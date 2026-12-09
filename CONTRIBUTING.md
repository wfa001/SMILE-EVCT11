# Zur AlphaESS Wallbox Bridge beitragen

[Projektübersicht](README.md) · [Benutzeranleitungen](docs/README.md)

Fehlerberichte, verständlichere Anleitungen und Rückmeldungen zu weiteren G1T-/G2T-Installationen helfen. Deutsch und Englisch sind willkommen.

## Support, Fehlerberichte und Vorschläge

**Support zur Einrichtung und Bedienung findet im [Storion4you-Forum](https://www.storion4you.de/thread/2020-alphaess-wallbox-bridge-f%C3%BCr-home-assistant-vorstellung/) statt.** Diagnose-ZIPs nach Absprache per privater Nachricht/Konversation an die antwortende Unterstützungsperson senden. [Supportablauf](docs/diagnose.md#support-über-storion4you).

Für reproduzierbare Softwarefehler und Verbesserungsvorschläge zuerst die [Fehlerbehebung](docs/diagnose.md) und vorhandene [Issues](https://github.com/wfa001/SMILE-EVCT11/issues) prüfen. Anschließend die passende [Vorlage](https://github.com/wfa001/SMILE-EVCT11/issues/new/choose) verwenden.

Für Fehler: genaue installierte Version, Home-Assistant-Version, Modell/Portalprofil, Uhrzeit/Zeitzone, Schritte sowie erwartetes und tatsächliches Verhalten nennen. Eine Diagnose möglichst aus dem betroffenen Zeitraum erstellen. Keine Passwörter, Kontaktdaten oder temporären Downloadlinks öffentlich einstellen. ZIP-Dateien bevorzugt privat übermitteln.

## Code oder Dokumentation ändern

1. Einen eigenen Fork/Branch vom aktuellen `main` verwenden.
2. Die Änderung auf ein nachvollziehbares Problem begrenzen.
3. Benutzerrelevante Änderungen in der passenden Anleitung erläutern.
4. Einen Pull Request mit Problem, resultierendem Verhalten und Prüfung öffnen.
5. Praktische Hardwaretests von simulierten/API-Tests unterscheiden. Nicht verfügbare Hardware offen benennen.

Die Integration bildet vorhandene Portal-Funktionen ab. Keine fehlenden Messwerte erfinden, Anlagenenergie nicht auf mehrere Wallboxen schätzen und keine unbestätigten G1T-Fähigkeiten freischalten. Cloud-Annahme, zurückgelesene Konfiguration und tatsächliche Ladeausführung getrennt behandeln. Bestehende Geräte-/Entitätskennungen und Benutzerkonfigurationen bei Updates erhalten.

Diagnoseänderungen sollen unbekannte technische API-Felder sichtbar lassen und bekannte sensible Daten weiterhin entfernen, maskieren oder pseudonymisieren. Eine Verbesserung der Benutzertexte benötigt keine unnötigen neuen Sensoren oder aktiven Ladeautomationen.

## Lokale Prüfung

Die vorhandenen isolierten Tests laufen ohne Home-Assistant-Installation, Zugangsdaten oder Netzwerkzugriff:

```bash
python -m compileall -q custom_components tests
python -m unittest discover -s tests -v
git diff --check
```

Die GitHub-Prüfung für Codeänderungen verwendet Python 3.12 und 3.13. Die Tests ersetzen keinen vollständigen Home-Assistant-/Hardwaretest. Neue Tests sollten beobachtbares Verhalten oder einen Fehlerfall prüfen.

Bei reinen Dokumentationsänderungen reichen passende Prüfungen der relativen Links, Anker, Bilder, Versionsangaben und Schritte anhand des vorhandenen Codes. Funktionsänderungen benötigen die dazu passenden Tests.

## Dokumentation pflegen

- `README.md`: kurzer Einstieg mit relevanten Modellnamen und Links.
- `README.en.md`: englischer Einstieg; Funktionsgrenzen mitführen.
- `docs/installation.md`, `docs/bedienung.md`, `docs/diagnose.md`: Benutzerwege.
- `docs/technik.md`: Quellen, API-Verhalten und Testgrenzen.
- `docs/development/`: historische Nachweise; alte Aussagen nicht als aktuelle Anleitung übernehmen.
- `CHANGELOG.md`: Änderungen nach Veröffentlichungsstand einordnen; ein PR ist noch kein Release.

Keine Zugangsdaten, echten privaten Gerätekennungen oder unbereinigten Diagnoseaufzeichnungen als Testdaten committen. Die [Projekt-Herkunft und Beiträge](README.md#projekt-und-lizenz) erhalten.
