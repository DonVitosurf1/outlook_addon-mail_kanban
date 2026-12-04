"""Local chat command contracts used by the WebView board."""

from __future__ import annotations

import json
import re
from datetime import date
from itertools import count, islice
from threading import Lock, Thread

from . import web_ai_prompts as prompts
from .web_ai_local import LocalModel, LocalModelError, decode_json, object_fields, partial_answer


_REQUIRED = object()
_STYLE_LIMITS = {"anrede": 80, "gruss": 80, "laenge": 80, "wendungen": 240}


def _field(row, name, kind=str, default=_REQUIRED):
    value = row.get(name, default)
    if not isinstance(value, kind):
        raise LocalModelError(f"Ungültiges Feld „{name}“.")
    return value


def _array(row, name, parse, default=_REQUIRED):
    values = _field(row, name, list, default)
    return [parse(value, name) for value in values]


def _string(value, name):
    if not isinstance(value, str):
        raise LocalModelError(f"Ungültiges Feld „{name}“.")
    return value


def _record(value, name):
    if not isinstance(value, dict):
        raise LocalModelError(f"Ungültiges Feld „{name}“.")
    return value


def _mail(value, name):
    row = _record(value, name)
    return {
        "sender": _field(row, "sender"), "subject": _field(row, "subject"), "body": _field(row, "body"),
        "received": _field(row, "received", default=""),
        "earlier": _array(row, "earlier", _earlier, []),
        "attachments": _array(row, "attachments", _string, []),
    }


def _earlier(value, name):
    row = _record(value, name)
    return _field(row, "direction"), _field(row, "text")


def _folder(value, name):
    row = _record(value, name)
    return _field(row, "key"), _field(row, "profile", default="")


def _subject_body(value, name, default=_REQUIRED):
    row = _record(value, name)
    return _field(row, "subject", default=default), _field(row, "body", default=default)


def _optional_text(row, name):
    return _field(row, name, (str, type(None)), None)


def _output_text(data, name):
    value = data.get(name)
    return value.strip() if isinstance(value, str) else ""


def _shorten(text, limit):
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _eligible(key):
    return bool(key.strip()) and not any(part.startswith("_") for part in re.split(r"[/\\]", key))


def _without_quotes(body):
    lines = []
    for line in body.split("\n"):
        line = line.removesuffix("\r")
        lower = line.strip().lower()
        if lower.startswith(">"):
            continue
        if (lower.startswith(("-----original message-----", "-----ursprüngliche nachricht",
                              "-----urspruengliche nachricht"))
                or (lower.startswith("am ") and " schrieb" in lower and lower.endswith(":"))
                or (lower.startswith("on ") and " wrote:" in lower and lower.endswith(":"))):
            break
        lines.append(line)
    return "\n".join(lines).strip()


def _conversation(rows):
    for direction, text in rows:
        text = _without_quotes(text)[:600]
        if text:
            yield {"richtung": "gesendet" if direction == "gesendet" else "eingegangen", "text": text}


def _nonblank_strings(strings, length, count):
    trimmed = (text.strip()[:length] for text in strings)
    return list(islice(filter(None, trimmed), count))


def _date(value):
    try:
        return date.fromisoformat(value) if value and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) else None
    except ValueError:
        return None


def _deadline(value, received):
    due = _date(value)
    if due is not None and (received is None or 0 <= (due - received).days <= 730):
        return value
    return None


def _ask(client, model, name, context, invalid_answer, schema=None):
    """Ask the verified local model with the prompt ``name`` and return the answer's JSON object."""
    metadata = client.local_metadata(model)
    payload = prompts.chat_request(model, name, context, schema, metadata)
    window = payload["options"]["num_ctx"]
    data = client.chat(payload)
    used = data.get("prompt_eval_count")
    # Füllt der Prompt das Kontextfenster ganz aus, hat Ollama vorne abgeschnitten, also auch den Systemprompt.
    if type(used) is int and used >= window:
        raise LocalModelError(f"Die Anfrage war für das Kontextfenster des Modells zu lang ({used} von {window} Tokens).")
    content = object_fields(data.get("message")).get("content")
    if isinstance(content, str):
        try:
            value = decode_json(content)
        except (ValueError, RecursionError):
            value = None
        if isinstance(value, dict):
            return value
    raise LocalModelError(invalid_answer)


def _analysis_task(value, name):
    row = _record(value, name)
    return _field(row, "text"), _optional_text(row, "frist")


_CONVERSATIONS = ("antworten", "warten", "kenntnis", "erledigt", "automatisch")
_MACHINE_LOCAL = (
    "noreply", "no-reply", "donotreply", "do-not-reply", "mailer-daemon", "postmaster",
    "bounce", "bounces", "notification", "notifications", "newsletter",
)
_AUTOMATED_SUBJECTS = (
    "automatische antwort", "automatic reply", "auto-reply", "out of office", "abwesenheits",
    "einladung:", "invitation:", "angenommen:", "abgelehnt:", "accepted:", "declined:",
    "tentative:", "vorläufig:", "abgesagt:", "canceled:", "cancelled:", "zugestellt:",
    "unzustellbar", "undeliverable",
)


def _sender_local(sender):
    match = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", sender, re.IGNORECASE)
    return match.group(0).split("@", 1)[0].lower() if match else ""


def _machine_local(local):
    for piece in re.split(r"[._+]", local):
        for part in _MACHINE_LOCAL:
            if piece == part or piece.startswith(part + "-") or piece.endswith("-" + part):
                return True
    return False


def _automated(mail):
    """Newsletter, Benachrichtigung, Abwesenheit oder Kalendereinladung, ohne das Modell zu fragen."""
    if _machine_local(_sender_local(mail["sender"])):
        return True
    subject = mail["subject"].strip().lower()
    if any(subject.startswith(prefix) for prefix in _AUTOMATED_SUBJECTS):
        return True
    return any(name.strip().lower().endswith(".ics") for name in mail["attachments"])


def _settle(mail, needs_reply, talk):
    """Macht den Gesprächsstatus verbindlich. Automatische Post ist nie eine nötige Antwort."""
    if _automated(mail):
        return False, "automatisch"
    if talk not in _CONVERSATIONS:
        talk = "antworten" if needs_reply else ""
    return talk == "antworten", talk


def _analyze(client, model, args):
    mail = _mail(args.get("mail"), "mail")
    folders = [(key, profile) for key, profile in _array(args, "folders", _folder) if _eligible(key)]
    types = _array(args, "types", _string, None) if args.get("types") is not None else []
    kinds = _nonblank_strings(types, 30, 20) or prompts.default_types()
    context = {
        "eingang": mail["received"], "eingang_wochentag": prompts.weekday(mail["received"]),
        "absender": mail["sender"][:180], "betreff": mail["subject"][:450],
        "neueste_nachricht": mail["body"][:3000],
        "verlauf": list(islice(_conversation(mail["earlier"]), 3)),
        "anhaenge": _nonblank_strings(mail["attachments"], 80, 10),
        "artenliste": kinds,
        "ordnerliste": [{"ordner": key, "steckbrief": profile[:200]} for key, profile in folders],
    }
    error = "Das Modell hat keine verwertbare Analyse geliefert."
    data = _ask(client, model, "analyze", context, error)
    try:
        summary = _field(data, "zusammenfassung")
        needs_reply = _field(data, "antwort_noetig", bool)
        raw_talk = data.get("gespraech")
        talk = raw_talk.strip() if isinstance(raw_talk, str) else ""
        needs_reply, talk = _settle(mail, needs_reply, talk)
        due = _optional_text(data, "frist")
        folder = _optional_text(data, "ordner")
        kinds = _array(data, "arten", _string, [])
        tasks = _array(data, "aufgaben", _analysis_task, [])
    except LocalModelError:
        raise LocalModelError(error) from None
    received = _date(mail["received"][:10])
    return {
        "zusammenfassung": summary[:700],
        "antwort_noetig": needs_reply,
        "gespraech": talk,
        "frist": _deadline(due, received),
        "ordner": folder if any(key == folder for key, _ in folders) else None,
        "arten": [kind for kind in kinds if kind.strip() and len(kind) <= 30][:2],
        "aufgaben": list(islice((
            {"text": _shorten(text.strip(), 120), "frist": _deadline(due, received)}
            for text, due in tasks if text.strip()
        ), 5)),
    }


def _choose(client, model, args):
    mail = _mail(args.get("mail"), "mail")
    candidates = _array(args, "candidates", _folder)
    keys = [key for key, _ in candidates]
    if len(keys) != 2 or keys[0] == keys[1] or not all(map(_eligible, keys)):
        raise LocalModelError("Die Stichwahl braucht genau zwei verschiedene Ablageziele.")
    schema = prompts.schema("choose")
    schema["properties"]["ordner"]["enum"] = [*keys, None]
    data = _ask(
        client, model, "choose",
        {"betreff": mail["subject"][:450], "anfang_der_mail": mail["body"][:1000],
         "kandidaten": [{"ordner": key, "steckbrief": profile[:400]} for key, profile in candidates]},
        "Das Modell hat keine verwertbare Stichwahl geliefert.", schema,
    )
    folder = data.get("ordner")
    if folder in keys:
        return {"ordner": folder, "grund": _shorten(_output_text(data, "grund"), 120)}
    return None


def _style(client, model, args):
    samples = _array(args, "samples", _mail)
    if not samples:
        raise LocalModelError("Keine gesendeten Mails.")
    data = _ask(
        client, model, "style",
        {"gesendet": [{"an": mail["sender"][:180], "betreff": mail["subject"][:200], "text": mail["body"][:600]}
                      for mail in samples[:30]]},
        "Unvollständiger Stilsteckbrief.",
    )
    result = {key: _output_text(data, key)[:limit] for key, limit in _STYLE_LIMITS.items()}
    form = _output_text(data, "form")
    result["form"] = form if form in ("Du", "Sie") else ""
    return result


def _reply_context(args):
    mail = _mail(args.get("mail"), "mail")
    profile = _field(args, "profile")
    style = _optional_text(args, "style") or ""
    examples = _field(args, "examples", (list, type(None)), None) or []
    examples = [_subject_body(value, "examples", "") for value in examples]
    context = {"absender": mail["sender"][:180], "betreff": mail["subject"][:450], "nachricht": mail["body"][:3000],
            "verlauf": list(islice(_conversation(mail["earlier"]), 3)),
            "projektkontext": profile[:1500], "stil": style[:800],
            "beispiele": [{"betreff": subject[:200], "text": body[:600]} for subject, body in examples[:2]]}
    instruction = (_optional_text(args, "instruction") or "").strip()
    if instruction:
        context["schreibauftrag"] = instruction[:1200]
    return context


def _final_answer(data):
    answer = _output_text(data, "antwort")
    if not answer:
        raise LocalModelError("Der Antwortentwurf ist leer.")
    return answer[:2000]


def _reply(client, model, args):
    return _final_answer(_ask(client, model, "reply", _reply_context(args), "Keine verwertbare Antwort des Modells."))


# Gestreamte Antwortentwürfe wie ai_reply_start/ai_reply_poll der Desktop-App: Kennung -> Fortschritt.
_DRAFTS: dict[str, dict] = {}
_DRAFTS_LOCK = Lock()
_DRAFT_IDS = count(1)


def _update_draft(job, **change):
    with _DRAFTS_LOCK:
        if job in _DRAFTS:
            _DRAFTS[job].update(change)


def _reply_start(client, model, args):
    """Startet einen gestreamten Antwortentwurf und liefert die Kennung für ``ai_reply_poll``."""
    context = _reply_context(args)
    job = f"entwurf-{next(_DRAFT_IDS)}"
    with _DRAFTS_LOCK:
        # Nicht abgeholte fertige Entwürfe (Dialog geschlossen) nicht ewig aufheben.
        if len(_DRAFTS) > 20:
            for stale in [key for key, row in _DRAFTS.items() if row["done"]]:
                del _DRAFTS[stale]
        _DRAFTS[job] = {"text": "", "done": False, "error": None}

    def run():
        try:
            metadata = client.local_metadata(model)
            payload = prompts.chat_request(model, "reply", context, None, metadata)
            raw = client.chat_stream(payload, lambda raw: _update_draft(job, text=partial_answer(raw)))
            try:
                data = decode_json(raw)
            except (ValueError, RecursionError):
                data = None
            if not isinstance(data, dict):
                raise LocalModelError("Keine verwertbare Antwort des Modells.")
            _update_draft(job, text=_final_answer(data), done=True)
        except LocalModelError as error:
            _update_draft(job, error=str(error), done=True)
        except Exception:  # noqa: BLE001 - der Thread darf den Entwurf nie offen lassen
            _update_draft(job, error="Der Antwortentwurf ist fehlgeschlagen.", done=True)

    Thread(target=run, daemon=True, name=job).start()
    return job


def _reply_poll(args):
    """Bisheriger Text eines gestreamten Entwurfs. Ein fertiger Entwurf wird beim Abholen vergessen."""
    job = _field(args, "job")
    with _DRAFTS_LOCK:
        progress = _DRAFTS.get(job)
        if progress is None:
            raise LocalModelError("Unbekannter Antwortentwurf.")
        if progress["done"]:
            del _DRAFTS[job]
        return dict(progress)


def _profile(client, model, args):
    key = _field(args, "key")
    samples = _array(args, "samples", _mail)
    if not samples:
        raise LocalModelError("Keine Beispielmails im Ordner.")
    error = "Unvollständiger Steckbrief."
    data = _ask(
        client, model, "profile",
        {"ordner": key, "beispiele": [{"betreff": mail["subject"][:200], "auszug": mail["body"][:260]}
                                      for mail in samples[:24]]},
        error,
    )
    parts = []
    for key, title in (("zweck", "Zweck"), ("stichworte", "Stichworte"),
                       ("passt", "Passt hierher"), ("nicht", "Passt nicht hierher")):
        value = data.get(key)
        if not isinstance(value, str):
            raise LocalModelError(error)
        parts.append(f"## {title}\n{value.strip()[:800]}")
    return "\n\n".join(parts)


def _subfolders(client, model, args):
    area = _field(args, "area")
    existing = _array(args, "existing", _string)
    examples = _array(args, "examples", _subject_body)[:40]
    data = _ask(
        client, model, "subfolders",
        {"ordner": area, "vorhanden": existing,
         "mails": [{"id": index, "betreff": subject[:450], "text": body[:200]}
                   for index, (subject, body) in enumerate(examples)]},
        "Die lokale KI hat keinen lesbaren Strukturentwurf geliefert.",
    )
    proposals = data.get("unterordner")
    if not isinstance(proposals, list):
        raise LocalModelError("Die lokale KI hat keine Unterordner vorgeschlagen.")
    rows = []
    for entry in map(object_fields, proposals):
        name = entry.get("name")
        if isinstance(name, str):
            ids = entry.get("mail_ids")
            ids = ids if isinstance(ids, list) else []
            subjects = list(islice((examples[index][0][:450] for index in ids
                                    if type(index) is int and 0 <= index < len(examples)), 3))
            rows.append({"name": name[:120], "subjects": subjects})
    return rows


def _name(client, model, name, context):
    data = _ask(client, model, name, context, "Die lokale KI hat keinen lesbaren Namensvorschlag geliefert.")
    name = _output_text(data, "name")
    if not name:
        raise LocalModelError("Die lokale KI hat keinen Namen vorgeschlagen.")
    return name[:80]


def _folder_name(client, model, args):
    key = _field(args, "key")
    profile = _field(args, "profile")
    subjects = _nonblank_strings(_array(args, "subjects", _string), 200, 20)
    if not subjects:
        raise LocalModelError("Im Ordner fehlen Betreffs für einen Namensvorschlag.")
    return _name(client, model, "folder_name", {"ordner": key[:200], "steckbrief": profile[:800], "betreffs": subjects})


def _cluster_name(client, model, args):
    subjects = _nonblank_strings(_array(args, "subjects", _string), 200, 20)
    if not subjects:
        raise LocalModelError("Der Gruppe fehlen Betreffs für einen Namensvorschlag.")
    return _name(client, model, "cluster_name", {"betreffs": subjects})


def _mail_action(client, model, args):
    action = _field(args, "action")
    source = _field(args, "source")
    instruction = _field(args, "instruction")
    if action not in {"revise", "compose", "translate", "findings"} or not source.strip():
        raise LocalModelError("Ungültige Mail-Aktion.")
    error = "Das Modell hat keine verwertbare Antwort geliefert."
    data = _ask(client, model, action, {"text": source, "anweisung": instruction}, error)
    if action != "findings":
        text = _field(data, "text")
        if not text.strip():
            raise LocalModelError(error)
        return {"text": text}
    rows = _field(data, "findings", list)
    findings = []
    for row in rows:
        quote = _field(_record(row, "Hinweis"), "quote")
        reason = _field(row, "reason")
        if quote.strip() and quote in source and reason.strip():
            findings.append({"quote": quote, "reason": reason})
    return {"findings": findings}


def _case_question(client, model, args):
    context = {"question": _field(args, "question"), "sources": _field(args, "sources", list)}
    return _ask(client, model, "case_question", context, "Ungültige Antwort auf die Vorgangsfrage.")


_CHAT = {
    "ai_case_question": _case_question,
    "ai_mail_action": _mail_action,
    "ai_analyze": _analyze,
    "ai_choose": _choose,
    "ai_subfolders": _subfolders,
    "ai_folder_name": _folder_name,
    "ai_style": _style,
    "ai_reply": _reply,
    "ai_reply_start": _reply_start,
    "ai_profile": _profile,
    "ai_cluster_name": _cluster_name,
}
COMMANDS = frozenset(_CHAT) | {"ai_models", "ai_model_info", "ai_reply_poll"}


def execute(command: str, args: dict):
    """Run a local model command and return its native JSON-compatible result."""
    if command not in COMMANDS:
        raise LocalModelError("Unbekannter KI-Befehl.")
    if command == "ai_reply_poll":
        return _reply_poll(_record(args, "args"))
    client = LocalModel(_field(_record(args, "args"), "url"), shared=True)
    if command == "ai_models":
        return client.models()
    model = _field(args, "model")
    if command == "ai_model_info":
        return client.model_info(model)
    return _CHAT[command](client, model, args)
