# Fehlerbehebung und Diagnose-ZIP

[Übersicht](README.md) · [Installation](installation.md) · [Bedienung](bedienung.md)

## Häufige Fragen

| Problem | Was prüfen? |
| --- | --- |
| Nach dem Update erscheint die Integration nicht | Home Assistant vollständig neu starten. Bei manueller Installation den Pfad `custom_components/alphaess_portal_bridge` kontrollieren. |
| Dashboard fehlt | Die Option **Wallbox-Bridge-Dashboard anzeigen** prüfen; gegebenenfalls Browseransicht neu laden. Die Integration kann unabhängig vom Dashboard funktionieren. |
| Home Assistant bleibt mit 0.6.1.5 bei „Wird geladen …“ hängen; Protokoll meldet `dict` ohne `parent_id` oder `user_id` | Die Wechselrichter-Diagnose kann den internen Zustandskontext von Home Assistant überschreiben. Auf eine korrigierte Bridge-Version aktualisieren und Home Assistant neu starten. Vorübergehend im abgesicherten Modus starten und die Entität **Wechselrichter-Diagnose** für jede betroffene Wallbox deaktivieren; anschließend normal neu starten. Nach dem Hotfix kann sie wieder aktiviert werden. |
| Aufmerksamkeit erforderlich / Anmeldung abgelehnt | Die erneute Authentifizierung des vorhandenen Eintrags öffnen. Eine AlphaESS-Sperrfrist zuvor abwarten. Nicht löschen und laufend neu einrichten. |
| Nach Wechselrichtertausch keine Verbindung | Ab 0.6.1.3 die automatische Geräteerkennung verwenden. Bei bereits pausierter Anmeldung einmal die Zugangsdaten erneut bestätigen. [Vorgehen](installation.md#nach-einem-wechselrichtertausch). |
| Start/Stopp fehlen oder sind unavailable | Bei G2T **Manuell**, Fahrzeuganschluss, Ladestatus und Portal-Verbindung prüfen. Der Button-Zustand allein ist keine Ladebestätigung. |
| App-Änderung erscheint verzögert | Die Bridge fragt die Cloud ab. Einstellungsintervall und Portal-Verzögerungen abwarten; Live-Status und Einstellungen haben unterschiedliche Abfragetakte. |
| Heute geladen ist unbekannt | Profil und Datenquelle prüfen. G1T benötigt für den Ersatzwert eine eindeutig zugeordnete Anlage mit genau einer Wallbox und plausible Energiedaten. |
| Letzte Ladung fehlt bei G1T | Erwartetes Verhalten: Die vorliegenden G1T-API-Antworten liefern keine Sitzungsenergie. |
| Sieben-Tage-Diagramm fehlt oder ist leer | Verlaufshilfe öffnen. Recorder, Energiesensor und Langzeitstatistiken prüfen; nach neuer Einrichtung müssen erst Daten gesammelt werden. |
| Werte widersprechen einem Ladebericht | AlphaESS erstellt Ladeberichte teilweise stark verzögert. Live-Tageswert, Sitzungswert und späteren Bericht nicht als identische Quellen behandeln. |

## Portal-Verbindung und Wallbox-Diagnose unterscheiden

**Wallbox Bridge Verbindung** bewertet den Zugriff auf die AlphaESS-Cloud. Sie ist kein direkter Test der Leitung zwischen Wechselrichter und Wallbox.

**Status** und **Wallbox-Diagnose** werten die empfangene Geräteantwort aus. Eine erfolgreiche Live-Antwort ohne Statusangabe kann als fehlende Statusrückmeldung erkannt werden; die Kommunikationswarnung im Status erscheint nach zwei aufeinanderfolgenden solchen Antworten. Ein Cache-Treffer zählt nicht als neue Antwort. Daraus wird keine bestimmte elektrische Fehlerursache bewiesen.

| Beobachtung | Bedeutung |
| --- | --- |
| Portal-Verbindung gestört/getrennt | Aktuelle Portalabfragen fehlen oder schlagen fehl. |
| Keine Statusrückmeldung | Das Portal antwortet, liefert aber keinen verwertbaren Wallboxstatus. |
| Wallbox meldet Störung | Eine auswertbare aktuelle Antwort meldet einen Fehlerstatus. |
| 0 W | Kann bei Standby, beendetem Laden oder fehlender Ladefreigabe normal sein. |

Vorhandene Energie- oder Verriegelungswerte allein beweisen keine aktive Gerätekommunikation. Nach Abfragefehlern können zuletzt empfangene Werte zunächst stehen bleiben. Bei nicht auswertbaren oder veralteten Daten gibt die Diagnose keine sichere Entwarnung.

## Diagnose-ZIP herunterladen

Die Bridge zeichnet standardmäßig bis zu **24 Stunden** API- und Bridge-Verlauf lokal auf. Dafür muss die entsprechende Option eingeschaltet sein. Es müssen nicht erst 24 Stunden vergehen: Der Export enthält den bis dahin vorhandenen Zeitraum und bei leerem Verlauf eine bereinigte Momentaufnahme.

1. Den Fehler möglichst bei aktiver Aufzeichnung nachstellen. Uhrzeit, Einstellung und Aktion notieren.
2. Als **Home-Assistant-Administrator** das Dashboard **Wallbox Bridge** öffnen.
3. Unter **Einstellungen** auf **Diagnose als ZIP herunterladen** drücken. Eine zusätzliche Freigabe ist für diesen Dashboard-Download nicht nötig.
4. Fortschrittsanzeige und anschließende Übertragung abwarten. Keinen zweiten Export parallel starten.
5. Die Datei enthält Datum und Uhrzeit der Home-Assistant-Zeitzone, beispielsweise `alphaess-wallbox-diagnose_2026-12-09_18-30-00.zip`.

Die Erstellung kann je nach aufgezeichnetem Datenumfang und Hardware dauern. Beim Export werden für eine passend zugeordnete Anlage mit genau einer Wallbox zusätzlich sieben Kalendertage Energie für die Diagnose abgefragt. Das macht aus dem lokalen 24-Stunden-Verlauf keine Sieben-Tage-Vollaufzeichnung.

Für ein Ladeproblem sollte der gespeicherte Zeitraum die betroffene Ladung enthalten. Nach abgeschalteter Aufzeichnung oder längerer Wartezeit kann ein alter Fehler nicht nachträglich rekonstruiert werden.

### Wenn das Dashboard ausgeschaltet ist

1. Auf der Wallbox-Geräteseite **Erweiterte API-Diagnose freigeben** drücken.
2. Über das Menü des Integrationseintrags die normale Home-Assistant-**Diagnose herunterladen**.
3. Diese JSON-Datei als Text öffnen. Das Feld `advanced_archive_download` enthält den einmal nutzbaren Link; bei mehreren Wallboxen kann es innerhalb eines Wallbox-Abschnitts stehen.
4. Den relativen Pfad an die eigene Home-Assistant-Adresse anhängen und im angemeldeten Administrator-Browser öffnen.

Der Link gilt etwa **fünf Minuten**. Er ist selbst eine temporäre Freigabe: nicht öffentlich weitergeben. Bei Ablauf die Freigabe erneut auslösen und eine neue normale Diagnose herunterladen. Der normale JSON-Download und die erweiterte ZIP sind unterschiedliche Dateien.

### Download schlägt fehl

- Freien Speicher auf dem Home-Assistant-System prüfen. Für Aufzeichnung und ZIP-Erstellung wird lokaler Speicher benötigt.
- Administratoranmeldung und Erreichbarkeit derselben Home-Assistant-Adresse prüfen.
- Nach einem Frontend-Update die Dashboard-Seite vollständig neu laden; die mitgelieferte Downloadkarte muss aktuell sein.
- Bei einem alten Freigabelink dessen Ablauf beachten. Bevorzugt den direkten Dashboard-Download verwenden.
- Zeitpunkt und sichtbare Fehlermeldung notieren und die Home-Assistant-Protokolle der Bridge prüfen.

## Was enthält die ZIP?

| Datei | Inhalt |
| --- | --- |
| `diagnose.json` | Zusammenfassung und verfügbare Zusatzdiagnose |
| `api-uebersicht.json` | Letzte bereinigte Antworten und letzte Fehler je Abfragetyp |
| `api-verlauf.jsonl` | Zeitlicher Ablauf der Leseabfragen mit Status und Antwortverweis |
| `api-momentaufnahme.json` | Zusätzliche bereinigte Momentaufnahme, wenn keine API-Leseereignisse im Export vorliegen |
| `api-antworten.jsonl` | Bereinigte Portalantworten; identische Antworten werden nur einmal gespeichert |
| `bridge-verlauf.jsonl` | Verarbeitung, ausgewählte Datenquellen und Bridge-Ereignisse |
| `steuerung.jsonl` | Steuerungsaufrufe und Rückmeldungen |
| `portal-beobachtungen.json` | Zusätzliche Hintergrundbeobachtungen: empfangene Fähigkeitsfelder, Schemaänderungen sowie Fehlerkontext der zugeordneten Anlage mit Empfangszeitpunkten |

Ab 0.6.1.3 enthält der Export die Wallboxen des jeweiligen Konto-Eintrags. Gerätekennungen werden pseudonymisiert, damit Antworten trotzdem dem gleichen Gerät zugeordnet werden können. [Technische Details](technik.md#diagnosedaten).

Die zusätzliche Portalbeobachtung startet bei eingeschalteter Verlaufsaufzeichnung
nach ungefähr 15 Sekunden und läuft anschließend ungefähr alle fünf bis fünfeinhalb
Minuten. Ein lokaler Timer prüft die Fälligkeit alle 30 Sekunden; echte Abfragen
bleiben mindestens 300 Sekunden auseinander. So verschiebt der erste Startabruf
den nächsten Durchlauf nicht versehentlich um einen ganzen Fünf-Minuten-Takt. Sie liest
Geräteinventar und – bei eindeutig passender Anlage – Fehlerlisten sowie begrenzte
Fehlerdetails für Wallbox und Wechselrichter. Die Abfragen verwenden dieselbe
Portal-Sitzung und sind vom Ladestatusabruf getrennt. Bei nicht unterstützten
Zusatzquellen wird das Ergebnis in der Diagnose vermerkt; eine fehlgeschlagene
Fehlerabfrage bedeutet keine Entwarnung. Der ZIP-Download exportiert diese
Beobachtungen aus dem Hintergrund, ohne Fehlerquellen erneut abzufragen.

`sampling_interval_seconds` in `portal-beobachtungen.json` bezeichnet den
Mindestabstand echter Zusatzabfragen, `sampling_check_interval_seconds` den
lokalen Prüftimer. Längere Pausen bei Fehlern und Verzögerungen durch einen
ausgelasteten HA-Prozess bleiben möglich. Der Prüftimer selbst sendet keine
Portal-Anfrage, solange die bestehende Fälligkeitsprüfung sie nicht erlaubt.

### Wechselrichter-Diagnose

Auf der Geräteseite und im mitgelieferten Dashboard unter **Einstellungen** gibt
es eine eigene Kachel **Wechselrichter-Diagnose**. Sie zeigt ausschließlich die
Meldungen des eindeutig zugeordneten Wechselrichters. Wallbox-Status und
Wallbox-Diagnose bleiben davon unabhängig. Die Kachel-Details enthalten Codes,
Originaltitel, den Empfangszeitpunkt der letzten Fehlerliste und zuletzt
beobachtete Meldungen. Die gemeinsame Gerätecodetabelle der AlphaESS-App enthält
40 Zuordnungen. Stimmen Code und Herstellername einer Portal-Gerätemeldung
überein, zeigt die Bridge modellübergreifend eine kurze Erklärung und deren
Herkunft an. Zwei zusätzlich beobachtete Portalpaare sind separat gekennzeichnet.
Originalcode und Originaltitel bleiben erhalten; unbekannte Meldungen bleiben sichtbar.
Je Liste werden höchstens acht Meldungen in den Sensorattributen angezeigt;
die Anzahl zählt alle empfangenen Wechselrichtermeldungen. Die vollständige
empfangene Liste steht in der erweiterten Diagnose.

Ein fehlender oder abweichender Herstellername wird nicht durch einen vermuteten
Fehler ersetzt. Bei bekannter Nummer steht gegebenenfalls ein
`catalog_candidate` mit `verified_for_source: false` in den Details. Dieser Name
aus der App-Tabelle ist nur ein Vergleichshinweis für die Diagnose.

In der erweiterten ZIP erhält die Historie für zugeordnete Wechselrichter- und
Wallbox-Meldungen ebenfalls eine `code_interpretation`. Ein nur numerischer
G1T-/G2T-Livewert im Feld `faultCode` bekommt höchstens einen unbestätigten
`live_fault_catalog_candidate`. Die Verbindung zwischen diesem Live-Feld und der
APK-Tabelle ist weiterhin nicht allgemein belegt. Daraus wird weder ein anderer
Wallbox-Status noch eine Steuerungsaktion abgeleitet. Die allgemeinen API- und
Berechtigungsfehler von AlphaESS gehören zu einem eigenen Codebereich.

**Keine Meldung in letzter Portalabfrage** bedeutet nur, dass die empfangene Liste
leer war. Es bestätigt weder die Behebung einer Störung noch einen erfolgreichen
Neustart. Bei Abfragefehlern, unklarer Zuordnung, deaktivierter Aufzeichnung oder
einem Alter von mehr als 330 Sekunden wird keine aktuelle Anzahl angegeben.
Der Fünf-Minuten-Abruf ist keine Echtzeitüberwachung.

Die erweiterte ZIP enthält unter `optional_reads.sites[].fault_history` bis zu
32 zuletzt beobachtete Fehlerereignisse je Anlage. Nach einer leeren Liste bleiben
diese mit ihren ursprünglichen Empfangszeiten erhalten. Die Historie im Speicher
gilt für den laufenden Aufzeichnungsabschnitt und wird bei erfolgreichen Abfragen
nach spätestens 24 Stunden bereinigt; nach einem Bridge-/HA-Neustart beginnt sie
neu. Ältere Aufzeichnungen bleiben innerhalb der regulären ZIP-Verlaufsfrist
auswertbar. Frühere Meldungen sind kein Nachweis weiterhin aktiver Störungen.

Für noch nicht erfasste Details werden höchstens drei Abfragen je Durchlauf
verteilt, auch wenn die ursprüngliche Meldung inzwischen nicht mehr in der Liste
steht. Die API fragt Details nur über Gerät und Code ab. Eine später empfangene
Detailantwort wird deshalb mit eigenem Empfangszeitpunkt gespeichert und nicht
als gesicherter Detailinhalt des früheren Ereignisses ausgegeben. Der normale
JSON-Diagnosedownload enthält hierzu nur Verfügbarkeit und Anzahl, keine
Fehlertexte oder Gerätekennungen. Die ZIP verwendet auch für die Fehlerhistorie
die bestehende Bereinigung persönlicher Daten.

Zusätzlich werden direkte Gerätedetails, Ladeeinstellungen, erweiterte
Einstellungen und sieben Kalendertage Energie je bekannter Wallbox untersucht.
Das ergänzt den möglichen Anlagen-Gesamtwert, ohne Energiesensoren auf eine noch
unbestätigte Quelle umzustellen. Ein Firmware-Scan oder Update wird nicht ausgelöst.

### Vorbereitung offener Funktionstests

`portal-beobachtungen.json` enthält zusätzlich `pending_test_observations`, je
Wallbox mit Empfangszeit und `observation`. Bei unverändertem Zustand entsteht
höchstens eine Vergleichsaufnahme pro Minute; Status-, Quellen- oder
Konfigurationslesewechsel werden zusätzlich erfasst. Änderungen an Freigaben,
Zeiten, Modus und Strom der vorhandenen Zeitfenster sowie Ladeeinstellung und
Phasenwahl lösen ebenfalls eine Aufnahme aus. Dafür werden keine zusätzlichen
API-Abfragen gesendet. Auch bei fehlgeschlagener
Konfiguration können vorhandene Statuswerte beobachtet werden, ausdrücklich mit
`configuration_read_ok: false`, ohne das letzte gültige Feldschema zu löschen.

- **Energie:** Tatsächlich vorhandene Sitzungs-/Tageskandidaten aus System und
  ausgewählter Statusantwort. Fehlend, `null`, echte Null, negative und ungültige
  Werte sind getrennt. Systemfelder wie `ev1_chgenergy_real` werden keiner Wallbox
  ohne Nachweis zugeordnet und ändern keinen produktiven Energiesensor.
- **Statuszeit:** `statusTs` bleibt getrennt vom Empfangszeitpunkt. Für naive
  Zeitangaben wird keine Zeitzone angenommen; numerische Angaben erhalten ohne
  Einheitenbeleg keine automatische Datumsinterpretation.
- **Bedienregeln:** Unterschiede zwischen den aktuellen App-Regeln und den
  bestehenden Bridge-Freigaben werden nur verglichen. Daraus werden keine
  zusätzlichen Start-/Stoppbefehle freigeschaltet.
- **Zeitfenster und Abfragen:** Empfangene/erwartete Anzahl, aktive Fenster,
  Konflikte und Live-Wiederholungsmetadaten helfen bei der nächsten Auswertung.
  Vorhandene Schutzprüfungen für unvollständige Listen bleiben bestehen.
- **Portalname:** Ausdrückliche Umbenennungsaufträge und ihr Rückleseergebnis
  stehen als `portal_name_feedback` im Kontrollverlauf. Namen werden
  pseudonymisiert, auch wenn sie in einer Fehlermeldung wiederholt werden.
  HTTP-Annahme allein bestätigt den neuen Namen nicht.
- **Offene Quellen:** Legacy-Sitzungsenergie, EV1–EV4-Firmware
  und Teilstrukturen bleiben ausdrücklich als ungeprüfte Tests gekennzeichnet.
  Eine Bridge-ZIP kann keine Antworten eines nicht abgefragten App-Endpunkts
  ersetzen. Dafür kann zusätzlich ein regulärer App-Mitschnitt erforderlich sein.

Der Kontrollverlauf enthält bei geänderten Ergebnissen `settings_field_read_back`
mit den Soll-/Istvergleichen des letzten Einstellungsauftrags. Solche Werte
bleiben der erweiterten Diagnose vorbehalten. Die normale HA-Diagnose enthält
weiterhin keine benutzerdefinierten Namen oder Soll-/Ist-Zeitwerte. Portalnamen
werden auch in bekannten begleitenden Freitexten bereinigt bzw. pseudonymisiert.

Für neue G1T-/G2T-Vergleiche möglichst mindestens zehn Minuten einer laufenden
Ladung sowie Einstecken, Start und Stopp aufzeichnen. Unbekannte API-Felder bleiben
in den bereinigten Antworten erhalten. Ein empfangenes Fähigkeitsflag allein
schaltet keine neue Bedienfunktion frei. [Befunde und konkrete Tests](development/APP_API_FINDINGS.md).

Vor einem tatsächlichen G2T-Einstellungs-PATCH enthält der Kontrollverlauf
`settings_write_scope`. `wallbox_component` bezeichnet den belegten Einzel-G2T-
Schreibumfang; `full_configuration` mit festem `reason` erklärt, warum für eine
abweichende Struktur der bisherige Umfang verwendet wird. Der Eintrag ist nur
die Auswahl der Nutzlast und keine Annahme- oder Ausführungsbestätigung.
Bei unveränderten Sollwerten wird kein neuer Schreibumfangseintrag erzeugt.
Diese Metadaten enthalten keine Namen, Seriennummern oder Einstellungswerte.

### Ladeberichte: fehlend, verzögert oder aus dem Cache

Unter `charge_report.retrieval` nennt die Diagnose den letzten tatsächlichen
Abrufversuch, den letzten erfolgreichen Abruf, das Alter des gespeicherten
Berichtsstands und die verbleibende Cache-Laufzeit. Altersangaben sind Sekunden
seit dem jeweiligen Ereignis im laufenden Bridge-Prozess; vor dem ersten Abruf
bleiben sie `null`. Ein Cache-Treffer setzt diese Altersangaben nicht zurück.

`last_request_result` unterscheidet `not_requested`, `pending`, `received`,
`unexpected_shape`, `request_failed` und `cancelled`. `received` kann auch eine
gültige leere Liste sein. Ein fehlgeschlagener Abruf kann einen älteren Cache
zurücklassen; der bleibt über sein Alter als solcher erkennbar. Eine unerwartete
Antwortstruktur gilt nicht als erfolgreich bestätigte leere Berichtsliste.
Die bisherige Abruf-, Cache- und Fehlerbehandlung bleibt erhalten.

`today_report_state: no_report_for_day` bedeutet weiterhin nur, dass im
vorliegenden Stand kein Bericht mit heutigem Beginn vorhanden ist. Es ist kein
Nachweis einer ausgebliebenen Ladung. Berichte können erst am Folgetag gebündelt
erscheinen. Eine verbleibende Cache-Laufzeit von 0 bedeutet nur, dass der nächste
reguläre Abruf den Cache nicht wiederverwenden darf, nicht automatisch einen
Fehler. Es entstehen keine zusätzlichen API-Abfragen und keine neuen
Energiequellen. Die neuen Metadaten enthalten keine Berichtszeiten,
Energiemengen, Namen oder Gerätekennungen.

## Automatischer API-Prüflauf ohne Fahrzeug

Der Teststand ergänzt auf der Home-Assistant-Geräteseite den Diagnoseknopf
**API-Prüflauf ohne Fahrzeug** und den Sensor **API-Prüflauf**. Damit lassen sich
mehrere Portal- und Einstellungsvergleiche in einem Lauf aufzeichnen. Der erste
reale Durchlauf in Home Assistant steht noch aus; die bisherigen Prüfungen
verwenden einen simulierten Portalserver.

1. Auto vollständig abstecken und die Option zur API-Verlaufsaufzeichnung
   einschalten. Eine Portal-Anmeldung muss verfügbar sein.
2. In HA **Einstellungen → Geräte & Dienste → AlphaESS Wallbox Bridge → Gerät**
   öffnen und **API-Prüflauf ohne Fahrzeug** einmal drücken.
3. Während des Laufs das Fahrzeug nicht anschließen und App-/Portal-Einstellungen
   nicht parallel ändern. Neue Schreibaufträge der Bridge für diese Wallbox
   werden währenddessen abgelehnt; vor dem Lauf wartende Aufträge werden
   anschließend nicht verspätet ausgeführt. Externe Steuerungen kann die Bridge
   nicht sperren. Der Lauf ist auf acht Minuten begrenzt; eine laufende
   Übertragung und die abschließende Rückstellungsprüfung können nachlaufen.
4. Bei Bedarf denselben Knopf erneut drücken: abbrechen und Wiederherstellung
   prüfen. Integration und Netzwerk dafür eingeschaltet lassen.
5. Den Sensor **API-Prüflauf**, insbesondere **Wiederherstellung**, **Grund** und
   **Schritte**, prüfen. Danach die Diagnose-ZIP herunterladen. Die Auswertung
   benötigt keine weiteren manuellen Einstellungswechsel.

| Prüfbereich | Was automatisch geschieht |
| --- | --- |
| Zuordnung und Quellen | Frische ESS-Konfiguration, Wallboxdetails, Live-Status sowie bekannte Strategieantworten lesen |
| Energie | Sieben Tage, laufenden Monat und laufendes Jahr vergleichen; Monats- und Jahresdimension für begrenzte Zeiträume lesen |
| Noch unbestätigte Variante | `HOUR` als ausdrücklich experimentellen Leseparameter versuchen; Antwort oder Ablehnung aufzeichnen |
| Leistung | Tagesverlauf mit Fünf-Minuten-Intervall und vorhandener Anlagen-/HA-Zeitzone lesen, einschließlich Sommerzeitgrenzen |
| Modellkatalog | Bestehende ausdrückliche Katalogabfrage, falls für diese Zuordnung in der letzten Stunde noch nicht versucht |
| Geeignete einzelne G2T | Vorhandene Fenster einzeln aus-/einschalten, passende bestehende Modi oder Stromwerte vergleichen, vorhandene Phasenwahl und unterstützte Kabelverriegelung umstellen und jeweils zurückstellen |

Aktive Versuche sind auf eine eindeutig zugeordnete einzelne
`SMILE-G3-EVCT11/S` mit zurückgemeldetem G2T-Layout und `STANDALONE` beschränkt.
Das Portal muss wiederholt frisch **Nicht angeschlossen**, Entriegelung und
0 W melden. Ohne passende Voraussetzungen bleibt der Lauf lesend und nennt
den Grund. G1T erhält durch diesen Knopf keine Phasenschaltung oder anderen
neuen Schreibzugriff. Geprüft werden ausschließlich bereits vorhandene Felder;
der Lauf erzeugt keine fehlenden allgemeinen Modus-/Stromfelder und schaltet
auch nicht das letzte aktive Zeitfenster aus.

Vor jedem Schreibversuch wird das vollständige Ausgangsobjekt lokal in der
HA-Speicherung gesichert. Dann wird genau ein Feld verändert, frisch
zurückgelesen, zurückgesetzt und erneut zurückgelesen. **`original_read_back`**
bedeutet, dass die ursprünglichen Portalwerte wieder gelesen wurden. Es beweist
keine physische Ausführung durch Wallbox oder Fahrzeug. HTTP 200 allein
bestätigt weder eine neue Gerätefunktion noch eine erfolgreiche Rückstellung.

Bei **Wiederherstellung prüfen** / **`not_confirmed`** das Auto noch nicht
anschließen und die Einstellungen kontrollieren. Die Sicherung bleibt lokal
erhalten. Derselbe Knopf versucht beim nächsten Druck zunächst ausschließlich
die Wiederherstellung. Auch nach einem HA-Neustart wird nur diese offene
Wiederherstellung versucht, niemals ein neuer vollständiger Test. Ein weiterhin
angeschlossenes Fahrzeug, eine Portal-Sperre oder ein abweichender Fremdwert
verhindert das automatische Zurückschreiben. Fremde Änderungen werden nicht
mit der Sicherung überschrieben. Nach einem unklaren Auftrag ohne sichtbare
Änderung wird die ursprüngliche Antwort erst nach mindestens zwei Minuten
erneut als Abschluss geprüft; bei HTTP 429 gilt eine Pause von 15 Minuten.
Lässt sich der Ausgangszustand nicht bestätigen, bleibt die Meldung offen.

Der Knopf probiert keine beliebigen der mehreren hundert App-APIs durch.
Er verändert weder Installationsstrom, Rechte, Zuordnung, Firmware noch
Ladeeinstellung und sendet weder Reset noch START/STOP. Die lokale Sicherung
kann eine ausgefallene Cloud nicht ersetzen. Bestehende Ladeautomationen sind
ein separater Bestandteil; deren YAML wird durch den Prüflauf nicht bearbeitet.

Die ZIP enthält die Ergebnisse in `portal-beobachtungen.json` unter
`automatic_checks`, Fortschrittsereignisse im Bridge-Verlauf und bereinigte
Request-/Antwortbelege im API-/Steuerungsverlauf. Originale Gerätekennungen
und private Werte bleiben nach den bestehenden Exportregeln bereinigt; die
unbereinigte Rückstellungsdatei wird nicht in die ZIP übernommen. Der letzte
Status ist laufzeitgebunden, die aufgezeichneten Ereignisse liegen im lokalen
24-Stunden-Verlauf. Deshalb die ZIP nach dem Lauf sichern.

## Modellkatalog gezielt prüfen

Die neue Diagnoseaktion **Modellkompatibilität diagnostisch prüfen** steht auf
der Wallbox-Geräteseite bereit. Bei aktiver Diagnoseaufzeichnung führt ein Druck
genau einen GET auf den in APK 7.4.14 belegten Modellkatalog aus, mit den bereits
zugeordneten Wallbox-/Wechselrichterkennungen. Es ist keine neue Installation
und keine Eingabe weiterer Seriennummern erforderlich. Keine Timer-Abfrage:
höchstens ein ausdrücklicher Versuch je Zuordnung und Stunde im laufenden
Integrationsabschnitt. Während einer laufenden optionalen Diagnose oder einer
HTTP-429-Pause wartet die Aktion. Eine abgelehnte optionale Quelle wird nicht
als falsches Kontopasswort gewertet; es gibt keinen automatischen zweiten Versuch.

Nach dem Druck und der Rückmeldung die erweiterte ZIP herunterladen. Unter
`model_catalog_checks` in `portal-beobachtungen.json` stehen Ergebnis, rohe
bereinigte Antwort und Schemaprüfung. Das API-Ereignis heißt
`diagnostic wallbox model catalog`. Eine leere oder mehrdeutige Liste beweist
weder einen Defekt noch eine sichere Gerätefreigabe. `version` ist eine
Katalog-/Variantenangabe, keine nachgewiesene aktuelle Wallbox-Firmwareversion.
Die Aktion installiert, entbindet oder verschiebt kein Gerät und ändert weder
Modellerkennung noch Stromgrenzen oder Steuerfreigaben. Der erste reale
Lesevergleich mit der Bridge-Sitzung steht noch aus.

## Datierte Portalenergie

Die bereits vorhandene Quelle `energy_seven_days` ergänzt eine Prüfung unter
`validation`: genau sieben passende Kalenderdaten, eindeutige Datumszuordnung,
endliche nichtnegative Zahlen und passende `summary.evCharger`-Summe. Fehlend,
`null`, ungültig und gemeldete Null bleiben unterscheidbar. Rohe Antworten werden
nicht verändert. `response_request_params` gehört zur tatsächlich gespeicherten
Antwort; `request_params` kann nach einem gescheiterten neueren Abruf abweichen.
Die Kalendergrenzen und die Datumsbasis sind vermerkt. Alte Antworten bekommen
durch einen fehlgeschlagenen Abruf kein neues Empfangsdatum.

Der optionale G2T-Sensor **Portalenergie 7 Tage** verwendet nur einen frischen,
vollständigen Zeitraum und den gemeldeten Summenwert; keine Ersatzenergie und
keine nachträgliche Befüllung von HA-Statistiken. Nach deaktivierter Aufzeichnung,
Entladen, Zuordnungs- oder Datumswechsel ist eine passende neue Antwort nötig.
Die bisher beobachteten vorübergehenden Datumslücken um Mitternacht und negativen
Herstellerwerte werden damit nicht als erfolgreiche Nullmessung verdeckt.

## Datenschutz und Weitergabe

Die Diagnose wird **bereinigt und anonymisiert bzw. pseudonymisiert**: Bekannte Zugangsdaten und Tokens werden maskiert; bekannte persönliche Standort-, Installateur-, Netzwerk- und Installationsangaben entfernt oder entsprechend gefiltert. Das gilt beim Export auch für ältere gespeicherte Aufzeichnungen.

Frei vergebene Anlagen- und Gerätenamen werden ebenfalls pseudonymisiert. Bekannte
Namen und Adressen werden zusätzlich in Fehlertexten bereinigt, wenn diese sich
auf Angaben aus den empfangenen Geräte- oder Fehlerdaten beziehen.

Betriebsdaten wie Zeitpunkte, Lademodi, Leistung und Energiemengen bleiben erhalten. Neue oder unbekannte technische API-Felder sollen für die Fehlersuche sichtbar bleiben. Die ZIP ist deshalb eine technische Supportdatei und keine Zusicherung vollständiger Anonymität beliebiger künftiger API-Inhalte. Vor einer öffentlichen Veröffentlichung prüfen; für die Auswertung bevorzugt privat übermitteln. Passwörter und Freigabelinks nicht in ein öffentliches Issue kopieren.

## Support über Storion4you

Der Support zur Bridge findet im **[Storion4you-Projektthread](https://www.storion4you.de/thread/2020-alphaess-wallbox-bridge-f%C3%BCr-home-assistant-vorstellung/)** statt:

1. Im Forum anmelden und im Projektthread das Problem mit den Angaben unten beschreiben. Zum Schreiben und für private Nachrichten ist ein Forumkonto erforderlich.
2. Falls eine Diagnose benötigt wird, die ZIP aus dem betroffenen Zeitraum erstellen.
3. Mit der im Thread antwortenden Unterstützungsperson die private Übergabe absprechen und die Datei über eine **private Nachricht/Konversation im Forum** senden.
4. Wenn Dateigröße oder Forumrechte den Versand verhindern, im Thread nach einem geeigneten privaten Übertragungsweg fragen. Keine öffentlich zugänglichen Freigabelinks einstellen.

Die Diagnose-Datei nicht ungeprüft an den öffentlichen Forenbeitrag anhängen. Eine automatische Übermittlung findet durch den Download nicht statt. GitHub Issues sind für nachvollziehbare Softwarefehler und Verbesserungsvorschläge gedacht; allgemeine Einrichtungs- und Supportfragen bitte im Forum stellen.

## Einen hilfreichen Fehlerbericht schreiben

Für einen Supportbeitrag im Forum sind hilfreich:

- genaue installierte Release-/Prerelease-Version aus HACS und Home-Assistant-Version;
- Wallbox-Modell, Portalprofil sowie Software-/Hardwareversion, soweit verfügbar;
- erwartetes und tatsächliches Verhalten;
- Schritte zur Wiederholung, betroffene Uhrzeit und Zeitzone;
- Status und Leistung vor/nach der Aktion;
- Fahrzeugmodell, falls der Fehler eine Ladung betrifft;
- Ergebnis des Vergleichs mit AlphaESS-App/Portal.

Für einen eingegrenzten Softwarefehler gibt es zusätzlich eine Vorlage unter [GitHub Issues](https://github.com/wfa001/SMILE-EVCT11/issues/new/choose). Die ZIP weiterhin privat bereitstellen. Eine ZIP allein ohne Fehlerbeschreibung macht die Zuordnung unnötig schwer.
