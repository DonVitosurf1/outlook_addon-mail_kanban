"""Laufzeitkonfiguration des Browserboards; die Oberfl?che verwaltet die Einstellungen."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .areas import is_excluded
from .models import Status

CATEGORY_COLORS = {
    "none": 0, "red": 1, "orange": 2, "peach": 3, "yellow": 4, "green": 5,
    "teal": 6, "olive": 7, "blue": 8, "purple": 9, "maroon": 10, "steel": 11,
    "darksteel": 12, "gray": 13, "darkgray": 14, "black": 15, "darkred": 16,
    "darkorange": 17, "darkpeach": 18, "darkyellow": 19, "darkgreen": 20,
    "darkteal": 21, "darkolive": 22, "darkblue": 23, "darkpurple": 24,
    "darkmaroon": 25,
}

DEFAULT_STATUS_COLORS = {
    Status.OFFEN: "blue",
    Status.IN_BEARBEITUNG: "orange",
    Status.WARTEN: "yellow",
    Status.ERLEDIGT: "green",
}


DEFAULT_FOLLOW_UP_TEXT = (
    "Guten Tag,\n\nich wollte kurz nachfragen, ob es zu meiner Anfrage schon etwas Neues gibt.\n\n"
    "Vielen Dank und viele Grüße"
)

DEFAULT_MAIL_TYPES = [
    "Anfrage", "Angebot", "Bestellung", "Auftragsbestätigung", "Lieferung",
    "Rechnung", "Reklamation", "Termin", "Info",
]


@dataclass
class Config:
    status_prefix: str = "Status: "
    status_colors: dict[Status, str] = field(default_factory=lambda: dict(DEFAULT_STATUS_COLORS))
    done_days: int = 14
    inbox_days: int = 60
    max_items_per_folder: int = 500
    preview_chars: int = 160
    poll_seconds: int = 30
    allow_move: bool = False
    project_folders: list[str] = field(default_factory=list)
    compact_cards: bool = True       # Vorschau nur beim Darüberfahren
    overdue_days: int = 5            # „Warten“ gilt danach als überfällig (0 = nie)
    suggestions: bool = True         # lernende Ablage-Vorschläge
    reply_to_offen: bool = False     # bei erkannter Antwort die wartende Karte erledigen (Name historisch)
    sent_days: int = 14              # „Gesendet ohne Antwort“: so viele Tage zurück
    llm_enabled: bool = False        # lokale KI (Ollama/llama.cpp) verwenden
    show_ai_summary: bool = True     # KI-Stichpunkte auf der Karte (Layout B; abschaltbar)
    llm_url: str = "http://127.0.0.1:11434"
    llm_model: str = ""              # leer = erstes Modell des Servers
    follow_up_text: str = DEFAULT_FOLLOW_UP_TEXT   # Text für „Nachfassen“ (Antwortentwurf)
    # Textbausteine: [{"label", "body", "kind": "follow_up"|"note"}, ...] — leer = Defaults
    text_snippets: list[dict] = field(default_factory=list)
    path: Path | None = None   # Datei, aus der geladen wurde / in die gespeichert wird
    archive_folder: str = ""         # „Erledigt“ verschiebt Posteingangs-Mails hierher ("" = aus)
    suggestion_folders: list[str] | None = None  # None = bisherige Projektordner mitlernen

    embeddings_enabled: bool = False
    embedding_model: str = "qwen3-embedding:0.6b"
    embedding_threshold: float = 0.78
    embedding_samples: int = 150
    embedding_include_sender: bool = True
    embedding_weight_recent: bool = True
    embedding_min_margin: float = 0.03
    embedding_prefilter: bool = True
    embedding_instruction: str = "Instruct: Represent this email for folder classification. "
    embedding_url: str = "http://127.0.0.1:11434"
    embedding_description_weight: float = 0.15   # Mindestanteil der Ordnerbeschreibung am Mittelpunkt
    learn_max_days: int = 730        # Lernbeispiele höchstens so alt (0 = egal)
    archive_after_days: int = 7      # Erledigtes im Posteingang ab so vielen Tagen zum Archivieren anbieten (0 = nie)
    hidden_sources: list[str] = field(default_factory=list)   # Vorschlagsquellen, die nicht gezeigt werden
    vip_senders: list[str] = field(default_factory=list)      # wichtige Absender (Name/E-Mail, Teiltreffer)
    folder_descriptions: dict[str, str] = field(default_factory=dict)
    # Feste Regeln: domain oder absender -> Ordner (überschreibt Modell)
    filing_rules: list[dict] = field(default_factory=list)  # [{"match": "domain:example.com", "folder": "/Projekte/X"}, ...]
    knowledge_dir: str = ""          # leer = <Ordner der config.yaml>/knowledge
    projects_area: str = "01 Projekte"  # darunter = Projekt-Steckbriefe
    mail_types: list[str] = field(default_factory=lambda: list(DEFAULT_MAIL_TYPES))
    mail_type_prefix: str = "Art: "
    # Eigene Ansichten (max. 9): name, view_id, folder, keyword, search, sort, group
    custom_views: list[dict] = field(default_factory=list)
    vorgang_templates: list[dict] = field(default_factory=list)  # [{"name", "items": [str]}]

    @property
    def knowledge_path(self) -> Path | None:
        """Wurzel der Steckbrief-Dateien; None wenn weder Pfad noch knowledge_dir gesetzt."""
        if self.knowledge_dir and str(self.knowledge_dir).strip():
            return Path(str(self.knowledge_dir).strip())
        if self.path is not None:
            return Path(self.path).parent / "knowledge"
        return None

    @property
    def effective_suggestion_folders(self) -> list[str]:
        """Lern-/Ablageziele; None folgt für bestehende Konfigurationen dem Board.
        Ordner mit ``_``-Segment (z. B. _Abgeschlossen) sind nie Vorschlagsziele."""
        raw = list(self.project_folders if self.suggestion_folders is None else self.suggestion_folders)
        return [k for k in raw if not is_excluded(k)]

    @property
    def move_folders(self) -> list[str]:
        """Alle ausdrücklich gewählten Ablageziele, in stabiler Reihenfolge."""
        archive = [self.archive_folder] if self.archive_folder else []
        return list(dict.fromkeys([*self.project_folders, *self.effective_suggestion_folders, *archive]))

    def outlook_color(self, status: Status) -> int:
        return CATEGORY_COLORS[self.status_colors[status]]

    def rekey_folder(self, old: str, new: str) -> None:
        """Ersetzt ``old`` und jeden Schlüssel mit Präfix ``old/`` in den Ordnerlisten."""
        def remap(key: str) -> str:
            if key == old:
                return new
            prefix = old.rstrip("/") + "/"
            if key.startswith(prefix):
                return new.rstrip("/") + "/" + key[len(prefix):]
            return key

        self.project_folders = [remap(k) for k in self.project_folders]
        if self.suggestion_folders is not None:
            self.suggestion_folders = [remap(k) for k in self.suggestion_folders]
        self.folder_descriptions = {remap(k): v for k, v in self.folder_descriptions.items()}
        for rule in self.filing_rules:
            if "folder" in rule:
                rule["folder"] = remap(str(rule["folder"]))
        if self.archive_folder:
            self.archive_folder = remap(self.archive_folder)

    def add_suggestion_targets(self, keys: list[str]) -> None:
        """Hängt Zielordner an die Vorschlagsliste (legt sie an, wenn sie dem Board folgt)."""
        if self.suggestion_folders is None:
            self.suggestion_folders = list(self.project_folders)
        known = {k.casefold() for k in self.suggestion_folders}
        for key in keys:
            if key and key.casefold() not in known:
                self.suggestion_folders.append(key)
                known.add(key.casefold())

    def remove_folder_everywhere(self, key: str) -> None:
        """Entfernt ``key`` und Unterordner aus Board- und Vorschlagsliste."""
        prefix = key.rstrip("/") + "/"

        def keep(k: str) -> bool:
            return k != key and not k.startswith(prefix)

        self.project_folders = [k for k in self.project_folders if keep(k)]
        if self.suggestion_folders is not None:
            self.suggestion_folders = [k for k in self.suggestion_folders if keep(k)]
