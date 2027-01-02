# Dashboard und Bedienung der AlphaESS Wallbox

[Übersicht](README.md) · [Installation](installation.md) · [Probleme lösen](diagnose.md)

## Das automatische Dashboard

[Original-Screenshots: Wallbox, Verlauf, Zeitfenster und Geräteseite](screenshots.md).

Die Seitenleiste **Wallbox Bridge** öffnet die zur Wallbox passenden Ansichten. Bei mehreren Wallboxen zuerst ein Gerät auswählen. Nicht unterstützte oder vom Portal nicht zuverlässig gelieferte Einstellungen werden nicht als nutzbare Bedienung dargestellt.

| Ansicht | Inhalt |
| --- | --- |
| **Wallbox** | Aktuelle Ladeleistung, Status, Energieanzeigen, Fahrzeug-/Steckerzustand und Ladebedienung |
| **Verlauf** | Zwölf Stunden Leistung und Status; Zeitbalken für verfügbare Modus-/Phaseneinstellungen und Zeitfenster; Tagesenergie über sieben Tage bei passenden Statistiken |
| **Zeitfenster** | Gespeicherte Zeitrahmen und deren verfügbare Einstellungen |
| **Einstellungen** | Gerätekonfiguration, Modell/Seriennummer, Verbindung, Diagnose-ZIP und Dashboard-Vorlage |

Kurze Erklärungen lassen sich direkt neben den passenden Einstellungen aufklappen. Warnungen erscheinen bei entsprechendem Fehlerzustand.

Unter **Einstellungen** ergänzt die Bridge drei Informationssensoren:

- **Name im AlphaESS-Portal:** Der vom Hersteller gemeldete Gerätename. Der
  lokale HA-Gerätename und bestehende Entitätskennungen werden dadurch nicht
  geändert. Cloud-Umbenennungen werden bei der nächsten Geräteerkennung als
  Metadaten übernommen, ohne die Integration neu zu laden. Fehlt der Name oder
  ist er nicht eindeutig vorhanden, bleibt die Information gegebenenfalls unbekannt.
- **Einstellungsrückmeldung:** Der letzte Auftrag für Ladestrom, Lademodus,
  Phasenwahl oder Zeitfenster. In den Entitätsdetails steht für jedes betroffene
  Feld der Sollwert, der zuletzt zurückgelesene Istwert und das Ergebnis.
  Eine Teilübernahme bestätigt nicht den gesamten Auftrag. Die Rückmeldung gilt
  für gespeicherte Portalwerte, nicht für die physische Ausführung. Sie beginnt
  nach einem Integrations-/HA-Neustart ohne vorherigen Auftrag neu.
- **Zeitfensterprüfung:** Hinweise auf Überschneidungen aktiver Fenster,
  unvollständige Daten und bei G2T-Zeitsteuerung fehlende Freigaben. Die Prüfung
  ändert keine Zeiten, aktiviert keine Fenster und gibt keine zusätzlichen
  Schreibzugriffe frei. Bei fehlgeschlagener Konfigurationsabfrage ist sie nicht
  aktuell auswertbar.

Das Eingabefeld **Portalname ändern** steht unter **Einstellungen** im Bridge-Dashboard
und als Textentität auf der Geräteseite bereit. Es ändert ausdrücklich den gemeinsamen
Namen in AlphaESS-App und Webportal. Zulässig sind 1 bis 32 Zeichen. Die Bridge prüft
zuerst die Wallboxzuordnung und liest den Namen nach dem Schreiben erneut zurück.
Erst eine passende Antwort bestätigt die Änderung. Bei einer unklaren Übertragung
wird der Schreibauftrag nicht automatisch wiederholt; den tatsächlichen Portalnamen
prüfen. Die Attribute des Eingabefelds zeigen Annahme und Rückleseergebnis getrennt.
Lokale HA-Gerätenamen, Seriennummern und bestehende Entitäts-IDs bleiben erhalten.
Der Schreib-/Rückleseweg ist im Code getestet; ein eigener Praxistest an G1T und G2T
bleibt erforderlich.

Die Informationssensoren können über ihre tatsächlichen HA-Entitätskennungen
ausgelesen werden; eigene Umbenennungen der Entitäten werden im Dashboard berücksichtigt.

## Automatischer Prüflauf ohne Fahrzeug

Für eine zusammenhängende Diagnose ohne Auto gibt es auf der Wallbox-Geräteseite
den Knopf **API-Prüflauf ohne Fahrzeug** und den Sensor **API-Prüflauf**. Nach
Installation dieses Teststands das Auto abstecken, die Verlaufsaufzeichnung
einschalten und den Knopf einmal drücken. Währenddessen keine App-/Portalwerte
ändern und das Auto nicht anschließen. Erneutes Drücken hält den Lauf an und
prüft die Wiederherstellung. Anschließend den Ergebnisstatus prüfen und die
Diagnose-ZIP sichern. Umfang, Voraussetzungen und offene Wiederherstellung
erklärt die [Prüflauf-Anleitung](diagnose.md#automatischer-api-prüflauf-ohne-fahrzeug).

## Ladeeinstellung und Lademodus unterscheiden

Die **Ladeeinstellung** legt fest, wer den Ladevorgang auslöst. Bei G2T sind das **Manuell**, **Zeitgesteuertes Aufladen** und **Plug and Play**. Die Auswahl erscheint nur, wenn das Portal sie unterstützt.

Der **Lademodus** bestimmt die Nutzung von PV-Erzeugung, Speicher und Netz. Die Bezeichnungen können zwischen AlphaESS-App und Bridge leicht abweichen.

| Lademodus | Kurz erklärt |
| --- | --- |
| **Langsamladung** | PV-Überschuss nach Haus und Speicher. Der Speicher liefert keinen Strom fürs Auto. |
| **Schonladung / Standardleistung** | PV und Speicher versorgen das Auto; der Hausverbrauch hat Vorrang. |
| **Schnellladung** | Das Auto hat bei der Nutzung von PV und Speicher Vorrang vor Hausverbrauch und Speicherladung. |
| **Kundenspezifische Ladeleistung** | Laden mit dem eingestellten maximalen Strom je Phase; fehlende Leistung wird aus dem Netz ergänzt. |

Die ECO-Modi sind herstellerseitige Lademodi. Die Bridge bildet diese Auswahl ab und führt keine eigene PV-Überschussregelung aus. Aus „Schnellladung“ folgt keine Garantie für exakt null Netzbezug.

## Laden starten und stoppen

Bei G2T:

1. Fahrzeug anschließen.
2. **Ladeeinstellung → Manuell** auswählen.
3. Den gewünschten Lademodus und gegebenenfalls den kundenspezifischen Ladestrom wählen.
4. **Laden starten** drücken und Status sowie Leistung beobachten.
5. Zum Beenden **Laden stoppen** verwenden, sobald der Status das erlaubt.

Bei G1T richtet sich die Bedienbarkeit nach den vom Portal gelieferten Feldern und dem aktuellen Status; eine nicht vorhandene globale Ladeeinstellung wird nicht ergänzt.

Start/Stopp werden im G2T-Dashboard nur bei **Manuell** angeboten. Unter Zeitsteuerung oder Plug and Play entscheidet die gewählte Ladestrategie. Fehlender Fahrzeuganschluss, unpassender Status oder eine Verbindungsstörung können die Tasten ebenfalls sperren.

**Stopp im AlphaESS-Zeitmodus:** Die offizielle App warnt bei diesem Vorgang,
dass Ab- und erneutes Anstecken nötig sein kann, bevor die Zeitstrategie wieder
startet. Ein solcher Stopp ist deshalb nicht automatisch eine kurze Pause bis zum
nächsten Zeitfenster. Das Verhalten muss für die jeweilige Firmware geprüft werden.
Die Bridge erweitert ihre G2T-Tasten damit nicht auf den Zeitmodus und führt
keinen automatischen Neustart oder Wakeup aus.

**`unavailable` an einem Button beweist weder „lädt“ noch „gestoppt“.** Für Automationen den Ladestatus, die Portal-Verbindung und bei einem eigenen Start-/Stopp-Aufruf dessen [Ladebefehl-Rückmeldung](#ladebefehl-rückmeldung) prüfen. Die Bridge wiederholt einen unbestätigten STOP nicht ungefragt.

## Zeitfenster

- **G1T:** zwei bestätigte Fenster mit Aktivierung, Beginn und Ende. Keine erfundenen Modi oder Stromwerte je Zeitfenster.
- **G2T:** bis zu drei Fenster mit Aktivierung, Beginn, Ende und den vom Portal unterstützten Modi/Stromwerten.

Bei G2T zuerst **Zeitgesteuertes Aufladen** auswählen, damit die gespeicherten Zeitfenster die Ladesteuerung übernehmen. Ein ausgeschaltetes Fenster kann seine Uhrzeiten weiterhin anzeigen. Auch ein aktivierter Zeitrahmen beweist nicht, dass zu diesem Zeitpunkt tatsächlich geladen wurde.

Minutengenaue Zeiten im Format `HH:MM` sind möglich, auch wenn die Weboberfläche ein Viertelstundenraster zeigt. Das Speichern und Zurücklesen wurde geprüft; daraus folgt keine Zusage für jede Firmware-/Fahrzeugkombination. Überlappungen möglichst vermeiden; die Bridge erfindet keine zusätzliche Priorität zwischen Fenstern.

## Strom, Phasenwahl und Smart Mode

**Ladestrom (kundenspezifisch)** ist der maximale Strom je Phase, üblicherweise 6–16 A im unterstützten Portalprofil. Das Fahrzeug kann weniger Leistung aufnehmen. Die **Hausstrom-Einstellung** ist eine andere, installationsbezogene Einstellung und kein zweiter Ladestromregler.

Die **OBC-Phasenwahl** bei G2T ist eine gespeicherte Sollwahl für das Onboard-Ladegerät des Fahrzeugs. Sie misst nicht die tatsächlich stromführenden Phasen. Insbesondere belegt „2-phasig“ keine tatsächliche zweiphasige Ladung.

**G1T unterstützt keine Software-Phasenumschaltung.** Das API-Feld `obcPhase` wird dafür nicht als Steuerung oder Phasenmessung angeboten.

**Smart Mode** wird nur bei gemeldeter G2T-Unterstützung angeboten. Die Bridge verlangt beim Aktivieren eine dreiphasige OBC-Auswahl, keine aktive Zeitsteuerung und einen unterstützten ECO-Modus. Der automatische Ein-/Dreiphasenwechsel ist vom Hersteller für Langsamladung beschrieben; die vollständige physische Umsetzung ist nicht für alle Kombinationen bestätigt. Vor einer manuellen Wahl von einer oder zwei Phasen Smart Mode ausschalten.

## Energieanzeigen

| Anzeige | Bedeutung |
| --- | --- |
| **Heute geladen** | Tagesenergie. Bei G2T aus dem gemeldeten Live-Tageszähler; G1T kann die Energiebilanz einer eindeutig zugeordneten Anlage mit genau einer Wallbox verwenden. |
| **Aktuelle Ladung** (bisher „Aktuelle / letzte Ladesitzung“) | G2T: `sessionChargingAmount`, wenn das Feld geliefert wird. Der laufende Zähler geht nach Stopp laut API auf 0. Ohne dieses Feld bleibt `lastChargingAmount` als verzögerter aktueller/letzter Sitzungswert der Rückfallweg; die Quelle steht im Attribut. |
| **Letzte Ladung** | Letzter positiver G2T-Sitzungswert, lokal gespeichert. Verspätete Portal-Korrekturen werden übernommen; der Wert bleibt bei Tageswechsel und Neustart erhalten. |
| **Portalenergie 7 Tage** (optional, G2T) | Gemeldete Portal-Summe für heute und sechs vorherige Kalendertage. Datierte Tageswerte stehen in den Attributen; eine unvollständige oder ungültige Reihe ergibt keinen Messwert. |

**Portalenergie 7 Tage** ist zunächst deaktiviert und kann in der Entitätsliste
des Geräts aktiviert werden. Sie nutzt die bereits vorhandenen optionalen
Abfragen und benötigt aktive Diagnoseaufzeichnung. Die Aktualisierung erfolgt
ungefähr alle fünf bis fünfeinhalb Minuten; es entstehen durch die Entität keine
zusätzlichen Abfragen. Veraltete oder fehlgeschlagene Antworten werden nicht als
aktueller Messwert angezeigt. Die Reihe folgt der Zeitzone des zugeordneten ESS,
soweit diese eindeutig als gültige IANA-Zeitzone gelesen wurde, sonst dem HA-Datum.
Die Datumsbasis steht im Attribut. Der rollierende Wert darf beim Tageswechsel
fallen und ist **kein Gesamtzähler für das Energiedashboard**. Tages- und
Sitzungszähler sowie die bestehende Verlaufansicht bleiben unverändert.

G1T liefert nach den vorliegenden API-Daten keine Sitzungsenergie. Die beiden Sitzungsentitäten werden deshalb nicht angeboten. Energie wird nicht aus der Ladeleistung geschätzt. Die Tagesenergie einer Anlage wird nicht auf mehrere Wallboxen verteilt.

Die Entitätskennung der aktuellen Ladung bleibt erhalten; ein individuell vergebener Name kann weiterhin die alte Bezeichnung zeigen. Die Änderung der Bedeutung kann bestehende Automationen betreffen, die den bisherigen Sitzungswert nach Ladeende verwendeten: dafür „Letzte Ladung“ verwenden. Ein explizit ungültiger schneller Zähler wird nicht durch einen anderen Wert verdeckt. „Letzte Ladung“ behält bei einem schnellen Zählerreset dessen letzten positiven Wert; ein älterer niedriger Zwischenstand überschreibt ihn nicht. Höhere Abschlusswerte werden nachgeliefert übernommen, sofern sie nicht dem gespeicherten Wert vor Ladebeginn entsprechen. Ohne eindeutige Sitzungskennung bleibt die Zuordnung konservativ; kurze Unterbrechungen gelten nicht als sicherer Nachweis einer abgeschlossenen Stecksitzung.

Bei `InsufficientPower` und einem weiterlaufenden positiven schnellen Zähler bleibt
die bisherige letzte Ladung erhalten, etwa während einer kurzen G2T-Phasenpause.
Ein neuerer gültiger positiver Zähler in der ersten Antwort nach `Charging` wird
noch berücksichtigt. Diese abgeleitete Energieanzeige glättet den Rohstatus nicht.

Ladeberichte können stark verzögert erscheinen. Sie ersetzen keinen aktuellen Live-Energiezähler. Die früheren zusätzlichen Berichtssensoren gehören nicht mehr zur aktuellen Bedienoberfläche.

In einer G2T-Aufzeichnung wurden mehrere Berichte erst nach dem Tageswechsel
gemeinsam sichtbar. Das ist kein zugesagter nächtlicher Veröffentlichungszeitpunkt.
Fehlt ein Bericht, beweist das weder 0 kWh noch eine ausgebliebene Ladung. Auch
die Zeit zwischen Berichtsanfang und -ende kann Wartezeiten und Ladepausen
enthalten; sie ist keine gemessene Dauer der Energieaufnahme.

### Verlauf richtig lesen

Für die Sieben-Tage-Energieanzeige braucht Home Assistant einen passenden Energiesensor mit Langzeitstatistiken sowie dessen Recorder-Aufzeichnung. Direkt nach der Einrichtung fehlen zunächst Daten; alte Ladungen werden nicht nachträglich rekonstruiert. Die eingeklappte Verlaufshilfe erklärt fehlende Voraussetzungen.

Zeitbalken für Lademodus, OBC-Wahl und Fensterfreigaben zeigen **gespeicherte Einstellungen**, keine Messung der tatsächlich aktiven Phasen oder einer durchgehend laufenden Ladung.

## Ladebefehl-Rückmeldung

Ab 0.6.1.1 steht für G1T und G2T ein eigener Sensor für **Start-/Stopp-Aufträge** bereit:

| Rückmeldung | Bedeutung |
| --- | --- |
| Wird gesendet | Der Aufruf läuft. |
| Vom Portal angenommen | Das Portal hat den Auftrag angenommen; die passende Statusantwort fehlt noch. |
| Ausführung bestätigt | Eine passende, nach Annahme abgefragte Statusrückmeldung wurde beobachtet. |
| Nicht bestätigt | Innerhalb von 120 Sekunden kam keine passende Bestätigung. Das beweist keine Ablehnung. |
| Abgelehnt / Verbindung gestört / Übertragung unklar | Annahme oder Ausführung ist entsprechend dem Fehler nicht zuverlässig bestätigt. |

Die Attribute enthalten Befehl, Vorgangsnummer, Zeitpunkte und weitere Details. Eine Automation muss die Rückmeldung ihrem eigenen Aufruf zuordnen. Ein früheres „bestätigt“ bestätigt keinen neuen Auftrag. Nach Neustart beginnt die Anzeige mit **Kein Ladebefehl erfasst**.

Befehle, die direkt in AlphaESS-App oder Webportal ausgelöst wurden, erzeugen
keinen eigenen Bridge-Auftrag und damit keine neue Ladebefehl-Rückmeldung.
Die Bridge zeigt deren Auswirkungen weiterhin über Ladestatus und Leistung an.

Einstellungsänderungen, beispielsweise Lademodus oder Ladestrom, haben eine getrennte Rückleseanzeige **Im Portal bestätigt**. Sie bestätigt gespeicherte Portalwerte, keine physisch gemessene Leistung oder Phasenumschaltung.

## Gerätenamen und Entitäten

Neue automatisch erkannte Geräte heißen beispielsweise **AlphaESS Wallbox 123456**, mit den letzten sechs Stellen der Wallbox-Seriennummer. Vorhandene Geräte behalten ihren bisherigen Namen; selbst vergebene Gerätenamen werden im Dashboard berücksichtigt. Die vollständige Wallbox-Seriennummer steht auf der Geräteseite als Sensor **Serialnummer**.

Home Assistant bildet beim ersten Anlegen die Entitäts-ID aus Entitätstyp, Gerätename und Funktion. Ein mögliches Beispiel ist `sensor.alphaess_wallbox_123456_leistung`; Umbenennungen oder bereits vergebene IDs können die Schreibweise verändern. Für Automationen immer die tatsächlich angezeigte Entitäts-ID verwenden.

Intern werden Wallboxen über stabile Kennungen getrennt. Bestehende ältere Kennungen werden beim Update und Wechselrichtertausch erhalten, damit Historie und Automationen weiterverwendet werden können.

## Eigenes Dashboard

1. Im Bridge-Dashboard die Ansicht **Einstellungen** öffnen.
2. **Dashboard als Vorlage herunterladen** wählen.
3. In Home Assistant unter **Einstellungen → Dashboards** ein eigenes leeres Dashboard anlegen.
4. Dieses bearbeiten und den **Raw-Konfigurationseditor** öffnen.
5. Den vollständigen Inhalt der heruntergeladenen Vorlage einfügen, speichern und nach Wunsch ändern.

Menübezeichnungen können je nach Home-Assistant-Version abweichen. [Offizielle Dashboard-Anleitung](https://www.home-assistant.io/dashboards/dashboards/).

Die Vorlage enthält die zur eigenen Installation passenden Entitäts-IDs, keine Zugangsdaten oder temporären Downloadlinks. Der Exportlink gilt zehn Minuten; bei Ablauf die Bridge-Ansicht neu laden. Die eigene Kopie wird nicht durch Bridge-Updates überschrieben. Nach späteren Entitätsumbenennungen muss sie selbst angepasst oder erneut exportiert werden.

Das automatisch verwaltete Dashboard lässt sich über **Wallbox-Bridge-Dashboard anzeigen** in den Bridge-Optionen ausblenden. Es verschwindet aus der Seitenleiste, wenn es für alle Einträge ausgeschaltet ist. Entitäten und Automationen funktionieren weiter.
