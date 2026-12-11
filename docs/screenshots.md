# Screenshots der AlphaESS Wallbox Bridge

[Projektübersicht](../README.md) · [Bedienung](bedienung.md) · [Einrichtung](installation.md)

Die folgenden Originalaufnahmen zeigen eine G2T-Installation in Home Assistant vom 11.12.2026. Sichtbare Werte und Zeitfenster sind Beispiele dieser Installation, keine empfohlenen Ladezeiten oder Einstellungen. Die Ansicht passt sich an Profil, verfügbare Entitäten und Bildschirmgröße an.

## Wallbox-Dashboard

Leistungstacho, Tagesenergie, letzte Ladung, Gerätestatus und Bedienung stehen zusammen. Im gezeigten zeitgesteuerten Betrieb sind manuelle Start-/Stopp-Tasten nicht eingeblendet. Das ist erwartetes Verhalten.

![AlphaESS Wallbox Bridge in Home Assistant: Leistungstacho, Ladeenergie, Status und G2T-Ladebedienung](assets/screenshots/dashboard-wallbox.png)

## Ladeverlauf und Tagesenergie

Leistungskurve, Ladeeinstellungen, Status und Energieverlauf. Die Phasen- und Zeitfensterbalken zeigen Einstellungen, keine physisch gemessenen Phasen oder garantierte Ladefreigaben. Die gemeldeten Energie- und Leistungswerte wurden für diese Darstellung nicht verändert.

![Ladeverlauf der AlphaESS Wallbox: Leistung über zwölf Stunden, Status, Einstellungen und Tagesenergie über sieben Tage](assets/screenshots/dashboard-verlauf.png)

## Zeitfenster

G2T mit drei gespeicherten Zeitrahmen. Die Modi und maximalen Ströme erscheinen nach den vom Portal unterstützten Feldern. G1T bietet einen anderen, eingeschränkten Umfang.

![G2T-Zeitsteuerung in Home Assistant mit drei Zeitrahmen, Lademodi und kundenspezifischem Strom](assets/screenshots/dashboard-zeitfenster.png)

## Integration unter Geräte und Dienste

Nach der Einrichtung findet sich ein Konto-Eintrag **AlphaESS Wallbox Bridge** mit dem zugeordneten Gerät. Die Entitätsanzahl und der Bereichsname können auf anderen Installationen abweichen. Die sichtbare Manifestversion unterscheidet nicht alle Prerelease-Stände; dafür die installierte Version in HACS prüfen.

![AlphaESS Wallbox Bridge als Home-Assistant-Integration mit zugeordnetem G2T-Gerät](assets/screenshots/integration.png)

## Bedienung auf der Geräteseite

Die Entitäten können unabhängig vom automatischen Dashboard verwendet werden. Im dargestellten Zeitbetrieb sind der globale Lademodus und die manuellen Tasten nicht verfügbar; deshalb werden sie auf der Geräteseite ausgegraut angezeigt. Das automatische Dashboard zeigt stattdessen die passenden Hinweise.

<img src="assets/screenshots/geraet-steuerung.png" alt="Home-Assistant-Geräteseite mit G2T-Ladeeinstellung, zustandsabhängigen Start-Stopp-Tasten und OBC-Sollwahl" width="429">

[Start/Stopp und Verfügbarkeit erklärt](bedienung.md#laden-starten-und-stoppen) · [Fehlerbehebung](diagnose.md)
