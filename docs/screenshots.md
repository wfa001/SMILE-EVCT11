# Screenshots der AlphaESS Wallbox Bridge

[Projektübersicht](../README.md) · [Bedienung](bedienung.md) · [Einrichtung](installation.md)

Die folgenden Aufnahmen zeigen eine G2T-Installation in Home Assistant vom 11.12.2026. Sichtbare Werte und Zeitfenster sind Beispiele dieser Installation, keine empfohlenen Ladezeiten oder Einstellungen. Die Ansicht passt sich an Profil, verfügbare Entitäten und Bildschirmgröße an. Seriennummern wurden vor der Bereitstellung entfernt; die gelieferten Bilder werden unverändert eingebunden.

## Wallbox-Dashboard

Leistungstacho, Tagesenergie, letzte Ladung, Gerätestatus und Bedienung stehen zusammen. Im gezeigten zeitgesteuerten Betrieb sind manuelle Start-/Stopp-Tasten nicht eingeblendet. Das ist erwartetes Verhalten.

![AlphaESS Wallbox Bridge in Home Assistant: Leistungstacho, Ladeenergie, Status und G2T-Ladebedienung](assets/screenshots/dashboard-wallbox.png)

## Ladeverlauf und Tagesenergie

Leistungskurve, Ladeeinstellungen, Status und Energieverlauf. Die Phasen- und Zeitfensterbalken zeigen Einstellungen, keine physisch gemessenen Phasen oder garantierte Ladefreigaben. Die gemeldeten Energie- und Leistungswerte wurden für diese Darstellung nicht verändert.

![Ladeverlauf der AlphaESS Wallbox: Leistung über zwölf Stunden, Status, Einstellungen und Tagesenergie über sieben Tage](assets/screenshots/dashboard-verlauf.png)

## Zeitfenster

G2T mit drei gespeicherten Zeitrahmen. Die Modi und maximalen Ströme erscheinen nach den vom Portal unterstützten Feldern. G1T bietet einen anderen, eingeschränkten Umfang.

![G2T-Zeitsteuerung in Home Assistant mit drei Zeitrahmen, Lademodi und kundenspezifischem Strom](assets/screenshots/dashboard-zeitfenster.png)

## Einstellungen und Diagnose im Dashboard

Geräteinformationen, Portal-Verbindung und Wallbox-Diagnose stehen neben den Wallbox-Einstellungen. Hier lassen sich auch die Diagnose-ZIP und die Dashboard-Vorlage herunterladen. Die Seriennummer ist für diese Aufnahme ausgeblendet.

![AlphaESS Wallbox-Einstellungen und Geräteinformationen mit Portal-Verbindung, Diagnose-ZIP und Dashboard-Vorlage](assets/screenshots/dashboard-einstellungen.png)

## Integration unter Geräte und Dienste

Nach der Einrichtung findet sich ein Konto-Eintrag **AlphaESS Wallbox Bridge** mit dem zugeordneten Gerät. Die Entitätsanzahl und der Bereichsname können auf anderen Installationen abweichen. Die sichtbare Manifestversion unterscheidet nicht alle Prerelease-Stände; dafür die installierte Version in HACS prüfen.

![AlphaESS Wallbox Bridge als Home-Assistant-Integration mit zugeordnetem G2T-Gerät](assets/screenshots/integration.png)

## Bedienung auf der Geräteseite

Die Entitäten können unabhängig vom automatischen Dashboard verwendet werden. Im dargestellten Zeitbetrieb sind der globale Lademodus und die manuellen Tasten nicht verfügbar; deshalb werden sie auf der Geräteseite ausgegraut angezeigt. Das automatische Dashboard zeigt stattdessen die passenden Hinweise.

<img src="assets/screenshots/geraet-steuerung.png" alt="Home-Assistant-Geräteseite mit G2T-Ladeeinstellung, zustandsabhängigen Start-Stopp-Tasten und OBC-Sollwahl" width="429">

[Start/Stopp und Verfügbarkeit erklärt](bedienung.md#laden-starten-und-stoppen) · [Fehlerbehebung](diagnose.md)

## Sensoren auf der Geräteseite

Die G2T-Ansicht zeigt Ladeenergie, Leistung, Fahrzeug- und Steckerstatus sowie die Ladebefehl-Rückmeldung. Bei G1T werden nicht gelieferte Werte wie die aktuelle/letzte Ladesitzung nicht angeboten.

<img src="assets/screenshots/geraet-sensoren.png" alt="G2T-Sensoren mit Ladeenergie, Status und Ladebefehl-Rückmeldung" width="439">

## Konfiguration auf der Geräteseite

Zeitfenster können auch direkt über die Entitäten eingestellt werden. Welche Stromfelder verfügbar sind, hängt vom jeweiligen Lademodus und Portal-Profil ab.

<img src="assets/screenshots/geraet-konfiguration.png" alt="G2T-Konfiguration mit drei Zeitrahmen, Beginn, Ende, Lademodus und maximalem Strom" width="306">

## Diagnose auf der Geräteseite

Modell, Portal-Profil, Hardware, Software und Verbindungszustand helfen bei der Zuordnung von Problemen. Die Seriennummer ist in der Aufnahme entfernt. Für den ZIP-Export und die sichere Weitergabe siehe [Diagnose und Support](diagnose.md).

<img src="assets/screenshots/geraet-diagnose.png" alt="Gerätediagnose der G2T mit bereinigter Seriennummer, Versionsangaben und Verbindungsstatus" width="313">
