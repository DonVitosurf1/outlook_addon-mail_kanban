"""Anbindung an ein lokales Sprachmodell (LLM) – nur auf diesem Rechner.

Unterstützt zwei verbreitete lokale Server:
- Ollama (eigene Schnittstelle, Standard: http://127.0.0.1:11434)
- OpenAI-kompatible Server wie llama.cpp (llama-server) oder LM Studio
  (z. B. http://127.0.0.1:8080 bzw. http://127.0.0.1:1234)

Sicherheit: Es werden ausschließlich Adressen auf diesem Rechner angesprochen
(localhost/127.0.0.1/::1), und ein eventuell eingestellter Firmen-Proxy wird
dafür bewusst NICHT benutzt. So kann kein Mailtext den Rechner verlassen.
Nur Python-Standardbibliothek, keine Zusatzpakete.
"""
from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

log = logging.getLogger(__name__)

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
MAX_BODY_CHARS = 3000

SYSTEM_PROMPT = """Du hilfst beim Sortieren von geschäftlichen E-Mails. Antworte nur mit JSON.
Felder:
- "zusammenfassung": genau 1 kurzer Satz auf Deutsch, handlungsnah für die Triage:
  Zuerst die erwartete Aktion oder Frage („Bitte: …“, „Rückfrage: …“, „Info: …“), dann der Kern.
  Kein Fluff, keine Anrede, maximal ~140 Zeichen. Das ist eine Zusammenfassung, kein Ordnervorschlag.
- "antwort_noetig": true, wenn der Empfänger etwas tun oder antworten soll, sonst false
  (z. B. Newsletter, reine Info, Lieferavis, automatische Mails → false)
- "frist": Datum JJJJ-MM-TT, falls eine Frist oder ein Termin genannt ist, sonst null.
  Relative Angaben („bis Freitag“, „nächste Woche“, „in 3 Tagen“) rechnest du vom Eingangsdatum
  der Mail aus, das über der Mail steht – nie von einem anderen Jahr.
- "ordner": der passendste Ordner aus der Liste oder null, wenn keiner passt.
  Beachte die genannten ähnlichen historischen Ordner als Orientierung, aber entscheide anhand des Inhalts.
- "arten": 0–2 Einträge nur aus der Liste „Arten“; "neue_art": nur wenn keine passt, sonst null.
Erfinde nichts, was nicht in der Mail steht."""

SCHEMA = {
    "type": "object",
    "properties": {
        "zusammenfassung": {"type": "string"},
        "antwort_noetig": {"type": "boolean"},
        "frist": {"type": ["string", "null"]},
        "ordner": {"type": ["string", "null"]},
        "arten": {"type": "array", "items": {"type": "string"}},
        "neue_art": {"type": ["string", "null"]},
    },
    "required": ["zusammenfassung", "antwort_noetig", "frist", "ordner", "arten", "neue_art"],
}

MAX_REPLY_CHARS = 2000

REPLY_SYSTEM_PROMPT = """Du schreibst einen Antwortvorschlag auf eine geschäftliche E-Mail. Antworte nur mit JSON im Feld "antwort".
Regeln:
- Schreibe in der Sprache der Mail (meist Deutsch), höflich und sachlich; Sie oder Du wie in der Mail.
- Beginne mit einer passenden Anrede und gehe auf die Fragen und Bitten der neuesten Nachricht ein. Höchstens etwa 120 Wörter.
- Ende mit einer kurzen Grußformel (z. B. „Viele Grüße“), aber ohne Namen und ohne Signatur – die fügt Outlook an.
- Erfinde keine Fakten, Termine, Preise oder Zusagen. Fehlt etwas, setze einen Platzhalter in eckigen Klammern, z. B. [Liefertermin].
- Absätze durch Leerzeilen trennen, kein Markdown."""

REPLY_SCHEMA = {
    "type": "object",
    "properties": {"antwort": {"type": "string"}},
    "required": ["antwort"],
}

BRIEFING_SCHEMA = {
    "type": "object",
    "properties": {"briefing": {"type": "string"}},
    "required": ["briefing"],
}

BRIEFING_SYSTEM_PROMPT = (
    "Du schreibst ein kurzes Morgen-Briefing für ein Mail-Board. Antworte nur mit JSON im Feld "
    "\"briefing\". Höchstens 5 Sätze auf Deutsch. Nutze ausschließlich die übergebenen Fakten "
    "(Zahlen, Betreffe, Absender) – keine Mailtexte erfinden."
)

MAX_BRIEFING_CHARS = 800

SUBFOLDER_SCHEMA = {
    "type": "object",
    "properties": {
        "unterordner": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "betreffe": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["name", "betreffe"],
            },
        },
    },
    "required": ["unterordner"],
}

SUBFOLDER_SYSTEM_PROMPT = (
    "Du schlägst Unterordner für einen Bereich vor. Antworte nur mit JSON. "
    "2–4 Unterordner mit kurzem Namen (ohne / oder \\) und Beispielbetreffen aus den Mails. "
    "Erfinde keine Themen, die in den Beispielen nicht vorkommen."
)

PROFILE_SCHEMA = {
    "type": "object",
    "properties": {
        "zweck": {"type": "string"},
        "passt": {"type": "array", "items": {"type": "string"}},
        "passt_nicht": {"type": "array", "items": {"type": "string"}},
        "stichworte": {"type": "array", "items": {"type": "string"}},
        "absender": {"type": "array", "items": {"type": "string"}},
        "partner": {"type": "array", "items": {"type": "string"}},
        "nummern": {"type": "array", "items": {"type": "string"}},
        "termine": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["zweck", "passt", "passt_nicht", "stichworte", "absender",
                 "partner", "nummern", "termine"],
}

PROFILE_SYSTEM_PROMPT = (
    "Du entwirfst einen kurzen Ordner-Steckbrief aus Beispielmails. Antworte nur mit JSON. "
    "Erfinde nichts; nur, was in den Beispielen steht. Leere Listen sind erlaubt."
)


class LLMError(Exception):
    """Für den Benutzer verständliche Fehlermeldung."""


@dataclass
class MailInsight:
    summary: str
    needs_reply: bool | None
    deadline: str | None
    folder: str | None
    seconds: float = 0.0
    raw: dict = field(default_factory=dict)
    types: list[str] = field(default_factory=list)
    new_type: str | None = None


def normalize_types(raw: dict, allowed: list[str]) -> tuple[list[str], str | None]:
    """Kanonisiert KI-Arten: max. 2 aus der Liste; neue Art nur wenn keine passt."""
    by_fold = {name.casefold(): name for name in allowed if str(name).strip()}
    known: list[str] = []
    unknown: list[str] = []
    for item in raw.get("arten") or []:
        name = str(item).strip()
        if not name:
            continue
        canon = by_fold.get(name.casefold())
        if canon is None:
            unknown.append(name)
            continue
        if canon.casefold() not in {k.casefold() for k in known}:
            known.append(canon)
        if len(known) >= 2:
            break
    known = known[:2]
    if known:
        return known, None
    candidate = unknown[0] if unknown else raw.get("neue_art")
    if candidate is None:
        return [], None
    text = str(candidate).strip()
    if not text or len(text) > 30 or text.casefold() in by_fold:
        return [], None
    return [], text


def strip_quoted(body: str) -> str:
    """Zitierten Verlauf („Von: … Gesendet: …“, „-----Original“) abschneiden –
    das Modell soll die neueste Nachricht bewerten, nicht den ganzen Verlauf."""
    patterns = [r"\n\s*-{3,}\s*Original", r"\n\s*Von:\s.*\n\s*Gesendet:", r"\n\s*From:\s.*\n\s*Sent:",
                r"\n\s*Am .{5,80} schrieb .{1,80}:", r"\n\s*On .{5,80} wrote:"]
    cut = len(body)
    for pattern in patterns:
        m = re.search(pattern, body)
        if m:
            cut = min(cut, m.start())
    return body[:cut].strip()


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)   # JSON irgendwo im Text
        if not m:
            raise LLMError(f"Das Modell hat kein JSON geliefert: {text[:200]!r}") from None
        data = json.loads(m.group(0))
    if not isinstance(data, dict):
        raise LLMError("Das Modell hat kein JSON-Objekt geliefert.")
    return data


WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def _date_header(today: date, received: datetime | None) -> str:
    """Datumszeilen für den Prompt: Ohne sie rät das Modell bei „bis Freitag“ ein Datum."""
    lines = [f"Heute ist {WEEKDAYS[today.weekday()]}, der {today:%d.%m.%Y}."]
    if received is not None:
        lines.append(f"Eingangsdatum der Mail: {WEEKDAYS[received.weekday()]}, {received:%d.%m.%Y}.")
    return "\n".join(lines) + "\n\n"


def _plausible_deadline(value: str | None, received: datetime | None) -> str | None:
    """Fristen vor dem Eingang oder mehr als zwei Jahre danach sind geraten – lieber keine."""
    if value is None or received is None:
        return value
    due = date.fromisoformat(value)
    if due < received.date() or due > received.date() + timedelta(days=730):
        log.info("KI-Frist %s verworfen (Eingang %s)", value, received.date())
        return None
    return value


def _clean_deadline(value) -> str | None:
    if not value or not isinstance(value, str):
        return None
    return value if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()) else None


class LocalLLM:
    def __init__(self, url: str = "http://127.0.0.1:11434", model: str = "", api: str = "auto",
                 timeout: float = 120.0, *, embedding_model: str = "nomic-embed-text"):
        parsed = urlparse(url)
        if parsed.hostname not in LOCAL_HOSTS:
            raise LLMError(
                f"Aus Datenschutzgründen sind nur lokale Adressen erlaubt (localhost/127.0.0.1), "
                f"nicht {parsed.hostname!r}."
            )
        self.embedding_model = embedding_model
        self.url = url.rstrip("/")
        self.model = model
        self.api = api            # "ollama", "openai" oder "auto"
        self.timeout = timeout
        # Kein Proxy für localhost – Firmen-Proxys aus HTTP(S)_PROXY bewusst ignorieren
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # ------------------------------------------------------------ HTTP
    def _request(self, path: str, payload: dict | None = None, timeout: float | None = None) -> dict:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(self.url + path, data=data,
                                     headers={"Content-Type": "application/json"})
        try:
            with self._opener.open(req, timeout=timeout or self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise LLMError(f"Der Modell-Server meldet Fehler {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            raise LLMError(
                f"Kein Modell-Server unter {self.url} erreichbar. Läuft Ollama / llama-server? ({exc})"
            ) from exc

    # ------------------------------------------------------------ Server und Modelle
    def detect_api(self) -> str:
        """Ermittelt, ob unter der Adresse Ollama oder ein OpenAI-kompatibler Server läuft."""
        if self.api != "auto":
            return self.api
        try:
            self._request("/api/tags", timeout=5)
            self.api = "ollama"
        except LLMError:
            self._request("/v1/models", timeout=5)   # wirft LLMError, wenn auch das nicht geht
            self.api = "openai"
        return self.api

    def list_installed_models(self) -> list[str]:
        """Alle Modellnamen auf dem Server, Embedding-Modelle eingeschlossen.

        Die Auswahlliste in den Einstellungen braucht sie. `list_models` blendet sie aus,
        damit die sprachliche KI nicht versehentlich ein Embedding-Modell nimmt."""
        if self.detect_api() == "ollama":
            models = self._request("/api/tags", timeout=5).get("models", [])
            return [m["name"] for m in models if m.get("name")]
        return [m["id"] for m in self._request("/v1/models", timeout=5).get("data", []) if m.get("id")]

    def list_models(self) -> list[str]:
        names = self.list_installed_models()
        if self.api != "ollama":
            return names
        embedding_names = {"nomic-embed-text", "mxbai-embed-large", "bge-m3"}
        current = self.embedding_model.removesuffix(":latest")
        return [name for name in names
                if name.removesuffix(":latest") != current and name.split(":")[0] not in embedding_names]

    def ensure_model(self) -> str:
        models = self.list_models()
        if not models:
            raise LLMError("Der Modell-Server läuft, hat aber noch kein Modell geladen "
                           "(bei Ollama z. B.: ollama pull qwen2.5:7b).")
        if not self.model:
            self.model = models[0]
        elif self.model not in models:
            raise LLMError(f"Modell {self.model!r} nicht gefunden. Vorhanden: {', '.join(models)}")
        return self.model

    # ------------------------------------------------------------ Anfragen
    def chat_json(self, system: str, user: str, schema: dict = SCHEMA) -> dict:
        api = self.detect_api()
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        if api == "ollama":
            payload = {"model": self.model, "messages": messages, "stream": False,
                       "format": schema, "options": {"temperature": 0}}
            try:
                text = self._request("/api/chat", payload).get("message", {}).get("content", "")
            except LLMError as exc:
                if "Fehler 4" not in str(exc) and "Fehler 5" not in str(exc):
                    raise
                # Ältere Ollama-Versionen kennen kein Schema – dann einfaches JSON
                payload["format"] = "json"
                text = self._request("/api/chat", payload).get("message", {}).get("content", "")
        else:
            payload = {"model": self.model, "messages": messages, "temperature": 0,
                       "response_format": {"type": "json_object"}}
            choices = self._request("/v1/chat/completions", payload).get("choices", [])
            text = choices[0].get("message", {}).get("content", "") if choices else ""
        return _parse_json(text)

    def analyze(self, subject: str, sender: str, body: str, folders: list[str],
                context_examples: list[tuple[str, float]] | None = None,
                received: datetime | None = None, today: date | None = None,
                folder_notes: dict[str, str] | None = None,
                types: list[str] | None = None) -> MailInsight:
        """Wertet eine Mail aus. Optional mit RAG-Kontext ähnlicher Ordner.
        received/today: damit relative Fristen („bis Freitag“) richtig umgerechnet werden.
        folder_notes: kurze Steckbrief-Zeilen je Ordner (Zweck; nicht: …).
        types: erlaubte Mail-Arten für „arten“ / „neue_art“."""
        text = strip_quoted(body or "")[:MAX_BODY_CHARS]
        context = ""
        if context_examples:
            lines = [f"- {folder} (Ähnlichkeit {score:.2f})" for folder, score in context_examples]
            context = "Ähnliche historische Ordner:\n" + "\n".join(lines) + "\n\n"
        notes = ""
        if folder_notes:
            note_lines = [f"- {key} — {note}" for key, note in folder_notes.items() if note]
            if note_lines:
                notes = "\n".join(note_lines) + "\n\n"
        types_line = ""
        if types:
            types_line = f"Arten: {', '.join(types)}\n"
        user = (f"{_date_header(today or date.today(), received)}"
                f"{context}{notes}"
                f"Ordner: {', '.join(folders) if folders else '(keine)'}\n"
                f"{types_line}\n"
                f"Von: {sender}\nBetreff: {subject}\n\n{text}")
        start = time.perf_counter()
        data = self.chat_json(SYSTEM_PROMPT, user)
        seconds = time.perf_counter() - start
        folder = data.get("ordner")
        if folder not in folders:
            folder = None
        needs = data.get("antwort_noetig")
        canon_types, new_type = normalize_types(data, types or [])
        return MailInsight(
            summary=str(data.get("zusammenfassung") or "").strip(),
            needs_reply=needs if isinstance(needs, bool) else None,
            deadline=_plausible_deadline(_clean_deadline(data.get("frist")), received),
            folder=folder,
            seconds=seconds,
            raw=data,
            types=canon_types,
            new_type=new_type,
        )

    def draft_reply(self, subject: str, sender: str, body: str, *, note: str = "",
                    received: datetime | None = None, today: date | None = None,
                    context: str = "") -> str:
        """Antwortvorschlag auf die neueste Nachricht (Umschalt+A). Gesendet wird nichts."""
        hint = f"Eigene Notiz zur Mail (nur als Hinweis, nicht zitieren): {note}\n\n" if note else ""
        folder_ctx = ""
        if context and str(context).strip():
            folder_ctx = ("Wissen zum Ordner (nur verwenden, wenn es zur Mail passt):\n"
                          f"{str(context).strip()}\n\n")
        user = (f"{_date_header(today or date.today(), received)}{hint}{folder_ctx}"
                f"Von: {sender}\nBetreff: {subject}\n\n{strip_quoted(body or '')[:MAX_BODY_CHARS]}")
        data = self.chat_json(REPLY_SYSTEM_PROMPT, user, REPLY_SCHEMA)
        text = str(data.get("antwort") or "").strip()[:MAX_REPLY_CHARS]
        if not text:
            raise LLMError("Die KI hat keinen Antworttext geliefert.")
        return text

    def briefing(self, facts: dict, today: date) -> str:
        """Kurzes Morgen-Briefing nur aus Fakten (kein Mailtext)."""
        payload = json.dumps(facts, ensure_ascii=False, default=str)
        user = f"Datum: {today.isoformat()}\nFakten (JSON):\n{payload}\n\nSchreibe das Briefing."
        data = self.chat_json(BRIEFING_SYSTEM_PROMPT, user, BRIEFING_SCHEMA)
        text = str(data.get("briefing") or "").strip()[:MAX_BRIEFING_CHARS]
        if not text:
            raise LLMError("Die KI hat kein Briefing geliefert.")
        return text

    def suggest_folder_description(self, folder: str, subjects: list[str],
                                   snippets: list[str] | None = None) -> str:
        """Kurze deutsche Beschreibung aus Betreffs und – wenn vorhanden – Textanfängen der Mails."""
        if not subjects:
            return ""
        snippets = snippets or [""] * len(subjects)
        lines = [f"- {s}" + (f" — {t[:300]}" if t else "") for s, t in zip(subjects[:12], snippets[:12])]
        prompt = (
            f"Ordner: {folder}\n"
            "Beispiele (Betreff — Textanfang):\n" + "\n".join(lines) +
            "\n\nSchreibe eine kurze Beschreibung (1 Satz) auf Deutsch, wofür dieser Ordner typischerweise ist."
        )
        try:
            data = self.chat_json("Antworte als JSON. Schreibe den Beschreibungssatz in das Feld "
                                  "„zusammenfassung“, die übrigen Felder bleiben leer.", prompt)
            return str(data.get("zusammenfassung") or data.get("description") or "").strip()[:200]
        except Exception:
            return ""

    @staticmethod
    def _clean_subfolder_name(name: str) -> str:
        text = (name or "").replace("/", " ").replace("\\", " ")
        text = re.sub(r"\s+", " ", text).strip()
        return text[:40]

    def propose_subfolders(self, area: str, examples: list[tuple[str, str]],
                           existing: list[str]) -> list[dict]:
        """2–4 Unterordner-Vorschläge; Namen bereinigen, Dubletten zusammenlegen."""
        lines = [f"- {s}" + (f" — {(t or '')[:200]}" if t else "") for s, t in (examples or [])[:40]]
        prompt = (
            f"Bereich: {area}\n"
            f"Bereits vorhanden: {', '.join(existing) if existing else '(keine)'}\n"
            "Mails direkt im Bereich (Betreff — Textanfang):\n"
            + ("\n".join(lines) if lines else "(keine)")
            + "\n\nSchlage 2–4 Unterordner vor."
        )
        data = self.chat_json(SUBFOLDER_SYSTEM_PROMPT, prompt, SUBFOLDER_SCHEMA)
        raw = data.get("unterordner") if isinstance(data, dict) else None
        if not isinstance(raw, list):
            raise LLMError("Die KI hat keine brauchbare Unterteilung gefunden.")
        known = {n.casefold() for n in existing if n}
        result: list[dict] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = self._clean_subfolder_name(str(item.get("name") or ""))
            if not name or name.casefold() in known:
                continue
            known.add(name.casefold())
            betreffe = item.get("betreffe")
            if isinstance(betreffe, list):
                samples = [str(b).strip() for b in betreffe if str(b).strip()]
            elif betreffe:
                samples = [str(betreffe).strip()]
            else:
                samples = []
            result.append({"name": name, "betreffe": samples})
        if len(result) < 2:
            raise LLMError("Die KI hat keine brauchbare Unterteilung gefunden.")
        return result[:4]

    def draft_profile(self, folder: str, kind: str, examples: list[tuple[str, str]]) -> dict:
        """Steckbrief-Felder aus Beispielmails. Erfindet nichts; leere Listen sind erlaubt."""
        lines = []
        for subject, snippet in (examples or [])[:12]:
            text = (snippet or "").strip()
            lines.append(f"- {subject}" + (f" — {text[:300]}" if text else ""))
        prompt = (
            f"Ordner: {folder}\nArt: {kind}\n"
            "Beispiele (Betreff — Textanfang):\n"
            + ("\n".join(lines) if lines else "(keine)")
            + "\n\nFülle die JSON-Felder. Erfinde nichts; nur, was in den Beispielen steht."
        )
        data = self.chat_json(PROFILE_SYSTEM_PROMPT, prompt, PROFILE_SCHEMA)
        result = {}
        for key in PROFILE_SCHEMA["required"]:
            value = data.get(key)
            if key == "zweck":
                result[key] = str(value or "").strip()
            else:
                if isinstance(value, list):
                    result[key] = [str(v).strip() for v in value if str(v).strip()]
                elif value:
                    result[key] = [str(value).strip()]
                else:
                    result[key] = []
        return result


# ====================================================================== Board-Anbindung

def insight_to_dict(r: MailInsight) -> dict:
    # dated: Frist wurde mit heutigem Datum und Eingangsdatum berechnet (ältere Einträge nicht)
    return {"summary": r.summary, "needs_reply": r.needs_reply, "deadline": r.deadline,
            "folder": r.folder, "seconds": round(r.seconds, 2), "dated": True,
            "types": list(r.types or []), "new_type": r.new_type}


class InsightCache:
    """Ergebnisse der lokalen KI, gespeichert in einer JSON-Datei, damit jede Mail nur
    einmal ausgewertet wird – auch über Neustarts hinweg. Schlüssel: MailCard.ai_key."""

    MAX_ENTRIES = 3000

    def __init__(self, path=None):
        self.path = path
        self._data: dict[str, dict] = {}
        if path is not None:
            try:
                self._data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._data = {}

    def get(self, key: str) -> dict | None:
        return self._data.get(key)

    def put(self, key: str, insight: dict) -> None:
        self._data[key] = insight
        if len(self._data) > self.MAX_ENTRIES:   # älteste Einträge zuerst raus
            for old in list(self._data)[: len(self._data) - self.MAX_ENTRIES]:
                del self._data[old]

    def save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            log.warning("KI-Zwischenspeicher nicht gespeichert: %s", exc)

    def clear(self) -> None:
        self._data.clear()
        self.save()

    def __len__(self) -> int:
        return len(self._data)


def ollama_executables() -> tuple[str | None, str | None]:
    """(„ollama app.exe“, „ollama.exe“) der Benutzer-Installation, falls vorhanden."""
    import os  # noqa: PLC0415
    import shutil  # noqa: PLC0415
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama")
    app = os.path.join(base, "ollama app.exe")
    cli = os.path.join(base, "ollama.exe")
    return (app if os.path.exists(app) else None,
            cli if os.path.exists(cli) else shutil.which("ollama"))


def start_ollama() -> bool:
    """Startet Ollama im Hintergrund, falls installiert (ohne Fenster). True, wenn versucht."""
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415
    if sys.platform != "win32":
        return False
    app, cli = ollama_executables()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    try:
        if app:
            subprocess.Popen([app], creationflags=flags)  # noqa: S603
        elif cli:
            subprocess.Popen([cli, "serve"], creationflags=flags)  # noqa: S603
        else:
            return False
    except OSError as exc:
        log.warning("Ollama konnte nicht gestartet werden: %s", exc)
        return False
    return True


class DemoLLM:
    """Stellt sich wie LocalLLM, rechnet aber nicht – für Demo-Modus und Tests."""

    def __init__(self, delay: float = 0.3):
        self.delay = delay
        self.model = "Demo-KI"

    def ensure_model(self) -> str:
        return self.model

    def suggest_folder_description(self, folder: str, subjects: list[str],
                                   snippets: list[str] | None = None) -> str:
        time.sleep(self.delay)
        name = folder.lstrip("/").split("/")[-1]
        return f"Mails rund um {name}, z. B. „{subjects[0]}“." if subjects else f"Mails rund um {name}."

    def draft_profile(self, folder: str, kind: str, examples: list[tuple[str, str]]) -> dict:
        time.sleep(self.delay)
        name = folder.lstrip("/").split("/")[-1]
        subjects = [s for s, _t in (examples or [])[:3]]
        return {
            "zweck": f"Mails rund um {name}.",
            "passt": subjects,
            "passt_nicht": [],
            "stichworte": [name.lower()] if name else [],
            "absender": [],
            "partner": ["Herr Huber"] if kind == "projekt" else [],
            "nummern": [],
            "termine": [],
        }

    def propose_subfolders(self, area: str, examples: list[tuple[str, str]],
                           existing: list[str]) -> list[dict]:
        time.sleep(self.delay)
        subjects = [s for s, _t in (examples or [])[:8]]
        known = {n.casefold() for n in existing if n}
        candidates = []
        for label in ("Zugänge", "Hardware", "Lizenzen", "Sonstiges"):
            if label.casefold() in known:
                continue
            candidates.append({"name": label, "betreffe": subjects[:2]})
            if len(candidates) >= 3:
                break
        if len(candidates) < 2:
            raise LLMError("Die KI hat keine brauchbare Unterteilung gefunden.")
        return candidates

    def draft_reply(self, subject: str, sender: str, body: str, *, note: str = "",
                    received: datetime | None = None, today: date | None = None,
                    context: str = "") -> str:
        time.sleep(self.delay)
        return f"Guten Tag,\n\nvielen Dank für Ihre Nachricht zu „{subject}“. [Antwort ergänzen]\n\nViele Grüße"

    def briefing(self, facts: dict, today: date) -> str:
        time.sleep(self.delay)
        n = int(facts.get("heute") or 0)
        return f"Heute sind {n} Dinge dran. Kurz prüfen und abarbeiten."[:MAX_BRIEFING_CHARS]

    def analyze(self, subject: str, sender: str, body: str, folders: list[str],
                context_examples: list[tuple[str, float]] | None = None,
                received: datetime | None = None, today: date | None = None,
                folder_notes: dict[str, str] | None = None,
                types: list[str] | None = None) -> MailInsight:
        time.sleep(self.delay)
        text = strip_quoted(body or "")
        sentences = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text.replace("Hallo,", "")).strip())
        core = (" ".join(sentences[:1]) or subject).strip()
        core = core[:1].upper() + core[1:]
        lower = (subject + " " + text).lower()
        needs = "?" in text or any(w in lower for w in ("bitte", "rückmeldung", "können wir", "fehlt"))
        if any(w in lower for w in ("newsletter", "lieferavis", "wartungsfenster")):
            needs = False
        # Handlungsnahe Demo-Zusammenfassung (wie der echte Prompt): Aktion zuerst
        if needs:
            summary = f"Bitte: {core}"[:140]
        elif any(w in lower for w in ("newsletter", "lieferavis", "wartungsfenster")):
            summary = f"Info: {core}"[:140]
        else:
            summary = core[:140]
        deadline = None
        m = re.search(r"bis (freitag|ende des monats|donnerstag)", lower)
        if m:
            base = received.date() if received else (today or date.today())   # wie die echte KI
            target = {"freitag": 4, "donnerstag": 3}.get(m.group(1))
            if target is not None:
                deadline = (base + timedelta(days=(target - base.weekday()) % 7 or 7)).isoformat()
            else:
                nxt = (base.replace(day=28) + timedelta(days=4)).replace(day=1)
                deadline = (nxt - timedelta(days=1)).isoformat()
        folder = next((f for f in folders if f.lower().split("/")[-1] in lower), None)
        found: list[str] = []
        allowed = types or []
        by_fold = {name.casefold(): name for name in allowed}
        for needle, label in (("rechnung", "Rechnung"), ("termin", "Termin")):
            if needle in lower:
                canon = by_fold.get(label.casefold(), label if not allowed else None)
                if canon and canon.casefold() not in {x.casefold() for x in found}:
                    found.append(canon)
        found = found[:2]
        return MailInsight(summary=summary, needs_reply=needs, deadline=deadline,
                           folder=folder, seconds=self.delay, types=found)
