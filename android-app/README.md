# Android-App

Capacitor-Hülle um die Web-App auf GitHub Pages. Gebaut wird in GitHub Actions (`.github/workflows/android.yml`),
das Ergebnis liegt unter Releases als `mein-feed.apk`.

- `capacitor.config.json`: App-ID, Adresse der Oberfläche, Startbild und Benachrichtigungen
- `res/`: App-Symbole (adaptiv), Benachrichtigungssymbol und Startbild
- `www/index.html`: Seite, die erscheint, wenn keine Verbindung besteht

Native Funktionen: Artikel im eingebetteten Chrome-Fenster (mit Lesezeit-Messung), Teilen, Vibration,
tägliche Briefing-Erinnerung, Statusleiste passend zum Farbmodus, Zurück-Taste, Update-Hinweis.
