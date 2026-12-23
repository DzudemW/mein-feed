# Anleitung: Feed stündlich frisch (einmal einrichten, 1 Minute)

**Warum?** GitHub startet den stündlichen Zeitplan nur 2 bis 3 Mal am Tag. Der Ablauf „Takt“ startet den Feed deshalb
selbst jede Stunde. Dafür braucht er eine Wartezeit, die nur du einstellen kannst. Kein Token, kein weiterer Dienst.

1. Öffne https://github.com/DzudemW/mein-feed/settings/environments
2. Auf **takt** klicken. (Fehlt es: **New environment** → Name `takt` → **Configure environment**.)
3. Haken bei **Wait timer** setzen und **50** eintragen.
4. **Save protection rules** klicken.
5. Öffne https://github.com/DzudemW/mein-feed/actions/workflows/takt.yml → **Run workflow** → grüner Knopf **Run workflow**.

Fertig. Der Lauf zeigt jetzt „Waiting“, das ist richtig so. Nach 50 Minuten startet er den Feed und wartet von vorn.
Nachts zwischen 0 und 6 Uhr wartet er nur. Bleibt die Kette einmal stehen, stößt der nächste Feed-Lauf sie wieder an.

**Anhalten:** auf derselben Seite rechts oben **…** → **Disable workflow**.
