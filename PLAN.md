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

## Paket B – „Kontext zu deinen Schlagzeilen“ statt „Klüger in 2 Minuten“

**Problem (Dominik 20.12.):** „Klüger in 2 Minuten“ zeigt zufällige Wikipedia-Artikel (Artikel des Tages, Schon
gewusst, Heute vor …) ohne Bezug zu dem, was er liest → wird nicht genutzt.

**Idee:** Wissen, das zu den heutigen Nachrichten passt. Für die wichtigsten Geschichten erkennt `fetch.py` den
zentralen Begriff (z. B. „Mercosur“, „Bürgergeld“, „Schuldenbremse“, eine Person) und holt dazu die
Wikipedia-Kurzfassung. Die App zeigt sie als „Worum geht's?“ direkt an der Meldung und als eigene Reihe.
Das macht klüger, weil es genau die Lücke schließt, die beim Lesen der Schlagzeile entsteht.

### B1 – Begriffe finden und nachschlagen (`fetch.py`)

Neue Funktionen (neben `knowledge()`, Zeile ~991), Aufruf in `main()` nach dem Bündeln (`cluster(...)`),
Ergebnis als `out["context"]`:

1. `context_terms(cluster_items, df, n_items)` – **rein, ohne Netz, testbar:**
   - Kandidaten aus Überschriften + Teasern der Bündel-Meldungen: Folgen von 1–3 großgeschriebenen Wörtern
     (`[A-ZÄÖÜ][\wäöüß\-]+`), ohne Satzanfang-Wort der Überschrift, wenn es ein normales Wort ist; Stoppwörter
     (Artikel, Pronomen, Wochentage, Monate, „Bundesliga“, „Polizei“, „Regierung“, „Menschen“, „Jahr“ …) raus.
   - Zählen, in wie vielen **verschiedenen Meldungen** des Bündels der Kandidat vorkommt; nur Kandidaten mit ≥ 2
     Meldungen (bei Bündeln mit 1 Meldung: Titel + Teaser derselben Meldung, ≥ 2 Vorkommen).
   - „Zu allgemein“: steht der Kandidat in > 3 % aller Meldungs-Überschriften des ganzen Feeds (`df`, `n_items`),
     raus (fängt „Deutschland“, „USA“, „Ukraine“, „Trump“ ab, die jeder kennt).
   - Rückgabe: bis zu 2 Kandidaten, längere Mehrwortbegriffe vor Einzelwörtern bei gleicher Zahl.
2. `context_cards(clusters, prev)` – mit Netz:
   - Bündel auswählen: Meldungen `kind == "news"`, Sprache Deutsch, nach Zahl verschiedener Quellen absteigend,
     dann neueste; die besten **14** Bündel.
   - Je Kandidat: zuerst Cache aus dem vorigen Feed (`prev["context"]`, Schlüssel = Begriff, jünger als 7 Tage →
     übernehmen ohne Abruf). Sonst `wiki_json("https://de.wikipedia.org/api/rest_v1/page/summary/" + quote(Begriff))`
     (folgt Weiterleitungen). Höchstens **15 neue Abrufe** je Lauf, Fehler = Kandidat überspringen.
   - Verwerfen: `type == "disambiguation"`, `extract` < 120 Zeichen, Titel ist eine Jahreszahl, Liste
     („Liste der …“) oder ein Land/eine Stadt aus der Allgemein-Liste.
   - Karte: `{"term", "title", "text": erste 2–3 Sätze aus extract (≤ 420 Zeichen, an Satzgrenze kürzen),
     "img": thumbnail.source oder "", "url": content_urls.mobile.page, "desc": description (z. B. „Handelsabkommen“),
     "cluster": Bündel-ID, "story": ID der Leitmeldung, "topic", "at": Abrufzeit}`.
   - Je Bündel höchstens 1 Karte, insgesamt höchstens 12. Log-Zeile: `Kontext: 9 Karten (4 neu abgerufen, 5 aus dem Cache)`.
   - Nur Kurzfassungen über die offizielle API, mit `UA_WIKI` (Wikipedia-Regeln: erkennbarer User-Agent, wenige Abrufe).
3. Auf den Meldungen des Bündels zusätzlich `it["ctx"] = term` setzen (für den Hinweis an der Karte).
4. `knowledge()` bleibt unverändert (für den Wissen-Tab).

Konstante `WIKI_SUMMARY = "https://de.wikipedia.org/api/rest_v1/page/summary/"` anlegen, damit der Test sie auf
den lokalen Testserver umbiegen kann.

### B2 – App (`docs/app.js`)

1. **Startseite (`vForYou`, Zeile ~375):** Abschnitt „Klüger in 2 Minuten“ ersetzen durch
   `sec('Worum geht\'s?', 'Kontext zu deinen Schlagzeilen', Knopf 'Alles' → go('learn'))` mit einer `rail`:
   erst die fällige Wiederholung (`reviewCard(due)`, bleibt), dann Kontextkarten in der Reihenfolge der
   persönlichen Rangliste (`rank().byScore`: Karten, deren `cluster` weiter oben steht, zuerst), höchstens 6.
   Gibt es keine Kontextkarten: nur `reviewCard` bzw. Abschnitt weglassen. **Keine** Zufalls-Wikipedia-Karten
   mehr auf der Startseite.
2. **Neue Funktion `ctxCard(c)`:** Kopfzeile „Worum geht's?“ + Begriff fett + `desc` klein, 3 Zeilen Text
   (line-clamp), unten klein „zu: <Überschrift der Leitmeldung>“. Antippen → `ctxSheet(c)`.
3. **`ctxSheet(c)`** (Muster `sheet(...)` wie `coverageSheet`): Titel = Begriff, Text, Bild (wenn vorhanden, klein),
   Knöpfe „Bei Wikipedia weiterlesen“ (`openUrl(c.url)`), „Merken“ (`addGloss({title, text, url})` → kommt in den
   Wissensspeicher mit Wiederholung), „Zur Meldung“ (öffnet die Leitmeldung wie ein Klick auf die Karte).
   `stat('look')` zählen; als schwaches Lernsignal `feedback(leitmeldung, 'look')` falls es diese Art schon gibt,
   sonst weglassen (nicht neu erfinden).
4. **An der Geschichte (`story`, Zeile ~271):** hat die Leitmeldung `ctx` und gibt es eine Karte dazu, unter dem
   Teaser einen kleinen Chip `ic('bulb') + 'Worum geht's: ' + term` (Klasse `ctxchip`, nur Varianten `hero` und
   `list`, nicht `compact`). Antippen → `ctxSheet`. Klick darf nicht die Meldung öffnen (`e.stopPropagation()`).
5. **Wissen-Tab (`vLearn`, Zeile ~420):** ganz oben nach der Wiederholung neuer Abschnitt
   `sec('Kontext zu heute')` mit allen Kontextkarten (Rangfolge wie oben) als Liste. Darunter bleibt alles Bisherige.
6. CSS für `.ctxcard` (Breite wie Wissenskarten in der Rail, Farbe `--know`/`--know-ink` wie bisherige
   Wissenskarten) und `.ctxchip` (klein, `--know` Hintergrund, abgerundet, 0,8rem).

### B3 – Tests

- `tools/test_fetch.py`:
  - `test_kontext_begriffe`: Bündel aus 3 Meldungen über „Mercosur-Abkommen“/„Mercosur“ + Feed, in dem
    „Deutschland“ in 10 % der Überschriften steht → Ergebnis enthält „Mercosur“, nicht „Deutschland“.
  - `test_kontext_karten`: Testserver liefert unter `/summary/Mercosur` ein JSON (type standard, extract 300
    Zeichen) und unter `/summary/Bank` eine Begriffsklärung; `fetch.WIKI_SUMMARY` auf den Testserver setzen →
    1 Karte für Mercosur, keine für Bank; zweiter Aufruf mit `prev` = erstes Ergebnis → 0 neue Abrufe (Zähler im
    Testserver).
- `tools/test_app.py`: synthetisches `feed.json` bekommt 3 Kontextkarten + `ctx` an passenden Meldungen; die
  Ansichten-Runde muss fehlerfrei laufen; ein Prüfschritt klickt den ersten `.ctxchip` und erwartet ein offenes Sheet.

**Fertig, wenn:** im echten Feed-Lauf die Log-Zeile „Kontext: …“ ≥ 5 Karten zeigt, die Begriffe stichprobenartig
sinnvoll sind (im Log alle Begriffe ausgeben und ansehen; Stoppwortliste nachschärfen, wenn Unsinn dabei ist),
Tests grün, Screenshot der Startseite zeigt die neue Reihe.

---

## Paket C – Anleitung „Feed stündlich frisch“ (für Dominik, nur Doku)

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

- In `coverageSheet` und im Karten-Menü Knopf „Verfolgen“ / „Nicht mehr verfolgen“. Speichern in `S.follow`
  (gibt es schon für Themen? vorher `grep -n "S.follow" docs/app.js` – vorhandene Struktur nutzen, sonst neues Feld
  `S.track = [{id, title, toks: [Top-8-Wortstämme], at, seen: [Meldungs-IDs]}]`, höchstens 20, nach 14 Tagen weg).
- Zuordnung neuer Meldungen: Überschrift-Wortstämme (gleiche Tokenisierung wie in der App vorhanden, `toks()`),
  Treffer wenn ≥ 3 gemeinsame Stämme oder Jaccard ≥ 0,3; Meldungen, die schon in `seen` stehen, nicht nochmal.
- Startseite: direkt nach dem Briefing Abschnitt mit höchstens 3 neuen Meldungen; Antippen markiert sie als gesehen.
- Test in `test_app.py`: verfolgte Geschichte + neue passende Meldung im Testfeed → Abschnitt erscheint.

---

## Fortschritt

- [ ] Paket A – Farbdesigns
- [ ] Paket B – Kontext zu deinen Schlagzeilen
- [ ] Paket C – Anleitung „Feed stündlich frisch“
- [ ] Paket D – Geschichte verfolgen

Am Ende: `CLAUDE.md` (Tabelle „Aufbau“ und „Gut zu wissen“) um neue Dateien/Felder ergänzen, diese Datei
abhaken, Dominik kurz berichten (was neu ist, was er tun muss: nur Paket C).
