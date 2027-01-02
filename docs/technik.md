# Technischer Hintergrund und Grenzen

[Übersicht](README.md) · [Benutzeranleitung](bedienung.md) · [Diagnose](diagnose.md)

Diese Seite richtet sich an technisch Interessierte und Mitwirkende. Für die normale Einrichtung werden keine API-Kenntnisse benötigt.

## Verbindungsweg

Die Integration verwendet die authentifizierte **AlphaESS-Kundenportal-API**. Sie ist eine Cloud-Polling-Integration und kein lokaler Modbus-/OCPP-Treiber. Sie verwendet für diese Anbindung auch nicht die separate AlphaESS OpenAPI.

Bei Internetausfall gibt es über diese Bridge keinen unabhängigen lokalen Kanal für STOP, SoC-Abschaltung oder einen Wechsel der Ladestrategie. Eine Stromunterbrechung wird nicht als dokumentierter Reset auf Plug and Play behandelt. Die Bridge implementiert keine eigene aktive Ladeautomation.

## Geräteerkennung und stabile Kennungen

Ab 0.6.1.3 werden die Anlagenliste und die Gerätelisten gelesen:

```text
GET /internal/v1/sites?snTypes=residential,commercial
GET /internal/v1/sites/{siteId}/devices
```

Die verschachtelte Zuordnung in `ess[].evChargers[]` verbindet Wallbox und Wechselrichter. Wiederholte Einträge in `others[]` werden anhand der Wallbox-Seriennummer zusammengeführt. Widersprüchliche Zuordnungen oder eine nur separat gefundene Wallbox benötigen eine Auswahl; die Bridge nimmt nicht einfach den ersten Wechselrichter.

Pro Konto-Eintrag wird eine Sitzung geteilt. Jede Wallbox hat eigene Statusdaten, Rückmeldungen und Entitäten. Einstellungsänderungen teilen sich je Wechselrichter eine Sperre, weil die API vollständige Einstellungsdokumente schreiben kann. Ein frischer Abruf und die Prüfung der konkreten Wallbox schützen vor einer versehentlichen Änderung eines anderen Geräts. Ein verbotener Gerätezugriff mit HTTP 403 wird nicht allein als Beweis eines falschen Kontopassworts behandelt.

Bei einer einzelnen eindeutig zugeordneten `SMILE-G3-EVCT11/S` im bestätigten
G2T-Layout senden Einstellungs- und Zeitfenster-PATCHes nur den Bereich
`evCharger`, wie im Webportal mitgeschnitten. Das vollständige frisch gelesene
Wallbox-Objekt bleibt darin enthalten, einschließlich unbekannter Felder;
Wechselrichter-, Batterie-, WLAN- und sonstige ESS-Bereiche werden ausgelassen.
Bei G1T, mehreren Wallboxen, anderen Modellen oder abweichender Verschachtelung
bleibt der bisherige Schreibumfang erhalten. Diese Auswahl erfolgt vor dem
Schreibaufruf. Eine abgelehnte oder unklare Übertragung löst keine Wiederholung
mit einer größeren Nutzlast aus. Frischer Abruf, Schreibsperre, Bedienregeln und
Rücklesebestätigung bleiben erhalten.

Die Erkennung läuft beim Start und ungefähr alle fünf Minuten. Eine fehlerhafte/teilweise fehlgeschlagene Inventarabfrage wird nicht als vollständige neue Liste übernommen. Nicht mehr gefundene Geräte bleiben als nicht verfügbar erhalten. Der explizite manuelle Modus hält seine feste Zuordnung.

Neue automatisch erkannte Geräte verwenden die volle Wallbox-Seriennummer als interne Basis und einen festen Funktionsschlüssel, beispielsweise `ALP_EXAMPLE_power`. Vorhandene ältere Identitätspräfixe bleiben unverändert. Die tatsächliche neue Wechselrichter-Seriennummer wird davon getrennt für API-Aufrufe verwendet. Geräte- und Entity-Registry sowie Restore-Daten können dadurch dieselben Kennungen weiterverwenden. Der Config-Flow verwendet Schema-Version 3.

## Automatischer API-Prüflauf

Der ausdrückliche [API-Prüflauf ohne Fahrzeug](diagnose.md#automatischer-api-prüflauf-ohne-fahrzeug)
ist von periodischen Abfragen getrennt. Er verwendet feste, belegte GET-Wege
und maximal zwölf Ein-Feld-Versuche im bestätigten einzelnen G2T-Layout.
Unbekannte Varianten sind auf einen gekennzeichneten Energie-Leseparameter
beschränkt. Ein lokales `Store`-Journal wird vor einem PATCH dauerhaft
gespeichert; Ziel und Rückstellung müssen frisch zurückgelesen werden. Neue
und vor dem Lauf wartende Benutzer-Schreibaufträge für dieselbe Wallbox werden
währenddessen blockiert beziehungsweise verworfen. Die bestehende Schreib-
und Befehlssperre umfasst den gesamten Lauf; optionale Hintergrundproben
pausieren. Live-Polling bleibt bestehen. Siehe die
[Entwicklungsbeschreibung](development/AUTOMATIC_API_CHECK.md) für Grenzen,
Abbruch und Wiederanlauf. Nach Installation ist zuerst ein beaufsichtigter
Praxistest ohne Fahrzeug erforderlich.

## Abfragetakte

| Abfrage | Aktueller Code |
| --- | --- |
| System und Einstellungen | Standard 30 Sekunden; Optionen 30–300 Sekunden in Schritten von 30 Sekunden. Gespeicherte Optionen haben Vorrang. |
| Separater Live-Status | Grundtakt ungefähr fünf Sekunden, wenn der Endpunkt verfügbar ist; kurzer Antwortcache von drei Sekunden. |
| Rücklesen nach HA-Befehl | Zusätzliche Rücklesung; bei ausstehendem Ladebefehl ungefähr drei Sekunden nach Abschluss der vorherigen Rücklesung. |
| Ladeberichte / G1T-Tagesenergie | Gecacht; im Normalbetrieb höchstens ungefähr alle fünf Minuten neu. |
| Konto-Geräteerkennung | Ungefähr alle fünf Minuten. |
| Zusätzliche Fehler-/Gerätediagnose | Erster Abruf ungefähr nach 15 Sekunden; danach mindestens 300 Sekunden Abstand. Lokale Fälligkeitsprüfung alle 30 Sekunden, bestehende Fehlerpausen bleiben erhalten. |
| Modellkatalog | Nur durch ausdrücklich betätigte Diagnoseaktion; ein GET je Versuch, höchstens einmal pro Zuordnung und Stunde, kein Timer. Laufende optionale Diagnose und HTTP-429-Pause werden respektiert. |

Das sind Abfragetakte und keine Zusage gleich häufiger neuer Cloud-Messwerte. AlphaESS kann Werte seltener aktualisieren. Änderungen aus der App lösen keine unmittelbare HA-Befehlsrücklesung aus, sondern werden durch normales Polling erkannt.

Fehler führen zu Wartezeiten. Bei G1T deaktiviert ein fehlender Live-Endpunkt mit HTTP 404 den schnellen Weg; vorübergehendes HTTP 409 wird mit begrenzter Wartezeit erneut versucht. HTTP 429 bei Live-Abfragen führt zu längerer Pause. Abgelehnte Anmeldungen werden getrennt behandelt: Weitere automatische Loginversuche pausieren bis zur bewussten erneuten Authentifizierung. Diese Pause übersteht einen Neustart. Ein HTTP 409 allein beweist keine Kontosperre.

## Einstellungen und Rückmeldungen

Die folgenden G2T-Zuordnungen werden als Zahlenwerte übertragen. Eine geänderte App-Beschriftung allein ändert diese API-Werte nicht.

| Feld | Zuordnung |
| --- | --- |
| `chargeStrategy` | `0` Manuell, `1` Zeitgesteuert, `2` Plug and Play |
| `chargeMode` | `1` Langsam, `2` Schon/Standard, `3` Schnell, `4` Kundenspezifisch |
| `chargeCurrent` | Maximaler kundenspezifischer Strom je Phase, 6–16 A |
| `obcPhase` | OBC-Sollwahl 1 / 2 / 3; kein Messwert aktiver Phasen |
| `smartMode` | Smart-Mode-Einstellung |
| `timePeriods` | Bis zu drei G2T-Zeitrahmen |
| `houseHoldCurrent` | Installationsbezogene Hausstrom-Einstellung; 25–1000 A im aktuellen Zahlenfeld, kein pauschal empfohlener Wert |
| `allowInstallersControl` | Vom Portal angebotene Installateurfreigabe; genauer Berechtigungsumfang nicht vollständig dokumentiert |
| `gunLineSelfLockEnable` | Kabel-Selbstverriegelung an der Wallbox; keine bestätigte Fahrzeugverriegelung |

G1T erhält keine aus solchen Feldern erfundene Software-Phasenumschaltung. Einstellungen und Dashboard folgen bestätigten Feldern, nicht allein einem Modellnamen. Fehlende, boolesche, ungültige oder unbekannte Werte werden nicht zu brauchbaren Stellwerten umgedeutet.

Beim G2T-Vergleich wurden Manuell mit kundenspezifisch 6 A und Plug and Play mit
kundenspezifisch 10 A jeweils nach dem Speichern neu geladen. Die ESS-Antworten
lieferten dafür das aktuelle Paar `chargeMode`/`chargeCurrent`. Nach Rückkehr zur
Zeitsteuerung fehlten diese allgemeinen Felder wieder; `timePeriods` mit den
einzelnen Modus-/Stromwerten blieb erhalten. Fehlende allgemeine Felder bedeuten
keinen gemeldeten Nullstrom. Ein ungespeicherter Wechsel im Formular zeigte den
zuvor angezeigten Wert weiter an; das belegt keine zwei getrennten serverseitigen
Speicher. Zusätzliche Manuell-/Plug-and-Play-Stromentitäten werden daraus nicht
abgeleitet.

Das Webportal kann `chargeCurrent` in nicht kundenspezifischen Zeitfenstern beim
Speichern weglassen. Die Bridge löscht solche vorhandenen Werte nicht pauschal:
Ein Freigabe- oder Zeitwechsel bewahrt die empfangene Feldstruktur. Ein Stromwert
wird nur durch einen ausdrücklichen unterstützten Stromauftrag gesetzt.

Eine erfolgreiche Einstellungs-PATCH-Antwort ist zunächst nur die Portalannahme. **Im Portal bestätigt** erfordert einen passenden später gestarteten Konfigurationsabruf der angeforderten Werte; ältere GETs, Live-Antworten und System-Fallbacks bestätigen keine Einstellung. Nach zwei Minuten kann **Nicht bestätigt** erscheinen; eine spätere passende Antwort kann noch bestätigen. Eine positive Portalbestätigung wird im kompakten Dashboard nach fünf Minuten ausgeblendet und ist keine physische Leistungsbestätigung.

Der separate Sensor **Ladebefehl-Rückmeldung** betrifft START/STOP. START erwartet eine nach Annahme abgefragte Meldung `Charging`; STOP erwartet `ChargingStopped` oder `CharingStopped` und, wenn vorhanden, 0 W. Ein Gerätezeitstempel muss gegebenenfalls neuer als die Annahme sein. Nach 120 Sekunden ohne passende Meldung folgt **Nicht bestätigt**. Vorgangsnummern trennen verschiedene Aufrufe. Es gibt keinen ungefragten zweiten STOP.

## Energiequellen

- **Portalenergie 7 Tage** ist eine optionale, zunächst deaktivierte G2T-Diagnoseentität. Sie liest keine eigene zusätzliche Quelle, sondern wertet die bereits erfasste Wallbox-Reihe `energy DAY` aus. Sieben eindeutige Daten müssen genau den angefragten Zeitraum abdecken; ausschließlich endliche nichtnegative Zahlen und eine bis auf 0,000001 kWh passende Portal-Summe ergeben einen Messwert. Fehlende und ungültige Einträge bleiben in den Attributen unterscheidbar. Empfangszeit, Ergebnis, Zuordnung und aktueller Kalenderzeitraum werden geprüft; mehr als 360 Sekunden alte Werte sind nicht aktuell. Keine `state_class` und kein monotoner Gesamtzähler. Die Anlagenzeitzone stammt nur aus einer erfolgreichen, zum verbundenen ESS passenden Konfiguration mit gültiger IANA-Kennung; sonst dokumentierter HA-Rückfallweg. Es erfolgt kein zusätzlicher Standortabruf und keine Integration von Leistung.
- G2T: `chargingAmount` bleibt der Tageszähler. „Aktuelle Ladung“ verwendet ein vorhandenes gültiges `sessionChargingAmount` einschließlich gemeldeter Null; fehlt das Feld, dient `lastChargingAmount` weiter als verzögerter aktueller/letzter Sitzungswert. Explizites `null`, boolesche, negative und nicht endliche Werte bleiben unbekannt. Die Kennung `last_energy` bleibt erhalten.
- „Letzte Ladung“ merkt sich positive schnelle Werte während `Charging` und übernimmt sie beim Übergang in einen normalen Ruhezustand. Ein späterer `lastChargingAmount` wird nur übernommen, wenn er mindestens den gemerkten Wert erreicht und nicht dem gespeicherten Wert vor Ladebeginn entspricht. Kleinere Zwischenwerte und der Nullreset überschreiben den gespeicherten Abschluss nicht. Alte G2T-Antworten ohne schnellen Zähler behalten die bisherige Abschlusskorrektur. Die Rücklesedaten bleiben über Neustarts gespeichert; keine zusätzliche API-Abfrage, Leistungsintegration oder geschätzte Energie.
- Diese Regeln belegen keine vollständige Zuordnung über beliebige Unterbrechungen: Ohne eindeutige Sitzungskennung sind ein gleicher alter/neuer Abschluss und Abwärtskorrekturen nicht zuverlässig zuzuordnen. In solchen Fällen bleibt der beobachtete schnelle Wert erhalten. Neue aktive Ladungen beenden die bisherige Korrekturzuordnung.
- Die normale Diagnose nennt Feldverfügbarkeit und Auswahlzustand unter `session_energy`, ohne kWh-Werte zu exportieren. Die erweiterte Diagnose behält die bereinigten API-Felder und protokolliert das tatsächlich ausgewählte `value_field`.
- G1T: Fehlt der Live-Tageswert, darf die Anlagenenergiebilanz `evCharge.load` verwendet werden, wenn Wechselrichter und genau eine Wallbox eindeutig zur Anlage passen. Der Wert wird nicht auf mehrere Wallboxen aufgeteilt.
- `evCharge.load` kann Zahlen sowie Objekte mit `source`/`parsedValue` enthalten. Datum und Wert müssen zusammenpassen. Die Quelle bleibt eine Anlagenquelle, kein individueller Sitzungszähler.
- Der G1T-Ersatzwert benötigt den Anlagenverbrauch zur Plausibilitätsprüfung: Wallbox-Energie darf ihn höchstens um 0,1 kWh oder 1 % überschreiten, je nachdem, welcher Betrag größer ist. Auffällige Rohwerte bleiben in der bereinigten Diagnose erhalten.
- G1T-Sitzungswerte werden nicht geschätzt und nicht angeboten. Stark verzögerte Ladeberichte ersetzen keine Live-Zähler.

Bei einer erfolgreichen G2T-Live-Antwort mit bekanntem normalem Status können fehlende Energiefelder als Portal-Nullwerte behandelt werden. Explizites `null`, ungültige Werte, Fehlerzustände, fehlender Status, erkannte Abfragefehler und System-Fallbacks erhalten keinen pauschalen Nullersatz. Tages- und Sitzungsfeld werden unabhängig ausgewertet.

Im G2T-Abgleich vom 28.10.2026 ergaben 3,73 kWh und 0,76 kWh zweier Sitzungen zusammen 4,49 kWh Tagesenergie. Details und weitere Beobachtungen: [Energieauswertung](wallbox_energy_2026-10-28.md).

## Status und Fehler

| Gemeldeter Status | Anzeige |
| --- | --- |
| `Disconnected` | Verbindung getrennt |
| `Error` | Allgemeiner Fehler |
| `Fault` | Störung |
| `Upgrading` | Softwareaktualisierung läuft |

`Disconnected` wird nicht pauschal als RS485-Ausfall ausgelegt. Zwei unterschiedliche erfolgreiche Live-Antworten ohne Status können eine Kommunikationswarnung auslösen; System-Fallbacks und fehlgeschlagene HTTP-Aufrufe erzeugen diese Meldung nicht. Bei einer passenden neuen Statusantwort erholt sich die Anzeige.

Die Wallbox-Diagnose trennt Portalzugriff, Statusalter und gemeldete Gerätefehler. Gerätezeitstempel und Zeitpunkt der empfangenen Statusantwort sind verschiedene Angaben. Fehlernamen werden nur bei bekannten, eindeutig dokumentierten Namen erläutert; numerische Fehlercodes oder LED-Blinkzahlen erhalten keine erratene API-Bedeutung. [Kommunikationstest](wallbox_communication_2026-10-23.md).

## Diagnosedaten

Der lokale Verlauf behält bis zu 24 Stunden Daten; ZIP-Kompression: Stufe 6. Identische bereinigte Antworten werden über Antwort-IDs referenziert. Unbekannte technische Felder und Unterschiede zwischen fehlend, `null`, Null und geänderten Datentypen bleiben sichtbar. Standort-/Kontodokumente werden bei der Gerätezuordnung nicht vollständig protokolliert; stattdessen Status, Anzahl und Zuordnungsergebnisse. Bekannte sensible Inhalte werden auch beim Export älterer Aufzeichnungen entfernt, maskiert oder pseudonymisiert.

`energy_sensor` benennt Datenquelle, Feld und bei G1T das Quelldatum sowie die Abrufzeit. `site_energy_seven_days` hält Diagnosewerte und Prüfergebnisse der zusätzlichen Abfrage von sieben Kalendertagen fest. Sie ersetzt nicht die lokale Vollaufzeichnung.

`recording_context` enthält Aufzeichnungsbeginn, zufällige Laufkennung und Code-Fingerabdruck. Neue Verlaufseinträge sind diesem Abschnitt zuordenbar; ältere Einträge werden keinem Build nachträglich zugeschrieben. Zähler beziehen sich auf den jeweiligen Coordinator-Start. Ein Release-Tag wird aus dem Fingerabdruck nicht geraten.

Die Dateiübersicht und der Downloadweg stehen in der [Diagnoseanleitung](diagnose.md).

## Teststand

| Bereich | Nachweis bzw. Grenze |
| --- | --- |
| G2T-Einzelgerät | Bedienung und Energieverhalten anhand realer Portal-/Ladedaten untersucht; Sonderfälle können weiter auftreten. |
| G1T-Einzelgerät | Status, Leistung, Tagesenergie und Bearbeitung bestätigter Zeitfenster praktisch untersucht. Keine Sitzungsenergie oder Software-Phasenumschaltung zugesagt. |
| Wechselrichtertausch | G2T nach realem Tausch mit erneut bestätigten Zugangsdaten erfolgreich verbunden; vorhandene Entitäts-IDs und Verlauf laut Nutzertest erhalten. |
| Künftiger Tausch ohne erneute Anmeldung | Automatische Neuzuordnung implementiert und simuliert geprüft; entsprechender Hardwareablauf nicht zusätzlich bestätigt. |
| Mehrere Wallboxen / Wechselrichter / Anlagen | Erkennung, Trennung, Zuordnungsfehler und gemeinsame Schreibsperren simuliert geprüft; keine echte Mehrgeräte-Testinstallation verfügbar. |
| Smart-Mode-Phasenautomatik | Aktivierung geprüft; vollständige automatische Ein-/Dreiphasenfolge nicht abschließend physisch bestätigt. |
| OBC-Auswahl 2-phasig | Speichern bestätigt; bei einem Fahrzeug wurden trotzdem drei aktive Phasen extern gemessen. |
| Minutengenaue Zeitfenster | G2T-Speichern von 08:07–09:23 mit HTTP 204 und Zurücklesen bestätigt; damit nicht jede Ladeausführung garantiert. |

Die automatisierten Tests verwenden überwiegend Standardbibliothek und isolierte Produktionsmethoden. Sie ersetzen keine vollständige Home-Assistant-Laufzeit oder Hardwareprüfung. Wie sie ausgeführt werden, steht in [CONTRIBUTING.md](../CONTRIBUTING.md). Frühere Paketstände: [Entwicklungsnotizen](development/README.md).
