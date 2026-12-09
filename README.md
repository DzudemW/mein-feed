# Mein Feed

**Android-App:** https://github.com/DzudemW/mein-feed/releases/latest/download/mein-feed.apk · **Web:** https://dzudemw.github.io/mein-feed/

Persönlicher Nachrichtenfeed im Stil von Google News: renommierte Zeitungen, Amateurfußball von der Bergstraße und Wissenskarten von Wikipedia. Die App lernt aus deinen Bewertungen, was du lesen willst.

## Einrichten (einmalig, ca. 5 Minuten)

1. Auf GitHub ein neues **öffentliches** Repository anlegen, zum Beispiel `mein-feed`. GitHub Pages ist nur für öffentliche Repos kostenlos. Im Repo liegen keine persönlichen Daten: Deine Bewertungen bleiben auf deinem Handy.
2. Den Inhalt dieses Ordners hochladen (Add file → Upload files). Der Ordner `.github` muss mit hoch.
3. **Settings → Pages → Build and deployment → Source: „GitHub Actions“** wählen.
4. **Actions → „Feed aktualisieren“ → Run workflow** starten. Nach etwa zwei Minuten steht die App unter `https://<dein-name>.github.io/mein-feed/`.
5. Die Adresse auf dem Handy öffnen und **„Zum Startbildschirm hinzufügen“** wählen. Dann startet sie wie eine App.

Danach läuft alles von selbst: Von 6 bis 24 Uhr holt GitHub stündlich neue Meldungen. Es entstehen dabei keine Commits, und es wird kein Claude-Kontingent verbraucht.

## Was drin ist

| Bereich | Inhalt |
|---|---|
| Für dich | Dein Briefing, Amateurfußball, „Verstehen statt nur lesen“, „Blick über den Tellerrand“, dann ein klares Ende statt Endlos-Scrollen |
| Schlagzeilen | Was gerade wichtig ist: je mehr Zeitungen berichten und je frischer, desto weiter oben |
| Bergstraße | Ergebnisse, nächste Spiele und Tabelle (hessenschau.de) für Kreisoberliga und Gruppenliga, Spielberichte, Regionalnachrichten |
| Wissen | Artikel des Tages, „Heute vor … Jahren“, Hintergrundstücke, dein Wissensspeicher mit Erinnerungen |
| Gemerkt | Gespeicherte Meldungen, auch wenn sie aus dem Feed verschwunden sind |

An jeder Meldung: Daumen hoch/runter, **Hintergrund** (Buch-Symbol: Begriffe bei Wikipedia nachschlagen und merken), Teilen, Merken, weitere Optionen (Thema mehr/weniger, Zeitung ausblenden).

## Quellen und Ligen ändern

Alles steht in `sources.json`:

- `sources`: Zeitungen mit RSS-Adresse. Funktioniert eine Adresse nicht, sucht das Skript auf der Startseite (`site`) selbst nach einem Feed.
- `google_news`: Suchanfragen für Lokalsport. Es kommen nur Artikel der Seiten unter `domains` durch.
- `leagues`: Ligen mit hessenschau-Tabellenseite.

Nach dem Speichern baut GitHub den Feed sofort neu. Ob jede Quelle funktioniert, zeigt die App unter **Profil → Abruf-Status**.

## Technik

- `fetch.py`: Python-Standardbibliothek, holt Feeds, Bilder (aus dem Feed oder dem Vorschaubild der Artikelseite), fasst gleiche Geschichten zusammen, liest die Tabellen und schreibt `docs/feed.json`.
- `docs/index.html`: die App, eine Datei ohne Abhängigkeiten. Bewertungen liegen im Browser (localStorage).
- `.github/workflows/feed.yml`: Zeitplan und Veröffentlichung auf GitHub Pages.
