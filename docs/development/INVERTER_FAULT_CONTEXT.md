# Wechselrichter-Fehlerkontext

## Beleg und Grenzen

Eine Portalaufzeichnung vom 28.12.2026 liefert in einer Fehlerliste diese sechs
Code-/Titelpaare. Die Gerätekennung passt jeweils zum `SMILE-S6-HV` im Inventar,
nicht zur Wallbox. Private Kennungen, Adressen und die Originalaufzeichnung sind
kein Bestandteil dieses Repositories. Regressionstests verwenden erfundene
Gerätekennungen und synthetische Antworten.

| Code | Originaltitel | Kurze Einordnung |
| --- | --- | --- |
| 100000 | Grid_OVP | Netzspannung zu hoch |
| 100001 | Grid_UVP | Netzspannung zu niedrig |
| 100002 | Grid_OFP | Netzfrequenz zu hoch |
| 100003 | Grid_UFP | Netzfrequenz zu niedrig |
| 100004 | Phase_locked_fault | Störung der Netzsynchronisation |
| 200018 | Comm failure | Kommunikationsfehler, Verbindung nicht benannt |

In der Aufzeichnung ist die Liste einmal mit sechs Einträgen gefüllt und bei
späteren Abrufen wieder leer. Der bisherige Detailabruf erfasst nur die ersten
drei Einträge. Daraus folgen die getrennte Anzeige der letzten Listenbeobachtung,
eine begrenzte Historie und die faire Detailwarteschlange.

Öffentliche Herstellerunterlagen enthalten weitere Tabellen, zum Beispiel:

- [Installationshandbuch auf alphaess.com](https://www.alphaess.com/Download/Installation_manual/Installationshandbuch_DE_SMILE-S6-HV.pdf), Abschnitt 9.2.1, gedruckte Seite 54 ff. Der abgerufene Inhalt trägt den Titel **STORION SMILE-Hi5-INV**, trotz S6-HV im Dateinamen.
- [G3-Installationshandbuch auf alphaess.com](https://www.alphaess.com/Public/Uploads/uploadfile/files/20220719/5.InstallationManual_EN_SMILE-G3_V01_20220719.pdf), Abschnitt 10.2.1, gedruckte Seite 60 ff. Inhalt/Geltungsbereich: **SMILE-G3-S5 / S3.6 / B5**.

Die Zahlen allein sind damit keine universelle AlphaESS-Codebibliothek. Dieses
Update erläutert nur die sechs direkt zusammen beobachteten Paare bei passendem
Modell; es übernimmt keine fremde Tabelle für andere Wechselrichter oder G1T/G2T.
`200018` belegt insbesondere keinen bestimmten RS485-, BMS- oder Wallbox-Defekt.
Neue Modelle/Paare erst nach passendem Herstellerbeleg oder einer eindeutigen
API-Beobachtung ergänzen und mit Quellenangabe testen.

## Datenfluss

- Vorhandene regionale Portal-Sitzung, ausschließlich GET:
  `/internal/v1/sites`, `/sites/{siteId}/devices`, `/sites/{siteId}/faults`,
  `/sites/{siteId}/fault?sysSn=…&errorCode=…` unter `/internal/v1`.
- Eindeutige verschachtelte Wechselrichter-/Wallbox-Zuordnung bleibt Voraussetzung.
  Der neue Sensor filtert auf den zugeordneten Wechselrichter, nicht alle Geräte
  der Anlage. Keine neue Fähigkeit oder Steuerungsfreigabe wird daraus abgeleitet.
- Unverändertes Abfrageintervall: 300 Sekunden; gesamtes Zusatzbatch maximal
  20 Sekunden; höchstens vier Anlagen und drei Detailanfragen pro Batch.
- Die Warteschlange berücksichtigt unerledigte und am längsten nicht versuchte
  Details über alle Anlagen. Erfolgreich zugeordnete Detailantworten werden für
  dieselbe beobachtete Meldung nicht ständig erneut abgefragt. 403/404 pausiert
  die betreffende Detailquelle für eine Stunde, 429 das gesamte Batch für
  15 Minuten. Abgelehnte Anmeldung wird durch diesen Timer nicht neu gestartet.
- Meldungsidentität: Gerätekennung, Code und die unveränderten Felder `ts` und
  `createDatetime`. Empfangszeiten sind UTC mit Zeitzone. Portal-Ereigniszeiten
  bleiben als `reported_at_raw` unverändert; eine naive Zeit wird nicht still als
  lokale Zeit ausgegeben.
- Eine Detailantwort mit anderem Gerät/Code oder ungeeignetem Schema wird als
  `unexpected_schema` erhalten und bleibt für einen späteren Versuch vorgemerkt.
  Der Endpunkt besitzt keine belegte Ereignis-ID als Parameter. Spätere Antworten
  werden daher nicht mit dem historischen Ereignis verschmolzen.
- `fault_history` hält maximal 32 Ereignisse pro Anlage für den laufenden Prozess,
  Ablauf nach 24 Stunden bei erfolgreichem Listenabruf. Kein zusätzliches Rohdaten-
  Persistenzformat; die bestehende bereinigte SQLite-Aufzeichnung bleibt bestehen.
  Die letzte Fehlerliste wird bereits vor Detailabrufen im Snapshot veröffentlicht,
  sodass ein Timeout danach die erhaltene Liste nicht verliert.
- Sensor und Dashboard erhalten nach Abschluss/Fehler eines Batches ein Update.
  Frische verlangt eine erfolgreiche passende Liste und maximal 330 Sekunden
  Empfangsalter. Bei deaktivierter Aufzeichnung, unklarer Zuordnung oder Fehlern
  ist die aktuelle Anzahl `None`; frühere Beobachtungen bleiben getrennt erkennbar.
- Standarddiagnose: ausschließlich bekannte Flags und Anzahl. Erweiterte ZIP:
  bestehende Bereinigung auch auf `fault_history` und Detailantworten anwenden.
  `installAddress` muss zusätzlich als privater Kontext erkannt werden, damit
  dieselbe Adresse in freiem Fehlertext ebenfalls pseudonymisiert wird.

## Abnahme auf einem echten System

1. Update installieren und Home Assistant neu starten. Bestehende Geräte und
   Entitätskennungen bleiben erhalten. Neue **Wechselrichter-Diagnose** auf der
   Wallbox-Geräteseite und im verwalteten Dashboard prüfen.
2. Bei eingeschalteter Aufzeichnung nach dem ersten Zusatzabruf den Zeitpunkt
   und die Anzahl mit der Portal-Fehlerliste vergleichen. Eine leere Antwort muss
   ausdrücklich als leere Portalabfrage bezeichnet sein.
3. Bei einer ohnehin auftretenden Meldung Originalcode/-titel und Gerätezuordnung
   vergleichen. Wallbox-Status darf sich durch diesen Sensor nicht ändern.
4. Falls die Meldung später aus der Portal-Liste verschwindet: aktuelle Anzahl
   null, bisherige Meldung unter **Zuletzt beobachtete Meldungen** mit altem
   Empfangszeitpunkt. Nicht als bewiesene Fehlerbehebung interpretieren.
5. Bei mehreren Meldungen mindestens zwei bis drei Zusatzabrufe abwarten. In der
   ZIP kontrollieren, welche späteren Details erfolgreich geliefert wurden.
   Ein später nicht mehr verfügbarer Detailinhalt kann nicht rekonstruiert werden.
6. Diagnoseaufzeichnung in den Optionen ausschalten: keine Zusatzanfragen und
   keine als frisch ausgegebene Fehleranzahl. Nach Wiederaktivierung/Neustart
   beginnt der Arbeitsspeicherverlauf neu.

Für diese Abnahme ist kein absichtliches Abschalten von FI/LS, Trennen von RS485
oder Auslösen elektrischer Fehler nötig. Mehranlagen-/Mehrwallbox-Szenarien sind
synthetisch getestet; eine reale Mehrgeräteanlage ist damit nicht bestätigt.
