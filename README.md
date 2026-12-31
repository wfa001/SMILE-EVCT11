# AlphaESS Wallbox Bridge für Home Assistant

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/alphaess_portal_bridge/brand/dark_logo@2x.png">
  <img src="custom_components/alphaess_portal_bridge/brand/logo@2x.png" alt="AlphaESS Wallbox Bridge – Home Assistant Integration für SMILE EVCT11, G1T und G2T" width="640">
</picture>

[![Stabiles Release](https://img.shields.io/github/v/release/wfa001/SMILE-EVCT11?label=Release)](https://github.com/wfa001/SMILE-EVCT11/releases/latest)
[![MIT-Lizenz](https://img.shields.io/github/license/wfa001/SMILE-EVCT11)](LICENSE)
[![Automatische Code-Tests](https://github.com/wfa001/SMILE-EVCT11/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/wfa001/SMILE-EVCT11/actions/workflows/validate.yml)

**AlphaESS-Wallbox in Home Assistant bedienen: Ladeleistung, Ladestatus, PV-Lademodi, Zeitfenster und Ladeenergie in einem automatisch eingerichteten Dashboard.**

Die Community-Integration verbindet **AlphaESS SMILE-EVCT11** und **SMILE-G3-EVCT11/S** über die AlphaESS-Kundenportal-API mit Home Assistant. Sie unterstützt die Portalprofile **G1T und G2T** und lässt sich über **HACS** installieren.

Home Assistant custom integration for AlphaESS EV chargers: SMILE EVCT11, G1T/G2T, charging power, PV surplus charging modes, schedules and diagnostics. [English quick start](README.en.md).

[Installation](docs/installation.md) · [Bedienung](docs/bedienung.md) · [Probleme und Diagnose](docs/diagnose.md) · [Alle Anleitungen](docs/README.md)

## Schnellstart

1. In **HACS → ⋮ → Benutzerdefinierte Repositories** diese Adresse als Typ **Integration** hinzufügen:
   ```text
   https://github.com/wfa001/SMILE-EVCT11
   ```
2. **AlphaESS Wallbox Bridge** in HACS herunterladen und Home Assistant neu starten.
3. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach **AlphaESS Wallbox Bridge** suchen.
4. Mit dem AlphaESS-Kundenkonto anmelden. Ab **0.6.1.3** genügt die Anmeldung mit E-Mail/Benutzername und Passwort; Geräte werden automatisch erkannt.
5. In der Seitenleiste **Wallbox Bridge** öffnen. Ein YAML-Import ist nicht nötig.

Schon installiert? **Den bestehenden Integrationseintrag behalten.** Nach dem Update Home Assistant neu starten. [Update und erneute Anmeldung](docs/installation.md#updates).

## Ein Blick ins Dashboard

<img src="docs/assets/screenshots/dashboard-wallbox.png" alt="AlphaESS Wallbox Bridge für Home Assistant mit Leistungstacho, Ladeenergie und G2T-Bedienung" width="900">

G2T-Beispiel im zeitgesteuerten Betrieb. Die Anzeige folgt den Gerätefähigkeiten; Start/Stopp werden bei G2T nur unter **Manuell** angeboten. [Weitere Screenshots: Verlauf, Zeitfenster und Geräteseite](docs/screenshots.md).

<details>
<summary>Ladeverlauf ansehen</summary>

![AlphaESS Wallbox Ladeverlauf mit Leistungskurve, Status und täglicher Ladeenergie](docs/assets/screenshots/dashboard-verlauf.png)

</details>

## Was bietet die Bridge?

- **Automatisches Dashboard:** Leistungstacho, Energieanzeigen, Ladeverlauf, Zeitfenster und Geräteeinstellungen.
- **Bedienung nach Gerätefähigkeiten:** Start/Stopp, Lademodus, Ladestrom und weitere vom Portal unterstützte Einstellungen.
- **PV-Laden:** vorhandene AlphaESS-Modi für PV-Überschuss, PV-/Speichernutzung und kundenspezifisches Laden auswählen.
- **Verlauf:** Leistung und Status über zwölf Stunden; Tagesenergie über sieben Tage bei passenden Home-Assistant-Statistiken.
- **Eigene Dashboards und Automationen:** Entitäten frei verwenden oder das Dashboard als Vorlage exportieren. Das mitgelieferte Dashboard ist abschaltbar.
- **Fehlerdiagnose:** getrennte Anzeigen für Portal-Verbindung und Wallbox-Status sowie bereinigter Diagnose-ZIP-Export mit bis zu 24 Stunden Verlauf.
- **Portalname:** Namen aus AlphaESS anzeigen und ausdrücklich ändern, mit Prüfung durch erneutes Auslesen. Lokale HA-Gerätenamen und bestehende Entitäts-IDs bleiben erhalten.
- **Automatische Gerätezuordnung ab 0.6.1.3:** mehrere Wallboxen, Anlagen und Wechselrichter erkennen; dieselbe Wallbox nach Wechselrichtertausch wieder zuordnen.

## G1T und G2T im Vergleich

Entscheidend sind das erkannte Portalprofil und die tatsächlich gelieferten Felder. Ein Modellname allein schaltet keine Funktion frei.

| Funktion | G1T | G2T |
| --- | --- | --- |
| Ladestatus und Ladeleistung | Ja | Ja |
| Start/Stopp und globaler Lademodus | Nach gemeldetem Status und verfügbaren Feldern | Start/Stopp nur bei **Manuell** |
| Heute geladen | Portal-Energiebilanz als Ersatzquelle bei genau einer Wallbox an der Anlage | Gemeldeter Tageszähler |
| Aktuelle/letzte Ladesitzung und gespeicherte letzte Ladung | Nicht angeboten; API liefert keine Sitzungsenergie | Ja |
| Zeitfenster | Zwei bestätigte Fenster: Aktivierung, Beginn und Ende | Bis zu drei Fenster, mit gemeldeten Modi und Stromwerten |
| OBC-Phasenwahl / Smart Mode | Keine Software-Phasenumschaltung | Bei gemeldeter Unterstützung; Phasenwahl ist ein Sollwert |
| Dashboard und Diagnose | Ja | Ja |

Die Bridge ergänzt keine geschätzte Sitzungsenergie und teilt eine Anlagen-Gesamtenergie nicht auf mehrere Wallboxen auf. [Details zu Energie und Einstellungen](docs/bedienung.md).

## Releases und Vorabversionen

- **Reguläres Release:** [aktuelle stabile Veröffentlichung](https://github.com/wfa001/SMILE-EVCT11/releases/latest).
- **Vorabversionen:** [alle Releases einschließlich Prereleases](https://github.com/wfa001/SMILE-EVCT11/releases).
- **Änderungen:** [Changelog](CHANGELOG.md).

Diese Anleitung beschreibt auch Funktionen ab **Prerelease 0.6.1.3**. Bei einer älteren Installation können Formulare und Funktionen abweichen. Die Dateien auf `main` sind nicht automatisch identisch mit der in HACS ausgewählten Veröffentlichung. Der Home-Assistant-Integrationsdialog kann weiterhin die Manifestversion `0.6.1` anzeigen; für den genauen Prerelease-Stand die installierte Version in HACS prüfen.

## Wichtig zu wissen

Die Bridge nutzt eine **Cloud-Verbindung zur AlphaESS-Portal-API**, keinen lokalen Modbus-, OCPP- oder OpenAPI-Steuerweg. Bei Cloud-/Internetausfall können Befehle nicht zuverlässig übertragen werden. Die Integration bietet keine unabhängige lokale Abschaltsicherung.

Die Ladelogik der AlphaESS-Wallbox bleibt beim Hersteller. Die Bridge stellt Bedienung, Messwerte und Rückmeldungen bereit; eigene Ladeautomationen sind kein Bestandteil der Integration. Eine fertige evcc-Anbindung wird hier nicht zugesagt.

Mehrgeräte-Konstellationen sind mit simulierten API-Antworten geprüft; ein entsprechender Hardwaretest steht aus. Die Wiederzuordnung einer G2T nach realem Wechselrichtertausch wurde mit erneuter Anmeldung und erhaltenen Entitäten sowie Verlauf erfolgreich getestet. [Teststand und Grenzen](docs/technik.md#teststand).

## Hilfe und Mitarbeit

- **Support und Fragen:** [Storion4you – AlphaESS Wallbox Bridge](https://www.storion4you.de/thread/2020-alphaess-wallbox-bridge-f%C3%BCr-home-assistant-vorstellung/).
- **Problem lösen:** [Fehlerbehebung und Diagnose-ZIP](docs/diagnose.md).
- **Reproduzierbaren Softwarefehler melden:** [GitHub Issues](https://github.com/wfa001/SMILE-EVCT11/issues/new/choose).
- **Verbesserung vorschlagen:** [Beitragsleitfaden](CONTRIBUTING.md).

**Support findet im Storion4you-Forum statt.** Im verlinkten Projektthread das Problem beschreiben. Diagnose-ZIPs nach Absprache per privater Nachricht/Konversation an die dort antwortende Unterstützungsperson senden; keine Zugangsdaten oder Freigabelinks veröffentlichen. [Vorgehen und nötige Angaben](docs/diagnose.md#support-über-storion4you).

## Projekt und Lizenz

Ein Community-Projekt von **wfa001 / Wolfgang**, mit von **Kavino** initiierten und praktisch getesteten G2T-Erweiterungen aus der Storion4you-Community. Keine offizielle AlphaESS-Integration. Lizenz: [MIT](LICENSE). Die G2T-Zuordnungen wurden anhand realer Portal- und Wallbox-Daten ermittelt.
