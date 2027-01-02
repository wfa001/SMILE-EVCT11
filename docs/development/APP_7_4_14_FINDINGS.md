# Ergänzungen aus AlphaESS Android 7.4.14

Untersucht am 02.01.2027: die vom aktuellen öffentlichen AlphaESS-App-Download
verlinkte APK und die tatsächlich referenzierten H5-Module. Paket `com.alpha.app`,
Version 7.4.14, Versionscode 1207. Das ist der untersuchte Download, keine
Zusicherung einer identischen regionalen Play-Store-Auslieferung. Quellen und
Prüfsummen stehen in [APP_7_4_14_SOURCES.json](APP_7_4_14_SOURCES.json).

## Modellkatalog: von der Zeichenkette zum belegten Aufruf

Die ARM64-Dart-AOT-Ausgabe (Dart 3.10.0) zeigt:

- `InstallEvChargerCubit.refreshModels` bei `0x2203c50` verwendet die beiden
  getrimmten vorhandenen Kennungen. Leere Eingaben führen zu keinem Abruf;
  Antworten für einen überholten Eingabeschlüssel werden nicht übernommen.
- `DeviceApi.getChargingPileModel` bei `0x22043c4` sendet
  `GET /support-hub/charging/pile/match`, Query `sysSn`, `chargingPileSn`.
- `ChargingPileModel.fromJson` bei `0x22044c4` liest `id`, `model`, `version`.
  Die Antwort ist eine Liste; Modell und Variante werden angezeigt. Eine
  Variantenangabe ist kein Nachweis einer aktuellen Gerätefirmware.
- Eine leere Liste und ein fehlgeschlagener Abruf sind im Client getrennte
  Zustände. Mehrere Einträge werden zur Auswahl angeboten. Eine Auswahl ist
  keine automatische Bestätigung der tatsächlichen Geräteidentität.

Die Bridge ergänzt deshalb ausschließlich eine ausdrückliche Diagnoseaktion:
ein begrenzter GET mit bestehender Zuordnung, kein periodischer Katalogabruf,
keine Neuinstallation und kein Update der Fähigkeiten aus diesem Ergebnis.
Die mögliche Verwendung mit der bestehenden Bridge-Sitzung wird erst durch
den nächsten realen Leseversuch geklärt. Es gibt keinen anderen Anmeldeweg und
keinen Retry mit geratenen Parametern. Aufruf und Ergebnis bleiben in der
bereinigten erweiterten Diagnose auswertbar.

## Energieverlauf: vollständige Daten von Lücken unterscheiden

Die neueren privaten Mitschnitte bestätigen die bestehende direkte
Wallbox-Tagesreihe mit `ts`, `evCharger` und `summary.evCharger`. Am Tageswechsel
fehlten zeitweise Kalenderdaten; ältere Antworten enthielten negative Werte.
Mehrere Exporte überschneiden sich und sind keine unabhängigen Gerätetests.

Die neue optionale G2T-Entität **Portalenergie 7 Tage** verwendet nur einen
frischen vollständigen Siebentageszeitraum und die passende empfangene Summe.
Sie erfindet keine fehlenden Tage und ersetzt keinen bestehenden Live-Zähler.
Die Zeitzone wird aus der eindeutig zugeordneten ESS-Konfiguration übernommen;
fehlt sie oder ist sie ungültig, wird die bisherige HA-Datumsbasis kenntlich
beibehalten. Es wird keine neue Standortabfrage benötigt.

Der H5-Client löst die Standortzeitzone über Geräte-/Standortdaten auf. Sein
referenzierter reiner Zeitraster-Helfer erzeugt bei fünf Minuten Auflösung für
Europe/Berlin 288, 276 beziehungsweise 300 Einträge für Normal-, Sommerzeit-
und Winterzeit-Wechseltage. Die Bridge verwendet hier ausschließlich
Kalenderdaten und implementiert keine neue Leistungsraster- oder Statistik-
Nachbefüllung. Monats-/Jahresantworten und Mehr-Wallbox-Aufteilungen bleiben
gesondert zu prüfen; der Enum-Wert `HOUR` allein ist kein Funktionsnachweis.

## Stopp im Zeitmodus und Leistungsmangel

Die H5-Wallboxseite wählt bei einem Stopp mit `chargeStrategy: 1` tatsächlich
`stopChargingTimedConfirm`. Der Hersteller weist dort auf Ab- und erneutes
Anstecken zur Wiederaufnahme der Zeitstrategie hin. Die Anleitung übernimmt
diese Einschränkung als Herstellerhinweis. Eine für jede Firmware bestätigte
physische Sperre oder einen zusätzlichen Resetbefehl beweist das nicht.

Der H5-Zustandshelfer bestätigt weiterhin: G2T kann bei `InsufficientPower`
unter Manuell oder Zeitsteuerung Stopp anbieten; G1T kann dort Start anbieten.
Bei G2T-Plug-and-Play wird die Stoppaktion ausgeblendet. Die reinen
API-/Zustandshelfer sind gegenüber dem untersuchten H5-Stand vom 28.12.2026 nach
Entfernung der Build-Dateinamen identisch. Andere Dateinamen werden nicht als
neue Funktion gezählt. Zusätzliche Bridge-Freigaben benötigen den Praxistest;
Rohstatus und vorhandene Regeln bleiben unverändert.

## Fehlercodes und Neustart: keine neue Wallbox-Freigabe

`DeviceHelper.getErrorNameBy` bei `0x2315164` liefert dieselben 40
Code-/Namenspaare wie die bereits eingebundene 7.4.6-Tabelle. Der allgemeine
Rückgabefall für unbekannte Codes ist kein zusätzlicher Code.

`RealTimeFailureBloc._onReconnectDevice` bei `0x273c918` ruft weiterhin
`SettingsApi.submitEvent` bei `0x2713e94` auf: POST auf
`/internal/v1/ess/{sysSn}/events` mit `type: RESTART`. Das ESS-Ziel darf nicht
als eigener Wallbox-Reset ausgegeben werden. Auch die aktuellen untersuchten
Wallbox-Module belegen keinen neuen CP-/Wakeup-, Firmware- oder Modbus-TCP-
Steuerweg. Es wurden für diese Untersuchung keine Gerätebefehle ausgeführt.
