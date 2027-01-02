# Automatischer Prüflauf ohne Fahrzeug

## Ziel und Nachweisgrenze

`automatic_diagnostics.py` bündelt den manuellen Vergleich bekannter Portalwege
und vorhandener Einstellungen. Button und Statussensor sind Diagnoseentitäten
auf der Geräteseite. Der Lauf startet nur ausdrücklich per Knopf; nach einem
Neustart wird ausschließlich eine vorhandene offene Rückstellung versucht.
HTTP-Annahme, gelesener Portalwert und physische Geräteausführung bleiben
verschiedene Nachweisstufen. Der erste Live-Durchlauf steht noch aus.

Die produktiven Quellen sind dieselben ESS-/Wallbox-Aufrufe wie im bisherigen
Client. Begrenzte Energie-/Leistungs-GETs und die APK-belegte Modellkatalogabfrage
ergänzen den Vergleich. `HOUR` ist ein unbestätigter Leseparameter, dessen
Rohantwort beziehungsweise Ablehnung gesammelt wird. Eine empfangene Liste
oder Modellkennung ändert weder Fähigkeiten noch Zuordnungen.

## Transaktion je Feld

1. Ausgeschlossenes Fahrzeug mit frischer, höchstens 30 Sekunden alter
   `statusTs`-Antwort bestätigen: `NotInsertedGun`, `gunIsLock: false`, `power: 0`.
2. Frische Konfiguration auf genau die bekannte Wallbox, dasselbe ESS und den
   bisher beobachteten Ausgangszustand prüfen.
3. Ausgangsobjekt und genau einen erlaubten Zielwert in einem lokalen HA-`Store`
   speichern. Ohne erfolgreiche Speicherung kein PATCH.
4. Ausschließlich `{"evCharger": [vollständiges Wallboxobjekt]}` übertragen.
   Andere ESS-Bereiche bleiben außerhalb der Nutzlast. Unbekannte Wallboxfelder
   werden unverändert mitgeführt. Keine Wiederholung eines Testschreibauftrags.
5. Ziel über frische Status-/Konfigurationsabfragen zurücklesen. Solange nur der
   bekannte Ausgangswert zurückkommt, begrenzt warten. Eine dritte Variante
   beendet den Versuch als Fremdänderung beziehungsweise unerwartete Normalisierung.
6. Nur bei unverändertem Zielobjekt den gespeicherten Ursprung übertragen und
   frisch zurücklesen. Erst danach die dauerhafte Sicherung löschen.

Jeder Versuch beginnt wieder am bestätigten Ursprung. Es gibt maximal zwölf
Versuche, zwei Sekunden Abstand bei Rücklesungen und drei Sekunden zwischen
Versuchen. Rücklesung ist auf acht Antworten begrenzt. Gesamtlaufzeit: 480 Sekunden;
abschließende Rückstellungsprüfung: bis zu 60 Sekunden. Ein bereits laufender
HTTP-PATCH wird bei Abbruch vor der Rückstellungsprüfung bis zum begrenzten
HTTP-Ergebnis abgewartet. Die bestehenden Netzwerk-Timeouts bleiben wirksam.

## Umfang aktiver Tests

Nur direktes einzelnes `SMILE-G3-EVCT11/S`-G2T-Layout mit `STANDALONE`:

- vorhandene boolesche Fensterfreigaben, wobei das letzte aktive Fenster erhalten bleibt;
- bestehende ECO-Fenstermodi 1–3 als Ein-Feld-Vergleich;
- bereits vorhandene kundenspezifische Ganzzahl-Stromwerte zwischen 6 und 16 A;
- vorhandene OBC-Phasenwahl 1/3 bei gemeldeter dreiphasiger Hardware und ausgeschaltetem Smart Mode;
- bestehende Kabelverriegelung bei ausdrücklich gemeldeter Unterstützung;
- bestehender allgemeiner ECO-Modus im manuellen Betrieb bei Smart Mode aus.

Keine fehlenden Felder erfinden; keine Zeitverschiebung, Strategieänderung,
Installationstrom-/Rechteänderung, Umbenennung, START/STOP, Firmware-, Reset-,
Entbindungs- oder unbekannten Schreibwege. G1T und geteilte oder unbekannte
Layouts bleiben lesend. Der Lauf deckt nicht sämtliche Kombinationen ab und
beweist insbesondere kein elektrisches Phasenwechselverhalten.

## Abbruch und Wiederanlauf

Ein zweiter Tastendruck hält an und prüft eine offene Rückstellung. Ein vor dem
ersten Task-Tick abgebrochener Lauf darf später keine Abfrage starten. Das
Vorhandensein einer Sicherung bedeutet immer zuerst Wiederherstellung und
keinen weiteren vollständigen Lauf. Gespeicherte Quellen müssen weiterhin zur
aktuellen Zuordnung und zu einem erlaubten Ein-Feld-Versuch passen; manipulierte
oder veraltete Zuordnungen erzeugen keinen Wiederherstellungs-PATCH.

Bei fremden Werten, angeschlossenem Fahrzeug, unklarer Übertragung, defekter
Speicherung oder gesperrter Anmeldung bleibt die Sicherung erhalten. HTTP 429
pausiert optionale Zugriffe 900 Sekunden und speichert diese Pause bei offenem
Journal auch für einen Neustart. Ist ein unklarer Zielauftrag nie sichtbar
geworden, wird die ursprüngliche Konfiguration frühestens nach 120 Sekunden
erneut als Abschluss geprüft. Diese Frist ist eine konservative Prüfregel,
keine Garantie über die interne Cloud-Warteschlange.

Die gewöhnliche Einstellungs-/Befehlssperre wird über den gesamten Lauf gehalten.
Ein Epochenschutz lehnt währenddessen neue sowie vor dem Test wartende Aufträge
ab. Optionale Hintergrunddiagnose und manuelle Modellprobe pausieren; reguläre
Live-/Einstellungsabfragen bleiben möglich. Externe App-/Webänderungen sind
nicht sperrbar; die Gleichheitsprüfung verhindert ein erkanntes Überschreiben,
ist aber kein serverseitiges Compare-and-swap und keine absolute Konfliktgarantie.

## Diagnose und Tests

`automatic_checks` in den Portalbeobachtungen enthält Schritte und
Wiederherstellungsstand; `automatic_check_progress` hält den Ablauf im
Bridge-Verlauf fest. API- und Kontrollereignisse verwenden die bestehenden
Bereinigungsregeln. Das ursprüngliche private Sicherungsdokument selbst ist
kein Exportbestandteil. Es liegt nur in der lokalen HA-Speicherung; bei offener
Rückstellung die Integration nicht löschen. Erfolgreicher Abschluss entfernt
die Sicherungsdaten. Statusanzeigen sind laufzeitgebunden, Ereignisse nutzen
die bestehende 24-Stunden-Aufzeichnung.

`tests/test_automatic_diagnostics.py` prüft den Produktionsablauf gegen einen
simulierten Portalserver und eine persistente Speicherattrappe: Einzeländerung
mit Rückstellung, verspätete Annahme/Timeout, Abbruch, Wiederanlauf, Fahrzeugwechsel,
Speicherfehler, Fremdänderung, Rate Limit, manipulierte Sicherung, G1T-/Mehrfach-
Ausschluss, blockierte wartende Aufträge, DST-Tagesgrenzen und ZIP-Datenschutz.
Ein vollständiger HA-Frontend-/Hardwaretest wird dadurch nicht ersetzt.
