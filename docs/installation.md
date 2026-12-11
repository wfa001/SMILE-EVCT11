# AlphaESS Wallbox Bridge installieren und einrichten

[Übersicht](README.md) · [Weiter zur Bedienung](bedienung.md)

## Voraussetzungen

- Eine laufende, aktuelle Home-Assistant-Installation.
- Eine AlphaESS-Wallbox, die im AlphaESS-Kundenkonto sichtbar und bedienbar ist.
- E-Mail/Benutzername und Passwort dieses Kontos sowie Internetzugriff für Home Assistant.
- Für die empfohlene Installation: bereits eingerichtetes [HACS](https://www.hacs.xyz/).

Die Bridge verwendet das Kundenportal-Konto. Ein AlphaESS-OpenAPI-Schlüssel ist nicht erforderlich. Zusätzliche Shelly-Geräte, eigene YAML-Automationen oder separat zu installierende Dashboard-Karten werden nicht benötigt. Die Diagnose-Downloadkarte wird von der Bridge mitgeliefert.

## Installation mit HACS

1. **HACS** in Home Assistant öffnen.
2. Oben rechts **⋮ → Benutzerdefinierte Repositories** wählen.
3. Als Repository `https://github.com/wfa001/SMILE-EVCT11` und als Typ **Integration** eintragen, dann hinzufügen.
4. Nach **AlphaESS Wallbox Bridge** suchen und herunterladen.
5. Home Assistant vollständig neu starten.
6. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** die **AlphaESS Wallbox Bridge** auswählen.

HACS-Menüs können je nach Version etwas anders heißen. Die [offizielle HACS-Anleitung für eigene Repositories](https://www.hacs.xyz/docs/faq/custom_repositories/) beschreibt den Vorgang.

### Reguläres Release oder Prerelease?

Für den normalen Betrieb das reguläre Release wählen. Vorabversionen nur dann auswählen, wenn neue Funktionen getestet werden sollen. In HACS bei der Bridge den Versions-/Downloaddialog öffnen und, je nach HACS-Version, die Anzeige von Beta-/Vorabversionen aktivieren. Vorher die zugehörigen [Release-Notizen](https://github.com/wfa001/SMILE-EVCT11/releases) lesen.

**Automatische Konto-Erkennung und Wiederzuordnung nach Wechselrichtertausch sind ab 0.6.1.3 enthalten.** Diese Version ist eine Vorabversion. Ältere Formulare können eine Wechselrichter-Seriennummer verlangen.

## Konto verbinden

Ab 0.6.1.3 läuft die normale Einrichtung so:

1. E-Mail/Benutzername und Passwort des AlphaESS-Kundenkontos eingeben.
2. **Seriennummern manuell zuordnen** ausgeschaltet lassen.
3. Absenden und die Erkennung abwarten.
4. Nur bei unklarer Zuordnung die passende Wallbox bzw. den zugehörigen Wechselrichter auswählen.
5. Das erkannte Gerät bei Bedarf einem Bereich wie **Carport** oder **Garage** zuordnen.

Alle eindeutig zugeordneten Wallboxen des Kontos werden eingebunden, auch über mehrere Anlagen und Wechselrichter. Bereits getrennt vorhandene Bridge-Einträge werden nicht ungefragt zusammengeführt.

Danach erscheint in der Seitenleiste **Wallbox Bridge**. Bei mehreren Wallboxen öffnet sich zunächst eine Geräteauswahl. Ein YAML-Import ist für dieses Dashboard nicht nötig.

### Erste Kontrolle

[So sieht die eingerichtete Integration aus](screenshots.md#integration-unter-geräte-und-dienste).

- Auf der Geräteseite stimmen Modell und **Seriennummer der Wallbox** mit dem Portal überein.
- Der Diagnose-Sensor **Portal-Profil** zeigt `g1T` oder `g2T`.
- Status und Ladeleistung werden geliefert. **0 W bei nicht ladendem Fahrzeug ist normal.**
- Unter **Wallbox Bridge Verbindung** ist der Portalzugriff erkennbar.

Die Anzahl der Entitäten hängt vom Profil und den verfügbaren Feldern ab. Bei G1T werden keine Sitzungsenergie-Sensoren angelegt. [Unterschiede und Bedienung](bedienung.md).

## Optionen

Unter **Einstellungen → Geräte & Dienste → AlphaESS Wallbox Bridge** die Optionen des Eintrags öffnen, meist über das Zahnrad bzw. **Konfigurieren**.

| Option | Bedeutung |
| --- | --- |
| Aktualisierung alle (Sekunden) | Reguläre Einstellungs-/Systemabfrage: 30–300 Sekunden in 30-Sekunden-Schritten. Der aktuelle Code verwendet standardmäßig 30 Sekunden; bereits gespeicherte Intervalle bleiben erhalten. |
| Wallbox-Bridge-Dashboard anzeigen | Automatisches Dashboard für diesen Eintrag anzeigen oder ausblenden. Die Entitäten bleiben nutzbar. |
| API-Diagnoseverlauf für 24 Stunden lokal aufzeichnen | Standardmäßig aktiv. Abschalten beendet die weitere Aufzeichnung; bereits gespeicherte Daten werden dadurch nicht sofort gelöscht. |

Die schnelle Statusabfrage arbeitet unabhängig vom regulären Intervall. [Abfragetakte](technik.md#abfragetakte).

## Updates

1. In HACS die neue Veröffentlichung der Bridge herunterladen.
2. Home Assistant vollständig neu starten.
3. Den vorhandenen Integrationseintrag **behalten**. Ein Löschen und erneutes Hinzufügen ist normalerweise nicht nötig.
4. Verbindung, Messwerte und eigene Automationen kontrollieren.

Die gleiche Wallbox behält bei der automatischen Übernahme ihre bisherigen Geräte- und Entitätskennungen. Dadurch können Verlauf, eigene Namen und Automationen weiterverwendet werden. Ein bereits pausierter Login benötigt gegebenenfalls einmal eine erneute Anmeldung.

Die Manifestversion im Home-Assistant-Dialog kann `0.6.1` anzeigen, obwohl ein neueres `0.6.1.x`-Prerelease installiert ist. Den genauen installierten Stand in HACS und den zugehörigen Release-Notizen prüfen.

### Nach einem Wechselrichtertausch

Die Bridge erkennt dieselbe Wallbox an ihrer Wallbox-Seriennummer und aktualisiert die Wechselrichter-Zuordnung beim Start bzw. bei der regelmäßigen Geräteerkennung, ungefähr alle fünf Minuten. Bestehende Entitätskennungen werden dafür nicht umbenannt.

Zeigt der Eintrag bereits **Aufmerksamkeit erforderlich / Neu konfigurieren**:

1. Den bestehenden Eintrag öffnen und **Neu konfigurieren / erneut authentifizieren** wählen.
2. Aktuelle E-Mail/Benutzername und Passwort absenden.
3. Die manuelle Seriennummern-Zuordnung ausgeschaltet lassen.
4. Falls die bisherige Wallbox nicht eindeutig wiederzuerkennen ist, die Auswahl bestätigen.

Bei dieser Anmeldung wird das Konto neu durchsucht und nicht nur die alte Wechselrichter-Seriennummer geprüft. Eine von AlphaESS gemeldete Kontosperre zuvor abwarten; nicht laufend erneut anmelden.

### Manuelle Zuordnung als Ausweichweg

Nur verwenden, wenn die automatische Erkennung scheitert. Im Anmeldeformular **Seriennummern manuell zuordnen** aktivieren und danach die Seriennummern von Wechselrichter und Wallbox angeben. Die Bridge prüft, ob die Wallbox im angegebenen Wechselrichter-Dokument enthalten ist.

Im manuellen Modus bleibt diese feste Zuordnung bestehen. Nach einem Wechselrichtertausch erneut konfigurieren oder auf die automatische Erkennung wechseln.

## Installation ohne HACS

1. Das gewünschte veröffentlichte Release unter [GitHub Releases](https://github.com/wfa001/SMILE-EVCT11/releases) herunterladen und entpacken.
2. Bei einem Update den vorhandenen Integrationsordner sichern.
3. Nur den Ordner `custom_components/alphaess_portal_bridge` nach `<Home-Assistant-Konfiguration>/custom_components/alphaess_portal_bridge` kopieren. Nicht das ganze Repository in `custom_components` ablegen und keine zusätzliche Verzeichnisebene erzeugen.
4. Home Assistant neu starten und anschließend wie oben beschrieben einrichten bzw. den bestehenden Eintrag weiterverwenden.

Funktioniert etwas nicht? [Fehlerbehebung und Diagnose](diagnose.md).
