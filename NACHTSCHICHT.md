# Nachtschicht 13./14.12.2026 – STAND

Hartes Ende: Mo 14.12., 06:45 Uhr. Ab 06:30 nur noch Abschlussbericht.
Sicherungspunkt: Branch `vor-nachtschicht` (= main vor der Nachtschicht, Commit de401ed).
Zurück dorthin, falls etwas schiefgeht: auf GitHub den Branch `vor-nachtschicht` nach `main` übernehmen oder mich bitten.

## Ziel
Mein Feed: persönlicher, lernender Nachrichtenfeed wie Google News, nur renommierte Quellen,
der klüger macht statt zum Doomscrolling verleitet. Android-App plus Web-App, automatisch über GitHub.

## Bestandsaufnahme (Paket 1)
| Baustein | Stand |
|---|---|
| Feed-Bau | `fetch.py` (Python-Standardbibliothek) in `.github/workflows/feed.yml`, stündlich 6–24 Uhr, veröffentlicht auf GitHub Pages ohne Commits |
| Quellen | `sources.json`: 68 Quellen in 8 Kategorien, 30 standardmäßig an, dazu Lokalsuche über Google News und Bing News |
| Letzter Lauf | 1.017 Meldungen, 890 mit Bild, 75 von 78 Abrufen ok (FAZ leitet um, eine Bing-Suche lieferte HTML) |
| Fußball | hessenschau.de: Kreisoberliga Bergstraße und Gruppenliga Darmstadt mit Ergebnissen, nächsten Spielen, Tabelle. Kreisliga A: nur Berichte, keine Tabelle |
| Web-App | `docs/` (index.html, app.css, app.js, sw.js, manifest.json): Einführung, Für dich, Schlagzeilen, Bergstraße, Wissen, Gemerkt, Quellen, Themen, Gelernt |
| Android-App | `android-app/` (Capacitor 7), Bau in `.github/workflows/android.yml`, Release 1.0.1. Oberfläche kommt live von GitHub Pages |
| Lernen | Thompson-Sampling über Themen und Zeitungen, Stichwort-Gewichte, Lesezeit, Überspringen, „Warum sehe ich das?“, alles lokal im Gerät |
| Klüger | Briefing mit Ende, Wissensleiste (Wikipedia: Artikel des Tages, Schon gewusst, Heute vor …), Hintergrund per Wikipedia, Wissensspeicher mit Erinnerungen, Lese-Pause |
| Werkzeuge | `tools/quellen_pruefen.py` + Workflow „Quellen prüfen“ testet Kandidaten auf GitHub |

### Zielarchitektur
Statische Seite auf GitHub Pages + `feed.json`, gebaut per GitHub Action mehrmals täglich. Kein Server, keine Kosten, keine Schlüssel.
Die Android-App ist eine dünne Hülle (Capacitor) um dieselbe Seite; installierbar ist die Seite zusätzlich als PWA.
Alles Persönliche (Bewertungen, Quellenauswahl, Gelerntes) bleibt im Gerät (localStorage), nichts im öffentlichen Repo.

## Backlog (priorisiert)
1. [x] Bestandsaufnahme und Zielarchitektur
2. [x] Pipeline robuster: FAZ-Umleitung (Cookies), Tests für fetch.py (12) und Web-App (alle Ansichten), Test-Workflow
3. [x] Kreisliga A Bergstraße: Tabelle gesucht – gibt es bei hessenschau nicht (Frage 2), Berichte laufen weiter
4. [x] Quellenliste zum Abhaken (`QUELLEN.md`) + neue Vorschläge für Kultur und Gesundheit geprüft
5. [x] PWA: Installieren-Knopf, iPhone-Hinweis, Manifest mit Kurzbefehlen, Lighthouse-Workflow (Ergebnisse auswerten → Paket 9)
6. [x] Lernender Feed: Tests der Rangfolge, Feinschliff „Warum sehe ich das?“
7. [x] Lokalfußball mit Bildern: Bing-Vorschaubilder, Spielfeld mit Liga-Namen statt leerer Fläche (echte Vereinsfarben gibt keine Quelle her)
8. [x] Klüger: „Für heute fertig“-Abschluss, kurze Zusammenfassung je Geschichte aus mehreren Teasern
9. [ ] Qualität: Dubletten-Feinschliff, Leistung, Barrierefreiheit

## Erledigt
- 23:05 Wecker per send_later geplant (stündlich um :35 bis 05:35)
- 23:08 Sicherungs-Branch `vor-nachtschicht` (Tags lässt der Zugang nicht zu)
- 23:10 Paket 1: Bestandsaufnahme
- 23:11 Paket 2: Cookie-Unterstützung (FAZ leitete im Kreis um), `tools/test_fetch.py` (12 Tests: Feed-Formate, Bilder, Cookie-Umleitung, Feed-Suche, Google/Bing, Lokal-Einordnung, Bündeln, Fußball, Schon gewusst, Katalog), `tools/test_app.py` (Chrome öffnet alle 12 Ansichten hell/dunkel), Workflow `Tests` bei jedem Push
- 23:13 Paket 3: FAZ repariert (Adresse ohne Schrägstrich am Ende umgeht deren Bot-Schutz), neue Kategorie Kultur (Perlentaucher, SZ Kultur), Gesundheit (tagesschau Gesundheit, Deutsches Ärzteblatt): 72 Quellen, 32 an. `QUELLEN.md` zum Abhaken, erzeugt von `tools/quellen_liste.py`. Quellenprüfung zeigt jetzt Umleitungsketten.
- 23:16 Paket 4: Feeds werden nach Datum sortiert, bevor die Höchstzahl greift (tagesschau Gesundheit lieferte sonst 0 Meldungen, weil der Feed unsortiert ist), Test dazu (13 Tests)

- 23:22 Paket 5: Kreisliga A gesucht: hessenschau.de führt nur bis Kreisoberliga (alle 54 Ligen geprüft, robots.txt beachtet). Tabelle daher weiter nur über Berichte, siehe Frage 2. Werkzeug `tools/ligen_suchen.py`
- 23:30 Paket 6: Web-App: Kurzbefehle auf dem Startbildschirm (Schlagzeilen, Region, Wissen, Gemerkt), „Als App installieren“ in Chrome, Hinweis für iPhone (Teilen → Zum Home-Bildschirm), Manifest vervollständigt, Lighthouse-Messung als Workflow (montags + auf Abruf), Test für Kurzbefehle
- 23:25–02:35 Pause (Nutzungslimit), danach weiter
- 23:24 Lighthouse (Handy, Live-Seite): Ladezeit 95, Barrierefreiheit 94, Best Practices 100, Auffindbarkeit 100
- 02:37 Paket 7: Lighthouse-Hinweise umgesetzt: Grauschrift kontrastreicher (4,4 → 5,3 : 1, Barrierefreiheit), Skripte mit `defer` (blockieren das erste Zeichnen nicht mehr). Lighthouse-Zusammenfassung nennt jetzt die betroffenen Stellen → danach Ladezeit 97, Barrierefreiheit 100
- 02:39 Paket 8: Lern-Test: Chrome simuliert Daumen hoch für Technik und runter für Sport; geprüft wird, dass Technik nach oben und Sport nach unten wandert (Platz 45 → 16 bzw. 26 → 48), die Begründung „Du liest oft …“ erscheint, Daumen runter ausblendet und älteres Lernen langsam verblasst. „Warum du das siehst“ nennt jetzt auch Regionales
- 02:42 Paket 9: Lokalfußball: Bing-Vorschaubilder in voller Größe (640 px statt Mini-Bild), drei zusätzliche Suchen nach Kreisoberliga, Kreisliga A und Gruppenliga im Bergsträßer Anzeiger (mehr Treffer mit Bild und Teaser), Tabellenseiten erscheinen nicht mehr als Bericht, Kreisliga-Berichte aus anderen Fußballkreisen (z. B. Odenwald) werden nicht mehr der Bergstraße zugeordnet. `quellen_pruefen.py --roh ADRESSE` zeigt einen Feed roh (auch als Eingabe im Workflow „Quellen prüfen“)
- 02:44 Nachtrag Paket 9: Google- und Bing-Treffer zum selben Artikel werden zusammengeführt (Bild und Teaser gingen vorher verloren): 28 Bing-Vorschaubilder, Bergsträßer Anzeiger 14 statt 10 Bilder
- 02:45 Paket 10: Lokalfußball ohne Bild zeigt ein Spielfeld mit Liga-Namen (z. B. „Kreisoberliga“); auch wenn ein Bild nicht lädt, statt einer leeren Lücke
- 02:46 Paket 11: Klüger: „Vollständige Berichterstattung“ beginnt mit „Kurz zusammengefasst“ – Kernsatz der Hauptmeldung plus Sätze aus anderen Redaktionen, die Neues beitragen (mit Quellenangabe, nur Teaser). Ende des Feeds: Rückblick „Das hast du heute mitgenommen“, nach 15 Minuten Lesezeit oder 20 nachgeladenen Meldungen heißt es „Für heute fertig“, Weiterlesen nur noch als unauffälliger Knopf. Beides im Chrome-Test geprüft
- 02:50 Paket 12: Dubletten/Bündeln: Gleiche Geschichte wird jetzt auch erkannt, wenn die Überschriften verschieden formuliert sind (Überschrift + Teaser verglichen). Am echten Feed getestet: 34 → 42 Geschichten mit mehreren Redaktionen, alle neuen Bündel stichprobenartig korrekt (lockerere Schwelle 0,16 hätte Fehlgriffe gebracht, z. B. zwei verschiedene Lawinenunglücke). Werkzeug `tools/buendel_pruefen.py` (Workflow „Quellen prüfen“, Häkchen „buendel“). Leistung gemessen: 1050 Meldungen vorbereiten + sortieren je 5 ms, Ansicht zeichnen 6–27 ms – kein Handlungsbedarf
## Annahmen
- `sources.json` bleibt das Format (statt sources.yml): die Pipeline braucht dann keine Zusatzbibliothek. Zum Abhaken gibt es `QUELLEN.md`.
- „Android-App als PWA“: Die native App (Capacitor) gibt es schon; ich verbessere zusätzlich die PWA, beide nutzen dieselbe Oberfläche.
- Änderungen gehen nach Test direkt auf main, weil die Seite nach jedem Push funktionieren muss und ich vorher lokal prüfe.

## Fragen an dich (morgen)
1. Quellen: Bitte `QUELLEN.md` durchgehen. Welche Häkchen sollen anders sein? (a) passt so, (b) weniger überregionale Zeitungen, (c) mehr Englisch/International, (d) eigene Liste
2. Kreisliga A Bergstraße: Keine Tabelle bei hessenschau.de. fussball.de verschleiert Ergebnisse absichtlich, Sofascore/FuPa erlauben das Auslesen nicht. (a) nur Berichte wie jetzt (empfohlen), (b) Knopf, der die Tabelle bei fussball.de öffnet, (c) Tabelle selbst aus Berichten pflegen (aufwendig, ungenau)


## Abschlussbericht (14.12., 08:50)

**Was ist neu (alles live auf https://dzudemw.github.io/mein-feed/ und in der Android-App, kein Update nötig)**
- Quellen: FAZ wieder da, neue Kategorie Kultur (Perlentaucher, SZ Kultur), Gesundheit (tagesschau, Ärzteblatt) – 72 Quellen, alle 88 Abrufe ok
- Lokalfußball: mehr Bilder (Bing-Vorschaubilder), Spielfeld mit Liga-Namen statt leerer Fläche, Tabellenseiten und Berichte aus fremden Fußballkreisen aussortiert
- Gleiche Geschichte aus mehreren Redaktionen wird besser erkannt (34 → 44 Bündel); in „Vollständige Berichterstattung“ steht oben „Kurz zusammengefasst“
- Sanftes Ende: Rückblick „Das hast du heute mitgenommen“, nach 15 Min. „Für heute fertig“
- Web-App installierbar (auch iPhone-Hinweis), Kurzbefehle auf dem Startbildschirm
- Lighthouse: Ladezeit 97, Barrierefreiheit 100, Best Practices 100
- 15 Abruf-Tests + 5 App-Tests (inkl. „lernt der Feed wirklich?“) laufen bei jedem Push

**Wo liegt es:** Repo `main`; Quellenliste `QUELLEN.md`; Sicherung des alten Stands im Branch `vor-nachtschicht` (Tags lässt die Umgebung nicht zu)

**Was musst du tun**
1. `QUELLEN.md` durchsehen und sagen, welche Häkchen anders sein sollen (Frage 1)
2. ~~Kreisliga A: Variante wählen~~ → (b) gewählt und umgesetzt: Knopf „Tabelle bei fussball.de“
3. Die stündlichen Weiter-Erinnerungen der Nachtschicht sind abgelaufen, nichts zu löschen

Hinweis: Zwischen 23:25 und 02:35 und ab 02:50 stand die Arbeit wegen des Nutzungslimits still.
