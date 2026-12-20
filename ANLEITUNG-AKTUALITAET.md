# Anleitung: Feed stündlich frisch (einmal einrichten, ca. 10 Minuten)

**Warum?** GitHub startet den stündlichen Zeitplan oft nur 1–2× am Tag. Der kostenlose Dienst cron-job.org klopft
deshalb jede Stunde bei GitHub an und startet den Feed-Lauf. Du brauchst dafür **kein Passwort zum Merken**, nur einen
Schlüssel („Token“), den du einmal kopierst und einfügst. Den Token nie in einen Chat oder ins Repo schreiben.

Du brauchst zwei Fenster nebeneinander: GitHub und cron-job.org. Am besten am Computer.

---

## Teil 1: Schlüssel bei GitHub erzeugen

1. Öffne https://github.com und melde dich an.
2. Oben rechts auf dein **Profilbild** klicken → **Settings**.
3. Links ganz unten auf **Developer settings**.
4. Links auf **Personal access tokens** → **Fine-grained tokens**.
5. Oben rechts auf **Generate new token**. (Falls GitHub dein Passwort oder einen Code verlangt: eingeben, das ist normal.)
6. **Token name:** `mein-feed-ausloeser`
7. **Expiration:** die längste angebotene Dauer wählen (zum Beispiel „1 year“).
8. **Repository access:** auf **Only select repositories** klicken, dann im Auswahlfeld **DzudemW/mein-feed** wählen.
9. Weiter unten auf **Permissions** → **Repository permissions** aufklappen → die Zeile **Actions** suchen →
   rechts daneben auf **Access: Read and write** stellen. **Sonst nichts ändern.**
10. Ganz unten auf **Generate token** → im Fenster nochmal **Generate token** bestätigen.
11. Der Token erscheint **einmal** (grünes Feld, beginnt mit `github_pat_`). Auf das **Kopier-Symbol** daneben klicken.
    Dieses Fenster offen lassen, bis Teil 2 fertig ist.

---

## Teil 2: Erinnerung bei cron-job.org einrichten

1. Öffne https://cron-job.org → **Sign up** (kostenlos). Die Anmeldung per Google geht auch. E-Mail bestätigen.
2. Nach der Anmeldung öffnet sich die Console. Oben rechts auf **Settings** (Zahnrad) → **Time zone** auf
   **Europe/Berlin** stellen → speichern. (Damit stimmen die Uhrzeiten unten.)
3. Links auf **Cronjobs** → **Create cronjob** (oder direkt https://console.cron-job.org/jobs/create).
4. Reiter **Common**:
   - **Title:** `Mein Feed aktualisieren`
   - **URL:** diese Zeile kopieren und einfügen:
     `https://api.github.com/repos/DzudemW/mein-feed/actions/workflows/feed.yml/dispatches`
   - **Execution schedule:** **User-defined** wählen →
     **Days of month:** alle → **Months:** alle → **Days of week:** alle →
     **Hours:** nur **6 bis 23** auswählen → **Minutes:** nur **7** auswählen.
     (Ergebnis: jeden Tag, stündlich von 06:07 bis 23:07 Uhr.)
5. Reiter **Advanced**:
   - **Request method:** **POST**
   - **Headers:** viermal **Add header** und je Name und Wert eintragen:

     | Name | Wert |
     | --- | --- |
     | `Authorization` | `Bearer ` + dein Token (Leerzeichen nach „Bearer“, dann einfügen mit Strg+V) |
     | `Accept` | `application/vnd.github+json` |
     | `X-GitHub-Api-Version` | `2022-11-28` |
     | `Content-Type` | `application/json` |

   - **Request body:** `{"ref":"main"}`
6. Unten auf **Create** (oder **Save**).
7. Zum Testen beim neuen Eintrag auf **Test run** klicken. Antwort **204** (oder „HTTP 204 No Content“) = richtig.
   - **401** = Token falsch eingefügt (Schritt 5, Zeile `Authorization` prüfen; „Bearer“ + Leerzeichen + Token).
   - **403** oder **404** = Token hat die falsche Berechtigung oder das falsche Repository (Teil 1, Schritt 8 und 9 prüfen).

---

## Teil 3: Prüfen, dass es klappt

1. GitHub → Repository **DzudemW/mein-feed** → Reiter **Actions** → links **Feed aktualisieren**.
2. Dort muss ein neuer Lauf stehen, bei dem als Auslöser **workflow_dispatch** steht (kurz nach dem Test run
   und danach jede Stunde um :07).
3. In der App oben auf der Startseite steht „Stand …“ mit der Uhrzeit des letzten Abrufs. Sie sollte höchstens
   eine Stunde alt sein.

---

## Wenn der Token abläuft

GitHub schickt vorher eine E-Mail. Dann nochmal **Teil 1** machen (neuer Token) und bei cron-job.org den Eintrag
öffnen (Stift-Symbol) → Reiter **Advanced** → den Wert der Zeile `Authorization` durch `Bearer ` + neuen Token
ersetzen → speichern. Den alten Token bei GitHub unter Developer settings → Fine-grained tokens löschen.

## Abschalten

Bei cron-job.org den Eintrag auf **Disabled** stellen oder löschen. Der Zeitplan von GitHub läuft weiter wie vorher.
