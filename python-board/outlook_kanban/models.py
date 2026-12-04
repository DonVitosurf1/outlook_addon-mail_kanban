"""Datenmodelle und reine Logik (ohne COM, ohne Qt) – gut testbar."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


INBOX_KEY = ""
SENT_KEY = "@gesendet"   # Ordner „Gesendete Elemente“ (wird immer mitgelesen, nur Mails mit Status)


class Status(str, Enum):
    OFFEN = "Offen"
    IN_BEARBEITUNG = "In Bearbeitung"
    WARTEN = "Warten"
    ERLEDIGT = "Erledigt"

    @classmethod
    def ordered(cls) -> list["Status"]:
        return [cls.OFFEN, cls.IN_BEARBEITUNG, cls.WARTEN, cls.ERLEDIGT]


@dataclass
class MailCard:
    entry_id: str
    store_id: str
    subject: str
    sender: str
    received: datetime
    folder_path: str            # Anzeige, z. B. "Posteingang" oder "Organisation/Personal"
    status: Status
    keywords: list[str] = field(default_factory=list)   # Kategorien ohne Status-Präfix
    preview: str = ""
    last_modified: datetime | None = None
    folder_key: str = INBOX_KEY  # "" = Posteingang, sonst Pfad relativ zum Posteingang
    # Seit wann der aktuelle Status gilt (gespeichert an der Mail, sonst geschätzt)
    status_since: datetime | None = None
    long_preview: str = ""                                  # für die Vorschau beim Darüberfahren
    attachments: list[str] = field(default_factory=list)    # Dateinamen der Anhänge
    sender_email: str = ""
    conversation_id: str = ""
    # Ablage-Vorschlag: (Ordner-Schlüssel, Sicherheit 0..1) oder None
    suggestion: tuple[str, float] | None = None
    suggestion_details: list[tuple[str, float]] | None = None  # Top-3 mit Scores für Tooltip
    is_sent: bool = False          # selbst gesendet (z. B. Rückfrage an einen Lieferanten)
    recipients: str = ""           # Empfänger (für gesendete Mails)
    recipient_emails: list[str] = field(default_factory=list)   # Empfänger-Adressen (gesendete Warten-Mails)
    # Erkannte Antwort auf eine wartende Mail: (Absender, Eingang, EntryID der Antwort)
    reply: tuple[str, datetime, str] | None = None
    suggestion_by_ai: bool = False   # Ablage-Vorschlag stammt von der lokalen KI
    body: str = ""                   # Mailtext für die lokale KI (gekürzt)
    # Ergebnisse der lokalen KI (None = noch nicht ausgewertet)
    ai_summary: str | None = None
    ai_needs_reply: bool | None = None
    ai_deadline: str | None = None   # JJJJ-MM-TT
    ai_folder: str | None = None
    ai_types: list[str] = field(default_factory=list)   # vorgeschlagene Mail-Arten
    ai_new_type: str | None = None                      # neue Art außerhalb der Liste
    # Eigene Nachfass-Frist für „Warten“ (statt der allgemeinen Frist) und Wiedervorlage
    follow_up: datetime | None = None      # ab diesem Tag gilt die Karte als überfällig
    snooze_until: datetime | None = None   # bis zu diesem Tag ausgeblendet
    suggestion_source: str | None = None  # Embedding, Bayes, Hybrid oder KI
    # False: Mail im Posteingang ohne Statuskategorie (steht nur deshalb unter „Offen“)
    has_status: bool = True
    # „Eine Karte pro Unterhaltung“: so viele ältere Mails derselben Unterhaltung und Spalte sind ausgeblendet
    thread_hidden: int = 0
    # Liegt OHNE Status in einem Projektordner; nur in der Ordneransicht (Klick links) sichtbar, grau
    unlisted: bool = False
    note: str = ""                   # eigene Notiz zur Karte (unsichtbares Feld an der Mail)
    vorgang: str = ""                # Vorgangs-ID (KanbanVorgang)
    suggestion_rule: str = ""        # Vorschlag aus dieser festen Regel (match)
    rule_model_folder: str = ""      # was das Lernmodell statt der Regel vorgeschlagen hätte

    @property
    def ai_key(self) -> str:
        """Bleibt beim Verschieben gleich (anders als die EntryID)."""
        stamp = self.received.strftime("%Y%m%d%H%M%S") if self.received else ""
        return f"{(self.sender_email or self.sender).lower()}|{self.subject}|{stamp}"

    @property
    def since(self) -> datetime | None:
        """Beginn des aktuellen Status, ersatzweise letzte Änderung bzw. Eingang."""
        return self.status_since or self.last_modified or self.received


@dataclass
class SentMail:
    """Gesendete Mail, auf die (noch) keine Antwort eingegangen ist."""
    entry_id: str
    store_id: str
    subject: str
    recipients: str
    sent: datetime
    conversation_id: str
    preview: str = ""


@dataclass
class IncomingMail:
    """Eingegangene Mail, die nicht als Karte auf dem Board steht (z. B. per Outlook-Regel in
    einen Projektordner verschoben, ohne Status) – nur für die Antwort-Erkennung."""
    entry_id: str
    store_id: str
    subject: str
    sender: str
    sender_email: str
    received: datetime
    conversation_id: str = ""
    folder_key: str = INBOX_KEY
    is_sent: bool = False


@dataclass(frozen=True)
class FolderOption:
    key: str      # "" = Posteingang, sonst Pfad relativ zum Posteingang
    label: str    # Anzeigename


# ---------------------------------------------------------------------------
# Kategorien-Logik
# ---------------------------------------------------------------------------

def status_category(status: Status, prefix: str) -> str:
    """Name der Outlook-Kategorie für einen Status, z. B. 'Status: Offen'."""
    return f"{prefix}{status.value}"


def parse_categories(raw: str | None, separator: str) -> list[str]:
    """Outlook liefert Kategorien als einen String, getrennt durch das
    Listentrennzeichen der Ländereinstellung (DE: ';', EN: ',')."""
    if not raw:
        return []
    return [c.strip() for c in raw.split(separator) if c.strip()]


def join_categories(categories: list[str], separator: str) -> str:
    return f"{separator} ".join(categories)


def status_from_categories(categories: list[str], prefix: str) -> Status | None:
    """Ermittelt den Status aus der Kategorienliste (erste passende gewinnt)."""
    lookup = {status_category(s, prefix).casefold(): s for s in Status}
    for cat in categories:
        status = lookup.get(cat.casefold())
        if status is not None:
            return status
    return None


def keywords_from_categories(categories: list[str], prefix: str) -> list[str]:
    """Alle Kategorien, die keine Statuskategorie sind."""
    p = prefix.casefold()
    return [c for c in categories if not c.casefold().startswith(p)]


def replace_status(categories: list[str], new_status: Status, prefix: str) -> list[str]:
    """Entfernt alle Statuskategorien und setzt die neue an den Anfang.
    Andere Kategorien bleiben unverändert und in ihrer Reihenfolge erhalten."""
    return [status_category(new_status, prefix)] + keywords_from_categories(categories, prefix)


def apply_keyword_change(current: list[str], previous: list[str], wanted: list[str]) -> list[str]:
    """Nur die Änderung übernehmen: was zwischen `previous` (Stand auf dem Board) und `wanted`
    hinzukam bzw. wegfiel. Schlagwörter, die inzwischen in Outlook dazugekommen sind, bleiben."""
    before = {k.casefold() for k in previous}
    after = {k.casefold() for k in wanted}
    removed = before - after
    added = [k for k in wanted if k.casefold() not in before]
    result = [k for k in current if k.casefold() not in removed]
    have = {k.casefold() for k in result}
    return result + [k for k in added if k.casefold() not in have]


def replace_keywords(categories: list[str], keywords: list[str], prefix: str) -> list[str]:
    """Setzt die Schlagwörter neu; vorhandene Statuskategorien bleiben erhalten."""
    p = prefix.casefold()
    status_cats = [c for c in categories if c.casefold().startswith(p)]
    seen: set[str] = set()
    clean = []
    for k in keywords:
        k = k.strip()
        if k and k.casefold() not in seen and not k.casefold().startswith(p):
            seen.add(k.casefold())
            clean.append(k)
    return status_cats + clean


def guess_folder_renames(missing: list[str], existing: list[str]) -> dict[str, str]:
    """Fehlende Ordner, die es unter einem umbenannten Elternordner gibt: z. B. alle „Neue Struktur/…“
    jetzt unter „New/…“. Gesucht wird die häufigste Umbenennung genau eines Pfadteils; zurück kommt
    alt → neu nur für Ordner, die es unter dem neuen Namen wirklich gibt."""
    def split(key: str) -> tuple[bool, list[str]]:
        return key.startswith("/"), [p.casefold() for p in key.strip("/").split("/")]
    have = {}
    for key in existing:
        have.setdefault(split(key)[0], {})[tuple(split(key)[1])] = key
    votes: dict[tuple[int, str, str], int] = {}
    for key in missing:
        absolute, parts = split(key)
        for other in have.get(absolute, {}):
            if len(other) == len(parts):
                diff = [i for i, (a, b) in enumerate(zip(parts, other)) if a != b]
                if len(diff) == 1:
                    i = diff[0]
                    votes[(i, parts[i], other[i])] = votes.get((i, parts[i], other[i]), 0) + 1
    if not votes:
        return {}
    (index, old, new), _n = max(votes.items(), key=lambda kv: kv[1])
    result = {}
    for key in missing:
        absolute, parts = split(key)
        if len(parts) > index and parts[index] == old:
            renamed = tuple(parts[:index] + [new] + parts[index + 1:])
            if renamed in have.get(absolute, {}):
                result[key] = have[absolute][renamed]
    return result
