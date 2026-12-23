# PLAN – Ausbau Dezember 2026 (für die Umsetzung mit Sonnet)

Geplant am 20.12.2026 mit Opus. Umsetzen in **dieser Reihenfolge**, ein Paket = ein Commit (oder wenige),
jedes Paket endet live und getestet. Nach jedem Paket unten unter „Fortschritt“ abhaken und committen.

## Arbeitsweise (gilt für jedes Paket)

1. `cd /home/claude/mein-feed && git pull --rebase` (Repo vorher mit `add_repo` + klonen, falls nicht da).
2. Große Dateien gezielt lesen (`grep -n`, `sed -n a,bp`), nie ganz: `docs/app.js` ~780 Zeilen, `fetch.py` ~1380.
3. Vor jedem Push alle Prüfungen grün:
   ```bash
   python3 -m py_compile fetch.py && python3 -m json.tool sources.json >/dev/null
   node --check docs/app.js && node --check docs/sw.js
   python3 tools/test_fetch.py && python3 tools/test_app.py
   ```
4. `git pull --rebase && git -c push.negotiate=true push`, dann Feed-Lauf abwarten:
   `gh run watch $(gh run list -R DzudemW/mein-feed --workflow feed.yml -L 1 --json databaseId -q '.[0].databaseId') -R DzudemW/mein-feed --exit-status`
5. Optische Änderungen prüfen: `python3 tools/test_app.py --shots /tmp/shots-NAME` und die PNGs ansehen (Read-Tool).
6. Harte Regeln aus `CLAUDE.md` gelten (öffentliches Repo, nur Standardbibliothek, kein Framework, `__BUILD__` nicht
   anfassen, Signierschlüssel-Schritt in `feed.yml` nicht entfernen, deutsche Texte und Commits).
7. Kein lookbehind `(?<=…)` in Regexen in `app.js` (ältere iPhones brechen sonst beim Laden ab).

---

## Paket A – Farbdesigns (Akzentfarbe + Hintergrund)

**Ziel:** In Profil → Darstellung neben „Farbmodus“ (System/Hell/Dunkel) zwei neue Einstellungen:
„Akzentfarbe“ (6 Farbpunkte) und „Hintergrund“ (Standard / Papier / Schwarz).

**Zustand:** `S.ui.accent` (Standard `'indigo'`) und `S.ui.bg` (Standard `'std'`). In `fresh()` (Zeile ~34) ergänzen;
`load()` muss alte Zustände ohne diese Felder vertragen (fehlend = Standard).

**CSS (`docs/app.css`, direkt nach dem Block `:root[data-dark]{…}`):** Je Akzent nur `--brand`, `--brand-2`,
`--brand-soft` überschreiben. Werte (Kontrast geprüft, Text in Akzentfarbe ≥ 4,5 : 1 auf allen Hintergründen):

| Name (`data-accent`) | Hell `--brand` / `--brand-2` / `--brand-soft` | Dunkel `--brand` / `--brand-2` / `--brand-soft` |
| --- | --- | --- |
| `indigo` (Standard, nichts setzen) | #4f46e5 / #7c3aed / #ecebff | #9096ff / #b18cff / #22234a |
| `ozean` | #0369a1 / #0891b2 / #e0f2fe | #5cbcf2 / #67e8f9 / #0f2a3d |
| `smaragd` | #047857 / #0d9488 / #dcfce7 | #4fd1a1 / #5eead4 / #0f2e24 |
| `bordeaux` | #be123c / #db2777 / #ffe4e6 | #ff8aa0 / #f9a8d4 / #3a1520 |
| `bernstein` | #a34a06 / #c2410c / #fef3c7 | #f5b14c / #fdba74 / #33240f |
| `graphit` | #374151 / #4b5563 / #e5e7eb | #c3cad6 / #e5e7eb / #262a34 |

Selektoren: `:root[data-accent="ozean"]{…}` und `:root[data-dark][data-accent="ozean"]{…}`.
`--brand-ink` bleibt (hell #fff, dunkel #0a0b0f) – passt für alle.

Hintergründe:
- `:root[data-bg="papier"]:not([data-dark])` → `--bg:#f5f1e8;--surface:#fffdf8;--surface-2:#f0ebe0;--surface-3:#e6dfd1;--line:#e3dccd`
- `:root[data-dark][data-bg="schwarz"]` → `--bg:#000;--surface:#0d0d10;--surface-2:#16171b;--surface-3:#212329;--line:#1e2026`
- „Papier“ im Dunkelmodus und „Schwarz“ im Hellmodus = Standard (Hinweistext unter der Auswahl: „Papier wirkt im
  hellen, Schwarz im dunklen Modus“).

**JS (`applyTheme()`, Zeile ~662):** Attribute `data-accent` (nur wenn ≠ indigo) und `data-bg` (nur wenn ≠ std) auf
`document.documentElement` setzen/entfernen. Statusleiste (nativ) und `<meta name="theme-color">` aus dem echten
Hintergrund setzen: `getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()` statt der festen
Werte #0a0b0f/#f3f4f7. Für die Meta-Tags: beide `theme-color`-Metas auf diesen Wert setzen.

**Boot-Skript in `docs/index.html` (Zeile ~20):** zusätzlich `u.accent`/`u.bg` lesen und dieselben Attribute
setzen, damit beim Start nichts aufblitzt.

**Oberfläche (`vProfile`, Abschnitt `sec('Darstellung')`, Zeile ~475):**
- Zeile „Akzentfarbe“: 6 runde Knöpfe (28 px, Hintergrund = helle Akzentfarbe bzw. im Dunkelmodus die dunkle),
  `role="radio"`, `aria-checked`, `aria-label` = Name („Indigo“, „Ozean“, „Smaragd“, „Bordeaux“, „Bernstein“,
  „Graphit“), gewählter Knopf mit Ring (`box-shadow:0 0 0 2px var(--surface),0 0 0 4px var(--text)`).
  Klick: `S.ui.accent = k; save(); applyTheme(); render(); haptic();`
- Zeile „Hintergrund“: gleiches `seg`-Muster wie Farbmodus mit `[['std','Standard'],['papier','Papier'],['schwarz','Schwarz']]`.

**Tests:**
- `tools/test_app.py`: neuer Fall `"farben": {"v": 3, "onboarded": True, "ui": {"theme": "dark", "accent": "ozean", "bg": "schwarz", "img": True, "fs": 1, "pause": 20}}`
  mit eigenem Prüfskript (Muster wie `kurzbefehl`): prüft `getComputedStyle(...).getPropertyValue('--brand').trim() === '#5cbcf2'`
  und `--bg` = `#000`, plus keine `__err`.
- Neuer Test in `tools/test_fetch.py` oder eigene Datei `tools/test_farben.py` (dann in `tests.yml` aufnehmen):
  liest `docs/app.css`, sammelt je Akzent die Werte und prüft Kontrast `--brand` gegen jeden passenden Hintergrund
  (`--bg`, `--surface` aller Hintergründe) ≥ 4,5 und `--brand-ink` gegen `--brand` ≥ 4,5 (WCAG-Formel, wie in
  NACHTSCHICHT Paket 7 benutzt).
- Screenshots: hell+bernstein+papier und dunkel+smaragd+schwarz ansehen.

**Fertig, wenn:** Auswahl wirkt sofort, bleibt nach Neuladen, kein Aufblitzen, Tests grün, Screenshots stimmig.

---

## Paket B – Kurzvideos statt „Klüger in 2 Minuten“

**Entscheidung (Dominik 20.12.):** „Klüger in 2 Minuten“ (zufällige Wikipedia-Artikel) fliegt von der Startseite.
Stattdessen **eine wischbare Reihe mit kurzen Videos** aus offiziellen, seriösen YouTube-Kanälen, passend zu seinen
Themen. Zusätzlich ein Abschnitt „Videos“ ganz oben im Wissen-Tab. Kein Quiz, nichts zum Lernen-Müssen.

### B1 – Kanäle finden und prüfen

Kandidaten (alle offiziell, öffentlich-rechtlich oder etabliert; je Kanal ein festes Thema):

| id | Kanal | Thema | Handle |
| --- | --- | --- | --- |
| `yt-tagesschau` | tagesschau | nachrichten (politik) | `@tagesschau` |
| `yt-zdfheute` | ZDFheute Nachrichten | nachrichten (politik) | `@ZDFheute` |
| `yt-sportschau` | Sportschau | sport | `@sportschau` |
| `yt-quarks` | Quarks | wissen | `@QuarksDE` |
| `yt-terrax` | Terra X Natur & Geschichte | wissen | `@TerraX` |
| `yt-mrwissen2go` | MrWissen2go (funk/ZDF) | politik (Erklärvideos) | `@MrWissen2go` |
| `yt-hessenschau` | hessenschau | region | `@hessenschau` |
| `yt-finanztip` | Finanztip | wirtschaft | `@Finanztip` |

Vorgehen: Die Topic-Schlüssel genau so nehmen, wie sie in `docs/app.js` (`TOPICS`) heißen – vorher
`grep -n "const TOPICS" -A12 docs/app.js`. Kanal-IDs nicht raten: in `tools/quellen_pruefen.py` einen Modus
`--youtube @handle …` ergänzen, der `https://www.youtube.com/@handle` lädt, `"channelId":"(UC[\w-]{22})"` sucht und
danach `https://www.youtube.com/feeds/videos.xml?channel_id=<ID>` testet (Anzahl Einträge, Datum des neuesten,
Anteil `/shorts/`-Links). Über den Workflow „Quellen prüfen“ laufen lassen (Eingabe `adresse` um ein Feld
`youtube` ergänzen oder die Handles in `kandidaten.json` als `"youtube": [...]`). Nur Kanäle aufnehmen, deren Feed
funktioniert und die in den letzten 14 Tagen etwas veröffentlicht haben.

### B2 – Abruf (`fetch.py`)

- In `sources.json` neue Kategorie `{"id": "videos", "name": "Videos"}` und je Kanal eine Quelle
  `{"id", "name", "cat": "videos", "type": "Video", "country": "DE", "pay": "frei", "on": true|false, "topic",
  "fixed_topic": true, "kind": "video", "about", "feeds": ["https://www.youtube.com/feeds/videos.xml?channel_id=UC…"],
  "per_feed": 6}`. Standardmäßig an: tagesschau, ZDFheute, Sportschau, Quarks, MrWissen2go, hessenschau;
  aus: Terra X, Finanztip. `max_age_hours` für `video`: 120 (Schlüssel ergänzen, im Code wie `local` behandeln).
- Der YouTube-Feed ist Atom mit `yt:videoId`, `media:group/media:thumbnail`, `media:description`.
  Prüfen, ob `parse_feed` Atom + `media:thumbnail` + `media:description` schon liest (Test schreiben!). Zusätzlich
  je Eintrag: `vid` = `yt:videoId`, `short` = `"/shorts/" in link`. Vorschaubild immer
  `https://i.ytimg.com/vi/<vid>/hqdefault.jpg` (bei Shorts `…/oardefault.jpg` versuchen? Nein – einfach `hqdefault`).
  Teaser = erste 200 Zeichen der Beschreibung, ohne Links, Hashtags und Zeilen wie „Abonnieren“, „Mehr Infos“.
- Für Videos **keine og:image-Anreicherung** und **nicht bündeln** (`cluster` = eigene ID).
- Log-Zeile: `Videos: 34 (12 Shorts) aus 6 Kanälen`.
- Nichts herunterladen oder speichern: nur Titel, Teaser, Vorschaubild-Link und Video-ID (Nutzungsbedingungen).

### B3 – App (`docs/app.js`)

1. Beim Vorbereiten (`prepare`) Meldungen mit `kind === 'video'` aus dem normalen Nachrichtenstrom heraushalten
   (nicht in Briefing, Schlagzeilen, Region), aber durch dieselbe Lern-Rangfolge schicken (Themen + Quelle zählen).
2. **Startseite (`vForYou`, Zeile ~375):** den Abschnitt „Klüger in 2 Minuten“ ersetzen durch
   `sec('Kurz erklärt', 'Videos zu deinen Themen', Knopf 'Alle' → go('learn'))` + `rail` mit höchstens 8 Videos:
   persönliche Rangfolge, höchstens 2 je Kanal, Shorts und Videos der letzten 48 h bevorzugt, Gesehene
   (`S.read[id]`) nach hinten. Die fällige Wiederholung (`reviewCard(due)`) bleibt als erste Karte, wenn vorhanden.
3. **`videoCard(it)`:** Vorschaubild 16:9 (Shorts: 9:16, schmaler), Play-Symbol mittig, Kanalname, Titel (2 Zeilen),
   Alter („vor 3 Std.“ – vorhandene Hilfsfunktion nutzen). Antippen → `videoSheet(it)`.
4. **`videoSheet(it)`** (Muster `sheet(...)`): eingebetteter Player
   `<iframe src="https://www.youtube-nocookie.com/embed/<vid>?autoplay=1&playsinline=1&rel=0" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin">`
   (16:9 bzw. 9:16 für Shorts, Breite 100 %), darunter Titel, Teaser, Knöpfe „Bei YouTube öffnen“ (`openUrl`),
   Daumen hoch/runter (gleiche `feedback`-Funktion wie bei Meldungen), Merken. Beim Schließen das iframe entfernen
   (sonst läuft der Ton weiter). Öffnen zählt als gelesen (`S.read`) und als Lernsignal wie das Öffnen einer Meldung.
   Fallback: in der Android-App (NATIVE) Fehler 153/„Video nicht verfügbar“ ist möglich – deshalb der Knopf
   „Bei YouTube öffnen“ immer sichtbar.
5. **Wissen-Tab (`vLearn`):** ganz oben `sec('Videos')` mit Filter-Chips je Thema (Alle, Nachrichten, Sport, Wissen,
   Region …, nur Themen mit Videos) und darunter Videos als Liste (Bild links, Text rechts), 20 Stück.
   Danach bleibt der bisherige Inhalt (Artikel des Tages, Schon gewusst …) unverändert.
6. **Quellen-Einstellungen:** Kategorie „Videos“ erscheint automatisch über `sources.json`; prüfen, dass die
   Schalter funktionieren und `QUELLEN.md` neu erzeugt wird (`python3 tools/quellen_liste.py`).
7. Datenverbrauch: Player erst beim Antippen laden (nie automatisch im Feed abspielen).
   Einstellung „Bilder laden“ (`S.ui.img`) gilt auch für Video-Vorschaubilder.
8. CSS: `.vcard` (Breite 240 px, Shorts 150 px, Radius `--r-md`, Play-Kreis 44 px mit `--brand`), `.vframe`
   (`aspect-ratio:16/9` bzw. `9/16` mit `max-height:70vh`).

### B4 – Tests

- `tools/test_fetch.py`: Fixture `youtube.xml` (Atom mit 2 Einträgen, einer davon `/shorts/`, `media:thumbnail`,
  `media:description` mit Link und Hashtags) → 2 Meldungen, `vid` gesetzt, `short` richtig, Bild =
  `i.ytimg.com/vi/<vid>/hqdefault.jpg`, Teaser ohne Link/Hashtags, `kind == "video"`.
- `tools/test_app.py`: synthetisches `feed.json` erzeugt aus den neuen Quellen automatisch Video-Meldungen –
  dabei `vid` und `short` mitgeben (Builder in `test_app.py` anpassen). Prüfen: Startseite hat `.vcard`,
  Klick öffnet Sheet mit `iframe`, Schließen entfernt das `iframe`, keine `__err`. Videos tauchen nicht im Briefing auf.
- Screenshot Startseite + Wissen-Tab ansehen.

**Fertig, wenn:** echter Feed-Lauf zeigt „Videos: …“ mit ≥ 20 Videos, die Reihe erscheint auf der Startseite,
ein Video spielt im Browser (in der Android-App zumindest „Bei YouTube öffnen“), Tests grün.

---

## Paket C – Anleitung „Feed stündlich frisch“ (für Dominik, nur Doku)

**Überholt seit 23.12.:** `takt.yml` löst das ohne Token und ohne fremden Dienst, siehe `ANLEITUNG-AKTUALITAET.md`.

GitHub startet den stündlichen Zeitplan nur 1–2× am Tag. Abhilfe: cron-job.org ruft stündlich den
`workflow_dispatch` auf. Dominik muss es selbst einrichten (Token). Datei `ANLEITUNG-AKTUALITAET.md` schreiben,
**ganz genaue, kurze Klick-Anleitung, nichts zum Nachdenken, kein Passwort zum Merken**:

1. GitHub → Profilbild → Settings → Developer settings → Personal access tokens → Fine-grained tokens →
   „Generate new token“. Name „mein-feed-ausloeser“, Ablauf: längste angebotene Dauer, Repository access:
   „Only select repositories“ → `DzudemW/mein-feed`, Permissions → Repository → **Actions: Read and write**
   (sonst nichts). Token kopieren.
2. cron-job.org → kostenlos registrieren (Anmeldung per Google möglich) → „Create cronjob“:
   - URL `https://api.github.com/repos/DzudemW/mein-feed/actions/workflows/feed.yml/dispatches`
   - Zeitplan: jede Stunde, Minute 7, von 6 bis 23 Uhr
   - Reiter „Advanced“: Request method **POST**; Header `Authorization: Bearer <Token>`,
     `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`; Request body `{"ref":"main"}`
   - Speichern, „Test run“ → Antwort **204** = richtig.
3. Prüfen: GitHub → Repo → Actions → „Feed aktualisieren“ zeigt einen Lauf mit Auslöser „workflow_dispatch“.
4. Hinweis: Wenn der Token abläuft, schickt GitHub vorher eine Mail; dann Schritt 1 wiederholen und den Header in
   cron-job.org ersetzen.

Vor dem Schreiben die aktuellen Bezeichnungen prüfen (WebSearch „GitHub fine-grained token actions write
workflow_dispatch“ und „cron-job.org POST header body“), damit die Klickpfade stimmen. In `CLAUDE.md` unter
„Gut zu wissen“ den Verweis auf diese Anleitung ergänzen.

---

## Paket D – Geschichte verfolgen (wenn noch Kontingent da ist)

**Ziel:** Bei einer Geschichte „Verfolgen“ antippen; kommen in späteren Feeds neue Berichte zu derselben Geschichte,
erscheinen sie oben als „Neu zu deinen verfolgten Themen“.

- In `coverageSheet` und im Karten-Menü Knopf „Verfolgen“ / „Nicht mehr verfolgen“. Neues Feld
  `S.track = [{id, title, toks: [Top-8-Wortstämme], at, seen: [Meldungs-IDs]}]` (höchstens 20, nach 14 Tagen weg;
  in `fresh()` ergänzen). Nicht `S.follow` benutzen – das sind Stichwörter („Ich folge“).
- Zuordnung neuer Meldungen: Überschrift-Wortstämme (gleiche Tokenisierung wie in der App vorhanden, `toks()`),
  Treffer wenn ≥ 3 gemeinsame Stämme oder Jaccard ≥ 0,3; Meldungen, die schon in `seen` stehen, nicht nochmal.
- Startseite: direkt nach dem Briefing Abschnitt mit höchstens 3 neuen Meldungen; Antippen markiert sie als gesehen.
- Test in `test_app.py`: verfolgte Geschichte + neue passende Meldung im Testfeed → Abschnitt erscheint.

---

## Fortschritt

- [x] Paket A – Farbdesigns
- [x] Paket B – Kurzvideos statt „Klüger in 2 Minuten“
- [x] Paket C – Anleitung „Feed stündlich frisch“
- [x] Paket D – Geschichte verfolgen

Am Ende: `CLAUDE.md` (Tabelle „Aufbau“ und „Gut zu wissen“) um neue Dateien/Felder ergänzen, diese Datei
abhaken, Dominik kurz berichten (was neu ist, was er tun muss: nur Paket C).
