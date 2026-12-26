# Lokale Wallbox-Steuerung: Modbus-Befunde

Untersuchungsstand: 26. Dezember 2026. Gesucht wurden lokale Zugriffswege in
der AlphaESS-App, ihren nachgeladenen Seiten, Herstellerunterlagen und
veröffentlichten Implementierungen. Es wurden keine Geräte im Heimnetz
abgefragt und keine Modbus-Schreibbefehle ausgeführt.

## Verbindliche Zielsetzung: TCP bei bestehender ESS-Verbindung

Gesucht ist ausschließlich eine lokale **Modbus-TCP-Steuerung**, bei der die
direkte Verbindung zwischen Wechselrichter und Wallbox sowie die vorhandene
AlphaESS-Regelung bestehen bleiben. Vorrang hat ein Zugriff über den
Modbus-TCP-Anschluss des Wechselrichters. Ein nativer TCP-Dienst der Wallbox
wäre nur geeignet, wenn sein unterstützter Parallelbetrieb mit der
ESS-Anbindung und die Zuständigkeit für Steuerbefehle nachgewiesen sind.

Eine Übernahme des RS485-Busses als neuer Master oder ein Abtrennen des
Wechselrichters ist kein Lösungsweg für dieses Vorhaben. Das unten untersuchte
G1T-RTU-Projekt bleibt als technischer Quellenvergleich dokumentiert; es ist
keine vorgeschlagene Betriebsart der Bridge. Auch transparentes RTU über einen
Netzwerkadapter erfüllt die Zielsetzung nicht.

## Ergebnis und Beleggrenzen

| Zugriffsweg | Tatsächlich gefunden | Noch offen |
| --- | --- | --- |
| G1T direkt über RS485 | Fremdprojekt mit ausführbarem Modbus-RTU-/MQTT-Steuercode und evcc-Konfiguration für `SMILE-EVCT11`. | Ersetzt den ESS-Bus-Master und scheidet deshalb als Zielweg aus. Zusätzlich fehlen eigener Hardwaretest, dreiphasige Sollstromzuordnung und mehrere Registerbedeutungen. |
| Netzwerkzugang zur G1T | Transparenter RS485-Netzwerkadapter; die Nutzdaten bleiben RTU-Telegramme mit CRC. | Kein nativer Modbus-TCP-Nachweis und kein geeigneter Ersatzweg bei bestehender ESS-Steuerung. |
| EVC-Register `0x3110–0x312B` | Öffentlich geteilte Tabellenkopie mit passenden Wallbox-Einstellungen und drei Zeitfenstern. | Vollständiges Ursprungsdokument, Geräte-/Firmwarezuordnung und erfolgreiche Antworten fehlen. Das ist eine gezielte Prüfspur, keine bestätigte G2T-Schnittstelle. |
| Modbus TCP des Wechselrichters | Dokumentierte Schnittstelle für ESS-/Speicherfunktionen. | Eine Weiterleitung der EVC-Einstellungen an unsere Wallboxen ist damit nicht bewiesen. |
| Native App und H5 | G1T-Hilfe nennt alternativen Modbus-Betrieb; weitere Modbus-Einstellungen betreffen ESS-/WLAN-/Industriefunktionen. | Kein bis zu Host, Port und Wallbox-Registern nachverfolgter lokaler TCP-Steuerweg. |

## 1. G1T-RTU-Fremdprojekt als Quellenvergleich

Quelle: [slymorian/alphaess-smile-b3-evct11-evcc](https://github.com/slymorian/alphaess-smile-b3-evct11-evcc),
geprüfter Commit `29b7331d7ba5fd5aa733690ed7054d01a491aa32`.
Der frühere Repositoryname `alphaess-evct11-evcc` verweist auf dieses Projekt.
README, `wallbox/wallbox_mqtt_bridge.py`, `wallbox/rs485_capture.py` und
`wallbox/evcc-beispiel.yaml` wurden in diesem Stand gelesen.

Der Autor ersetzt den Wechselrichter als Master des Wallbox-Busses. Seine
Konfiguration verwendet Unit-ID 1, 9600 Baud, 8N1. Für aktiven Betrieb muss der
bisherige Master von diesem Bus getrennt sein. Das ist kein zusätzlicher
Steuerkanal bei unverändert parallel arbeitender AlphaESS-Regelung. Die dort
beschriebene Umkonfiguration des Smile-B3 für einen zweiten Speicherbus ist
eine Besonderheit seines Aufbaus, keine belegte Voraussetzung für andere ESS.

Der Netzwerkadapter arbeitet im transparenten TCP-Server-Modus. Der Code
öffnet beispielsweise eine `socket://`-Verbindung auf Adapterport 4196 und
erzeugt selbst Modbus-RTU-Telegramme einschließlich CRC. Es wird kein
Modbus-TCP-MBAP-Header verwendet. Port 4196 ist eine Adaptereinstellung,
keine entdeckte Wallbox-Schnittstelle auf Port 502.

### Empirisch untersuchte Register dieses Projekts

| Adresse / Block | Verwendung im Fremdprojekt | Einordnung |
| --- | --- | --- |
| `0x0001`, 38 Register | Geräteidentifikation im ursprünglichen Busverkehr. | Enthält Kennungen; Mitschnitte vor Weitergabe bereinigen. |
| `0x0091`, 19 Register, Funktion 03 | Telemetrie; darin `0x0094` als Leistung in W. | Vom Autor praktisch untersucht; nicht automatisch ein G2T-Registerplan. |
| `0x00A1` | Verbindungserkennung anhand eines Schwellwerts. | Empirische Heuristik, keine dokumentierte vollständige Zustandsliste. |
| `0x00A2`, `0x00A3` | Veränderliche Zähler. | Bedeutung, Einheit und Zusammensetzung ungeklärt; keine belastbare Sitzungsenergie. |
| `0x0100`, neun Register, Funktion 16 | Steuerblock mit einem veränderlichen Sollwert an `0x0101`; alle zwei Sekunden gesendet. | Weitere Werte im Block sind ungeklärt. Keine unveränderte Übernahme als Bridge-Steuerbefehl. |

Der Sollwert wird aus Messungen mit einem **einphasig ladenden Fahrzeug**
angenähert. Der Autor nennt ausdrücklich die fehlende dreiphasige Prüfung.
Der Code setzt für drei andere Register feste Ersatzwerte unbekannter
Bedeutung. Das reicht nicht als universeller 6–16-A-Regler oder als Nachweis
einer Phasenumschaltung. Die G1T bleibt ohne Software-Phasenschaltung.

Auch die Rückmeldungen benötigen vor einer Übernahme weitere Arbeit:

- Das MQTT-Feld `enabled` liefert im geprüften Code den angeforderten Zustand,
  keine bestätigte Ausführung durch die Wallbox.
- Bei Busausfall bleiben letzte Messwerte erhalten; ein Verbraucher kann ohne
  zusätzliche Alters-/Verfügbarkeitsprüfung alte Werte als aktuell behandeln.
- Der MQTT-Sollstrom hat keine ausdrückliche Prüfung auf den zulässigen
  Hardwarebereich und endliche Zahlen.
- Die tatsächliche Reaktion der Wallbox auf Kommunikationsausfall ist durch
  diese Codeprüfung nicht festgestellt.

Das enthaltene `rs485_capture.py` liest nur vom seriellen Anschluss und schreibt
lokale Mitschnittdateien. Es enthält keinen aktiven seriellen Schreibaufruf.
Ein nur empfangender Busmitschnitt könnte das vorhandene Protokoll erklären.
Er belegt jedoch keinen TCP-Zugriff und ist kein Ersatzweg für das hier
festgelegte Betriebsziel.

## 2. Neue Prüfspur: EVC-Konfiguration `0x3110–0x312B`

Im [Forenbeitrag vom 23.11.2025](https://www.storion4you.de/thread/1464-alphaess-daten-lesen-schreiben-am-beispiel-home-assistant-modbus/?postID=21641#post21641)
steht eine [Tabellenabbildung mit EVC-Überschrift](https://www.storion4you.de/wcf/file-download/5673/).
Die Abbildung trägt einen SMILE-Schriftzug, enthält aber weder eine verifizierte
Dokumentversion noch den vollständigen Kontext zu Transport, Slave und Firmware.
Sie wird hier ausdrücklich als **unbestätigte Tabellenkopie** behandelt.

| Adresse | Dezimal | In der Abbildung bezeichnete Funktion | Offene Bedeutung |
| --- | --- | --- | --- |
| `0x3110` | 12560 | Eingangsstrom, Einheit 1 A | Möglicherweise Hausanschlussgrenze; nicht als Ladestrom-Sollwert verwenden. |
| `0x3112` | 12562 | EVC-Freigabe | Nicht bekannt, ob ESS-Aktivierung oder tatsächliche Ladefreigabe. |
| `0x3114` | 12564 | Smart Mode | Werte-/Firmwareunterstützung fehlt. |
| `0x3115` | 12565 | Ladestrategie: manuell, Zeitsteuerung, Einstecken | Abbildung nennt 0/1/2; erst mit realen Antworten vergleichen. |
| `0x3116` | 12566 | Phasenparameter mit 1 und 3 | Kein Beweis einer physischen Umschaltung und keine G1T-Freigabe. |
| `0x3117–0x312B` | 12567–12587 | Drei Zeitfenster mit Modus, Freigabe, Beginn, Ende und Stromgrenze | Passt zur G2T-Oberfläche, beweist aber keine Gerätekompatibilität. |

Die drei Zeitfenster und Smart Mode machen diese Spur besonders interessant
für die G2T. Das ist eine Schlussfolgerung aus der Feldstruktur, keine vom
Hersteller bestätigte Zuordnung. Ein gesonderter Start-/Stoppbefehl wird in
dieser Abbildung nicht erklärt.

Ein anschließender Forentest meldet `ILLEGAL DATA ADDRESS` bei **`0x3100`**.
Das ist eine andere Adresse als der hier gezeigte Beginn `0x3110`. Aus dieser
einzelnen Fehlermeldung lässt sich weder Unterstützung noch Nichtunterstützung
von `0x3112`, `0x3115` oder `0x3116` auf unserem ESS ableiten.

## 3. Abgegrenzte Spuren

- Der explizite native App-Text `MODBUS-TCP` wird in
  `device_control/industrial_function_settings/basic_settings/basic_settings_page.dart`
  verwendet, zusammen mit SunSpec und IEC104. Das ist kein belegter
  Wallbox-Verbindungsdialog. Der Hersteller dokumentiert solche EMS-Funktionen
  auch für [C&I StaX-M](https://docs.alphaess.com/de/products/cni/stax-m/manual-for-users/ems-function-introduction-and-operation.html).
- `ModbusAddress` und `ModbusBaudrate` kommen in WLAN-/Systemkonfiguration und
  Android-WLAN-SDK-Modellen vor. Die geprüften Felder belegen weder TCP-Port
  noch lokale G1T-/G2T-Schreibregister. Fehlende Zeichenketten beweisen umgekehrt
  nicht die Abwesenheit eines TCP-Servers.
- Der [G1T-Hilfetext der H5-Oberfläche](H5_WALLBOX_FINDINGS.md) nennt Modbus bei
  ausgeschalteter ESS-Steuerung. Erst das oben geprüfte Fremdprojekt liefert
  dazu einen konkreten seriellen Implementierungsweg.
- Das [offizielle G2T-Datenblatt](https://www.alphaess.com/Public/Uploads/uploadfile/files/20240621/Datasheet_EN_SMILE-G3-EVCT11_V04.20052024.pdf)
  nennt EMS über RS485 sowie OCPP 1.6 JSON. Er belegt keinen nativen
  Modbus-TCP-Dienst. Daraus folgt keine Aussage über jede undokumentierte Funktion.
- Die fünf Modbus-PDFs und die Implementierung von
  [ramonvanraaij/ha-alphaess-modbus](https://github.com/ramonvanraaij/ha-alphaess-modbus/tree/01fc1dfa51dece77675f2e487c9e84238bae6078/docs)
  wurden auf Wallboxbezug geprüft. Im Parameterdokument gehören `0x2340` und
  folgende Register zum Abschnitt **HouseHold PVChanger** mit Batteriewerten;
  `0x2341` ist Batterie-SOC. Das ist kein belegter EV-Laderegler. Die README
  berichtet für den getesteten G3-T10 ausdrücklich fehlende lokale EV-Zuordnung.
  Das ersetzt keinen gezielten Versuch an anderen ESS-/Firmwareständen.
- Zusätzlich geprüfte Register-PDFs von
  [Hillview Lodge](https://projects.hillviewlodge.ie/alphaess/) liefern keinen
  unabhängig bestätigten Ursprung der obigen EVC-Tabellenkopie.
- Die [evcc-G2T-Vorlage](https://docs.evcc.io/de/chargers/alpha-ess-smile-g3-evct11/)
  verwendet OCPP. Das ist ein anderer Zugriffsweg. Die bekannten
  [eigenen OCPP-Tests](https://github.com/evcc-io/evcc/discussions/21869)
  mit unzuverlässiger Umsetzung akzeptierter Befehle bleiben relevant.

## 4. Nächste gezielte Nachweise

1. **EVC am bestehenden ESS-TCP-Anschluss nur lesen:** Die bereits belegte
   Modbus-Adresse des eigenen Wechselrichters benutzen, nicht die Unit-ID des
   G1T-Fremdprojekts übernehmen. Zunächst `0x3115`, `0x3116` und `0x3112`
   einzeln als Holding-Register abfragen. Keine Schreibzugriffe und kein
   fortlaufender Bereichsscan. Pro Fehler die Adresse, Funktion und Antwort
   erfassen; bei Nichterreichbarkeit abbrechen statt dauerhaft weiterzufragen.
2. **Mit echten Portalwerten vergleichen:** Empfangszeit, ESS-/Wallboxmodell,
   Firmware und aktuell angezeigte Einstellungen festhalten. Für eindeutige
   Zuordnung mehrere normale Einstellungen über die vorhandene Oberfläche
   ändern und dieselben Register erneut lesen. Null, fehlende Antwort und
   Modbus-Ausnahme getrennt behandeln. Ein erfolgreicher Lesezugriff allein
   beweist weder einen wirksamen Schreibzugriff noch die physische Ausführung.
3. **Alternativen TCP-Dienst nur mit Koexistenznachweis verfolgen:** Ein
   belegter nativer Wallbox-TCP-Dienst müsste mit der unveränderten
   ESS-Verbindung zusammenarbeiten. Benötigt werden Host-/Portbezug,
   Registerplan, Geräte-/Firmwarezuordnung und Regeln für konkurrierende
   Steuerbefehle. Ohne diese Belege bleibt die TCP-Steuerung offen; kein
   automatischer Wechsel auf einen anderen RS485-Master.
4. **Erst danach Steuerung entwickeln:** Registerbedeutung, Geräteauswahl,
   zulässige Grenzen, Rücklesen, Messwertalter und Verhalten bei Ausfall
   müssen belegt sein. Zusätzlich müssen ESS-Regelung, Vorrang bei
   konkurrierenden Einstellungen und Rückkehr zur normalen Regelung bei
   Ausfall geprüft werden. Eine passende Portalantwort bleibt von
   tatsächlicher Ladeausführung getrennt.

Die Cloud-Diagnose-ZIP enthält keine RS485-Rohtelegramme. Ein solcher
Busmitschnitt muss separat gewonnen werden. Identifikationsblöcke können
Seriennummern enthalten; Originale privat halten und für Vergleich/Weitergabe
bereinigen. Die bestehende Hintergrunddiagnose startet keinen lokalen
Portscan oder ungeprüfte Modbus-Abfragen.

## Übernahme in die Bridge

Dieser Untersuchungsstand ergänzt ausschließlich die Entwicklerdokumentation.
Er schaltet weder Modbus-Steuerung noch neue Entitäten frei. Die bereits
vorbereiteten zusätzlichen Portal-Lesequellen bleiben der Weg für die nächsten
G1T-/G2T-Diagnose-ZIPs. Besonders die EVC-Register sind ein konkreter nächster
Test, aber noch keine belastbare Grundlage für einen automatischen Laderegler.
