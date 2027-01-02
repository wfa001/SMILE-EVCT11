# App-Befunde und nächste G1T-/G2T-Diagnose

**Neuer Vergleich mit Android 7.4.14:** Die [Nachanalyse](APP_7_4_14_FINDINGS.md)
belegt den aktuellen Modellkatalog-GET samt Parametern und Antwortmodell,
bestätigt den unveränderten Codekatalog und ergänzt den Stopp-Hinweis im Zeitmodus.
Die gezielte Modellprüfung ist eine ausdrückliche Diagnoseaktion; sie verändert
keine Gerätezuordnung oder Steuerfreigabe.

Untersuchungsstand: 25. Dezember 2026. Untersucht wurde die bereitgestellte
AlphaESS-App 7.4.6 für ARM64. Die Aussagen unten stammen aus rekonstruierten
Aufrufketten, nicht nur aus gefundenen Zeichenketten. Eine Funktion in der App
beweist weder eine Berechtigung dieses Kontos noch ihre Wirkung an einer
bestimmten Wallbox. Es wurden keine Neustart-, Entsperr- oder Löschbefehle an
Hardware gesendet.

Referenz der untersuchten XAPK: SHA-256
`754a75cd3c943f3dd2cc20e6cdf91ed64795f46c060b61a72244070944cd5eb4`.
Adressen beziehen sich auf die Dart-AOT-Funktionen in `libapp.so` dieser Version.
Die folgenden Pfade sind Vorlagen ohne echte Gerätekennungen.

**Ergänzung:** Die nachgeladenen Weboberflächen liefern weitere belegte
Wallbox-Ressourcen, den G1T-Hinweis zur ESS-Steuerungsfreigabe und einen allgemeinen
Firmware-Dienst. Sie sind separat in [H5_WALLBOX_FINDINGS.md](H5_WALLBOX_FINDINGS.md)
dokumentiert. Dort ist auch die Kennung der Wallbox-Umbenennen-Aufrufkette geklärt.

**Ergänzung zur Fehlercodetabelle:** Die wiedergefundene Aufrufanalyse enthält
40 gemeinsame Gerätecode-/Namenspaare der App. Ihre quellengebundene Verwendung,
Abgrenzung zum API-Wörterbuch und die vollständige Herkunft sind unter
[Gemeinsame APK-Gerätetabelle](INVERTER_FAULT_CONTEXT.md#gemeinsame-apk-ger%C3%A4tetabelle)
und in [APP_DEVICE_CODES.json](APP_DEVICE_CODES.json) dokumentiert.

**Produktive Informationsfunktionen und offene Tests:** Portalname als eigener
Informationssensor, Einstellungsrückmeldung mit Feldvergleichen und eine reine
Zeitfensterprüfung sind in der [Bedienungsanleitung](../bedienung.md) beschrieben.
Cloud-Namensänderung, zusätzliche Start-/Stoppzustände, Firmwareziele und
Schreibzugriffe auf unvollständige Zeitfenster bleiben ungeprüft und unverändert
gesperrt. Die [erweiterte Diagnose](../diagnose.md#vorbereitung-offener-funktionstests)
hält dafür begrenzte Beobachtungen vorhandener Antworten fest, einschließlich
Energiekandidaten und Abfrage-/Live-Wiederholungsmetadaten. Sie führt keine alten
App-Anmeldungen, unbekannten Aufrufe oder Firmware-Scans aus.

## Zusätzliche Einstellungen und Befehle

| Befund | Beleg / genaue Abgrenzung | Umsetzung in der Bridge |
| --- | --- | --- |
| Neustart im neuen Fehlerdialog | `RealTimeFailureBloc._onReconnectDevice` (`0x2409ee4`) ruft `SettingsApi.submitEvent` (`0x23ebc44`) auf: `POST /internal/v1/ess/{sysSn}/events`, `type: RESTART`. Das Ziel ist der ESS-Pfad. | Kein Wallbox-Reset-Button. Ein Neustart des Wechselrichters darf nicht als Wallbox-Reset angeboten werden. |
| Älterer Neustart und Entsperrung | `FunctionApi.rebootSystem` (`0x225879c`) verwendet `/iterate/backflow/reboot` mit `sysSn`; `_restartOrUnlock` ruft alternativ `unlockSystem` auf. `clearSystemLockOld` (`0x2245d8c`) verwendet `/iterate/sysSet/clearSystemLock` mit `id`. | Nur dokumentiert. Gerätebereich, Berechtigung und tatsächliche Wirkung sind nicht für unsere Wallboxen belegt. |
| Weitere Neustartziele | `CommandBloc._onSubmit` verwendet `RestartInverter`, `RestartEMS`, `RestartBattery`; `FunctionApi.sendCommandOld` (`0x21fbffc`) verwendet `/stable/remoteControl/addRemoteControl` mit `sysSn` und `remoteControlCode`. | Keine automatischen Wiederherstellungsversuche über diese Befehle. Es sind Anlagenbefehle. |
| Nachgeladene Befehlsverwaltung | `command-management-B2eSsCo5.js` verwendet `POST /support-hub/remote-controls`, ebenfalls mit `sysSn` und `remoteControlCode`. Die Oberfläche wählt ausschließlich `RestartInverter`, `RestartEMS` oder `RestartBattery`. | Zusätzlicher belegter Befehlsweg, aber kein belegter Wallbox-Neustart. Kein Soft-/Hard-Parameter in dieser Aufrufkette. |
| Wallbox aus der Zuordnung lösen | `EvChargerApi.unBindCharger` (`0x1fa2520`): `PUT /internal/v1/ev-charger/{Kennung}/un-bind`. | Nicht als Reset verwenden und nicht aufrufen. Entbinden ist keine nachgewiesene Reparatur oder Rücksetzung. |
| WLAN-Passwort zurücksetzen | `WifiConnect.resetDefaultPassword` führt in die WLAN-/Bluetooth-Einrichtung. | Kein Beleg für einen Wallbox-Werksreset über die Portal-API. |
| Gerätename im Portal ändern | `SiteApi.updateSiteDeviceBasicInfo` (`0x1fa0ce4`): `PUT /internal/v1/device/{Kennung}/basic-info`, JSON `nickName` und `platform`; Aufruf durch `DeviceManagerBloc._onRenameDevice` (`0x1f9f93c`). Die nachgeladene Wallbox-Seite belegt ergänzend die Wallbox-SN als Kennung. | Die Bridge bietet den Auftrag mit Zuordnungsprüfung und frischer Rücklesung an. Der reale Schreib-/Rücklesetest für G1T/G2T steht aus. Bestehende HA-Namen und Entity-IDs werden nicht geändert; Diagnosewerte werden bereinigt. |
| Lastverteilung / versteckte Bearbeitungsrechte | In einem vorliegenden G2T-Mitschnitt stehen `powerShare.availability: HIDDEN_NOT_SUPPORTED`, `canEditEnabled: false`, `canEditTotalPowerLimited: true`, `adaptedPileCount: 1`; `g2T.powerShareRole: STANDALONE`. | Alle erhaltenen Felder bleiben in den bereinigten Antworten. Eine einzelne positive Teilberechtigung aktiviert keine Lastverteilungssteuerung. |
| Ältere Fähigkeitsflags | `EnhancedChargingPileSettingModel.fromJson` (`0x21efb40`, siehe Hinweise unten) verarbeitet u. a. `enableCurrentSet`, `enableObcSet`, `chargingpileControlOpen`, `threeUnbalanceEn`, `enableParallelVersion`, `evcpLimit`, `evcpParallelEn`, `evcpParallelSn`. Nachgewiesen ist das Einlesen dieser Schlüssel; eine bedienbare, versteckte Funktion folgt daraus nicht. | Neue oder geänderte Felder und empfangene Fähigkeitswerte werden protokolliert. Keine Zuordnung unbestätigter Felder auf Schreibbefehle. Insbesondere keine Software-Phasenumschaltung bei G1T. |
| Unterschiedliche Vorgaben für Manuell / Einstecken | `NewPileData.fromJson` liest `chargingmodeManual`, `chargingmodePlug`, `maxCurrentManual`, `maxCurrentPlug`; `OldPileData` liest `chargingmode`, `maxCurrent` und zwei Zeitfenster. | Als Schemaunterschied dokumentiert. Keine Gleichsetzung mit den Feldern der aktuellen REST-Konfiguration ohne korrespondierende Antworten. |

Für die älteren Modellfelder sind die einzelnen Schlüssel-Lesezugriffe der
belastbare Beleg, beispielsweise `enableCurrentSet` bei `0x21efce8`,
`enableObcSet` bei `0x21efd8c`, `threeUnbalanceEn` bei `0x21f0050` und
`evcpLimit` bei `0x21f0194`. Modellfelder allein beweisen keine wirksame Steuerung.

**Ergebnis zur Reset-Frage:** In den untersuchten Aufrufketten ist kein eindeutig
zu G1T/G2T gehörender Wallbox-Werksreset oder sicherer Wallbox-Neustart über die
von der Bridge verwendete Portal-API belegt. Die Suchtreffer betreffen überwiegend
das ESS, Kontopasswörter, WLAN-Einrichtung oder das Entfernen der Gerätezuordnung.

## Fahrzeug-Wakeup: erneute Prüfung am 26. Dezember 2026

Neun lokal vorliegende Diagnose-ZIPs einschließlich des Mitschnitts vom
20. Dezember wurden erneut nach Wakeup-, CP-/Pilot-, Reset- und verwandten
Feldern sowie Befehlswerten durchsucht. Die 338.020 JSONL-Einträge enthalten
auch wiederholte Beobachtungen; sie sind keine ebenso große Zahl unabhängiger
Gerätetests. Darin ist kein eigenständiger Fahrzeug-Wakeup-Befehl belegt.

Auch die nativen Wallbox-Seiten/-Modelle und die untersuchten H5-Wallbox-Module
liefern keinen nachvollzogenen CP-Unterbrechungs- oder Replug-Aufruf. Die H5-
Steuerung verwendet `POST /internal/v1/ev-charger/{WallboxSN}/events` mit den
beobachteten Steuerwerten `START` und `STOP`. Aus dem Clientumfang folgt keine
vollständige Aussage über alle intern möglichen Serverbefehle; unbestätigte
Steuerwerte werden nicht auf Verdacht gesendet.

Die auffälligen App-Felder `wakeupSoc`, `wakeupSoc2` und `Wakeup_Soc` gehören
in den nachverfolgten Ansichten zur Off-Grid-/Speicherregelung. Beispielsweise
verarbeitet `ChargeModel` gleichzeitig `isSupportOffGridSocControl`; die Ansicht
`ChargeAndDischargeSettingsPage._buildOffGridSoc` (`0x1d4bea4`) verwendet
die Off-Grid-Wakeup-SOC-Hilfe. Das ist kein Fahrzeug-Wakeup-Schalter.

Ein [früherer eigener Testbericht](https://www.storion4you.de/thread/1304-evcc-co-alpha-ess/?postID=19959#post19959)
beschreibt, dass ein OCPP-Reset der G2T den e-208 aufweckte. Das ist eine
konkrete historische Beobachtung eines anderen Steuerwegs. Welches Signal den
Wiederanlauf bewirkte, ob es mit heutiger Firmware reproduzierbar ist und ob
gleichzeitige ESS-Steuerung funktioniert, ist damit nicht geklärt. Ein OCPP-
Reset ist kein nachgewiesener gezielter Wakeup über die Portal-API. Daraus wird
keine Reset- oder Wakeup-Entität abgeleitet.

Die privat geprüfte gespeicherte `wallbox_wakeup.yaml` (Version 8,
31.10.2026) erzeugt den Wakeup dagegen über ein externes Shelly-CP-Relais:
Auslösen, kurze Unterbrechung und Rückkehr in den normalen verbundenen Zustand.
Das ist eine andere Ursache als ein von der Wallbox selbst erzeugter Impuls.
Ein erfolgreicher Ladestart bei laufender Automatik beweist deshalb keinen
nativen Wallbox-Wakeup. Die Bridge-ZIP kennzeichnet diese externen Impulse
derzeit nicht automatisch als eigene Wakeup-Ereignisse; Aktionszeit und
vorhandener HA-Automationsverlauf sind für die Zuordnung nötig.

Der ergänzte [Test T14](LIVE_CHARGE_TEST_PLAN.md#t14--start-nach-ruhephase-ohne-und-mit-bestehendem-wakeup)
vergleicht einen einzelnen Start nach einer Ruhephase ohne externen Impuls mit
dem vorhandenen, erprobten Wakeup. Kein Neustart, keine Kabeländerung und kein
experimenteller API-Befehl werden dafür ausgeführt.

### Gezielte Suche nach Soft-/Hard-Neustart über die App-API

Die Untersuchung wurde ausdrücklich auf funktionale Entsprechungen eines
Wallbox-Neustarts erweitert, nicht auf den Wortlaut „Wakeup“ beschränkt.
Geprüft wurden native Neustartaufrufe und ihre Aufrufer, die Wallbox-APIs,
allgemeine Geräte-/Anlagen-APIs sowie elf weitere im H5-Einstieg referenzierte
Befehls- und Einstellungsdateien. Der zusätzliche Befehlsweg
`/support-hub/remote-controls` ist oben mit seinen tatsächlich ausgewählten
Steuercodes dokumentiert; Quelle und SHA-256 stehen in `H5_SOURCES.json`.

Die drei Beleggrenzen bleiben wichtig:

1. `SettingsApi.submitEvent` baut den Pfad ausdrücklich mit `/ess/` und sendet
   `type: RESTART`. Ein allgemeiner Name wie „Gerät neu starten“ in der
   Oberfläche macht daraus keinen Wallbox-Aufruf.
2. Beide Varianten der Befehlsverwaltung wählen im untersuchten Code nur
   Wechselrichter-, EMS- und Batterieneustarts. Ein frei übergebenes Feld
   `remoteControlCode` ist kein Nachweis weiterer akzeptierter Befehle.
   Wallbox-SNs oder erfundene Reset-Codes werden dort nicht eingesetzt.
3. Die beiden aufgenommenen Dateien `PCAPdroid_25_Dez._08_41_09.csv` und
   `PCAPdroid_25_Dez._21_50_15.csv` enthalten Transport-/Verbindungsmetadaten,
   aber weder HTTP-Methoden und URL-Pfade noch JSON-Anfragen/-Antworten.
   Darin lässt sich kein beim Bedienen der App gesendeter Reset-Payload
   rekonstruieren. Dafür wäre ein regulär verfügbarer HTTP-/App-Debugexport
   mit den tatsächlichen Anfrage- und Antwortinhalten erforderlich.

Auch `/internal/v1/sites/{siteId}/charge-control` wurde als mögliche Spur
verfolgt. Seine nativen Aufrufer `_forceChargeDischarge` und
`_stopForceChargeDischarge` gehören zur Anlagen-Lade-/Entladesteuerung;
der Pfad ist kein belegter Wallbox-Reset. Treffer wie `canReset` beziehen
sich in der nachverfolgten Zustandsklasse auf das Zurücksetzen des
Kontopassworts und liefern ebenfalls keine Gerätefunktion.

Das [OCPP-1.6-Reset-Schema](https://github.com/mobilityhouse/ocpp/blob/master/ocpp/v16/schemas/Reset.json)
unterscheidet `Hard` und `Soft`. Weder diese Bezeichnungen noch die Existenz
eines OCPP-Resets beweisen gleichnamige Portalbefehle. Im untersuchten App-
Stand ist weiterhin kein eindeutig zugeordnetes Soft-/Hard-Reset- oder
CP-Unterbrechungskommando der G1T/G2T über die Portal-API belegt. Das ist
keine Aussage, dass ein interner Hersteller-Service einen solchen Befehl
grundsätzlich nicht besitzen kann.

## G1T-Sitzungsenergie: interessante Spur, noch kein neuer Sensor

`ChargingPileRunStatusModel.curChargeEnergy` (`0x1da9ca0`) liest einen dynamisch
gebildeten Schlüssel mit dem Suffix `_chgenergy_real`. Der Präfix stammt aus dem
ausgewählten Ladestationsmodell, nicht aus einer fest eingetragenen Seriennummer.
Die Oberfläche beschriftet den Wert als „Charged this session“ / „Aktuelle Ladung“
und zeigt ihn in kWh. Der Getter liefert bei fehlendem Feld selbst Null zurück.
Dieser App-Ersatzwert beweist deshalb keine echte gemessene Null.

Die älteren Quellen sind `FunctionApi.fetchEnhancedChargingPileBySN`
(`0x21efa3c`, `/iterate/newEv/getNewEvBySn`) und
`fetchChargPileStatusByPileSn` (`0x21f2ee8`, `/iterate/ev/getEvPowerDataBySn`).
Eine weitere Variante ist `fetchChargPileStatusByChargingPileId`
(`0x21f6ea8`, `/iterate/ev/v2/getChargPileStatusByPileSn`).
Die Kompatibilität ihrer Sitzung mit dem regionalen Portal-Token der Bridge ist
nicht bestätigt. Die Bridge überträgt daher keine Tokens an einen anderen
App-Host und probiert diese alten Pfade nicht auf Verdacht aus.

Die neue Beobachtung markiert passende Feldnamen, falls sie in den vorhandenen
System- oder Live-Antworten auftauchen. Die vollständigen bereinigten Antworten
bleiben die maßgebliche Datenbasis. Fehlend, `null` und echte Null werden nicht
gleichgesetzt. G1T bekommt dadurch vorerst keinen Sitzungsenergiesensor zurück.
Für die alten Endpunkte wäre bei Bedarf weiterhin ein lesbarer App-Mitschnitt
mit Antwortinhalt notwendig; eine reine Verbindungs-CSV enthält diese Werte nicht.

## Neue Hintergrunddiagnose

`PortalObservations` läuft getrennt von den Ladestatus- und Einstellungsabfragen:

- Ein erster optionaler Lauf nach ungefähr 15 Sekunden, anschließend alle fünf
  Minuten; nur bei eingeschalteter API-Verlaufsaufzeichnung.
- Ausschließlich GETs über die vorhandene regionale Portal-Sitzung, keine
  zusätzliche Anmeldung und keine neuen Steuerbefehle. Eine bereits abgelehnte
  Anmeldung wird durch den Diagnosetimer nicht neu gestartet.
- Maximal 20 Sekunden pro Lauf, höchstens vier Anlagen im vollständigen Inventar,
  vier zusätzlich untersuchte Wallboxen und insgesamt drei Fehlerdetail-Abfragen. Bei größerem oder unvollständigem
  Inventar wird die Untersuchung ausdrücklich als unvollständig markiert.
- `GET /internal/v1/sites`, anschließend `GET .../{siteId}/devices`.
  Fehlerquellen werden nur bei einer eindeutigen verschachtelten Zuordnung von
  Wallbox und Wechselrichter verwendet. Es wird keine erste Anlage geraten.
- `FaultApi.getFaultList` (`0x2409e10`) belegt `GET .../{siteId}/faults`;
  `getFaultDetail` (`0x23ebeec`) belegt `GET .../{siteId}/fault` mit `sysSn` und
  `errorCode`. Details werden nur für die zugeordnete Wallbox und ihre
  Wechselrichter abgefragt. Die Liste selbst bleibt als Anlagenkontext erhalten.
- Fehlertexte, unbekannte Codes, Schweregrade und zusätzliche technische Felder
  werden bereinigt aufgezeichnet. Sie ändern weder den Wallboxstatus noch lösen
  sie eigenständig einen Ladestopp aus. Ob ein Fehler die Ladung verursacht hat,
  muss anschließend anhand des zeitlichen Zusammenhangs beurteilt werden.
- Fehlgeschlagene oder strukturell unbekannte Fehlerantworten löschen die letzte
  gültige Beobachtung nicht. Ihr ursprünglicher Empfangszeitpunkt bleibt erhalten.
  Fehler und veraltete Daten werden nicht als Entwarnung interpretiert.
- HTTP 403/404 der optionalen Fehlerliste führt zu einer Pause von einer Stunde;
  HTTP 429 beendet den optionalen Lauf und verlängert die Pause auf 15 Minuten.
  Diese Zusatzfehler pausieren die Kontoanmeldung nicht.
- Feldschema, Typänderungen, empfangene Fähigkeitsflags und mögliche
  Sitzungsfelder werden bei Änderungen auch im normalen Abfragetakt festgehalten.

Die erweiterte ZIP enthält zusätzlich `portal-beobachtungen.json`. Darin stehen
der letzte Versuch, ursprüngliche Empfangszeiten, Geräteinventar, Fehlerkontext
und Feldbeobachtungen sowie direkte Wallbox-Einstellungs- und Energieressourcen.
Die zusätzlichen HTTP-Antworten stehen mit eigenem
Abfragetyp im normalen API-Verlauf. Die ZIP-Erstellung fragt Fehler nicht erneut
ab; sie exportiert den Hintergrundstand. Normale HA-Diagnose bleibt davon getrennt.

Namen (`nickName`, `chargingpilename`, Gerätenamen), Seriennummern und IDs werden
pseudonymisiert. Bekannte Namen und Adressen werden zusätzlich aus benachbarten
Fehlertexten entfernt bzw. ersetzt. Standort-/Installateurangaben und Zugangsdaten
werden weiterhin gefiltert, auch beim erneuten Export alter Daten. Herstellertexte
und unbekannte technische Werte bleiben grundsätzlich sichtbar. Beliebige bisher
unbekannte Freitextfelder können nicht pauschal als anonym zugesichert werden.

## Konkrekte Rückmeldungsverbesserung

Wenn ein frischer Konfigurationsabruf bereits den gewünschten Wert liefert,
meldet die Bridge jetzt **Bereits im Portal gesetzt**. Dafür wird kein PATCH
gesendet; eine alte Ablehnung bleibt nicht fälschlich als Ergebnis dieses neuen
Auftrags stehen. Das gilt auch für Zeitfenster. Bei tatsächlichen Schreibaufrufen
werden zusätzlich Bestätigungsdauer und eine Bestätigung nach Ablauf der
120-Sekunden-Wartefrist erfasst. Die Bestätigung bezieht sich auf den im Portal
gelesenen Wert, nicht auf den physisch gemessenen Strom oder die Phasen.

## Nächste Live-Mitschnitte

Die ausführliche [Ladetest-Checkliste T01–T14](LIVE_CHARGE_TEST_PLAN.md)
ergänzt die folgende kompakte Übersicht: zehn Minuten je Ladeeinstellung,
optionale G2T-Phasenwahl und Zeitsteuerung, Wakeup-/Shelly-Protokoll sowie
Export direkt nach dem Versuch und nach Erscheinen des verzögerten Ladeberichts.

G1T und G2T bitte getrennt aufzeichnen. Ein kurzer Aktionszettel mit lokaler
Uhrzeit genügt; keine Passwort- oder Seriennummernliste mitschicken.

| Test | Ablauf / Auswertungsziel |
| --- | --- |
| L1 – Einstecken | Auto im manuellen Modus anstecken, noch nicht starten; mindestens eine Minute warten. Reale Statusfolge und Feldanwesenheit vergleichen. |
| L2 – Start / laufende Ladung | Starten, mindestens zehn Minuten laden. Energiezähler, Status, Leistungswerte und Anlagenfehler vergleichen. |
| L3 – Einstellung bestätigen | Einen unterstützten Strom- oder Moduswert ändern; danach denselben Wert erneut setzen. Portal-Rücklesung, „Bereits gesetzt“ und tatsächliche Leistung auseinanderhalten. |
| L4 – Stopp / Neustart | Laden regulär stoppen, fünf Minuten angeschlossen lassen, anschließend erneut starten. Beobachten, ob Sitzungsfelder stehen bleiben, verschwinden oder auf Null gehen. |
| L5 – Ende / Abstecken | Nach regulärem Ladeende fünf Minuten warten und vor dem Abstecken notieren, welche Werte App und Bridge zeigen. Nach dem Abstecken erneut prüfen. |
| L6 – Später Bericht | Wenn möglich eine weitere ZIP erstellen, nachdem der Hersteller-Ladebericht tatsächlich erschienen ist. Verzögerte Berichte nicht als unmittelbare Ladebestätigung behandeln. |

Ein Export nach dem Versuch muss noch innerhalb der 24-Stunden-Aufbewahrung
liegen. G1T benötigt für diese Untersuchung keinen Phasenwechsel. Neustart,
Werksreset und Entbinden sind ausdrücklich kein Teil dieser Tests.
