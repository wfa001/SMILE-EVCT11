# Changelog

## Unveröffentlicht

- Diagnoseknopf **API-Prüflauf ohne Fahrzeug** und Fortschrittssensor **API-Prüflauf**: begrenzte lesende Portalvergleiche und einzeln abgesicherte Einstellungsversuche für eine passende einzelne G2T. Jeder Schreibversuch sichert den Ausgangszustand vorher lokal und liest Ziel und Rückstellung frisch zurück. Ein zweiter Tastendruck bricht ab und prüft die Rückstellung; nach Neustart wird bei offener Sicherung ausschließlich eine Wiederherstellung versucht. Unklare Antworten, fremde Änderungen, Fahrzeuganschluss und Fehlerpausen verhindern weitere Versuche. G1T und nicht bestätigte Layouts erhalten nur Leseprüfungen. Kein Reset, Update oder Ladestart; erste reale HA-/Portalprüfung steht aus. [Ablauf und Grenzen](docs/diagnose.md#automatischer-api-prüflauf-ohne-fahrzeug).
- Optionaler G2T-Diagnosesensor **Portalenergie 7 Tage** mit datierten Tageswerten aus den bereits bestehenden Zusatzabfragen. Der Sensor ist zunächst deaktiviert, verwendet nur eine vollständige gültige Reihe samt passender Portal-Summe und besitzt keine Gesamtzähler-Statistik. Fehlende, negative, veraltete oder widersprüchliche Daten bleiben ohne Messwert; bestehende Tages-/Sitzungssensoren bleiben erhalten.
- Energie-Zusatzabfragen berücksichtigen die IANA-Zeitzone einer frisch gelesenen, eindeutig zugeordneten ESS-Konfiguration. Fehlt diese, bleibt das HA-Datum der dokumentierte Rückfallweg. Kalenderdaten werden nicht als feste 24-Stunden-Intervalle behandelt.
- Neue Diagnoseaktion **Modellkompatibilität diagnostisch prüfen**: ein ausdrücklich ausgelöster, begrenzter GET nach der in APK 7.4.14 belegten Modellkatalog-Aufrufkette. Kein automatischer Timer-Aufruf, höchstens ein Versuch pro Zuordnung und Stunde; gemeinsame HTTP-429-Pause, Abbruch beim Entladen und Datenschutz. Die Antwort steht zur Auswertung in der erweiterten ZIP, ändert aber keine Zuordnung oder Steuerfreigabe.
- APK-Befunde für 7.4.14, unveränderte 40 Code-/Namenspaare und der Herstellerhinweis zur Wiederaufnahme nach einem Stopp im Zeitmodus dokumentiert. Zusätzliche Start-/Stoppzustände bleiben bis zum Fahrzeugtest gesperrt.

- Hintergrunddiagnose: Der separate Startabruf nach etwa 15 Sekunden kann den nächsten Fünf-Minuten-Termin nicht mehr um einen ganzen Takt verzögern. Ein lokaler Prüftimer kontrolliert alle 30 Sekunden die Fälligkeit; tatsächliche Zusatzabfragen bleiben frühestens alle 300 Sekunden erlaubt. Bestehende Fehlerpausen, insbesondere bei HTTP 429, bleiben erhalten.

- G2T-Einstellungs- und Zeitfenster-PATCHes senden bei einer einzelnen eindeutig zugeordneten `SMILE-G3-EVCT11/S` nur noch den vom Portal belegten Bereich `evCharger`. Das vollständige frisch gelesene Wallbox-Objekt einschließlich unbekannter Felder bleibt erhalten; Wechselrichter-, Batterie- und WLAN-Bereiche werden nicht mitgesendet. Für G1T, mehrere Wallboxen und unbekannte Layouts bleibt der bisherige Schreibumfang erhalten. Keine automatische Wiederholung mit einer größeren Nutzlast.
- Erweiterte Diagnose protokolliert den ausgewählten G2T-Schreibumfang als `settings_write_scope`, getrennt von HTTP-Annahme und Rücklesebestätigung. Vorhandene Stromwerte in nicht kundenspezifischen Fenstern werden nicht pauschal gelöscht und fehlende Werte beim reinen Aktivieren/Deaktivieren nicht ergänzt.

- Ladeberichtsdiagnose nennt den letzten Abrufversuch, das Ergebnis und das Alter des gespeicherten Berichtsstands. Cache-Treffer erscheinen nicht als frische Portalantworten; Fehler und unerwartete Antwortstrukturen bleiben von gültigen leeren Listen unterscheidbar. Keine zusätzlichen Abfragen oder geänderten Energiequellen.
- G2T-Energietests ergänzen den lokalen Jahreswechsel mit fehlenden Energiefeldern, schnellem Sitzungsreset und verspätetem Endwert. Nachträglich erschienene Berichte überschreiben keine Live-Zähler. Berichtsdauer und tatsächliche Energieaufnahme werden in der Anleitung getrennt erklärt.

- Kritischer Hotfix für 0.6.1.5: Die Wechselrichter-Diagnose überschreibt nicht mehr den internen Entitätskontext von Home Assistant. Verhindert `AttributeError` bei Zustandsupdates und WebSocket-Übertragung, der das Laden von Browser und Companion App blockieren konnte. Entitätskennung, Diagnoseinhalt und Steuerfunktionen bleiben unverändert.

- Neue Informationssensoren „Name im AlphaESS-Portal“, „Einstellungsrückmeldung“ und „Zeitfensterprüfung“ im Dashboard. Portalnamensänderungen aktualisieren nur Metadaten; HA-Gerätenamen und Identitäten bleiben erhalten und die Integration wird dafür nicht neu geladen.
- Einstellungsaufträge zeigen auf Wunsch Soll-/Istwerte und das Rückleseergebnis je Feld, einschließlich Teilübernahmen. Der Gesamtauftrag wird weiterhin erst nach vollständiger passender Portal-Rücklesung bestätigt.
- Zeitfensterprüfung weist auf aktive Überschneidungen, G2T-Zeitsteuerung ohne Freigabe und unvollständige Strukturen hin, ohne Zeiten oder Schreibfreigaben zu verändern.
- Erweiterte Diagnose ergänzt begrenzte Vergleichsaufnahmen für Energie-Kandidaten, Statuszeitstempel, Zeitfensterstrukturen, App-/Bridge-Bedienregeln und geplante Live-Wiederholungen. Offene Legacy-, Umbenennungs- und Firmwaretests werden ausdrücklich als ungeprüft gekennzeichnet; keine neuen API-Probes oder Steuerfunktionen.

- Gemeinsame APK-Gerätecodetabelle mit 40 belegten Code-/Namenspaaren eingebunden. Passende Paare aus der Anlagen-Fehlerliste werden modellübergreifend erklärt; Originalwerte und Herkunft bleiben sichtbar. Die beiden zusätzlichen Portalpaare `100004` und `200018` bleiben separat gekennzeichnet.
- Erweiterte Diagnose ergänzt die Einordnung auch für zugeordnete Wallbox-Meldungen. Rein numerische G1T-/G2T-Livecodes bekommen nur einen ausdrücklich unbestätigten APK-Hinweis; Lade- und Fehlerstatus bleiben unverändert. Allgemeine API-/Geschäftsfehler werden getrennt behandelt.

- Eigene Wechselrichter-Diagnose je Wallbox mit letzter Portalabfrage, unveränderten Codes und getrennt gekennzeichneten früheren Meldungen; Wallbox-Status bleibt unabhängig. Sechs am SMILE-S6-HV bestätigte Code-/Titelpaare erhalten eine kurze Erläuterung.
- Erweiterte Diagnose bewahrt bis zu 32 Fehlerereignisse je eindeutig zugeordneter Anlage für bis zu 24 Stunden im laufenden Aufzeichnungsabschnitt. Leere Listen, fehlgeschlagene Abfragen und veraltete Beobachtungen werden getrennt behandelt.
- Fehlerdetails werden mit weiterhin höchstens drei GETs je Fünf-Minuten-Abfrage fair verteilt; auch kurzzeitig sichtbare Meldungen bleiben vorgemerkt. Spätere Detailantworten gelten als eigene Beobachtung.
- Datenschutz: Eine im Feld `installAddress` empfangene Adresse wird auch aus begleitenden Fehlertexten entfernt bzw. pseudonymisiert, einschließlich gespeicherter Fehlerhistorie.

- G2T: „Aktuelle Ladung“ nutzt den schnellen API-Zähler `sessionChargingAmount`, wenn geliefert, und folgt dessen Nullwert nach Stopp. Bestehende Entitätskennung bleibt erhalten; ältere Antworten nutzen weiterhin den verzögerten Sitzungswert.
- G2T: „Letzte Ladung“ erhält den letzten positiven schnellen Wert beim Stopp und schützt ihn vor niedrigeren verzögerten Zwischenständen; Wiederherstellung und spätere Abschlusswerte berücksichtigt.
- Diagnose nennt die ausgewählte Sitzungsquelle und unterscheidet fehlende, ungültige und Nullwerte; G1T erhält weiterhin keine Sitzungsentitäten.

- Aktuelle G2T-Screenshots auf den Einstiegsseiten und in einer Bilderübersicht ergänzt, einschließlich Einstellungen, Sensoren, Konfiguration und Diagnose. Verlauf und Zeitfenster ohne verdeckende Headerleiste; ausschließlich Aufnahmen ohne sichtbare Seriennummern.
- Storion4you als zentralen Supportweg mit privater Diagnoseübergabe dokumentiert; Release-, Lizenz- und Code-Test-Badges auf den Einstiegsseiten ergänzt.
- README als kurze Projekt- und Einstiegshilfe neu aufgebaut; deutsche Benutzeranleitungen und englischen Schnellstart ergänzt.
- Installation, Dashboard-Bedienung, Fehlerbehebung, Datenschutz und technische Details getrennt dokumentiert. Frühere Dashboard-Paketnotizen unter `docs/development/` eingeordnet.
- Überholte Beta-/Berichtssensorhinweise und die frühere G1T-Standardintervallangabe in der Benutzeranleitung korrigiert.
- Issue-/PR-Vorlagen und Beitragsleitfaden ergänzt. Keine Änderung an Integration, Entitäten oder Ladelogik.

## 0.6.1.3 (Vorabversion)

- Konto-Erkennung aller eindeutig zugeordneten Wallboxen, Anlagen und Wechselrichter. E-Mail/Benutzername und Passwort genügen; manuelle Seriennummern-Zuordnung bleibt optional.
- Dieselbe Wallbox nach Wechselrichtertausch neu zuordnen und bestehende Geräte-/Entitätskennungen erhalten.
- Geräteerkennung beim Start und ungefähr alle fünf Minuten. Fehlende Geräte bleiben erhalten; fehlerhafte Inventarabfragen ersetzen keine bestehenden Zuordnungen.
- Status und Rückmeldungen je Wallbox getrennt; gemeinsame Schreibsperren je Wechselrichter schützen Einstellungen.
- Dashboard und pseudonymisierte Diagnose berücksichtigen die Wallboxen des Konto-Eintrags. Die G1T-Energie-Schutzregeln bleiben bestehen.

## 0.6.1.2 (Vorabversion)

- G1T setzt schnelle Statusabfragen nach vorübergehendem HTTP 409 mit begrenzter Wartezeit fort; nur ein tatsächlich fehlender Endpunkt (404) deaktiviert sie.
- Erweiterte Diagnose zeichnet vollständige bereinigte Tages-/Wochenenergieantworten einschließlich unbekannter Betriebsfelder auf; private Anlagen-URLs bleiben ausgespart.
- Diagnose nennt die verwendete Energiequelle, Quelldatum und Abrufzeit und unterscheidet fehlende Tagesberichte von berichteter Nullenergie und ungültigen Werten.
- Polling-Takt, laufende Abfrage und Wartezeit werden getrennt ausgewiesen. Gerätezeitstempelalter und HTTP-Antwortalter stehen separat zur Verfügung, ohne neue Warnschwellen.
- Aufzeichnungsabschnitte und neue Verlaufseinträge erhalten Laufkennung und Code-Fingerabdruck. Zähler werden als Werte seit Coordinator-Start gekennzeichnet.
- Installationsdatumsfelder werden auch aus alten Aufzeichnungen beim Export entfernt. G1T erhält keine Software-Phasenumschaltung.

## 0.6.1.1 (Vorabversion)

- Neuer Sensor „Ladebefehl-Rückmeldung“ für G1T und G2T mit Vorgangsnummer, Befehl, Zeitpunkten und Fehlergrund. Start/Stopp unterscheidet Portalannahme und eine anschließend beobachtete Ausführung. Nach 120 Sekunden ohne passende Rückmeldung wird „Nicht bestätigt“ angezeigt. Der Sensor bleibt bei Verbindungsproblemen auslesbar.
- Rücklesung während einer ausstehenden Bestätigung, Anzeige im Dashboard und Aufzeichnung im erweiterten Diagnoseverlauf.

## 0.6.1

- Eigenes Dashboard mit automatischer Entitätszuordnung, optionaler Seitenleistenanzeige und Vorlagenexport für eigene Dashboards.
- Profilabhängige Bedienung für G1T und G2T, kurze Erklärungen zu Ladeeinstellungen sowie ein Verlauf für Ladeleistung, Status und Zeitfenster.
- G1T übernimmt „Heute geladen“ bei fehlendem Live-Tageszähler aus der Portal-Energiebilanz. Voraussetzung ist eine eindeutig zugeordnete Anlage mit genau einer Wallbox. Tageswerte werden auf Plausibilität geprüft. Die beiden Sitzungsentitäten werden bei G1T entfernt, da das Portal dafür keine Werte liefert.
- G2T speichert „Letzte Ladung“ lokal und übernimmt verspätete Korrekturen nach Ladeende. Der gespeicherte Wert übersteht Tageswechsel und Neustarts.
- Verständlichere Rückmeldungen bei Start/Stopp und getrennte Anzeigen für Portal-Verbindung, fehlenden Wallbox-Status und gemeldete Störungen. Eine Kommunikationswarnung bei fehlendem Status erscheint nach zwei aufeinanderfolgenden Live-Antworten.
- Lokal gespeicherter API-Diagnoseverlauf für bis zu 24 Stunden, abschaltbar in den Optionen. ZIP-Download mit Fortschrittsanzeige, Datum und Uhrzeit im Dateinamen sowie einer Übersicht der letzten Portalantworten und Fehler.
- Bekannte persönliche Angaben und Zugangsdaten werden im Diagnoseexport entfernt, maskiert oder pseudonymisiert. Das gilt auch für ältere Aufzeichnungen und die Installations-ID. Betriebszeiten und Energiewerte bleiben für die Fehlersuche enthalten.
- Das Integrationsmanifest trägt die Version 0.6.1, sodass Home Assistant und zukünftige Diagnoseexporte den installierten Stand ausweisen.

Nach der Installation Home Assistant neu starten.


### G1T-/G2T-Sitzungsenergie bei fehlendem Nullwert

- Ergänzt den bereits für die Tagesenergie vorhandenen geschützten Nullwert-Ersatz auch für `lastChargingAmount`. Fehlende Sitzungswerte werden bei erfolgreicher G1T-/G2T-Live-Antwort mit normalem Status als 0 kWh angezeigt, etwa nach Tageswechsel oder zu Sitzungsbeginn.
- Behält gemeldete Sitzungswerte nach dem Abstecken bei. Explizites `null`, ungültige Werte, Fehlerstatus, fehlender Status, erkannte Lesefehler und System-Fallbacks erhalten keinen Nullersatz; die gleiche Regel ist für G1T aktiviert, dessen Tageswechsel noch praktisch zu bestätigen ist.
- Benennt „Aktueller / letzter Ladeabschnitt“ in „Aktuelle / letzte Ladesitzung“ um. Unique-ID und Datenquelle bleiben unverändert. Der Hinweis erläutert, dass der Portalwert auch nach Tageswechsel zurückgesetzt werden kann.
- Dokumentiert den G2T-Abgleich zweier Ladesitzungen vom 28.10.2026 und ergänzt Regressionstests für unabhängige Zähler und die Nullwert-Schutzbedingungen.

### Gemeinsames Integrationssymbol und englisches Projektlogo

- Ersetzt das feste G2T-Produktfoto als Integrationssymbol durch das gemeinsame Ladestecker-Symbol mit „for AlphaESS“. Das allgemeine Symbol steht damit für G1T und G2T.
- Ergänzt ein breites englisches Projektlogo, eine Variante für dunkle Hintergründe und hochauflösende PNGs mit transparentem Hintergrund. Die README zeigt je nach Farbschema die passende Variante.
- Behält die getrennten G1T-/G2T-Produktfotos beim Diagnose-Sensor Portal-Profil bei. Eine Symbolalternative ohne Schrift liegt unter docs/assets/charging-plug.png bereit.

### G1T-Ladestrom als ganzzahliger Dezimalwert

- Akzeptiert den vorhandenen Portalwert `chargeCurrent` auch als ganzzahlige Dezimalzahl, etwa `14.0`. Die bisherige reine `int`-Prüfung blockierte solche Werte vor dem Schreibaufruf.
- Behält den Bereich 6–16 A und die Ablehnung von booleschen Werten, Zeichenketten, fehlenden Werten, Bruchteilen und nicht endlichen Zahlen bei. Modus- und START-/STOP-Prüfungen bleiben unverändert.
- Ergänzt drei Regressionstests mit Grenzwert-/Datentypfällen und Prüfung, dass ungültige Werte keinen PATCH auslösen; 22 G1T-Kompatibilitäts- und Schreibtransaktionstests erfolgreich.
- Lokal nach Core-Neustart geprüft: geänderte Sollwerte 13 A und 9 A wurden fehlerfrei gesetzt und vom Portal zurückgemeldet. Eine entsprechende physische Ladeleistungsänderung ist damit noch nicht bestätigt.

### Geräteseite und korrekte Modellangabe

- Ordnet Ladeeinstellung, Lademodus, kundenspezifischen Ladestrom, OBC-Phasenwahl und Smart Mode der täglichen Steuerung zu. Zeitfenster und seltene Einstellungen bleiben in Konfiguration; Diagnose und Messwerte behalten ihre Bereiche.
- Verwendet das tatsächlich vom Portal gemeldete Modell statt der festen Angabe SMILE-EVCT11. Software- und Hardwareversion ergänzen die Geräteinformationen, sofern vorhanden; ohne Modellangabe wird neutral AlphaESS Wallbox verwendet.
- Keine Nummern oder Änderungen an Geräte-/Entity-Unique-IDs. Innerhalb der Standardbereiche bleibt die HA-Sortierung alphabetisch. Vier zusätzliche Tests für G1T-/G2T-Metadaten, fehlende Angaben und stabile Identität.

### „Heute geladen“ ohne Energiefeld nach Tageswechsel

- Ergänzt wie im G2T-Portal 0 kWh, wenn eine erfolgreiche Live-Antwort einen normalen Status enthält, aber `chargingAmount` auslässt. Nach Mitternacht ohne neue Ladung am 24.10.2026 beobachtet.
- Keine Nullergänzung bei Kommunikations-/Lesefehlern, Fehlerzuständen, System-Fallbacks, explizitem `null`, ungültigen Werten oder unbestätigtem G1T-Schema. „Aktueller / letzter Ladeabschnitt“ bleibt getrennt.
- Sechs zusätzliche Regressionstests; insgesamt 106 Tests. Mehrere Ladevorgänge am selben Tag und der genaue Resetzeitpunkt bleiben offen.

### Wallbox-Kommunikation und Fehlerstatus

- Zeigt bei G1T und G2T entsprechend der gemeinsamen Portal-Logik eine Kommunikationsmeldung an, wenn eine erfolgreich empfangene `real-status`-Antwort kein befülltes `status`-Feld enthält. Cloud-Zugriffsfehler bleiben davon getrennt.
- Verarbeitet G1T-/G2T-Antworten mit ausschließlich Energiezählern/Verriegelung weiter und setzt das Live-Polling fort. Wiederverbindungen werden automatisch erkannt; nicht mehr gemeldete Leistungswerte bleiben unbekannt.
- Ergänzt verständliche Statusnamen für `Disconnected`, `Error`, `Fault` und `Upgrading`. Diese Zustände bestätigen kein angeschlossenes Fahrzeug.
- Dokumentiert den RS485-Versuch und die Grenzen der Fehlererkennung. Keine erfundenen Detailfehlercodes oder zusätzlichen API-Aufrufe. 17 neue Regressionstests, insgesamt 100 Tests erfolgreich. Der G1T-Praxistest steht aus; HTTP 404/409 des G1T-Live-Endpunkts behalten den bisherigen Fallback.

### Anmeldung nach Passwortwechsel

- Stoppt automatische Anmeldeversuche bei abgelehnten Zugangsdaten und bei HTTP 409/429 während der Anmeldung. Die Pause bleibt nach Neuladen und Neustart erhalten.
- Ergänzt die erneute Authentifizierung in Home Assistant: Zugangsdaten nach Ablauf einer etwaigen AlphaESS-Sperre aktualisieren, ohne die Integration oder ihre Entitäten zu löschen.
- Serialisiert parallele Sitzungsanfragen, damit wartende Abfragen nach einer Ablehnung nicht erneut dasselbe Passwort senden. Normale Verbindungsfehler und G1T-Live-Status-Konflikte bleiben getrennt behandelt.
- Ergänzt Regressionstests ohne Cloud-Zugriff. Keine neue Versionsnummer oder Veröffentlichung.
- Aktualisiert bestehende Testobjekte für Diagnosefelder, Zeitstempel und das bestätigte G1T-Schema mit zwei Zeitfenstern. Die vollständige Testsammlung enthält nun 83 erfolgreiche Tests; nicht unterstützte dritte G1T-Zeitfenster bleiben gegen Lesen und Schreiben abgesichert.

## 0.5.92 – Beta

### Wallbox-Steuerung

- Erlaubt STOP im Zustand `WaitingForChargingPile` sowohl über den Stopp-Button als auch über die API. Der Anlagenbetreiber konnte in diesem Zustand über die AlphaESS-App bereits durch Stopp und anschließenden Start die Ladung beginnen.
- Bestehende START-Freigaben, die G2T-Bedingung Ladeeinstellung Manuell und die Live-Statusprüfung bleiben erhalten. Kein automatischer Stopp-/Startablauf ergänzt.
- Die lokale Änderung wurde gespeichert und zurückgelesen; die HA-Konfigurationsprüfung war erfolgreich. Der Funktionstest über die angepasste Bridge steht noch aus.

## 0.5.91 – Beta

### API-Diagnose und Grafiken

- Ergänzt einen Diagnose-Sensor für den Verbindungsstatus zur AlphaESS-Portal-API und verbessert die Fehlerdiagnose für G1T und G2T.
- Über eine Schaltfläche lässt sich vorübergehend eine einmalige erweiterte Diagnoseausgabe bereits zwischengespeicherter API-Daten freigeben. Dafür erfolgen keine zusätzlichen API-Abfragen oder Änderungen an Wallbox-Einstellungen.
- Vertrauliche Daten werden nach bestem Bemühen gefiltert; Diagnoseberichte vor einer Weitergabe prüfen.
- G1T- und G2T-Wallboxbilder sowie das Integrationssymbol durch transparente Grafiken ersetzt.

## 0.5.9 – Beta

### G1T-Zeitfenster

- Die beiden vom Portal gemeldeten G1T-Zeitfenster lassen sich in Home Assistant aktivieren und mit Start- und Endzeit bearbeiten.
- Das Portal liefert für G1T keine Lademodi oder Stromwerte pro Zeitfenster. Dafür werden daher keine Bedienelemente angeboten und beim Speichern keine zusätzlichen API-Felder angelegt.
- Der lokale Praxistest bestätigte, dass eine über Home Assistant geänderte Zeit im AlphaESS-Portal gespeichert wird. Die tatsächliche Ladeausführung nach Zeitplan wurde nicht geprüft.
- Der G2T-Pfad bleibt erhalten.

## 0.5.72b – Beta

### G2T-Zeitfenster mit Minutengenauigkeit

- G2T-Zeitfenster können jetzt minutengenau im Format `HH:MM` (00:00–23:59) über die Portal-API geändert werden. Die Werte werden nicht mehr auf Viertelstunden gerundet.
- Praxistest vom 10.10.2026: PATCH von 08:07 bis 09:23 lieferte HTTP 204. AlphaESS-App und Home Assistant zeigten anschließend die gespeicherten Zeiten korrekt an. Der Test erfolgte ohne Fahrzeug; die tatsächliche Ladeausführung zu diesen Zeiten wurde nicht geprüft.
- Time-Entitäten und Validierung unterstützen die Minuteneingabe.
- Bereits in der AlphaESS-App gespeicherte G2T-Minutenwerte werden in Home Assistant ohne Rundung angezeigt. Die zuvor am 15-Minuten-Raster orientierte Schreibbegrenzung wurde mit dem erfolgreichen API-Test aufgehoben.
- Ein Hinweis zu überlappenden Zeitfenstern wurde ergänzt. Prioritäten, Ladeprogramme und die native PV-/Smart-Mode-Regelung wurden nicht geändert.

### Rückmeldungen und Anzeige

- Die Anzeige der gewählten Ladeeinstellung und der Zeitfenster, die laut Portal-Modus ausgewählt sind, wurde klargestellt. Gespeicherte Zeiträume bleiben dabei unangetastet.
- Der benutzerdefinierte Ladestrom wird ausdrücklich als Portal-Sollwert bezeichnet, nicht als physisch bestätigter Istwert.
- Deaktivierte, ausgewählte und lediglich gespeicherte Timer werden anhand der Portal-Flags unterschieden. Fehlen Aktivierungsflags, wird ihr Status als unbekannt ausgewiesen.

### Schnellere G2T-Livewerte

- Für G2T wird der schreibgeschützte Portal-Endpunkt für Live-Status ungefähr alle 5 Sekunden abgefragt. Der normale Abruf von Konfiguration und Ladebericht bleibt davon getrennt und unverändert.
- Eine gemeinsam genutzte Kurzzeit-Cache verhindert überlappende doppelte Live-Abfragen.
- Bei Fehlern wird die Abfrage verzögert; nach HTTP 429 und Authentifizierungsfehlern beträgt die Wartezeit 120 Sekunden.
- G1T, bestehende Bedienelemente und der native AlphaESS PV Smart Mode bleiben unbeeinflusst.
- Mock-basierte Regressionstests wurden ergänzt. Ein vollständiger Praxistest in Home Assistant sowie die Maintainer-Prüfung stehen noch aus.

### Tests

- Automatisierte Regressionstests für Timer-Hinweise, minutengenaue Zeitvalidierung und Live-Abfrage ergänzt.

## 0.5.7

- Ersetzt die Auswahl des Abfrageintervalls durch ein Zahlenfeld (30–300 Sekunden in 30-Sekunden-Schritten); die G1T-/G2T-Standardwerte bleiben 120 beziehungsweise 30 Sekunden.

## 0.5.6

- Behebt einen Fehler im Optionsfluss: Das ungültige Auswahlmodus-Enum `RADIO` wird durch `LIST` ersetzt.

## 0.5.5

- Stellt die Integration in die Standardstruktur `custom_components/alphaess_portal_bridge/` um.
- Ergänzt HACS- und Home-Assistant-Metadaten im Manifest.
- Richtet die Profilbild-Pfade an den kleingeschriebenen Dateinamen aus.

## 0.5.4

- Zeigt beim Portal-Profil-Sensor das passende G1T- oder G2T-Bild.
- Ergänzt englische Übersetzungen für Einrichtungs- und Optionsdialoge sowie den Profil-Sensor.

## 0.5.3

- Setzt das Standardintervall abhängig vom Portal-Profil: G1T 120 Sekunden, G2T 30 Sekunden.
- Zeigt das gespeicherte Intervall im Optionsdialog mit einer Radio-Auswahl zuverlässig an.

## 0.5.2

- Entwicklungsstand 0.5.2 als öffentliche Beta paketiert.
- START/STOP bei G2T auf Ladeeinstellung **Manuell** begrenzt – UI und API-Schutz.
- `WaitingForChargingPile` als **„Warten auf Antwort des E-Autos“** übersetzt.
- Smart-Mode-Schutz für Zeitsteuerung, OBC-Phasenwahl und Lademodus ergänzt.
- OBC-Auswahl 1/2/3 beibehalten; 2-phasig ausdrücklich als Sollwahl dokumentiert.
- `chargingAmount` als **„In dieser Sitzung geladen“** und `lastChargingAmount` als **„Letzter Ladeabschnitt“** getrennt geführt.
- Separater Sensor **„Heute laut Ladebericht“**.
- Unnötige `null`-Attribute im Status reduziert.
- Installateursteuerung und Kabel-Selbstverriegelung schreibbar.
- Öffentliche Beta-Dokumentation und bekannte Einschränkungen ergänzt.

### Ältere Entwicklungsstände

#### 0.5.11

- Installateursteuerung und Kabel-Selbstverriegelung als schreibbare Schalter ergänzt und praktisch bestätigt.

#### 0.5.9

- G2T-Schutz- und Validierungsfehler vereinheitlicht und auf Deutsch ausgegeben.

#### 0.5.8

- Zeitrahmen auf das 15-Minuten-Raster des AlphaESS-Portals begrenzt.

#### 0.5.7

- Hardware-Phasen als 1/2/3 dargestellt.
- Nicht unterstützte Power-Share-Diagnosewerte ausgeblendet.

#### 0.5.4–0.5.6

- Hausstrom-Einstellung schreibbar gemacht.
- G2T-Konfiguration weiter vervollständigt.

#### 0.5.1–0.5.3

- Grundlegende G2T-Erkennung sowie Status-, Lade-, OBC-, Zeitrahmen- und Energieentitäten aufgebaut.
