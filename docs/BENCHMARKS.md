# Leistungsmessung der Board-Logik

Wie schnell das Board rechnet, wenn es Karten sucht, filtert, sortiert und gruppiert. Gemessen wird nur diese Rechenarbeit im Board. Der Zugriff auf Outlook über COM kommt bei echten Postfächern hinzu und ist hier nicht enthalten.

**Rechner:** 13th Gen Intel Core i7-13850HX, 32 GB Arbeitsspeicher, Windows 11. **Node.js:** 26.14.0. **Datum:** 4. Dezember 2026. **Version:** 0.2.3.

## Methode

`scripts/bench-cases.ts` erzeugt aus einem festen Seed (20261204) ein künstliches Postfach: 40 Absender, 25 Ordner, vier Status, etwa 20 % mit Anhang und 15 % im Fokus, Eingänge über drei Jahre, Betreff mit 5 und Text mit 120 Wörtern aus einer Liste von 300 Wörtern. Jede Messung läuft dreimal zum Aufwärmen und danach 30-mal. Angegeben sind Median und 95. Perzentil.

Die Messung läuft nicht in der CI, weil die Zeiten auf geteilten Rechnern von GitHub zu stark schwanken.

## Ergebnisse

### 5000 Mails

| Messung | Median (ms) | 95. Perzentil (ms) |
|---|---:|---:|
| Suche ein Wort | 6.48 | 7.79 |
| Suche von: + anhang:ja + älter:30 | 0.32 | 0.44 |
| Phrase | 6.35 | 6.82 |
| Heute dran | 0.57 | 0.74 |
| Sortieren (neueste zuerst) | 26.46 | 27.83 |
| Gruppieren nach Ordner | 0.45 | 0.66 |

### 20000 Mails

| Messung | Median (ms) | 95. Perzentil (ms) |
|---|---:|---:|
| Suche ein Wort | 26.86 | 28.68 |
| Suche von: + anhang:ja + älter:30 | 0.90 | 1.36 |
| Phrase | 26.51 | 28.26 |
| Heute dran | 2.52 | 2.91 |
| Sortieren (neueste zuerst) | 135.70 | 139.45 |
| Gruppieren nach Ordner | 1.51 | 2.00 |

## Auffällig

- **Sortieren** (`orderCards`, neueste zuerst) braucht bei 20.000 Mails rund 136 ms und ist damit der langsamste Schritt, der bei jedem Neuzeichnen anfällt. Die anderen Schritte bleiben unter 30 ms. Behoben ist das noch nicht.
- **Suche über alle Felder** wächst mit der Textmenge (27 ms bei 20.000 Mails). Bei mehr als 1.000 Mails wartet das Board ohnehin 180 ms auf das Tippende. Operatoren wie `von:` oder `anhang:ja` sind schneller, weil sie früh aussortieren.

## Selbst wiederholen

```cmd
npm ci
npm run bench
```
