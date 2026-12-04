# Schnellschritte und eigene Sichten

Freigegeben am 4. Dezember 2026. Zwei Ergänzungen auf dem bestehenden Board. Lesen und Senden bleiben in Outlook.

## Wozu

Eine kurze, wiederkehrende Kette soll mit einem Paletteneintrag laufen, und eine Suche mit Feldbezug soll sich in der Seitenleiste merken lassen. Die vier festen Sichten bleiben.

## Ziele

- Drei Schnellschritte von Anfang an, weitere selbst gebaut, Aufruf über die Befehlspalette auf die markierten Karten.
- Eine Kette schreibt in einem Schritt. Strg+Z nimmt sie ganz zurück.
- Die bisherige Wortsuche bleibt. Zusätzlich Feldoperatoren und drei Datumsplatzhalter, die beim Filtern eingesetzt werden.
- Eine nicht leere Suche lässt sich unter einem Namen unter den vier festen Sichten merken und wieder entfernen.

## Nicht das Ziel

Stummschalten, Rundschreiben bündeln, umbelegbare Kürzel, Taskleiste, zweites Fenster, Cloud-Modelle, eigenes Senden.

## Randbedingungen

- Deutsch in der Oberfläche.
- Ablage lokal unter `mailboard-quick-steps-v1` und `mailboard-saved-views-v1`. Im Beispielpostfach nur im Speicher, wie Routinen und Vorgänge. Die ZIP-Sicherung nimmt die Schlüssel mit und prüft, dass die Werte Listen sind.
- Ketten fragen nicht nach Datum oder Text. Werte stehen im Schritt.
- Eine Archiv-Verschiebung im echten Postfach nutzt die vorhandene Bestätigung, weil das Board echte Verschiebungen nur danach ausführt. Im Beispielpostfach läuft die Kette ohne Rückfrage.
- Operatoren gelten, solange „≈ Bedeutung“ aus ist. Ist die Bedeutungssuche an, bleibt die Eingabe eine Bedeutungsabfrage.
- Ein Token mit unbekanntem Präfix, etwa `foo:bar`, bleibt ein Suchwort. Bestehende Suchen mit Doppelpunkt bleiben Treffer.

## Ansätze

Feldprüfungen in die bisherige Und-Suche zu mischen, verliert den Feldbezug. Ein eigener Parser verbindet die Feldtreffer mit der bestehenden Wortsuche. So bleibt `matchesQuery` für die freien Wörter zuständig.

Die Kette als Folge einzelner Knöpfe zu klicken, erzeugt mehrere Rückgängig-Schritte und öffnet die bestehenden Dialoge. Stattdessen wird die Kette zu einer Änderung zusammengesetzt und in einem Schreibvorgang ausgeführt, im Beispielpostfach in einem Demo-Schritt, mit Outlook in einem `begin`.

## Schnellschritte

Drei Schritte, solange noch nichts gespeichert ist:

| Name | Aktionen |
|---|---|
| Erledigt und archivieren | Status Erledigt, dann archivieren |
| Warten und in 3 Werktagen nachfassen | Status Warten, Nachfassen in 3 Werktagen |
| In Bearbeitung und Wiedervorlage in 2 Werktagen | Status In Bearbeitung, Wiedervorlage in 2 Werktagen |

Werktage überspringen Samstag und Sonntag. Ab Montag, dem 23. November 2026, sind 3 Werktage der 26. November und 2 Werktage der 25. November. Ab Freitag, dem 27. November 2026, ist 1 Werktag der 30. November.

Weitere Aktionen im Editor: Status, Archivieren, Fokus an, Fokus aus, Nachfassen in 1–30 Werktagen, Wiedervorlage in 1–30 Werktagen, Notiz mit festem Text bis 200 Zeichen. Höchstens 6 Aktionen, Name bis 60 Zeichen, höchstens 20 Schritte. Nachfassen setzt den Status auf Warten, wenn die Kette keinen eigenen Status setzt. Archivieren verschiebt nur Posteingangsmails und nur, wenn ein Archivziel festliegt. Fehlt es, bleibt der übrige Schritt wirksam und die Meldung sagt das. Fokus schreibt die Kategorie „Fokus“. Die letzte Aktion gewinnt, wenn dasselbe Feld zweimal vorkommt.

Ohne markierte Karte meldet die Palette „Zuerst eine Karte auswählen.“ Mehrere markierte Karten bekommen denselben Schritt in einem Rückgängig-Schritt.

Der Editor liegt unter Werkzeuge → Schnellschritte.

## Eigene Sichten

Freie Wörter bleiben eine Und-Suche über Absender, Betreff, Text, Ordner, Kategorien, Anhänge und Notiz.

| Operator | Treffer |
|---|---|
| `von:` | Teil des Absenders |
| `an:` | Teil der Empfänger |
| `betreff:` | Teil des Betreffs |
| `ordner:` | Teil des Ordners oder Pfads |
| `kategorie:` | Kategorie, ohne Großschreibung, ganzes Wort |
| `status:` | einer der vier Status, ohne Großschreibung |
| `hat:anhang` | mindestens ein Anhang |
| `seit:` / `bis:` | Eingangstag, beide Grenzen eingeschlossen |

`seit:heute` ist der heutige Kalendertag, `seit:woche` der Montag dieser Woche, `bis:heute` der heutige Tag. `seit:triage` ist der Kalendertag des letzten beendeten Triage-Zeitpunkts. Fehlt der, gilt der Vortag. Ein Datum `JJJJ-MM-TT` ist ebenfalls zulässig. Eine Mail ohne Eingangsdatum fällt bei einem Datumsoperator durch. Leere Werte (`von:`) treffen nichts. Mehrere Operatoren und die freien Wörter gelten zusammen.

„Sicht merken“ steht an der Suche, sobald etwas eingetragen ist, und fragt nach dem Namen. Gespeichert wird der Text, wie er dasteht, einschließlich `seit:woche`. Ein Klick setzt die Suche auf diesen Text und lässt die aktive feste Sicht bestehen. Höchstens 20 Sichten, Name bis 40 Zeichen, Abfrage bis 200 Zeichen. Ein × entfernt die Sicht nach Bestätigung.

## Festlegungen beim Bauen

Die Oberfläche nutzt die vorhandenen Dialoge, Knöpfe und die Seitenleiste. Kein neues Farbschema. Die drei Beispielketten und die Operatorliste oben sind verbindlich.
