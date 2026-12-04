"""Pfadlogik für Ablage-Bereiche (ohne Qt/COM).

Bereich = erstes Pfadsegment. Ordner, deren Segment mit ``_`` beginnt, sind
keine Vorschlagsziele (z. B. ``_Abgeschlossen``). Absolute Schlüssel
(führendes ``/``) und relative zum Posteingang werden gleich behandelt.
"""
from __future__ import annotations


def _segments(key: str) -> list[str]:
    return [p for p in str(key or "").replace("\\", "/").split("/") if p]


def is_excluded(key: str) -> bool:
    """True, wenn ein Pfadsegment mit ``_`` beginnt."""
    return any(seg.startswith("_") for seg in _segments(key))


def area_of(key: str) -> str:
    """Erstes Segment; führendes ``/`` bleibt, wenn vorhanden. Leer für leeren Schlüssel."""
    text = str(key or "")
    absolute = text.replace("\\", "/").startswith("/")
    parts = _segments(text)
    if not parts:
        return ""
    return ("/" if absolute else "") + parts[0]


def is_area(key: str) -> bool:
    """Genau ein Pfadsegment (Bereich selbst)."""
    return len(_segments(key)) == 1


def display_name(key: str) -> str:
    """Anzeige: ein Segment = Name; sonst ``<Bereich> › <letztes Segment>``."""
    parts = _segments(key)
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} › {parts[-1]}"
