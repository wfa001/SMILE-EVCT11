# Wallbox-Funktionen der nachgeladenen App-Seiten

Untersucht am 25.–26. Dezember 2026: Die in der APK referenzierten Wallbox-Seiten
unter `https://h5-app.alphaess.com/ev-charger-settings`. Diese Seiten werden
nachgeladen und sind nicht vollständig in der APK enthalten. Die Befunde
ergänzen deshalb die [native App-Analyse](APP_API_FINDINGS.md).
Es wurden öffentliche Programmdateien gelesen, keine Kontodaten abgefragt,
keine Berechtigungen umgangen und keine Gerätebefehle ausgeführt.

Die genaue Herkunft und SHA-256-Prüfsummen stehen in [H5_SOURCES.json](H5_SOURCES.json).
Die Dateinamen mit Build-Kennung können sich ändern. Die folgenden Aussagen
beschreiben diesen Programmstand, nicht eine zugesicherte Funktion aller Geräte.

## Firmware: Dienst gefunden, Wallbox-Ziel noch unbestätigt

Die nachgeladene Seite `upgrade-management-DvpLc5oD.js` implementiert einen
vollständigen Updateablauf:

| Vorgang | Belegter Aufruf / Daten |
| --- | --- |
| Online-/Updatezustand lesen | `GET /support-hub/devices/{sysSn}/upgrade-status`; ausgewertet werden `isOnline` und `upgradeId`. |
| Verfügbare Firmware prüfen | `GET /support-hub/single-strategies/scan/{sysSn}`; Antwortfelder `allowUpgrade`, `susResList`, je Eintrag u. a. `firmwareType`, `upgradeable`, `currentVersion`, `latestVersion`, `firmwareSize`, `estimatedUpgradeTime`. |
| Update starten | `POST /support-hub/single-strategies/upgrade`, Körper mit `sysSn` und `firmwareTypes`. Die Oberfläche verlangt freigegebene, ausgewählte Firmwaretypen. |
| Fortschritt lesen | `GET /support-hub/devices/{upgradeId}/upgrade-process`. Trotz des Pfadnamens wird hier die zuvor erhaltene **Update-ID**, nicht die Geräte-SN eingesetzt. |
| Abbruch anfordern | `PUT /support-hub/devices/upgrade-cancel`, Körper mit einer Liste unter `sysSn`. Ein tatsächlicher sicherer Abbruch jeder Updatephase ist dadurch nicht bewiesen. |

Der Fortschritt wird alle 15 Sekunden abgefragt. Die Oberfläche kennt u. a.
Warten, Herunterladen, Installieren, abgeschlossen und fehlgeschlagen sowie
Prozentfortschritt und Zielversion je Firmwarekomponente.

**Die fehlende Verbindung:** Diese Seite verwendet eine allgemeine `sysSn` aus
dem Navigationskontext. Die untersuchten Wallbox-Seiten rufen den Updatedienst
nicht auf und enthalten keinen Firmware-Startknopf. Die Firmwaretypen kommen
dynamisch vom Server. Ein Eintrag für die Firmware unserer G1T/G2T wurde noch
nicht in einer Antwort nachgewiesen. Der Zustand `Upgrading` in der
Wallbox-Statusliste beweist nur, dass die App einen solchen Zustand darstellen
kann; er beweist keinen vom Nutzer auslösbaren Updateweg.

Deshalb weder Update-Entität noch automatischer Firmware-Scan in der Bridge.
Auch ein GET mit dem Namen `scan` ist ohne Prüfung seines Gerätebezugs kein
ausreichend belegter passiver Diagnoseabruf. Für den nächsten Schritt wäre eine
legitim von der App erzeugte Versionsantwort mit eindeutigem Wallbox-Bezug und
passendem `firmwareType` erforderlich. Ein Update selbst muss dafür nicht
gestartet werden.

## Weitere konkrete Wallbox-Befunde

| Funktion / Quelle | Was der Programmablauf tatsächlich belegt | Grenze / Nutzen |
| --- | --- | --- |
| G1T-Aktivierung `setting.enable` | Nur für `SMILE-EVCT11` und ein empfangenes boolesches Feld erscheint der Schalter. Der Speichercode sendet `enable` nur, wenn der Nutzer den geladenen Wert geändert hat. | Neu eingegrenzt: Der Hersteller-Hilfetext beschreibt die **Steuerung durch das Energiespeichersystem**. Daraus folgt kein allgemeiner Ladestopp oder Ausschalten der Stromversorgung. Zunächst Diagnosewert. |
| Modbus-Hinweis | Der Hilfeeintrag `evCharger.wallboxActivationTip` nennt Modbus als Beispiel eines alternativen Kommunikations-/Steuerungsbetriebs bei ausgeschalteter ESS-Steuerung. | Aus dem H5-Text allein folgt kein Registerplan oder TCP-Zugriff. Die [gezielte Modbus-Untersuchung](MODBUS_WALLBOX_FINDINGS.md) ergänzt eine fremde G1T-RTU-Implementierung und eine bislang unbestätigte EVC-Registertabelle; noch keine Steuerfreigabe für unsere Geräte. |
| Nachgeladene Neustartbefehle | `command-management-B2eSsCo5.js`: `POST /support-hub/remote-controls` mit `sysSn` und `remoteControlCode`. Die Auswahl enthält `RestartInverter`, `RestartEMS`, `RestartBattery`. | Kein belegtes Wallbox-Ziel und kein Soft-/Hard-Reset-Parameter. Der neue Pfad wird nicht als Wallbox-Wakeup verwendet. [Gezielte Reset-Untersuchung](APP_API_FINDINGS.md#gezielte-suche-nach-soft-hard-neustart-über-die-app-api). |
| Direkte Geräteinformationen | `GET /internal/v1/ev-charger/{WallboxSN}`. Die Oberfläche unterscheidet `sn` der Wallbox von `sysSn` ihres verbundenen ESS und zeigt Modell, Hard-/Softwareversion und Startleistung. | Eigene Zusatzquelle in der Diagnose, unabhängig vom vollständigen ESS-Konfigurationsdokument. |
| Ladeeinstellungen | `GET` und `PUT /internal/v1/ev-charger/{WallboxSN}/charge-strategy`; das Speicherobjekt enthält u. a. `model`, `sn`, `num` und `setting`. | GET wird untersucht. Kein Wechsel des bisherigen Schreibwegs ohne Vergleich der tatsächlichen Antworten und Rückmeldung. |
| Erweiterte Einstellungen | `GET` und `PUT .../{WallboxSN}/advanced-strategy`; `setting` enthält Hausstromgrenze, Kabel-Selbstverriegelung, Installateursteuerung und Lastverteilung. | GET wird untersucht. Die eigenen G1T-/G2T-Schemas und Rechte müssen erhalten bleiben. |
| Energie je einzelner Wallbox | `GET .../{WallboxSN}/energy`; Datumsparameter `startDate`, `endDate`, `dimension` mit `DAY`, `MONTH` oder `YEAR` im jeweiligen Bildschirm. Als Zeitreihe wird `evCharger` zusammen mit `ts` gelesen. | Interessante Quelle zusätzlich zum Anlagen-Gesamtwert `evCharge.load`. Die Hintergrunddiagnose liest sieben Tage mit `dimension: DAY`, ohne einen Sensor umzuschalten oder fehlende Werte durch Null zu ersetzen. |
| Leistungszeitreihe | `GET .../{WallboxSN}/power` mit `beginDateTime`, `endDateTime`, `interval`; die Oberfläche verwendet fünf Minuten und liest `evCharge`. | Belegter Pfad für eine spätere Verlaufsauswertung. Noch kein zusätzlicher Dauerabruf. |
| G1T-Energieansicht eingeschränkt | Der Einstieg in das Energiediagramm wird für `SMILE-EVCT11` im Frontend ausgeblendet. | Die vorhandene API-Funktion beweist keine G1T-Unterstützung. HTTP 403/404 der Zusatzquelle wird protokolliert und pausiert; der bekannte Tageswert bleibt unverändert. |
| Referenz-Wallbox übertragen | `PUT .../{WallboxSN}/power-share/reference`, optional `expectedReferencePileSn`. Der Client behandelt einen Konflikt mit HTTP 409 und Code 6001 durch erneutes Laden. | Konkrete Schutzlogik gegen veraltete Referenzen. Keine automatische Umschaltung und kein Schreibzugriff bei fehlender Berechtigung. |
| Lastverteilung und gemeinsame Einstellungen | Sichtbarkeit und Bedienung hängen getrennt von `availability`, `canEditEnabled`, `canEditTotalPowerLimited`, `canSetAsReference` und der Rolle `REFERENCE` / `FOLLOWER` ab. `totalPowerLimited` wird als boolescher Schalter verwendet. | Einzelne positive Flags sind keine Freigabe. Ein Folger übernimmt Ladeeinstellungen vom Referenzgerät; seine eigenen Modus-/Stromfelder werden beim Speichern teilweise weggelassen. Der Herstellertext beschreibt eine gemeinsame begrenzte Leistung mit Vorrang für die zuerst gestartete Ladung. |
| Umbenennen genauer zugeordnet | Die Wallbox-Geräteseite ruft `PUT /internal/v1/device/{WallboxSN}/basic-info` mit `nickName` und `platform: chargingPile` auf; Eingabelimit 32 Zeichen. | Die Bridge bietet diesen ausdrücklichen Auftrag mit geprüfter Gerätezuordnung und frischer Detail-Rücklesung an. Der eigene reale Schreib-/Rücklesetest steht noch aus. Namen werden in der Diagnose pseudonymisiert. |
| Modellabhängige Grenzen | `SMILE-G3-EVCT11/S`: drei Zeitfenster, 16 A, Smart Mode. `SMILE-EVCT11`: zwei Zeitfenster, 16 A, kein Smart Mode. Die beiden `EVCS7`-Varianten haben im Client 32 A und keine OBC-Auswahl. | Erlaubt eine gezielte Prüfung künftiger Modellunterstützung. Die Bridge erweitert dadurch keine Stromgrenze an unbekannter Hardware. |
| OBC-Auswahl mit 1, 2 oder 3 | Die Weboberfläche bietet diese drei OBC-Parameter an; die Hilfe bezieht sich auf die Ladespezifikation des Fahrzeugs. Selbst das G1T-Modell hat im Frontend ein OBC-Sichtbarkeitsflag. | **Kein Beleg für Software-Phasenschaltung der G1T.** Auch die Zwei-Phasen-Option ist kein Nachweis einer entsprechenden elektrischen Umschaltfunktion. |
| Zustandsabhängige Start-/Stoppwahl | Die aktuelle Weboberfläche lässt bei G2T einen Stopp auch bei `InsufficientPower` zu. Bei G1T kann derselbe Status zur Startfreigabe gehören. | Wichtiger Unterschied gegenüber einer pauschalen Statusliste. Eine Bridge-Änderung benötigt einen gezielten Lese-/Befehlstest, keine geglätteten Rohzustände. |

## Was jetzt für die Test-ZIPs ergänzt wird

Zusätzlich zu Inventar und Anlagenfehlern liest die Hintergrunddiagnose die
Gerätedetails, Ladeeinstellungen, erweiterten Einstellungen und die Energie der
letzten sieben Kalendertage **je bekannter Wallbox**. Alle vier Quellen verwenden
dieselbe regionale Portal-Sitzung und ausschließlich die oben belegten GETs.
Datumsgrenzen richten sich nach der Home-Assistant-Zeitzone.

Pro Konto werden höchstens vier Wallboxen zusätzlich untersucht. Der gesamte
Diagnoselauf einschließlich der bereits bestehenden Anlagenabfragen bleibt auf
20 Sekunden begrenzt. Es gibt keine zweite Anmeldung, keine Firmware-Scans und
keine Schreibbefehle. Bei HTTP 403/404 wird die jeweilige Quelle eine Stunde
pausiert; HTTP 429 beendet den Lauf und verlängert die Gesamtpause.

Die Empfangszeit gehört zur tatsächlich gespeicherten Antwort. Nach einem
Fehler wird eine alte Antwort nicht als frisch ausgegeben. Unbekannte Felder,
Codes und die Unterschiede zwischen `null`, fehlend und Null bleiben in den
bereinigten Daten erhalten. Die API-Verlaufsereignisse tragen eine pseudonyme
Wallbox-Zuordnung, auch wenn die Energieantwort selbst keine Gerätekennung enthält.

Die Quellen stehen unter `optional_reads.wallbox_readbacks` in
`portal-beobachtungen.json` und mit getrennten Abfragetypen im API-Verlauf.
Damit können die kommenden G1T-/G2T-Ladungen erstmals den ESS-Konfigurationsweg
mit den direkt von der App verwendeten Wallbox-Ressourcen vergleichen.
