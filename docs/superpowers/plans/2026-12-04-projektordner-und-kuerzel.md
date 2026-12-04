# Umsetzung für Projektordner und Kürzel

Grundlage ist der freigegebene [Entwurf](../specs/2026-12-04-projektordner-und-kuerzel.md). Die gemeinsame TypeScript-Oberfläche nutzt die vorhandenen Python- und Tauri-Outlook-Anbindungen.

- [x] Ordnerleiste in src/board.ts: Tests für Reihenfolge, Laden gespeicherter Pins und Postfachwechsel zuerst ausführen. Ordnerkennungen speichern und erreichbare Pin-Schalter in die vorhandene Leiste einfügen. Bedienung prüfen.
- [x] Kürzel in src/shortcuts.ts: Konflikt- und Rücksetztests zuerst ausführen. Belegung zentral auflösen, im Hilfedialog bearbeiten und in Kartenaktionen, Palette und Menüs verwenden. Eingabefokus prüfen.
- [x] Ordnerhistorie: Seitenvertrag für Python, Rust und C# zuerst testen. Fortsetzung für identische Zeitpunkte prüfen. Nachladeaktion in die Ordneransicht einbinden und Auswahl, Ende, Fehler und veraltete Antworten prüfen.
- [x] Gemeinsam npm test, Frontend-Build und gezielte Backend- und Bedienungstests ausführen. Einschränkungen der verfügbaren Laufzeit dokumentieren.

Geprüft mit simuliertem Outlook, dem C#-Helfer, Rust und dem gemeinsamen Browser-Frontend. Eine Abnahme mit echtem Outlook steht aus.
