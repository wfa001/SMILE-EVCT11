# Ladetest für eine aussagekräftige erweiterte Diagnose

Stand: 26. Dezember 2026. Manueller Testplan für den erweiterten Datensammler
aus PR #62. Er startet keine automatische Testsequenz. G1T und G2T werden in
getrennten Durchläufen untersucht; nur die am jeweiligen Modell unterstützten
Bedienelemente verwenden.

Ziel ist eine zusammenhängende Aufzeichnung von Einstecken, Befehlen,
Portal-Rückmeldungen, tatsächlicher Ladeleistung, Sitzungsenergie und Ladeende.
Die direkte Verbindung zwischen Wallbox und Wechselrichter bleibt bestehen.
Modbus-Abfragen, Firmwareänderungen, Reset und Entbinden gehören nicht dazu.

## Vorbereitung

- [ ] Eine Testversion mit dem Stand von PR #62 installieren und die Bridge starten.
- [ ] API-/Bridge-Verlaufsaufzeichnung eingeschaltet lassen und freien Speicher prüfen.
- [ ] Fahrzeug mit genügend freier Akkukapazität bereitstellen. Fahrzeug-Ladelimit notieren; Vollladen auf 100 % ist keine Voraussetzung.
- [ ] Datum, G1T/G2T-Profil, Bridge-Version und verfügbare Firmwareversionen notieren. Keine Seriennummern, Adressen oder Zugangsdaten in den Aktionszettel aufnehmen.
- [ ] Bisherige Lademodi, Phasenwahl und Zeitfenster notieren, damit die normale Ladung anschließend wieder eingerichtet werden kann. Genug Zeit bis zum Ende eines günstigen Tariffensters einplanen.
- [ ] Falls vorhanden, die unabhängige Shelly-Messung mitlaufen lassen; idealerweise Leistung je Phase erfassen.
- [ ] Andere Steuerungen sollen nicht unbemerkt gleichzeitig Einstellungen ändern. Eine benötigte Wakeup-Automation darf laufen; ihre Auslösungen und zusätzlichen Befehle mit Uhrzeit notieren. Dieser Plan belegt noch keine Kompatibilität mit einer bestimmten Wakeup-YAML.

Die Zusatzquellen werden etwa alle fünf Minuten gelesen. Deshalb jede
Ladeeinstellung möglichst **zehn Minuten** halten. Live-Status und bestehende
Bridge-Abfragen laufen in ihrem normalen Takt weiter. Nicht unterstützte
Zusatzquellen können in der ZIP als Fehler oder pausiert erscheinen; ihr
Fehlen ist keine Aussage darüber, ob das Fahrzeug lädt.

## Grundtest T01–T09

Immer nur eine Einstellung ändern. Start/Stopp in diesen Abschnitten im
manuellen Betrieb verwenden. Bei einem fehlgeschlagenen Befehl die Rückmeldung
abwarten; einen erneuten Versuch mit eigener Uhrzeit protokollieren.

| Erledigt | Test | Aktion | Beobachtungszeit / Auswertungsziel |
| --- | --- | --- | --- |
| [ ] | **T01 – Ausgangszustand** | Auto nicht angeschlossen; Ausgangseinstellungen erfassen. | 5–10 Minuten: Verbindung, Status, Energie-Ausgangswerte und Anlagenfehler. |
| [ ] | **T02 – Nur einstecken** | Manuellen Betrieb wählen, Auto anstecken, noch nicht starten. | 10 Minuten: Statusfolge, Fahrzeugerkennung, Verriegelung und mögliches Statuswechseln. |
| [ ] | **T03 – Start mit 6 A** | Unterstützten Modus für kundenspezifische Ladeleistung wählen, 6 A setzen und einmal starten. | 10 Minuten: Befehlsrückmeldung, tatsächlicher Start, Leistung und Energieentwicklung. Falls diese Einstellung nicht angeboten wird, als nicht durchführbar notieren. |
| [ ] | **T04 – Auf 10 A erhöhen** | Während der Ladung nur den Sollstrom auf 10 A ändern. | 10 Minuten: Portalbestätigung und gemessene Leistung mit Zeitversatz vergleichen. |
| [ ] | **T05 – Auf 16 A erhöhen** | Nur den Sollstrom auf 16 A ändern, soweit für die Anlage zulässig. | 10 Minuten: höhere Last, Stromgrenzen und Fehlerkontext beobachten. Andernfalls zulässigen Höchstwert notieren. |
| [ ] | **T06 – Unterbrechen** | Regulär stoppen, Fahrzeug angeschlossen lassen. | 10 Minuten: tatsächlicher Stopp, Status und Verhalten der Sitzungsenergie. |
| [ ] | **T07 – Erneut starten** | Mit derselben Einstellung wieder starten. | 10 Minuten: Wiederanlauf sowie Fortführung oder Rücksetzung der Energiezähler. |
| [ ] | **T08 – Natürliches Ladeende** | Gewünschte normale Ladeeinstellung wiederherstellen und bis zum Fahrzeug-Ladelimit laden lassen. | Ladeende ohne Stopptaste beobachten; danach weitere 30–60 Minuten angeschlossen lassen. Späte Energieänderungen mit erfassen. |
| [ ] | **T09 – Abstecken** | Kabel entfernen. | Weitere 10 Minuten: Status, Verriegelung und erhaltene oder verschwindende Energiewerte vergleichen. |

Bei T03–T05 keine bestimmte Wattzahl voraussetzen: Fahrzeug, tatsächlich
genutzte Phasen und Spannung beeinflussen die Leistung. Ein im Portal
gespeicherter Sollwert belegt noch keine physische Umsetzung. Eine G1T ohne
Sitzungsenergiesensor benötigt für den Test keinen solchen Sensor; maßgeblich
bleiben die tatsächlich gelieferten Rohfelder.

## Optionale Erweiterungen während des Durchlaufs

Diese Abschnitte nach T07 und vor dem abschließenden T08/T09 durchführen.
Nicht unterstützte oder zeitlich nicht mögliche Tests als ausgelassen markieren.

- [ ] **T10 – G2T-Phasenwahl:** Nur die vorgesehene, unterstützte Phasenwahl verwenden. Für den ersten Durchlauf regulär stoppen, auf einphasig umstellen, neu starten und zehn Minuten beobachten. Danach regulär stoppen, auf dreiphasig umstellen, neu starten und erneut zehn Minuten beobachten. Tatsächliche Leistung je Phase mit dem Sollwert vergleichen. Kein Umschalten über Sicherungen. **Bei G1T entfällt dieser Test; sie unterstützt keine Software-Phasenschaltung.** Ein Wechsel während laufender Ladung ist ein späterer eigener Versuch und nicht Teil dieses ersten Durchlaufs.
- [ ] **T11 – Lademodi:** Die tatsächlich angebotenen Modi einzeln testen, beispielsweise Schon-/Standardladung, Schnellladung und kundenspezifische Ladeleistung. Jeweils zehn Minuten halten und nur den Modus ändern. Bei Zeitsteuerung gehört der Lademodus zum jeweiligen Zeitfenster; Start/Stopp-Buttons sind dort kein manueller Testweg.
- [ ] **T12 – Zeitsteuerung:** Einen echten Start und Stopp an einer Zeitfenstergrenze aufzeichnen, vorzugsweise mit einem vorhandenen Zeitfenster. Jeweils ausreichend Zeit davor und danach erfassen. Falls ein eigenes Testfenster eingerichtet wird, bisherige Einstellungen danach wiederherstellen. Der Sammler selbst garantiert weder automatisches Fertigladen noch ein Tarifende.

Optional kann nach einer bestätigten Einstellung derselbe Wert nochmals über
eine unterstützte Bedienung angefordert werden. Notieren, ob dabei überhaupt
ein Auftrag ausgelöst wurde. Nur dann lässt sich die Rückmeldung „Bereits im
Portal gesetzt“ prüfen; manche Bedienelemente senden bei unverändertem Wert
keinen neuen Auftrag.

## T14 – Start nach Ruhephase ohne und mit bestehendem Wakeup

Optionaler, beaufsichtigter Vergleich für ein Fahrzeug mit bekanntem
Wiederanlaufproblem. Diesen Test getrennt von T10–T12 planen: Zwischenzeitliche
Ladungen, Phasenwechsel oder andere Befehle würden die Ruhephase verändern.
Es wird kein Wallbox-Reset ausgelöst. Die Verbindung zum Wechselrichter und
die vorhandene Verkabelung bleiben bestehen.

- [ ] **Vorbereiten:** Manuellen Betrieb und einen unterstützten Modus mit ausreichendem zulässigem Sollstrom wählen. Ladebedarf und Fahrzeug-Ladelimit prüfen. Ladung regulär stoppen, Fahrzeug angeschlossen lassen und normalen geschlossenen CP-Zustand prüfen.
- [ ] **A – Ohne externen Wakeup:** Nur für diesen beaufsichtigten Abschnitt die automatische externe Wakeup-Auslösung pausieren; den CP-Kontakt selbst im normalen verbundenen Zustand belassen. Fahrzeug ungestört ruhen lassen, beispielsweise 60–90 Minuten. Diese Wartezeit ist eine Testbedingung, kein sicherer Nachweis des Fahrzeug-Schlafzustands. Öffnen/Entriegeln, Fernbedienung und Fahrzeug-App währenddessen vermeiden; weitere Zugriffe oder Wakeup-Auslöser notieren.
- [ ] Danach genau einen normalen Start über die Bridge anfordern. Rückmeldung, Status und unabhängige Leistung zehn Minuten beobachten. Keinen weiteren Start, Moduswechsel oder CP-Impuls unbemerkt dazwischenschieben.
- [ ] **B – Bestehenden Wakeup vergleichen:** Falls keine Ladung beginnt, den vorhandenen erprobten externen Wakeup kontrolliert wieder verwenden. Zeitpunkt von Auslösung, CP-Rückkehr und tatsächlichem Ladebeginn notieren; verfügbaren HA-Automationsverlauf sichern. Keine neuen Hardware- oder API-Resetversuche.
- [ ] Normale Wakeup-Automatik und gewünschte Ladeeinstellungen wiederherstellen. Zeitpunkt und Ergebnis einschließlich eines möglichen Fehlschlags ins Aktionsprotokoll aufnehmen und die erweiterte ZIP rechtzeitig exportieren.

Beginnt die Ladung erst nach B, war in diesem Versuch zusätzliche Hilfe nötig.
Beginnt sie bereits bei A, ist ein Start ohne externen Impuls beobachtet; ein
gezielter nativer Wakeup ist damit noch nicht bewiesen, da das Fahrzeug auch
noch wach gewesen sein könnte. Status „Warten auf Antwort des E-Autos“ und
0 W allein sind kein Beweis für Schlaf oder ein reines Wakeup-Problem.

Die Bridge-ZIP protokolliert externe Shelly-Impulse derzeit nicht automatisch
als eigene Wakeup-Ereignisse. Deshalb sind Aktionszeit und Automationsverlauf
für die Trennung der beiden Ursachen nötig. [Erneute Datenprüfung](APP_API_FINDINGS.md#fahrzeug-wakeup-erneute-prüfung-am-26-dezember-2026).

## Kurzes Aktionsprotokoll

Lokale Uhrzeit verwenden und ungeplante Eingriffe ebenfalls notieren. Die
Leistungsanzeige in Home Assistant ist keine unabhängige Gegenmessung; eine
vorhandene Shelly-Messung deshalb getrennt kennzeichnen.

| Lokale Uhrzeit | Test | Aktion / gewünschter Wert | Rückmeldung / tatsächliche Beobachtung |
| --- | --- | --- | --- |
| 22:10 | T03 | Start mit 6 A | Zeitpunkt der Rückmeldung und tatsächlicher Ladebeginn |
| 22:20 | T04 | Auf 10 A geändert | Zeitpunkt der gemessenen Leistungsänderung |
| 22:30 | T05 | Auf 16 A geändert | Leistung, Status oder Fehlermeldung |
| 22:40 | T06 | Stopp gedrückt | Zeitpunkt des tatsächlichen Stopps |

Die Uhrzeiten sind Beispiele. Für die spätere Auswertung reichen tatsächliche
Aktionszeiten, durchgeführte/ausgelassene Testnummern und auffällige Beobachtungen.
Sichtbare Energiewerte in App, Bridge und gegebenenfalls Gegenmessung bei T06,
T07 und T08 zusätzlich notieren.

## Export und später Ladebericht

- [ ] **Export 1:** Nach T09 die **erweiterte Diagnose-ZIP** über das Wallbox-Bridge-Dashboard herunterladen. Liegt T01 sonst mehr als 24 Stunden zurück, bereits früher eine zusätzliche ZIP sichern. Die normale Home-Assistant-Diagnose-JSON ersetzt diese ZIP nicht.
- [ ] **T13 – Verzögerter Ladebericht:** Sobald der AlphaESS-Ladebericht tatsächlich erschienen ist, seine Verfügbarkeit und Werte notieren und eine zweite erweiterte ZIP sichern. Nicht mit dem ersten Export darauf warten: Der lokale Verlauf wird nur 24 Stunden aufbewahrt.
  In beiden Exporten zusätzlich `charge_report.retrieval` vergleichen: letzter
  tatsächlicher Abruf, Cache-Alter und Abrufresultat. Ein fehlender Bericht ist
  keine Nullenergie. Auch nach dem Tageswechsel bei den regulären Abfragen bleiben;
  es ist kein zusätzlicher Aufruf oder fester Veröffentlichungszeitpunkt nötig.
  Berichtsanfang/-ende getrennt von Beginn/Ende der tatsächlichen Leistung notieren.
- [ ] Beide ZIPs zusammen mit dem Aktionsprotokoll privat zur Auswertung übermitteln. Bekannte persönliche Daten werden bereinigt bzw. pseudonymisiert; beliebige neue Freitextfelder sind nicht pauschal als anonym zugesichert.

Sieben Tage Zusatz-Energiedaten sind keine siebentägige vollständige
API-Aufzeichnung. Falls der Bericht erst nach Ablauf der Aufbewahrung erscheint,
bewahrt Export 1 die ursprüngliche Ladung; Export 2 ergänzt den späteren Stand.

[Anleitung zum ZIP-Download](../diagnose.md#diagnose-zip-herunterladen) ·
[App-Befunde](APP_API_FINDINGS.md) ·
[Direkte Wallbox-Quellen](H5_WALLBOX_FINDINGS.md)

## Zusatztests für Portalnamen, Einstellungen und Zeitfenster

- [ ] **T15 – Portalname:** Den neuen Sensor **Name im AlphaESS-Portal** mit der
  App vergleichen. Falls ohnehin ein Name in der App geändert wird: nach der
  nächsten Geräteerkennung den Informationssensor prüfen. Lokaler HA-Gerätename,
  Entitätskennungen und Verbindung sollen erhalten bleiben. Anschließend über
  **Portalname ändern** in der Bridge einen eindeutigen Testnamen setzen.
  App, Informationssensor und **Name zurückgelesen** vergleichen. Den bisherigen
  Portalnamen über denselben Weg wiederherstellen. Der Auftrag ändert keinen
  lokalen HA-Gerätenamen. Bei einer unklaren Bestätigung zunächst den tatsächlichen
  Namen prüfen, statt den Schreibaufruf blind zu wiederholen. G1T/G2T getrennt testen.
- [ ] **T16 – Einstellungsrückmeldung:** Einen bereits unterstützten Sollwert
  über die Bridge ändern und die neue **Einstellungsrückmeldung** öffnen. Soll,
  Ist, Rücklesezeit und Gesamtzustand vergleichen; danach denselben Wert erneut
  setzen. Erwartet: **Bereits im Portal gesetzt** ohne unnötigen Schreibaufruf.
  Ein gemeldeter Portalwert ist kein Nachweis des tatsächlich fließenden Stroms.
- [ ] **T17 – Einzelnes Zeitfenster deaktivieren:** Vorher Zeiten notieren,
  ein bestehendes Fenster über die regulären Bedienelemente deaktivieren, App
  und Bridge vergleichen und anschließend wieder aktivieren. Vorhandene Zeiten
  sollen erhalten bleiben. Bei einer tatsächlich verkürzten/unbekannten
  Antwortstruktur keine fehlenden Plätze erzwingen; ZIP und Uhrzeit sichern.
- [ ] **T18 – Gezielte Beobachtungen während der normalen Ladung:** G1T und G2T
  getrennt aufzeichnen. Nach regulärem Start, mindestens zehn Minuten Ladung,
  Stopp und Abstecken die ZIP sichern. Für die Legacy-Sitzungsquelle oder einen
  Firmware-Komponentenbezug reicht eine Bridge-ZIP allein gegebenenfalls nicht:
  zusätzliche lesbare App-Antworten privat bereitstellen, soweit regulär
  verfügbar. Keine unbekannten App-Befehle, Updates oder Störungen auslösen.

Die ZIP enthält die begrenzten Vergleichsaufnahmen unter
`pending_test_observations`. Abweichende App-/Bridge-Freigaben werden nur
dokumentiert. Insbesondere wird dadurch weder G1T-Phasenschaltung noch eine
weitere Start-/Stoppfreigabe produktiv aktiviert.

- [ ] **T19 – Bridge-Tasten und Befehlsrückmeldung:** Bei einem regulären, begleiteten
  Ladetest die konkurrierende Steuerung berücksichtigen und bei G2T Manuell wählen.
  Diesmal ausdrücklich **Laden starten** in der Bridge drücken, Uhrzeit notieren und
  Ladebefehl-Rückmeldung sowie reale Leistung beobachten. Ein eventuell erforderliches
  bekanntes Wakeup separat notieren. Danach **Laden stoppen** in der Bridge verwenden
  und Rückmeldung/Leistung vergleichen. Unbestätigte Befehle nicht als ausgeführt
  werten. Der nächste sichere Schritt richtet sich nach dem tatsächlichen Zustand.
  Ein Druck im AlphaESS-Webportal prüft diese Bridge-Rückmeldung nicht.

- [ ] **T20 – G2T-Komponenten-PATCH nach Installation dieses Teststands:** Bei
  einer einzelnen `SMILE-G3-EVCT11/S` ein aktuell nicht benötigtes vorhandenes
  Zeitfenster in HA deaktivieren und danach wieder aktivieren. Im Portal nur
  neu laden und ablesen. Beide Rücklesebestätigungen, die unveränderten anderen
  Fenster und den wiederhergestellten Endzustand prüfen. ZIP sichern: Der
  Kontrollverlauf soll `settings_write_scope: wallbox_component` zeigen und die
  PATCH-Nutzlast ausschließlich die Wurzel `evCharger` enthalten. Ein anderer
  Umfang wird mit Grund dokumentiert; nicht durch manuelles Kürzen erzwingen.
  Die bisherige Synchronisation wurde bereits mit dem älteren vollständigen
  Bridge-PATCH praktisch bestätigt. T20 prüft gezielt die neue Nutzlast und wird
  erst nach Installation des entsprechenden Teststands durchgeführt.

- [ ] **T21 – Hintergrunddiagnose nach Neuinitialisierung:** Nach Installation
  dieses Teststands die Integration regulär neu laden oder HA neu starten und
  mindestens sechs Minuten aufzeichnen. In der ZIP den ersten optionalen
  Diagnoseabruf und den nächsten Durchlauf vergleichen. Im normalen Betrieb
  ohne Fehlerpause soll der Startabruf nicht mehr einen ganzen zusätzlichen
  Fünf-Minuten-Takt kosten. Die Mindestabstände und HTTP-429-Pausen bleiben
  verbindlich; bei einer tatsächlich gemeldeten Fehlerpause diese dokumentieren,
  statt zusätzliche Abrufe zu erzwingen. Für den Test keine Störung erzeugen.

- [ ] **T22 – Optionaler Hersteller-Energiezeitraum:** Nach Installation des
  erweiterten Teststands **Portalenergie 7 Tage** auf der G2T-Geräteseite
  aktivieren und bei laufender Diagnoseaufzeichnung den ersten vollständigen
  Abruf abwarten. Zeitraum, Datumsbasis und Tageswerte mit der Herstelleransicht
  vergleichen. Fehlende, negative oder veraltete Antworten dürfen keinen
  Messwert erzeugen. Das ist ein rollierender Zeitraum einschließlich heute,
  kein Gesamtzähler für das Energiedashboard. Eine Ladung ist für den ersten
  Lesevergleich nicht erforderlich; vorhandene Daten genügen. ZIP sichern.
- [ ] **T23 – Modellkatalog, ausdrücklicher Leseversuch:** Auf der Geräteseite
  einmal **Modellkompatibilität diagnostisch prüfen** drücken. Es wird keine
  erneute Geräteinstallation benötigt. Nach der Rückmeldung ZIP herunterladen:
  `model_catalog_checks` und `diagnostic wallbox model catalog` auswerten.
  Leere Liste, Schemaabweichung und HTTP-Fehler getrennt dokumentieren; keine
  Variantenkennung als Firmwareversion verwenden. Bei einer Abfragepause warten,
  nicht durch wiederholtes Drücken oder neue Anmeldungen umgehen. G1T und G2T
  getrennt prüfen; die Antwort gibt keine zusätzlichen Steuerfunktionen frei.
- [ ] **T24 – Hersteller-Stopp im Zeitmodus (späterer Fahrzeugtest):** Nur bei
  einer regulär laufenden, begleiteten G2T-Ladung und berücksichtigter separater
  Automation den offiziellen App-/Portal-Stopp vergleichen. Vorherigen Zustand,
  Annahme, reale Leistung, spätere Zeitsteuerung und gegebenenfalls reguläres
  Ab-/Anstecken getrennt notieren. Der Hersteller warnt vor erforderlichem
  erneutem Anstecken. Die Bridge-Tasten werden dafür nicht freigeschaltet.
  Keine Fehler-/Leistungsmangelzustände künstlich erzeugen und keinen Neustart
  als vermeintlichen Wakeup auslösen. T24 ist keine Voraussetzung für die
  rein lesenden T22/T23 und kein Beleg für G1T-Verhalten.

- [ ] **T25 – Zusammenhängender API-Prüflauf ohne Fahrzeug:** Nach Installation
  dieses Teststands das Fahrzeug vollständig abstecken und die Aufzeichnung
  aktivieren. Auf der Geräteseite einmal **API-Prüflauf ohne Fahrzeug** drücken.
  Währenddessen keine externen Einstellungsänderungen auslösen. Sensor
  **API-Prüflauf** bis zum Ende beobachten und die ZIP sichern. Pro geeignetem
  Feld müssen Ziel und Ausgangswert frisch zurückgelesen werden; nach dem Lauf
  die ursprünglichen Portal-Einstellungen kontrollieren. Auslassungen und
  offene Wiederherstellungen sind Ergebnisse, kein pauschal bestandener Test.
  T25 übernimmt passende Teile von T20/T22/T23, prüft aber weder die optionale
  Energieentität selbst noch Start/Stopp, Umbenennung oder das Ladeverhalten.
  G1T-/Mehrfachkonfigurationen bleiben lesend. Bei Abbruch einmal erneut drücken
  und die Rückstellung abwarten; keine Störung, HA-Abstürze oder HTTP-429-Antworten
  künstlich herbeiführen. Erst nach bestätigter Rückstellung wieder anschließen.
