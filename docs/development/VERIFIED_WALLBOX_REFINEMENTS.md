# Portalname und Korrekturen an G2T-Energieübergängen

## Belegte Aufrufkette für Namen

Der offizielle Wallbox-Client ruft `PUT /internal/v1/device/{WallboxSN}/basic-info`
mit `nickName` und `platform: chargingPile` auf. Die Eingabe ist auf 32 Zeichen
begrenzt; Details werden über `GET /internal/v1/ev-charger/{WallboxSN}` gelesen.
Quellen und Hashes stehen in [H5_SOURCES.json](H5_SOURCES.json) und den
[H5-Befunden](H5_WALLBOX_FINDINGS.md). Ein externer G2T-Namenswechsel wurde in
Inventar und Detailantwort beobachtet. Ein eigener Live-PUT der Bridge fehlt noch.

Die neue Textentität bietet nur einen ausdrücklichen Auftrag. Vorher werden
Seriennummer, bekanntes Modell und gegebenenfalls Wechselrichterbezug geprüft.
Der PUT sendet ausschließlich den Namen und das festgelegte Plattformmerkmal.
Eine frische Detailantwort muss danach Gerät und Namen bestätigen. Bei unklarer
Übertragung gibt es keinen automatischen Wiederholungsversuch. Ein bereits
passender Name erfordert keinen PUT. Lokale HA-Identitäten bleiben unverändert.
Die bisherige Informationsentität bleibt zur Kompatibilität erhalten.

Ein laufender Inventarabruf darf nach einer zwischenzeitlich abgeschlossenen
Umbenennung keinen alten Namen zurückschreiben. Revisionen umfassen Beginn und
Ende des serialisierten Auftrags. Aufträge anderer Wallboxen bleiben getrennt.

## Energieübergänge

Die Auswertung echter G2T-Antwortfolgen belegt:

- Ein positiver schneller Zähler kann in der ersten Nicht-Ladeantwort noch
  weitergestiegen sein. Dieser empfangene Wert darf nicht übergangen werden.
- Bei einer kurzen Phase mit `InsufficientPower` kann derselbe schnelle Zähler
  weiterlaufen. Das ist kein hinreichender Beleg für einen Abschluss; der
  vorherige letzte Ladewert bleibt bei positivem, nicht zurückgesetztem Zähler stehen.
- Ein echter Zählerreset oder bestätigter anderer Abschlusszustand bleibt
  wirksam. Verzögerte ältere Energiefelder werden weiter konservativ behandelt.

Es wird keine Energie integriert oder aus Tageswertdifferenzen erzeugt. Die
Originalzustände bleiben sichtbar. Tests verwenden synthetische Angaben und
enthalten keine privaten Aufzeichnungen.

## Diagnoseänderungen

Kurze Änderungen bestehender Fensterfreigaben, Zeiten, Modi/Stromwerte,
Ladeeinstellung und Phasenwahl lösen eine Vergleichsaufnahme aus. Unveränderte
Zustände bleiben auf eine Aufnahme pro Minute begrenzt. Es entstehen keine neuen
Hintergrundabfragen und keine Freigaben für unbekannte API-Funktionen.

## Ergänzungen aus der Nachkontrolle

Weitere G2T-Antwortfolgen belegen einen Tages-/Jahreswechsel mit zunächst fehlenden
älteren Energiefeldern, einen späteren schnellen Sitzungsreset und einen nochmals
verzögerten älteren Endwert. Die bestehende Speicherung verhält sich in dieser
Folge richtig; zusätzliche synthetische Regressionstests sichern das ab. Auch
ein einzelner `NotInsertedGun`-Status wird weiterhin unverändert dargestellt und
nicht als Beweis tatsächlichen Absteckens bezeichnet.

Zuvor fehlende Berichte wurden erst nach dem Tageswechsel gemeinsam sichtbar.
Das belegt eine verzögerte Bereitstellung, aber keinen festen Nacht-Job der API.
Die Berichtsintervalle können länger als die tatsächliche Leistungsaufnahme sein.
Weder fehlende Berichte noch deren Anfangs-/Endzeiten ersetzen Live-Zähler oder
die Beobachtung realer Ladeleistung.

`charge_report.retrieval` ergänzt dafür lokale Abruf-/Cache-Metadaten. Ein
Cache-Treffer verändert den Zeitpunkt des letzten tatsächlichen Abrufs nicht.
Fehler und unerwartete Strukturen werden separat markiert; Altersangaben bleiben
vor einem passenden Ereignis unbekannt. Die neuen Metadaten enthalten keine
Gerätekennungen, Berichtszeiten oder Energiemengen. Der bisherige Fünf-Minuten-
Cache, die bestehende Pagination, Energiequellen und Fehlerbehandlung bleiben
unverändert. Insbesondere gibt es keine zusätzlichen Portalaufrufe und keinen
automatischen Schreib- oder Wiederholungsauftrag.

## Belegter G2T-Schreibumfang

Ein privater Chrome-Netzwerkmitschnitt vom 01.01.2027 zeigt den vollständigen
Webportal-PATCH an `ess/{WechselrichterSN}`: Die einzige Wurzel ist `evCharger`,
mit dem gesamten ausgewählten Wallbox-Objekt. Wechselrichter-, Batterie- und
WLAN-Bereiche sind nicht enthalten. Die privaten Kennungen und die Original-
Nutzlast werden nicht im Repository gespeichert; Tests verwenden synthetische
Werte und prüfen diese Komponentengrenze.

Für eine einzelne, eindeutig zugeordnete `SMILE-G3-EVCT11/S` mit G2T-Profil und
direkter `evCharger`-Liste wird dieselbe Grenze für vorhandene Einstellungs- und
Zeitfenster-Schreibpfade verwendet. Unbekannte Felder innerhalb der Wallbox
bleiben erhalten. Die vollständige Konfiguration wird weiterhin vor jedem
Auftrag frisch gelesen; Schreibsperren, Validierung und No-op-Erkennung bleiben
wirksam. Nach Ablehnung/Timeout gibt es keinen breiteren zweiten Schreibversuch.

Der Mitschnitt belegt nicht den Teil-PATCH für G1T, andere Modelle oder mehrere
Wallboxen. Diese Fälle behalten den bisherigen Umfang; `settings_write_scope`
nennt die Auswahl und den festen Grund. Insbesondere wird keine einzelne
Wallbox aus einer Mehrfachliste herausgeschnitten.

In nicht kundenspezifischen Fenstern fehlt im Webportal-Schreibauftrag teilweise
`chargeCurrent`, während es in zurückgelesenen Daten weiterhin vorhanden sein
kann. Die Bridge normalisiert dies nicht durch Löschen oder Erfinden von Feldern.
Erhalten bleibt die empfangene Struktur; ein ausdrücklicher Stromauftrag ist
davon getrennt.

Die vorherigen Praxisaufnahmen bestätigen Aus/Ein in beiden Richtungen und den
Erhalt der drei Zeitfenster mit dem älteren vollständigen Bridge-PATCH. Sie sind
kein Live-Test des neuen Schreibumfangs. Der entsprechende Test nach Installation
des Teststands steht unter T20 im [Testplan](LIVE_CHARGE_TEST_PLAN.md).

## Diagnose-Timer nach dem Start

Nach einem neuen Aufzeichnungsabschnitt blieb eine optionale Diagnoseaufnahme
im Mitschnitt mehrere Minuten alt, während Live-Status und Konfiguration
weiterliefen. Der Timerkonflikt ist mit den Produktionsmethoden reproduziert:
Ein erster Abruf nach etwa 15 Sekunden setzt die nächste Freigabe auf etwa
315 Sekunden nach Setup. Der unabhängige 300-Sekunden-Timer kommt zu früh und
überspringt den Abruf; erst sein nächster Termin kann wieder lesen. Auch kleine
Terminabweichungen können dadurch einen ganzen Takt kosten.

Die lokale Timerprüfung erfolgt deshalb alle 30 Sekunden. Die unveränderte
Fälligkeitsprüfung erlaubt weiterhin frühestens nach 300 Sekunden einen neuen
Batch. Der 15-Minuten-Aufschub bei HTTP 429 sowie Abschaltung, Authentifizierung,
laufende Abfrage und Begrenzung der GETs bleiben wirksam. Tests simulieren den
tatsächlich registrierten Timer mit Startversatz, Terminabweichungen und
Rate-Limit-Pause. Der neue Prüftakt ist im Diagnose-Schnappschuss ausgewiesen.

## Beobachtete Manuell-/Plug-and-Play-Felder

Neugeladene G2T-Antworten bestätigen Manuell mit `chargeMode: 4` und 6 A sowie
Plug and Play mit `chargeMode: 4` und 10 A. Nach der gespeicherten Rückkehr zur
Zeitsteuerung fehlen die allgemeinen Modus-/Stromfelder wieder; die drei
Zeitfenster bleiben vollständig erhalten. Die im ungespeicherten Formular
weitergezeigten 10 A sind nur ein Frontend-Befund. Getrennte serverseitige
Manuell-/Plug-Speicher sind damit nicht belegt; keine zusätzlichen Entitäten
oder synthetischen Standardwerte werden eingeführt.

## Start und Stopp

Der analysierte offizielle Client und die Bridge verwenden
`POST /internal/v1/ev-charger/{WallboxSN}/events` mit `control: START` oder `STOP`.
Die Freigaberegeln sind nicht in allen Zuständen identisch. Dieses Update erweitert
die bestehenden Bridge-Freigaben nicht. Ein Browser-/App-Auftrag erzeugt keinen
neuen lokalen Bridge-Auftrag und damit keine zugehörige Befehlsrückmeldung.

Der nächste gezielte Bedientest muss die vorhandenen Bridge-Tasten verwenden:
[T19 im Testplan](LIVE_CHARGE_TEST_PLAN.md). Status, reale Leistung und
Ladebefehl-Rückmeldung werden getrennt geprüft. Die konkurrierende YAML ist eine
separate Steuerung; sie wird durch dieses Update nicht geändert.

## Validierung und Grenzen

Der [automatische Prüflauf](AUTOMATIC_API_CHECK.md) verbindet bekannte lesende
Abfragen mit journalgestützten Ein-Feld-Versuchen an einer passenden einzelnen
G2T. T25 ersetzt einen Teil der wiederholten manuellen Eingaben. Die Sicherung
wird vor einem Schreibversuch lokal gespeichert; Ziel und Rückstellung werden
getrennt nachgewiesen. Fehlende Rücklesung, neue fremde Werte, Fahrzeuganschluss,
Authentifizierung und HTTP-429-Pause verhindern weitere Versuche. Ein Neustart
startet nur die Wiederherstellung einer offenen Sicherung. Der erste echte
HA-/Portal-Durchlauf steht aus; die automatisierten Fehlersimulationen prüfen
auch Abbruch, Speicherfehler, konkurrierende Änderungen und Wiederanlauf.

Die [APK-Nachanalyse 7.4.14](APP_7_4_14_FINDINGS.md) ergänzt eine gezielte
manuelle Modellkatalog-Diagnose und eine optionale Siebentages-Energieentität.
Letztere nutzt vorhandene GETs, prüft datierte Vollständigkeit, Summe, Frische,
Zuordnung und Kalendergrenzen und bleibt zunächst deaktiviert. Zuordnungen,
Modelle, Stromgrenzen und Start-/Stoppfreigaben werden aus der Katalogantwort
nicht verändert. Die ersten produktiven Leseversuche stehen unter T22/T23.

Abgedeckt sind Namensvalidierung, Zuordnung, exakte PUT-Nutzlast, frische
Rücklesung, Ablehnung/unklare Annahme ohne Retry, Datenschutz, Namensmetadaten,
Dashboard-Auflösung sowie die Energie- und Diagnoseübergänge. Die Prüfungen
ersetzen keinen eigenen Live-Umbenennungstest auf G1T/G2T und keinen vollständigen
Home-Assistant-Frontendtest. Insbesondere bleibt der frühere `_context`-Hotfix erhalten.
