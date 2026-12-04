"""Local Ollama embeddings and bounded, content-addressed folder centroids."""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
from collections import OrderedDict
from datetime import datetime
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable
from urllib.parse import urlparse

from .llm import strip_quoted
from .suggest import CosineSimilarity

log = logging.getLogger(__name__)
Vector = tuple[float, ...]


BATCH_SIZE = 32

Sample = tuple[str, str] | tuple[str, str, datetime | None]


def recommended_instruction(model: str) -> str:
    """Return a sensible instruction prefix for known embedding models."""
    name = model.lower()
    if "nomic" in name:
        return "search_document: "
    if "qwen3-embedding" in name or "qwen3" in name:
        return "Instruct: Represent this email for folder classification. "
    if "bge" in name or "mxbai" in name or "snowflake" in name:
        return ""
    if "e5" in name:
        return "query: "
    return "search_document: "  # safe default for many modern models



def folder_description_text(key: str, description: str) -> str:
    """Build embedding text from a folder description."""
    return f"Ordner: {key}\nBeschreibung: {description.strip()}" if description.strip() else ""


def mail_text(subject: str, body: str, sender_email: str = "", sender_name: str = "",
              *, include_sender: bool = True, instruction: str = "", folder_desc: str = "") -> str:
    """Use the same bounded input for historical, filed and incoming mail."""
    _, at, domain = sender_email.strip().rpartition("@")
    parts = []
    if instruction.strip():
        parts.append(instruction.strip())
    if folder_desc.strip():
        parts.append(f"Ordnerbeschreibung: {folder_desc.strip()[:200]}")
    parts.append(subject.strip()[:300])

    if include_sender and at and domain and not any(c.isspace() for c in domain):
        parts.append("Domain: " + domain.casefold()[:253])
    if include_sender and sender_name.strip():
        parts.append("Absender: " + sender_name.strip()[:120])
    parts.append(strip_quoted(body[:4000])[:1500])

    return "\n".join(part for part in parts if part)


def unit(values: list | tuple) -> Vector:
    """Validate and normalize an embedding before computing cosine similarity."""
    if not isinstance(values, (list, tuple)) or not values or not all(type(x) in (int, float) for x in values):
        raise ValueError("Ungültiger Embedding-Vektor")
    norm = math.hypot(*values)
    if not math.isfinite(norm) or not norm:
        raise ValueError("Ungültige Vektorlänge")
    return tuple(x / norm for x in values)


class OllamaEmbedder:
    """Contact only loopback, without proxy or redirect handling."""

    def __init__(self, model: str, *, timeout: float = 8, url: str = "http://127.0.0.1:11434"):
        self.timeout = timeout
        self.model = model
        self.verified = False
        parsed = urlparse(url)
        if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("Nur lokale Adressen für Embeddings erlaubt")
        self.host = parsed.hostname or "127.0.0.1"
        self.port = parsed.port or 11434

    def _post(self, path: str, payload: dict) -> dict:
        conn = HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            conn.request("POST", path, json.dumps(payload).encode(), {"Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"Ollama HTTP {response.status}")
            data = json.loads(response.read())
            if not isinstance(data, dict):
                raise ValueError("Ungültige Ollama-Antwort")
            return data
        finally:
            conn.close()

    def __call__(self, texts: list[str]) -> list:
        if not self.verified:
            info = self._post("/api/show", {"model": self.model})
            if not info.get("model_info") or info.get("remote_model") or info.get("remote_host") or "cloud" in self.model.lower():
                raise ValueError("Lokales Embedding-Modell erforderlich")
            self.verified = True
        return self._post("/api/embed", {"model": self.model, "input": texts})["embeddings"]


class HybridSuggester:
    """Compare incoming messages with the mean of each folder's unit vectors."""

    def __init__(self, model: str, limit: int, path: Path | None,
                 embed: Callable[[list[str]], list] | None = None, *, weight_recent: bool = False,
                 url: str = "http://127.0.0.1:11434", description_weight: float = 0.15):
        self.model, self.limit, self.path = model, limit, path
        self.weight_recent = weight_recent
        # Ordnerbeschreibung: fester Mindestanteil am Mittelpunkt (bei wenigen Beispielen mehr, max. 50 %)
        self.description_weight = max(0.0, min(0.5, description_weight))
        self.descriptions: dict[str, tuple[str, Vector]] = {}   # Ordner -> (Text, Vektor)
        self._base: dict[str, Vector] = {}                       # Mittel der Beispiele ohne Beschreibung
        self.embed = embed or OllamaEmbedder(model, url=url)
        self.members: dict[str, dict[str, Vector]] = {}
        self.centroids: dict[str, Vector] = {}
        self.stats = {"accepted": 0, "rejected": 0, "embedding_hits": 0, "bayes_fallbacks": 0}

        self._folder_hashes: dict[str, str] = {}
        self._queries: OrderedDict[str, Vector] = OrderedDict()
        self._query_path = path.with_name("queries.json") if path else None
        if self._query_path and self._query_path.exists():
            try:
                data = json.loads(self._query_path.read_text(encoding="utf-8"))
                if data.get("version") == 1 and data.get("model") == model:
                    for text, vec in data.get("queries", {}).items():
                        self._queries[text] = unit(vec)
                        if len(self._queries) >= 512:
                            break
            except (ValueError, TypeError, KeyError, OSError):
                self._queries.clear()
        if path and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data["version"] == 3 and data["model"] == model:
                    for key, (text, vector) in (data.get("descriptions") or {}).items():
                        self.descriptions[key] = (str(text), unit(vector))
                    for key, entries in data["folders"].items():
                        self._replace(key, {k: unit(v) for k, v in entries})
                    if "stats" in data and isinstance(data["stats"], dict):
                        self.stats.update(data["stats"])
            except (ValueError, TypeError, AttributeError, KeyError, OSError, OverflowError):
                self.members.clear()
                self.centroids.clear()

    def _vectors(self, texts: list[str]) -> list[Vector]:
        rows = self.embed(texts)
        if not isinstance(rows, list) or len(rows) != len(texts):
            raise ValueError("Unvollständige Embeddings")
        return [unit(row) for row in rows]

    def prepare_queries(self, texts: list[str]) -> None:
        """Embed each uncached input once, in bounded Ollama requests."""
        missing = list(dict.fromkeys(t for t in texts if t and t not in self._queries))
        for start in range(0, len(missing), BATCH_SIZE):
            batch = missing[start:start + BATCH_SIZE]
            self._queries.update(zip(batch, self._vectors(batch), strict=True))
            while len(self._queries) > 512:
                self._queries.popitem(last=False)
            self._save_queries()

    def _save_queries(self) -> None:
        if self._query_path is None:
            return
        payload = {
            "version": 1,
            "model": self.model,
            "queries": {k: list(v) for k, v in list(self._queries.items())[-256:]},  # keep recent
        }
        try:
            self._query_path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", dir=self._query_path.parent, delete=False, encoding="utf-8") as output:
                temporary = Path(output.name)
                json.dump(payload, output, separators=(",", ":"))
            os.replace(temporary, self._query_path)
        except OSError:
            log.warning("Query-Cache konnte nicht gespeichert werden.")
        finally:
            if 'temporary' in locals() and temporary.exists():
                temporary.unlink(missing_ok=True)

    def query(self, text: str) -> Vector:
        if text not in self._queries:
            self.prepare_queries([text])
        self._queries.move_to_end(text)
        return self._queries[text]

    def _mean(self, vectors: list[Vector]) -> Vector | None:
        if not vectors:
            return None
        axes = zip(*vectors, strict=True)
        if self.weight_recent and len(vectors) > 1:
            # The newest example counts twice as much as the oldest.
            n = len(vectors)
            weights = [2 - i / (n - 1) for i in range(n)]
            mean = tuple(math.fsum(x * w for x, w in zip(axis, weights)) for axis in axes)
        else:
            mean = tuple(map(math.fsum, axes))
        # A unit vector has the same direction for both sum and mean.
        return unit(mean) if any(mean) else None

    def description_share(self, examples: int) -> float:
        """Anteil der Ordnerbeschreibung am Mittelpunkt: mindestens description_weight, bei wenigen
        Beispielen mehr (3 Beispiele → 50 %), höchstens 50 %. 0 = Beschreibungen aus."""
        if self.description_weight <= 0:
            return 0.0
        return min(0.5, max(self.description_weight, 3 / (3 + examples)))

    def _blend(self, key: str, base: Vector | None, examples: int,
               use_description: bool = True) -> Vector | None:
        desc = self.descriptions.get(key) if use_description else None
        if desc is None or self.description_weight <= 0:
            return base
        if base is None:
            return desc[1]
        w = self.description_share(examples)
        mixed = tuple((1 - w) * b + w * d for b, d in zip(base, desc[1], strict=True))
        return unit(mixed) if any(mixed) else base

    def _replace(self, key: str, entries: dict[str, Vector]) -> None:
        base = self._mean(list(entries.values()))
        if base is not None:
            self._base[key] = base
        else:
            self._base.pop(key, None)
        centroid = self._blend(key, base, len(entries))
        if centroid is not None:
            self.centroids[key] = centroid
        else:
            self.centroids.pop(key, None)
        self.members[key] = entries

    def set_descriptions(self, texts: dict[str, str]) -> None:
        """Ordnerbeschreibungen einbetten (nur geänderte) und die Mittelpunkte neu mischen."""
        wanted = {k: t for k, t in texts.items() if t.strip()}
        changed = [k for k, t in wanted.items() if self.descriptions.get(k, ("", ()))[0] != t]
        for key in list(self.descriptions):
            if key not in wanted:
                del self.descriptions[key]
                changed.append(key)
        todo = [k for k in changed if k in wanted]
        for start in range(0, len(todo), BATCH_SIZE):
            batch = todo[start:start + BATCH_SIZE]
            for key, vector in zip(batch, self._vectors([wanted[k] for k in batch]), strict=True):
                self.descriptions[key] = (wanted[key], vector)
        for key in set(changed):
            if key in self.members or key in self.descriptions:
                self._replace(key, self.members.get(key, {}))
        if changed:
            self._save()

    def holdout_ranking(self, holdout: dict[str, set[str]], use_description: bool = True,
                        ) -> dict[str, list[tuple[str, float]]]:
        """Testlauf: Mittelpunkte OHNE die zurückgehaltenen Beispiele berechnen und jedes zurückgehaltene
        Beispiel damit vergleichen. holdout: Ordner -> Tokens. Ergebnis: Token -> [(Ordner, Kosinus) …]
        absteigend. Braucht keine neuen Embeddings (die Vektoren liegen schon im Speicher)."""
        centers = {}
        for key, entries in self.members.items():
            rest = [v for t, v in entries.items() if t not in holdout.get(key, set())]
            center = self._blend(key, self._mean(rest), len(rest), use_description)
            if center is not None:
                centers[key] = center
        result = {}
        for key, tokens in holdout.items():
            for token in tokens:
                vector = self.members.get(key, {}).get(token)
                if vector is None:
                    continue
                ranked = sorted(((k, math.fsum(a * b for a, b in zip(vector, c, strict=True)))
                                 for k, c in centers.items()), key=lambda x: -x[1])
                result[token] = ranked
        return result

    @staticmethod
    def _key(identity: str, text: str, received: datetime | None = None) -> str:
        stamp = received.isoformat() if received else ""
        return stamp + "|" + hashlib.sha256((identity + "\0" + text).encode()).hexdigest()

    def train(self, folders: dict[str, list[Sample]], cancelled: Callable[[], bool]) -> None:
        """Reconcile the selected snapshots, embedding only new or changed inputs."""
        for key in self.members.keys() - folders.keys():
            del self.members[key]
            self.centroids.pop(key, None)
            self._folder_hashes.pop(key, None)
        for key, samples in folders.items():
            # Dirty tracking: skip unchanged folders
            sample_keys = tuple(self._key(*s) for s in samples[:self.limit] if s[1])
            current_hash = hashlib.sha256("|".join(sample_keys).encode()).hexdigest()[:16]
            if current_hash == self._folder_hashes.get(key) and key in self.members:
                continue
            texts = {self._key(*s): s[1] for s in samples[:self.limit] if s[1]}
            previous = self.members.get(key, {})
            entries = {k: previous[k] for k in texts if k in previous}
            missing = [k for k in texts if k not in entries]
            for start in range(0, len(missing), BATCH_SIZE):
                if cancelled():
                    return
                batch = missing[start:start + BATCH_SIZE]
                entries.update(zip(batch, self._vectors([texts[k] for k in batch]), strict=True))
            self._replace(key, {k: entries[k] for k in texts})
            self._folder_hashes[key] = current_hash
        self._save()

    def reject(self, key: str, identity: str, text: str, received: datetime | None = None) -> None:
        """Remove a previously learned sample after user feedback that the suggestion was wrong."""
        token = self._key(identity, text, received)
        old = self.members.get(key, {})
        if token in old:
            del old[token]
            self._replace(key, old)
            self._save()
            self.stats["rejected"] = self.stats.get("rejected", 0) + 1
            # Track by source if we had one (caller should pass it)



    def learn(self, key: str, identity: str, text: str, received: datetime | None = None) -> None:
        """Insert the confirmed filing and evict the oldest sample at the limit."""
        token = self._key(identity, text, received)
        old = self.members.get(key, {})
        if text and token not in old:
            # Same newest-first ordering as the Outlook rebuild, even for late filings.
            ordered = sorted([token, *old], key=lambda k: k.partition("|")[0], reverse=True)[:self.limit]
            if token not in ordered:
                return
            entries = {k: self.query(text) if k == token else old[k] for k in ordered}
            self._replace(key, entries)
            self._save()
            self.stats["accepted"] = self.stats.get("accepted", 0) + 1


    def similar_examples(self, text: str, limit: int = 3) -> list[tuple[str, float]]:
        """Return top similar folder keys with scores for RAG context."""
        if not text or not self.centroids:
            return []
        try:
            vector = self.query(text)
        except Exception:
            return []
        ranked = []
        for key, center in self.centroids.items():
            cosine = math.fsum(a * b for a, b in zip(vector, center, strict=True))
            ranked.append((min(1.0, max(-1.0, cosine)), key))
        ranked.sort(reverse=True)
        return [(k, s) for s, k in ranked[:limit]]

    def suggest(self, text: str, threshold: float, min_margin: float = 0.0,
                candidates: set[str] | None = None) -> tuple[str, float, list[tuple[str, float]]] | None:
        """Return best match + top-3 list if criteria are met."""
        if not text or not self.centroids:
            return None
        vector = self.query(text)
        ranked = []
        for key in self.centroids if candidates is None else candidates.intersection(self.centroids):
            center = self.centroids[key]
            cosine = math.fsum(a * b for a, b in zip(vector, center, strict=True))
            ranked.append((min(1.0, max(-1.0, cosine)), key))
        ranked.sort(reverse=True)
        if log.isEnabledFor(logging.DEBUG):
            log.debug("Embedding Top-3 (Kosinus): %s", [(k, round(s, 4)) for s, k in ranked[:3]])
        if not ranked:
            return None
        score, key = ranked[0]
        gap = score - ranked[1][0] if len(ranked) > 1 else math.inf
        top3 = [(k, s) for s, k in ranked[:3]]
        if score > threshold and gap > 0 and gap >= min_margin:
            return key, CosineSimilarity(score), top3
        return None

    def _save(self) -> None:

        if self.path is None:
            return
        payload = {
            "version": 3,
            "model": self.model,
            "folders": {key: list(entries.items()) for key, entries in self.members.items()},
            "centroids": self.centroids,
            "descriptions": {k: [t, list(v)] for k, (t, v) in self.descriptions.items()},
            "stats": self.stats,
        }
        temporary = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False,
                                    encoding="utf-8") as output:
                temporary = Path(output.name)
                json.dump(payload, output, separators=(",", ":"))
            os.replace(temporary, self.path)
        except OSError:
            log.warning("Centroid-Cache konnte nicht gespeichert werden.")
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink(missing_ok=True)



EMBEDDING_ERRORS = (OSError, HTTPException, ValueError, TypeError, KeyError, OverflowError)
