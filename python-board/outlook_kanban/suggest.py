"""Lernende Ablage-Vorschläge – lokal, ohne Zusatzpakete, ohne Netzwerk.

Ein einfacher Naive-Bayes-Klassifikator lernt aus den Mails, die schon in den
gewählten Lernordnern liegen: Absender, Absender-Domain, Wörter im Betreff und die
Unterhaltung (ConversationID). Eine Antwort in einer Unterhaltung, die schon
einmal abgelegt wurde, ist dabei das stärkste Signal.

Vorschläge gibt es nur, wenn das Modell sich sicher ist und die Mail wenigstens
ein bekanntes Merkmal hat – lieber kein Vorschlag als ein falscher.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

# Präfixe von Antworten/Weiterleitungen, die nichts über den Inhalt sagen
_PREFIX = re.compile(r"^\s*((re|aw|wg|fw|fwd|antw|tr)\s*:\s*)+", re.IGNORECASE)
_WORD = re.compile(r"[a-zäöüß][a-zäöüß0-9\-]{2,}", re.IGNORECASE)
_STOP = {
    "und", "der", "die", "das", "für", "mit", "von", "den", "dem", "des", "ein", "eine",
    "einer", "auf", "aus", "bei", "ihre", "ihr", "ist", "zur", "zum", "the", "and", "for",
    "your", "you", "with", "from", "bitte", "info", "anfrage", "rückfrage", "frage",
}

# Gewicht je Merkmalsart (wie oft ein Merkmal „zählt“)
_WEIGHTS = {"conv": 4, "from": 2, "dom": 1, "name": 1, "w": 1}


def subject_words(subject: str) -> list[str]:
    text = _PREFIX.sub("", subject or "")
    return [w.lower() for w in _WORD.findall(text) if w.lower() not in _STOP]


def features(sender_email: str = "", sender_name: str = "", subject: str = "",
             conversation_id: str = "") -> list[str]:
    feats: list[str] = []
    email = (sender_email or "").strip().lower()
    if email:
        feats.append(f"from:{email}")
        if "@" in email:
            feats.append(f"dom:{email.rsplit('@', 1)[1]}")
    name = (sender_name or "").strip().lower()
    if name:
        feats.append(f"name:{name}")
    if conversation_id:
        feats.append(f"conv:{conversation_id}")
    feats.extend(f"w:{w}" for w in dict.fromkeys(subject_words(subject)))
    return feats


def _weighted(feats: list[str]) -> list[tuple[str, int]]:
    return [(f, _WEIGHTS.get(f.split(":", 1)[0], 1)) for f in feats]


class FolderSuggester:
    """Naive Bayes über Ordner. `learn` und `suggest` sind schnell (Mikrosekunden)."""

    def __init__(self, min_confidence: float = 0.85, min_examples: int = 3):
        self.min_confidence = min_confidence
        self.min_examples = min_examples
        self._docs: Counter[str] = Counter()                      # Ordner -> Anzahl Mails
        self._feat: dict[str, Counter[str]] = defaultdict(Counter)  # Ordner -> Merkmal -> Anzahl
        self._totals: Counter[str] = Counter()                    # Ordner -> Summe Merkmale
        self._vocab: set[str] = set()
        # Unterhaltung -> Ordner, in die Mails dieser Unterhaltung abgelegt wurden
        self._conv: dict[str, Counter[str]] = defaultdict(Counter)

    @property
    def trained(self) -> bool:
        return sum(1 for c in self._docs.values() if c >= self.min_examples) >= 1

    @property
    def example_count(self) -> int:
        return sum(self._docs.values())

    def clear(self) -> None:
        self.__init__(self.min_confidence, self.min_examples)

    def learn(self, folder: str, feats: list[str]) -> None:
        for f in feats:
            if f.startswith("conv:"):
                self._conv[f][folder] += 1
        self._docs[folder] += 1
        for f, w in _weighted(feats):
            self._feat[folder][f] += w
            self._totals[folder] += w
            self._vocab.add(f)

    def scores(self, feats: list[str]) -> list[tuple[str, float]]:
        """Wahrscheinlichkeit je Ordner (Summe 1), absteigend."""
        folders = [f for f, n in self._docs.items() if n >= self.min_examples]
        if not folders:
            return []
        n_docs = sum(self._docs[f] for f in folders)
        vocab = len(self._vocab) or 1
        weighted = _weighted([f for f in feats if f in self._vocab])
        logp = {}
        for folder in folders:
            total = self._totals[folder]
            lp = math.log(self._docs[folder] / n_docs)
            counts = self._feat[folder]
            for f, w in weighted:
                lp += w * math.log((counts[f] + 1) / (total + vocab))
            logp[folder] = lp
        top = max(logp.values())
        exp = {f: math.exp(v - top) for f, v in logp.items()}
        norm = sum(exp.values())
        return sorted(((f, v / norm) for f, v in exp.items()), key=lambda x: -x[1])

    def suggest(self, feats: list[str]) -> tuple[str, float] | None:
        """Bester Ordner, wenn sicher genug – sonst None."""
        # 1. Regel: Teil einer Unterhaltung, die schon (eindeutig) abgelegt wurde
        for f in feats:
            folders = self._conv.get(f)
            if folders:
                (best, n), *rest = folders.most_common()
                if not rest or n >= 3 * rest[0][1]:
                    return best, 0.97
        # 2. Wahrscheinlichkeitsmodell über Absender und Betreff
        known = [f for f in feats if f in self._vocab]
        if not known:
            return None
        # Nur Betreffwörter und sonst nichts Bekanntes? Dann mindestens zwei davon.
        if all(f.startswith("w:") for f in known) and len(known) < 2:
            return None
        ranked = self.scores(feats)
        if not ranked:
            return None
        folder, p = ranked[0]
        return (folder, p) if p >= self.min_confidence else None


class CosineSimilarity(float):
    """Semantic similarity, distinct from estimated classifier confidence."""


def confidence_text(p: float) -> str:
    """Sicherheit für die Anzeige – nie „100 %“, eine Wahrscheinlichkeit ist keine Garantie."""
    if isinstance(p, CosineSimilarity):
        return f"Ähnlichkeit {p:.2f}"
    if p >= 0.97:
        return "sehr sicher"
    return f"{min(p, 0.99):.0%} sicher"


# Interne Quellnamen → Alltagssprache auf der Karte (Dashboard/Hilfe behalten die Fachbegriffe)
_SOURCE_LABELS = {
    "Bayes": "aus Betreff",
    "Embedding": "aus Inhalt",
    "Hybrid": "Betreff+Inhalt",
    "Regel": "Regel",
    "Bereich": "Bereich",
    "KI": "lokale KI",
    "KI-Stichwahl": "KI-Wahl",
}


def suggestion_source_label(source: str | None) -> str:
    """Kurzer deutscher Herkunftshinweis für den Ablage-Vorschlag auf der Karte."""
    if not source:
        return _SOURCE_LABELS["Bayes"]
    return _SOURCE_LABELS.get(source, source)
