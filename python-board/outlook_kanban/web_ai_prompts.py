"""Prompts, Antwortschemas und Anfrageform der lokalen KI.

Einzige Quelle ist ``ai_prompts.json``, die auch die Desktop-App liest (``src-tauri/ollama/src/prompts.rs``).
``tests/fixtures/ai-requests.json`` prüft, dass beide Seiten dieselben Anfragen senden.
"""

from __future__ import annotations

import copy
import json
import re
from datetime import date
from functools import cache
from pathlib import Path

# Wie lange Ollama das Modell nach einer Anfrage geladen hält.
KEEP_ALIVE = "30m"
# Reserve für die Antwort, wenn der Befehl kein eigenes Tokenlimit hat.
_ANSWER_RESERVE = 1024
# Feste Stufen des Kontextfensters. Wechselnde Werte ließen Ollama das Modell bei jeder Anfrage neu laden.
_CONTEXT_TIERS = (8192, 16384, 32768)


@cache
def _all() -> dict:
    return json.loads(Path(__file__).with_name("ai_prompts.json").read_text(encoding="utf-8"))


def _command(name: str) -> dict:
    return _all()["befehle"][name]


def version() -> int:
    """Version der Prompts. Das Board erstellt gespeicherte Analysen neu, wenn sie sich ändert."""
    return int(_all()["version"])


def default_types() -> list[str]:
    """Mail-Arten, wenn der Aufrufer keine eigenen nennt."""
    return list(_all()["standard_arten"])


def schema(name: str) -> dict:
    """Antwortschema eines Befehls (Kopie, damit die Stichwahl ihre Kandidaten eintragen kann)."""
    return copy.deepcopy(_command(name)["schema"])


def weekday(received: str) -> str:
    """Deutscher Wochentag des Eingangs (``JJJJ-MM-TT`` am Anfang), leer ohne gültiges Datum."""
    day = received[:10]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day):
        return ""
    try:
        return _all()["wochentage"][date.fromisoformat(day).weekday()]
    except ValueError:
        return ""


def model_context(metadata) -> int | None:
    """Kontextlänge laut ``/api/show``."""
    info = metadata.get("model_info") if isinstance(metadata, dict) else None
    if not isinstance(info, dict):
        return None
    value = next((value for key, value in info.items() if key.endswith(".context_length")), None)
    return value if type(value) is int and value >= 0 else None


def can_think(metadata) -> bool:
    """Ollama meldet in ``/api/show`` unter ``capabilities`` u. a. „thinking“."""
    capabilities = metadata.get("capabilities") if isinstance(metadata, dict) else None
    return isinstance(capabilities, list) and "thinking" in capabilities


def context_size(chars: int, reserve: int, model_limit: int | None) -> int:
    """Kleinste Stufe, in die Prompt (grob drei Zeichen je Token) und Antwortreserve passen, höchstens die Modellgrenze."""
    needed = -(-chars // 3) + reserve
    tier = next((tier for tier in _CONTEXT_TIERS if tier >= needed), _CONTEXT_TIERS[-1])
    return min(tier, model_limit) if model_limit else tier


def dumps(value) -> str:
    """Kompaktes JSON wie ``serde_json::to_string``."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def chat_request(model: str, name: str, context: dict, schema_override: dict | None = None, metadata=None) -> dict:
    """Anfrage an Ollamas ``/api/chat`` für den Befehl ``name``. Für llama.cpp und LM Studio übersetzt ``LocalModel.chat``."""
    spec = _command(name)
    system = spec["system"]
    user = dumps(context)
    limit = spec.get("max_tokens")
    options = {"temperature": spec["temperatur"]}
    if limit is not None:
        options["num_predict"] = limit
    options["num_ctx"] = context_size(len(system) + len(user), limit or _ANSWER_RESERVE, model_context(metadata))
    payload = {
        "model": model, "stream": False, "keep_alive": KEEP_ALIVE,
        "format": schema_override if schema_override is not None else schema(name), "options": options,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    # Denkende Modelle brauchen sonst ein Vielfaches der Zeit. Ollama nimmt `think` nur bei Modellen mit „thinking“ an.
    if spec.get("denken") is False and can_think(metadata):
        payload["think"] = False
    return payload
