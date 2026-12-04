# Vier KI-Aktionen im Mail-Board

## Ziel und Bedienung

Die Aktionen verwenden das bereits konfigurierte lokale Modell und starten auf ausdrücklichen Klick. Entwürfe bleiben bis zur Übergabe an Outlook im Board bearbeitbar. Gesendet wird in Outlook.

1. Im Antworteditor stehen Kürzen, Nur Rechtschreibung und eine freie Anweisung bereit. Grundlage ist immer der sichtbare Text einschließlich manueller Änderungen. Namen, Beträge, Zusagen und Termine sollen erhalten bleiben. Vorherige Fassung stellt den exakten Text vor dem letzten Anwenden wieder her.
2. An einem offenen Vorgangsschritt vom Typ Mail schreiben entsteht aus Betreff, Empfänger und zugehörigem Vorgang ein Textvorschlag. Die Vorschau lässt sich bearbeiten und mit Empfänger, Betreff und Text als neue Nachricht in Outlook öffnen. Das Öffnen erledigt den Schritt nicht automatisch. Der bisherige direkte Weg zum Entwurf bleibt verfügbar.
3. Auf Deutsch lesen übersetzt den lesbaren Nachrichtentext der ausgewählten Mail. Original anzeigen schaltet im Lesebereich zurück. Original und gespeicherte Maildaten bleiben erhalten.
4. Auffälligkeiten zeigen liefert je Fund ein wörtliches Zitat aus der geöffneten Mail und eine kurze deutsche Erklärung. Nur im Quelltext belegte Zitate werden gezeigt. Ein leeres Ergebnis wird als fehlender konkreter Hinweis formuliert. Es gibt keine automatische Einstufung als sicher.

## Ansätze und Einbindung

Der vom Nutzer beauftragte Vorschlag verteilt die Aktionen auf Antworteditor, Vorgangsschritt und Lesebereich. Ein gemeinsames KI-Fenster würde zusätzliche Navigation erfordern. Gemeinsame Modellanbindung und aktionsspezifische Eingaben ermöglichen die vier kontextbezogenen Einstiege. Bestehende Outlook- und Modellwege sind vor der Erweiterung je unterstützter Laufzeit abzugleichen.

## Fehlerfälle und Prüfung

Fehler erhalten den Ausgangstext. Späte Ergebnisse dürfen nach Kartenwechsel oder manueller Bearbeitung keine fremden oder neueren Inhalte überschreiben. Modelltexte werden als Text dargestellt. Ohne verfügbares Modell bleibt die normale Mailbearbeitung nutzbar. Tests decken exakte Rücknahme, Übergabe eines bearbeiteten neuen Entwurfs an simuliertes Outlook, Originalansicht, Quellenprüfung sowie verspätete Ergebnisse ab.

Für die beiden Leseaktionen wird beim Klick der vollständige Nachrichtentext angefordert. Liegt nur ein Ausschnitt vor oder erfordert das Modell eine Kürzung, kennzeichnet die Oberfläche den tatsächlich bearbeiteten Umfang. Die Entwurfsübergabe erweitert den Python-Pfad und den Desktop-Pfad über Rust und den C#-Helfer um optionalen Nachrichtentext. Aufrufe mit Empfänger und Betreff bleiben gültig.
