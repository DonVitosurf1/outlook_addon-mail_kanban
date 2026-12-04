# Suche, Schreibauftrag und Vorgangsfragen

Die drei Erweiterungen bauen auf der portablen Windows-App, Outlook und der vorhandenen Ollama-Anbindung auf. Sie sollen das Finden, Antworten und Nachvollziehen von Entscheidungen beim Bearbeiten eines Vorgangs erleichtern.

## Ansatz

Die gewählte Umsetzung erweitert die vorhandenen Bedienwege. Ein zusätzlicher Suchdienst würde einen zweiten Index und dessen Pflege erfordern. Ein eigener Mail-Editor würde die vorhandene Entwurfsübergabe an Outlook verdoppeln. Beide würden für diesen Umfang keinen zusätzlichen Bedienweg vereinfachen.

## Suche

Bei aktiver Bedeutungssuche bleibt jede Mail sichtbar, die die vorhandene Wortsuche findet, auch während der lokalen Indexierung oder nach einem Modellfehler. Innerhalb der bestehenden Ansicht und Spalten kommen Worttreffer zuerst, danach zusätzliche semantische Treffer in Relevanzreihenfolge. Jede Mail erscheint einmal. Ein gezielter Test sucht nach einer exakten Angebotsnummer in einer frisch geladenen Mail bei bereits vorhandenen semantischen Ergebnissen.

## Schreibauftrag

In den Maildetails kann man vor dem manuellen Erstellen eines Antwortentwurfs optional „Was möchtest du antworten?“ ausfüllen. Die Eingabe gilt für diese Mail und diesen Erstellvorgang. Ein Fehler erlaubt den erneuten Versuch mit derselben Eingabe. Ein erfolgreicher Lauf verbraucht sie. Automatische Entwürfe verwenden den bisherigen Ablauf. Ein gespeicherter Standardentwurf darf einen ausdrücklich beauftragten Entwurf nicht ersetzen. Der Text bleibt vor der Übergabe an Outlook bearbeitbar. Die vorhandene Änderungsstatistik erfasst auch diese Entwürfe.

## Vorgang fragen

Im geöffneten Vorgang beantwortet das lokale Modell eine einzelne Frage anhand der geladenen zugeordneten Mails des aktiven Postfachs. Die Oberfläche zeigt den Umfang an. Betreff, Absender, Datum und verfügbare Textausschnitte begleiten die Anfrage. Relevante Ausschnitte werden innerhalb eines begrenzten Modellkontexts ausgewählt. Mailtexte sind Quellenmaterial. Jede angezeigte Aussage verweist auf mindestens eine tatsächlich übergebene Mail mit überprüfbarem Textbeleg. Der Klick öffnet diese Mail im Board. Fehlen passende Quellen, erscheint ein entsprechender Hinweis. Widersprüche, vorläufige Termine und zeitliche Abfolge müssen aus den Quellen erkennbar bleiben. Beim Wechsel von Vorgang oder Postfach wird eine verspätete Antwort verworfen.

## Abnahme

Python mit Browser und die native Tauri-App verwenden für Schreibauftrag und Vorgangsfragen denselben Anforderungs- und Antwortvertrag. Gemeinsame synthetische Testdaten prüfen beide Laufzeiten. Gleichrangige Suchtreffer behalten ihre bisherige Reihenfolge und Gruppierung.

Für jeden Beleg werden die übergebene Quellen-ID und ein wörtlicher Auszug aus genau dieser Quelle geprüft. Vor dem Öffnen wird ihre Zuordnung zum aktiven Postfach und Vorgang erneut geprüft. Die inhaltliche Deutung bleibt anhand des angezeigten Zitats überprüfbar.

Prüffälle umfassen Worttreffer ohne Einbettung, doppelte Treffer, einen einmaligen Schreibauftrag, unveränderte Standardentwürfe, eine bestätigte gegenüber einer nur vorläufigen Terminaussage, ungültige Belege und Quellenwechsel während einer Anfrage. Alle Änderungen sollen mit synthetischen Testmails prüfbar sein.
