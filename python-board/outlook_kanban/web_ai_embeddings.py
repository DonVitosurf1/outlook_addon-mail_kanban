"""Semantic board commands backed by verified local models and cached vectors."""
from __future__ import annotations

import hashlib
import math
import os
import re
import struct
import sys
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from operator import mul
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from .web_ai_local import LocalModel


Vector = tuple[float, ...]


_TEXT_LIMIT = 2200
_MAX_VECTOR_BYTES = 128 * 1024
_TOKEN = re.compile(r"[0-9a-fA-F]{64}")
_DIMENSION_ERROR = "Dimensionen der Embeddings stimmen nicht überein."
_PRUNE_LOCK = Lock()
_LAST_PRUNE: dict[Path, float] = {}


def unit(values: list | tuple) -> Vector:
    """Validate and normalize an embedding before computing cosine similarity."""
    if not isinstance(values, (list, tuple)) or not values or not all(type(x) in (int, float) for x in values):
        raise ValueError("Ungültiger Embedding-Vektor")
    norm = math.hypot(*values)
    if not math.isfinite(norm) or not norm:
        raise ValueError("Ungültige Vektorlänge")
    return tuple(x / norm for x in values)


def _multiply_and_sum(a: Vector, b: Vector) -> float:
    return sum(map(mul, a, b))


_dot_product = getattr(math, "sumprod", _multiply_and_sum)


def _cache_path() -> Path:
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return root / "OutlookKanban" / "embeddings-v1"
    root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return root / "outlook-kanban" / "embeddings-v1"


def _token(url: str, model: str, text: str) -> str:
    # Keep the native length-prefixed token format. Only the hash names the cache file.
    digest = hashlib.sha256()
    for value in (url, model, text):
        data = value.encode("utf-8")
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


class _VectorCache:
    def __init__(self, root: Path):
        self.root = root

    def load(self, token: str) -> Vector | None:
        if not _TOKEN.fullmatch(token):
            return None
        try:
            with (self.root / token).open("rb") as source:
                data = source.read(_MAX_VECTOR_BYTES + 1)
            if len(data) > _MAX_VECTOR_BYTES or len(data) % 4:
                return None
            return unit(struct.unpack(f"<{len(data) // 4}f", data))
        except (OSError, ValueError):
            return None

    def save(self, token: str, vector: Vector) -> None:
        if len(vector) * 4 > _MAX_VECTOR_BYTES:
            return
        temporary = None
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            self._prune()
            with NamedTemporaryFile(dir=self.root, delete=False) as target:
                temporary = Path(target.name)
                target.write(struct.pack(f"<{len(vector)}f", *vector))
            temporary.replace(self.root / token)
        except OSError:
            pass
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    def _prune(self) -> None:
        with _PRUNE_LOCK:
            now = time.monotonic()
            if now - _LAST_PRUNE.get(self.root, -math.inf) < 900:
                return
            _LAST_PRUNE[self.root] = now
        entries = []
        for path in self.root.iterdir():
            if _TOKEN.fullmatch(path.name):
                try:
                    info = path.stat()
                    entries.append((info.st_mtime, info.st_size, path))
                except OSError:
                    continue
        size = 0
        for index, (_, length, path) in enumerate(sorted(entries, reverse=True)):
            size += length
            if index >= 16000 or size > 160 * 1024 * 1024:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    continue


class _Embeddings:
    def __init__(self, args: dict, cache: _VectorCache):
        self.client = LocalModel(_field(args, "url", str), shared=True)
        self.model = _field(args, "model", str)
        self.cache = cache
        self.client.local_metadata(self.model)

    def token(self, text: str) -> str:
        return _token(self.client.url, self.model, text)

    def vectors(self, texts: list[str], *, batch_size: int = 16) -> tuple[list[Vector], int]:
        tokens = [self.token(text) for text in texts]
        vectors = {}
        missing = {}
        for token, text in zip(tokens, texts, strict=True):
            if token in vectors or token in missing:
                continue
            vector = self.cache.load(token)
            if vector is None:
                missing[token] = text
            else:
                vectors[token] = vector
        pending = list(missing.items())
        for offset in range(0, len(pending), batch_size):
            batch = pending[offset:offset + batch_size]
            response = self.client.embed(self.model, [text for _, text in batch])
            if not isinstance(response, list) or len(response) != len(batch):
                raise ValueError("Embedding-Antwort unvollständig.")
            try:
                normalized = [unit(vector) for vector in response]
            except (ValueError, OverflowError) as exc:
                raise ValueError("Ungültige Embeddings.") from exc
            for (token, _), vector in zip(batch, normalized, strict=True):
                self.cache.save(token, vector)
                vectors[token] = vector
        return [vectors[token] for token in tokens], len(missing)


def _field(obj, key, kind, default=None):
    value = obj.get(key, default) if isinstance(obj, dict) else None
    if type(value) is not kind:
        raise ValueError(f"Ungültiger Parameter für Embeddings: {key}.")
    return value


def _number(value) -> float:
    if type(value) in (int, float):
        try:
            value = float(value)
            if math.isfinite(value):
                return value
        except OverflowError:
            pass
    raise ValueError("Ungültiger Zahlenwert für Embeddings.")


def _eligible(key: str) -> bool:
    return bool(key.strip()) and all(not part.startswith("_") for part in key.replace("\\", "/").split("/"))


@dataclass(frozen=True)
class _Item:
    id: str
    text: str


def _items(obj: dict) -> list[_Item]:
    return [_Item(_field(row, "id", str), _field(row, "text", str)[:_TEXT_LIMIT])
            for row in _field(obj, "items", list)]


def _weighted_sum(vectors: list[Vector], weights: list[float]) -> Vector:
    if not vectors:
        return ()
    dimension = len(vectors[0])
    totals = [0.0] * dimension
    for vector, weight in zip(vectors, weights, strict=True):
        if len(vector) != dimension:
            raise ValueError(_DIMENSION_ERROR)
        for i, value in enumerate(vector):
            totals[i] += value * weight
    return tuple(totals)


def _unit_or_none(vector: Vector) -> Vector | None:
    try:
        return unit(vector)
    except ValueError:
        return None


def _cosine(a: Vector, b: Vector) -> float | None:
    if not a or len(a) != len(b):
        return None
    norm = math.hypot(*a) * math.hypot(*b)
    if not norm:
        return None
    score = _dot_product(a, b) / norm
    return score if math.isfinite(score) else None


def _scores(query: Vector, candidates: Iterable[tuple[str, Vector]]) -> Iterator[tuple[str, float]]:
    return ((key, score) for key, vector in candidates if (score := _cosine(query, vector)) is not None)


def _ranked(query: Vector, candidates: Iterable[tuple[str, Vector]]) -> list[tuple[str, float]]:
    return sorted(_scores(query, candidates), key=lambda match: match[1], reverse=True)


def _members(obj: dict, name: str, field: str) -> list[tuple[str, list[_Item]]]:
    return [(_field(row, field, str), _items(row)) for row in _field(obj, name, list)]


def _split(vectors: list[Vector], sets: list[tuple[str, list[_Item]]]) -> Iterator[tuple[str, list[_Item], list[Vector]]]:
    offset = 0
    for key, items in sets:
        end = offset + len(items)
        yield key, items, vectors[offset:end]
        offset = end


def _embed(args: dict, cache: _VectorCache) -> int:
    items = _items(args)
    client = _Embeddings(args, cache)
    return client.vectors([item.text for item in items])[1]


def _rank(args: dict, cache: _VectorCache) -> list[dict]:
    query = _field(args, "query", str)[:_TEXT_LIMIT]
    items = _items(args)
    client = _Embeddings(args, cache)
    vectors, _ = client.vectors([query, *(item.text for item in items)])
    candidates = ((item.id, vector) for item, vector in zip(items, vectors[1:], strict=True))
    return [{"id": key, "score": score} for key, score in _ranked(vectors[0], candidates)]


def _groups(args: dict, cache: _VectorCache) -> list[dict]:
    items = _items(args)
    groups = _members(args, "groups", "name")
    texts = [item.text for _, group in groups for item in group]
    client = _Embeddings(args, cache)
    vectors, _ = client.vectors(texts + [item.text for item in items])
    centers = []
    for name, group, members in _split(vectors, groups):
        center = _unit_or_none(_weighted_sum(members, [1.0] * len(group)))
        if center is not None:
            centers.append((name, center))
    matches = []
    for item, vector in zip(items, vectors[len(texts):], strict=True):
        ranking = _ranked(vector, centers)
        if ranking:
            key, score = ranking[0]
            margin = score - ranking[1][1] if len(ranking) > 1 else 1.0
            matches.append({"id": item.id, "best": key, "score": score, "margin": margin})
    return matches


def _require_matching_vectors(vectors: list[Vector]) -> None:
    if vectors and any(len(vector) != len(vectors[0]) for vector in vectors):
        raise ValueError(_DIMENSION_ERROR)


def _outliers(args: dict, cache: _VectorCache) -> list[dict]:
    threshold, margin = _number(args.get("threshold")), _number(args.get("margin"))
    folders = [(key, items) for key, items in _members(args, "folders", "key") if _eligible(key) and items]
    client = _Embeddings(args, cache)
    vectors, _ = client.vectors([item.text for _, items in folders for item in items])
    _require_matching_vectors(vectors)
    members = list(_split(vectors, folders))
    sums = [_weighted_sum(group, [1.0] * len(items)) for _, items, group in members]
    centers = [_unit_or_none(total) for total in sums]
    result = []
    for index, (folder, items, group) in enumerate(members):
        if len(items) < 2:
            continue
        # The native evaluator prefers the last folder when the foreign scores tie.
        other_centers = [(folders[i][0], center) for i in reversed(range(len(folders)))
                         if i != index and (center := centers[i]) is not None]
        for item, vector in zip(items, group, strict=True):
            rest = tuple(value - x for value, x in zip(sums[index], vector, strict=True))
            own = _cosine(vector, rest)
            if own is None:
                continue
            best = max(_scores(vector, other_centers), key=lambda match: match[1], default=None)
            if best is not None:
                suggested, other = best
                if other >= threshold and other - own >= margin:
                    result.append({"id": item.id, "folder": folder, "suggested": suggested, "own": own, "other": other})
    return sorted(result, key=lambda row: row["other"] - row["own"], reverse=True)


def _clusters(args: dict, cache: _VectorCache) -> list[dict]:
    items = _items(args)
    minimum, threshold = _field(args, "minSize", int), _number(args.get("threshold"))
    if minimum < 0:
        raise ValueError("Ungültige Mindestgröße für Embeddings.")
    client = _Embeddings(args, cache)
    vectors, _ = client.vectors([item.text for item in items])
    _require_matching_vectors(vectors)
    norms = [math.hypot(*vector) for vector in vectors]
    taken = set()
    clusters = []
    for seed, vector in enumerate(vectors):
        if seed in taken:
            continue
        taken.add(seed)
        members = [items[seed].id]
        total = vector
        norm = norms[seed]
        for other in range(seed + 1, len(vectors)):
            if not norm:
                break
            if other in taken:
                continue
            score = _dot_product(vectors[other], total) / (norms[other] * norm)
            if score >= threshold:
                taken.add(other)
                members.append(items[other].id)
                total = tuple(value + x for value, x in zip(total, vectors[other], strict=True))
                norm = math.hypot(*total)
        if len(members) >= max(1, minimum):
            clusters.append({"ids": members})
    return sorted(clusters, key=lambda group: len(group["ids"]), reverse=True)


def _sample_weight(weight: float) -> float:
    return min(1.0, max(0.01, weight))


def _profile_share(weight: float, length: int) -> float:
    return min(0.5, max(weight, 3.0 / (length + 3)))


def _blend(base: Vector, description: Vector, weight: float) -> Vector:
    return tuple((1 - weight) * b + weight * d for b, d in zip(base, description, strict=True))


def _centroid(args: dict, cache: _VectorCache) -> dict:
    samples = _field(args, "samples", list)
    entries = [(_field(row, "text", str)[:_TEXT_LIMIT], _number(row.get("weight"))) for row in samples][:300]
    description = _field(args, "description", str)
    weight = _number(args.get("descriptionWeight"))
    client = _Embeddings(args, cache)
    vectors, _ = client.vectors([text for text, _ in entries], batch_size=24)
    weights = [_sample_weight(value) for _, value in entries]
    total = _weighted_sum(vectors, weights)
    weight_total = sum(weights)
    mean = tuple(value / weight_total for value in total)
    if description.strip() and weight > 0:
        descriptions, _ = client.vectors([description[:1000]])
        profile = descriptions[0]
        if mean and len(profile) != len(mean):
            raise ValueError("Dimension des Steckbriefs passt nicht.")
        mean = _blend(mean, profile, _profile_share(weight, len(samples))) if mean else profile
    return {
        "vector": list(unit(mean)),
        "index": {
            "members": [{"token": client.token(text), "weight": value} for text, value in entries],
            "description": client.token(description[:1000]) if description else None,
        },
    }


def _suggest(args: dict, cache: _VectorCache) -> list[dict]:
    folders = [(_field(row, "key", str), _field(row, "profile", str, "")) for row in _field(args, "folders", list)]
    targets = [(key, profile) for key, profile in folders if _eligible(key)]
    supplied = _field(args, "centroids", dict)
    if any(not isinstance(row, list) for row in supplied.values()):
        raise ValueError("Ungültige Ordnervektoren.")
    centroids = {key: tuple(_number(x) for x in row) for key, row in supplied.items()}
    query = _field(args, "text", str)[:_TEXT_LIMIT]
    client = _Embeddings(args, cache)
    if not targets:
        return []
    vectors, _ = client.vectors([query])
    vector = vectors[0]
    scores = []
    missing = []
    for key, profile in targets:
        score = _cosine(vector, centroids.get(key, ()))
        if score is None:
            missing.append((key, profile))
        else:
            scores.append((key, score))
    fallback, _ = client.vectors([f"{key}\n{profile[:500]}" for key, profile in missing], batch_size=24)
    candidates = ((key, center) for (key, _), center in zip(missing, fallback, strict=True))
    scores.extend(_scores(vector, candidates))
    scores.sort(key=lambda match: match[1], reverse=True)
    return [{"folder": key, "score": score} for key, score in scores[:3]]


def _holdout(args: dict, cache: _VectorCache) -> dict:
    weight = _number(args.get("weight"))
    threshold, margin = _number(args.get("threshold")), _number(args.get("margin"))
    result = {"predictions": [], "tested": 0, "missing": 0,
              "plain": {"shown": 0, "correct": 0}, "profiled": {"shown": 0, "correct": 0}}
    plain, profiled, queries = [], [], []
    for folder in _field(args, "folders", list):
        key = _field(folder, "key", str)
        index = _field(folder, "index", dict)
        members = [(_field(row, "token", str), _number(row.get("weight"))) for row in _field(index, "members", list)]
        description = index.get("description")
        if description is not None and not isinstance(description, str):
            raise ValueError("Ungültiger Steckbrief-Index.")
        held = _field(folder, "held", dict)
        if any(not isinstance(id_, str) or not isinstance(pos, str) or not pos.isascii() or not pos.isdecimal()
               for pos, id_ in held.items()):
            raise ValueError("Ungültige Teststichprobe.")
        if not _eligible(key):
            continue
        held = {int(pos): id_ for pos, id_ in held.items()}
        training, weights = [], []
        training_missing = False
        for pos, (token, sample_weight) in enumerate(members):
            vector = cache.load(token)
            if pos in held:
                if vector is None:
                    result["missing"] += 1
                else:
                    queries.append((key, held[pos], vector))
            elif vector is None:
                training_missing = True
            else:
                training.append(vector)
                weights.append(_sample_weight(sample_weight))
        # Keep held-out queries even if their folder's training centroid cannot be rebuilt.
        if training_missing or not training or any(len(v) != len(training[0]) for v in training):
            continue
        base = _unit_or_none(_weighted_sum(training, weights))
        if base is None:
            continue
        plain.append((key, base))
        profile = cache.load(description) if description and weight > 0 else None
        if profile is not None and len(profile) == len(base):
            base = _blend(base, profile, _profile_share(weight, len(training)))
        profiled.append((key, base))
    for truth, id_, vector in queries:
        result["tested"] += 1
        for mode, centers in (("plain", plain), ("profiled", profiled)):
            ranking = _ranked(vector, centers)
            if not ranking:
                continue
            folder, score = ranking[0]
            gap = score - ranking[1][1] if len(ranking) > 1 else math.inf
            if score > threshold and gap > 0 and gap >= margin:
                result[mode]["shown"] += 1
                result[mode]["correct"] += folder == truth
                if mode == "profiled":
                    result["predictions"].append({"truth": truth, "id": id_, "folder": folder, "gap": gap if math.isfinite(gap) else 1.0})
    return result


_OPERATIONS = {
    "ai_centroid": _centroid,
    "ai_clusters": _clusters,
    "ai_embed": _embed,
    "ai_groups": _groups,
    "ai_holdout": _holdout,
    "ai_outliers": _outliers,
    "ai_rank": _rank,
    "ai_suggest": _suggest,
}
COMMANDS = frozenset(_OPERATIONS)


def execute(command: str, args: dict, *, cache_path: Path | None = None) -> int | list | dict:
    """Invoke a semantic board command with its native JSON argument and result shapes."""
    if not isinstance(command, str) or command not in COMMANDS or not isinstance(args, dict):
        raise ValueError("Unbekannter Embedding-Befehl.")
    return _OPERATIONS[command](args, _VectorCache(cache_path if cache_path is not None else _cache_path()))
