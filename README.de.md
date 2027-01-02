# Philips Air+ für Home Assistant

[🇬🇧 English](README.md) | 🇩🇪 Deutsch

<img src="https://raw.githubusercontent.com/Ka3seBr0t/HA_Philips_Air_Plus/main/brand/logo.png" alt="Philips Air+ Integrations-Icon" width="96" height="96">

[![Öffne deine Home-Assistant-Instanz und öffne dieses Repository im Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Ka3seBr0t&repository=HA_Philips_Air_Plus&category=integration)

Eine Home-Assistant-Custom-Integration für Geräte in der **Philips-Air+-App**:
Ventilatoren, Luftreiniger, Luftbefeuchter und Heizlüfter. Gebaut für den
**CX3550/01** (Standventilator "Series 3000") und daran verifiziert. Was bei
welchem Gerät geht, steht unter [Weitere Modelle](#weitere-modelle).

Sie spricht mit der Philips-Cloud (AWS-IoT-Device-Shadow per MQTT-over-WSS,
hinter Philips' clientseitig signierter *air-matters/gaoda*-Auth-Kette) und
braucht deshalb eine Internetverbindung. Viele dieser Geräte lassen sich auch ohne
Cloud steuern, zum Beispiel mit
[philips-airpurifier-coap](https://github.com/kongo09/philips-airpurifier-coap).
Diese Integration kann das noch nicht.

> **Nicht** die Upstream-Versuni/HomeID-Integration (z.B.
> `ShorMeneses/philips-airplus-homeassistant`). Die liefert "no devices
> found" für den CX3550, weil sie ein anderes Philips-Backend nutzt. Wenn eine
> der beiden dein Gerät nicht findet, probier die andere. Entferne die erste vorher:
> Beide nutzen den Ordner `philips_airplus` und gehen nicht gleichzeitig.

## Haftungsausschluss

*Inoffiziell, nicht mit Philips/Versuni verbunden. Markennamen dienen nur dazu,
kompatible Geräte zu benennen. Diese
Integration betreibt Reverse Engineering ausschließlich zur Interoperabilität
mit dem eigenen Gerät (§§69e, 69g UrhG; Richtlinie 2009/24/EG Art. 6 & 8;
§3 GeschGehG). Keine App-Konstanten, keine dekompilierte APK und keine
persönlichen Daten werden veröffentlicht oder weitergegeben. Jeder Nutzer
extrahiert den Signierwert aus seiner eigenen, rechtmäßig erworbenen Kopie
der App.* Dies ist **keine Rechtsberatung**.

## Warum du eine APK bereitstellen musst

Die Philips-Air+-Cloud braucht einen clientseitigen
HMAC-Signierwert (`mSecret`), der nur in der Philips-App steckt. Einen anderen
Weg, an ihn heranzukommen, kennen wir nicht.

Dieses Repository **enthält den Wert nicht**. Bei der Einrichtung lädst du eine
Kopie der App (APK) in dein eigenes Home Assistant hoch. Die Integration liest den
Wert daraus und speichert ihn nur dort. Weder die APK noch der Wert werden
woandershin geschickt. Der Code dafür ist kurz:
[`apk_extract.py`](custom_components/philips_airplus/apk_extract.py).

## Einrichtung

### 1. Installation über den Marketplace

Die Integration ist im Home Assistant Marketplace. Du musst kein eigenes
Repository hinzufügen:

1. **Einstellungen → Marketplace** öffnen und nach "Philips Air+" suchen, oder auf
   den Button oben klicken.
2. Herunterladen.
3. Home Assistant neu starten.

Neue Versionen zeigt dir der Marketplace ebenfalls an.

**Home Assistant 2026.10 oder älter:** Der Marketplace ist das frühere HACS und
erst seit 2026.11 fest eingebaut. Auf älteren Versionen geht es genauso über HACS.

**Von Hand:** kopier `custom_components/philips_airplus/` in deinen HA-Ordner
`config/custom_components/` und starte Home Assistant neu.

### 2. Integration hinzufügen

**Einstellungen → Geräte & Dienste → Integration hinzufügen → "Philips Air+"**, dann:

1. **Lade die Philips-Air+-APK hoch** (`com.philips.ph.homecare`). Es gibt zwei
   Wege, an sie heranzukommen:
   - **Vom eigenen Android-Handy** (am vertrauenswürdigsten):
     `adb shell pm path com.philips.ph.homecare`, dann `adb pull <path>`.
   - **Als Download** (einfacher): die neueste Version von
     [APKMirror](https://www.apkmirror.com/apk/versuni-netherlands-b-v/philips-air/).
     Getestet mit 3.21.0. Die Integration durchsucht die Datei nur nach dem
     Signierwert und führt sie nie aus.
   - **iPhone-Nutzer:** Die APK ist nur eine Datei, die einmal hochgeladen
     wird. Ein Android-Gerät ist nicht nötig: am Computer im Browser
     herunterladen und die iOS-App mit demselben Philips-Konto weiter nutzen.
2. **Gib deine Philips-Konto-E-Mail ein.** Du bekommst einen 6-stelligen
   Code per E-Mail.
3. **Gib den Code ein.** Die Integration meldet sich an, sucht die Geräte in
   deinem Philips-Konto und legt den Eintrag an.

Ein Passwort oder Geräte-IDs brauchst du nicht.

## Was du bekommst (CX3550)

| Entität | Plattform | Steuert / zeigt |
|---|---|---|
| Ventilator | `fan` | An/Aus, Stufe 1/2/3 (Prozent), Presets **Schlafen** / **Natürlich**, Oszillation |
| Piepton | `switch` | Tastenton An/Aus (Konfiguration) |
| Timer | `switch` | Auto-Aus-Timer An/Aus (Konfiguration) |
| Timer-Dauer | `number` | Auto-Aus-Timer-Länge, 0–12 h in 1-h-Schritten (Konfiguration); die Taste am Gerät bietet nur 1, 2, 3, 4, 8 und 12 h |
| Timer-Restzeit | `sensor` | Countdown in Minuten (nur lesbar) |
| Signalstärke | `sensor` | WiFi-RSSI in dBm (Diagnose, standardmäßig aus) |
| Laufzeit | `sensor` | Geräte-Laufzeit in Sekunden (Diagnose, standardmäßig aus) |
| Freier Speicher | `sensor` | Freier Heap in Bytes (Diagnose, standardmäßig aus) |

Alle Funktionen sind an einem echten CX3550/01 getestet: An/Aus,
Stufe 1/2/3, Schlafen und Natürlich, Oszillation, Piepton, Timer An/Aus
und -Dauer.

## Weitere Modelle

Andere in der Air+-App eingebundene Geräte werden an der Modell-ID erkannt:

| Modelle | Haupt-Entität | Stand |
|---|---|---|
| CX3550 | `fan` | verifiziert |
| CX7550 | `fan`: 12 Stufen, Presets Automatisch / Schlafen / Natürlich, Oszillation; Auswahl Lüfterstufe (1–12), Anzeigeindikator, Temperaturfarbe und Temperatur im Standby | am CX7550/01 verifiziert (Firmware 0.2.9) |
| Heizlüfter CX3120, CX5120 | `fan` nur mit An/Aus, Piepton, Timer, Raumtemperatur, Kindersicherung (CX3120) | Temperatur am CX3120/01 verifiziert; noch keine Heizungssteuerung |
| AC3360 | `fan`: 8 Presets und passender Regler | am AC3360/11 verifiziert (Firmware 0.2.1) |
| AC2210, AC2220, AC2221, AC3210, AC3220, AC3221, AC3420, AC3421, AC4220, AC4221 | `fan`: 5 Stufen, Presets Automatisch / Schlafen / Mittel / Turbo | Messwerte und die meisten Funktionen am AC3210 bestätigt, andere Modelle **noch nicht verifiziert** |
| AC0850 (neuere Firmware), AC0950, AC0951 | `fan` nur mit Presets: Automatisch / Schlafen / Turbo, AC095x auch Mittel | **noch nicht verifiziert** |
| AC3737 | `fan`: 2 Stufen, Presets Automatisch / Schlafen / Turbo | **noch nicht verifiziert** |
| AMF765 | `fan`: 10 Stufen, Presets Automatisch / Schlafen / Turbo | **noch nicht verifiziert** |
| HU5710, HU5600, HU1509, HU1510, HU4209, HU4210 | `humidifier`: Zielwert 30–70 % (bei manchen 40–70 %), Modi Automatisch / Schlafen / Mittel / Hoch | **noch nicht verifiziert** |
| AC2889, AC3259, AC5659, AC5660 | `fan` + Filter-Protokoll, siehe "Klassische Luftreiniger" | Anzeige am AC2889/10 verifiziert, Steuerung nur kurz getestet |
| AC2729, AC3829 | `fan`: 4 Stufen, Modi Automatisch / Schlafen, dazu ein `humidifier` (40 bis 70 %) | **noch nicht verifiziert** |
| AC1214 | `fan`: 4 Stufen, Modi Automatisch / Night Sense | **noch nicht verifiziert** |
| AC4550, AC4558 | `fan`: 4 Stufen (Schlafen / 1 / 2 / Turbo), Modus Automatisch | **noch nicht verifiziert** |
| AC2936, AC2939, AC2958, AC2959 | `fan`: Modi Automatisch / Schlafen / Schonend / Turbo | **noch nicht verifiziert** |
| AC3021, AC3033, AC3036, AC3039, AC3055, AC3059, AC3836, AC3854, AC3858, AC4231, AC4236 | `fan`: 2 Stufen, Modi Automatisch / Schlafen / Turbo, manche auch Allergie-Ruhemodus. Chinesische Varianten und manche Geräte mit älterer Firmware haben keine Stufen | **noch nicht verifiziert** |
| alles andere | `fan` nur mit An/Aus, Piepton und Timer, außer die Cloud meldet einen bekannten Gerätetyp oder das Modell gehört zu einer älteren Reihe (AC12xx, AC27xx, AC28xx, AC45xx, AC56xx, Firmware-Name Ms2xxx bis Ms4xxx) | bitte Modell melden |

Die "noch nicht verifiziert"-Zeilen nutzen die Codes, die
[philips-airpurifier-coap](https://github.com/kongo09/philips-airpurifier-coap)
dokumentiert. Die Philips-Air+-App 3.21.0 benutzt dieselben Werte, nennt aber die
Modelle AC22xx und AC32xx nicht. Ein HU5710 wurde ausprobiert: An/Aus und
die Anzeige der Werte klappen, der Moduswechsel klappte in v0.5.0 nicht. Ob es klappt oder nicht, gib bitte Bescheid:
[Gerät testen und Log einschicken](#gerät-testen-und-log-einschicken).

Je nach Modell gibt es außerdem einen Schalter für Kinder-/Haustiersperre, eine
Auswahl für die Displayhelligkeit und Sensoren für PM2.5, Allergenindex,
Gasindex, Temperatur, Luftfeuchtigkeit und Filter-Reststunden. Diese Sensoren
erscheinen, sobald das Gerät den Wert meldet.

**Lampe:** Die Modelle AC2210 bis AC4221 aus der Tabelle, der AC3360 und die
HU5710, HU5600, HU1509 und HU1510 bekommen eine Auswahl **Lampe** wie in der
Philips-App: Aus, Luftqualität (bei Luftbefeuchtern Luftfeuchtigkeit) und die
Stimmungen Warm, Morgenrot, Kühl und Luftig. Geräte, die keine Stimmung melden,
haben stattdessen Stimmungsleuchten. Der AC3360 hat außerdem Feuer und
Spaß-Reinigung. Wie in der App lässt sich die Lampe nur ändern, wenn das Gerät
eingeschaltet ist. **Noch nicht verifiziert.**

**Einstellungen:** Sensorüberwachung im Standby, Temperatur im Standby, Anzeige, Befeuchtung
fortsetzen über 70 %, Allergie-Ruhemodus, Priorität des Automatikmodus und automatischer
QuickDry-Modus erscheinen, sobald das Gerät sie meldet. Luftbefeuchter mit QuickDry bekommen außerdem
einen Schalter und den Fortschritt; QuickDry startet nur mit leerem Tank. AC3420, AC3421
und AC3737 bekommen eine **Zielfeuchtigkeit** (40 bis 70 %). **Noch nicht
verifiziert.**

**Wassertank:** Die HU-Modelle, AC3420, AC3421 und AC3737 bekommen zwei Sensoren,
**Wassertank fehlt** und **Wassertank leer**, sobald das Gerät seinen Fehlercode
meldet. **Noch nicht verifiziert.**

**AC3360:** Presets und Regler sind dieselbe Einstellung. Die Positionen
1/10/20/35/50/60/85/100 % wählen Automatisch, Schlafen, Niedrig, Mittel, Hoch,
Öko, Turbo und Fellhaar-Boost. An einem Gerät gemessen: Schlafen 3,0 W,
Niedrig 5,2 W, Mittel 9,8 W, Hoch 18,0 W, Öko 27,0 W, Turbo 51,0 W,
Fellhaar-Boost 73,9 W.

## Klassische Luftreiniger (AC2889 und ähnliche)

Ältere Luftreiniger der AC-Serie nutzen die klassischen Philips-Schlüssel
(`pwr`, `mode`, `om`, `pm25`, `iaql`, `fltsts*`, …) statt D-Codes und bekommen
deshalb eigene Entitäten:

| Entität | Plattform | Steuert / zeigt |
|---|---|---|
| Luftreiniger | `fan` | an/aus, 5 Stufen (Schlaf / 1 / 2 / 3 / Turbo; andere Modelle siehe oben), Voreinstellung **Automatisch** |
| Automatik-Programm | `select` | Programm für *Automatisch*: Allgemein / Allergen / Bakterien und Viren, beim AC45xx auch Luftverschmutzung und Gas. Nicht bei Modellen mit nur einem Programm |
| Luftbefeuchter | `humidifier` | AC2729 und AC3829: an/aus und Ziel 40 bis 70 % |
| PM2.5 | `sensor` | µg/m³ |
| Allergen-Index | `sensor` | Innenraum-Allergen-Index 1–12 |
| Vorfilter / HEPA / Aktivkohle | `sensor` | Reststunden laut Gerät |
| Kindersicherung, Tastenbeleuchtung | `switch` | (Konfiguration) |
| Lichthelligkeit, Anzeige, Timer | `select` | (Konfiguration) |
| Timer-Restzeit, Fehlercode | `sensor` | (Diagnose) |
| *Filter gewechselt*-Knöpfe | `button` | eigenes Filter-Protokoll, siehe unten |
| *… in Benutzung* / *… Durchschnitt* | `sensor` | Tage seit dem letzten Eintrag / durchschnittlicher Abstand |

**Warum nur eine Voreinstellung:** Die HomeKit-Bridge von Home Assistant
bildet eine `auto`-Voreinstellung auf den Luftreiniger-Zustand
*Automatisch / Manuell* ab, macht aber aus jeder weiteren Voreinstellung einen
eigenen Schalter in Apple Home. Deshalb liegt das Automatik-Programm in einer
eigenen Auswahl.

**Filter-Protokoll:** Die Filterzähler des Geräts werden oft zurückgesetzt,
ohne dass der Filter wirklich getauscht wurde. Drück den passenden
*gewechselt*-Knopf nur beim echten Tausch/Reinigen; die Integration speichert
das Datum lokal (`.storage`) und zeigt, wie lange der aktuelle Filter drin ist
und wie lange du Filter im Schnitt nutzt.

Ein Beispiel-Dashboard (Anzeigen in den Farbstufen des Geräts, Verlauf,
Filterübersicht) liegt unter [`examples/purifier_dashboard.yaml`](examples/purifier_dashboard.yaml).

## Gerät testen und Log einschicken

Programmierkenntnisse brauchst du nicht. Wenn alles klappt, reicht ein kurzer
Kommentar mit deinem Modell. Wenn etwas nicht stimmt oder fehlt:

1. Auf 0.4.0 oder neuer aktualisieren und Home Assistant neu starten. Ältere
   Versionen schreiben persönliche Daten in die Diagnosedatei.
2. **Diagnose herunterladen:** Einstellungen → Geräte & Dienste → Philips Air+ →
   dein Gerät → *Diagnose herunterladen*. Sie zeigt den aktuellen Zustand des Geräts.
3. **Debug-Protokollierung einschalten:** Einstellungen → Geräte & Dienste →
   Philips Air+ → ⋮ → *Debug-Protokollierung aktivieren*.
4. **Immer nur eine Sache ändern**, am Gerät oder in der Philips-App: jede Stufe,
   jeden Modus, Kindersicherung, Display und so weiter. Nach jedem Schritt etwa
   40 Sekunden warten und Uhrzeit und Aktion notieren, z. B. `14:02 Stufe 1`.
5. **Debug-Protokollierung im selben Menü wieder ausschalten.** Home Assistant
   lädt das Log dann herunter.
6. Das Log in einem Texteditor öffnen und **nur die Zeilen mit `D-code`**
   kopieren. Sie zeigen, welcher Wert sich geändert hat, IDs und Namen sind
   maskiert. Andere Zeilen können Geräte-IDs oder Daten anderer Integrationen
   enthalten.
7. [Issue öffnen](https://github.com/Ka3seBr0t/HA_Philips_Air_Plus/issues/new/choose)
   oder in einem bestehenden antworten: mit Modell, der Liste aus Schritt 4, den
   `D-code`-Zeilen und der Diagnosedatei. Issues sind öffentlich, schau deshalb
   vorher alles durch.

Falls sich Philips-App und Home Assistant bei Schritt 4 ständig gegenseitig
trennen, nimm stattdessen die Tasten am Gerät.

## Fehlerbehebung

- **"Der Signierwert wurde in der Datei nicht gefunden"**: Stell sicher, dass du
  die Philips-Air+-/Philips-HomeCare-APK selbst hochgeladen hast, nicht nur ein
  Teilpaket für Sprache oder Bildschirmauflösung. Du brauchst die Basis-APK oder
  ein `.apkm`-/`.xapk`-Bundle, das sie enthält.
- **"Anmeldung bei der Philips-Cloud fehlgeschlagen"**: Prüf zuerst die
  Internetverbindung von Home Assistant und versuch es noch einmal. Klappt es
  weiter nicht, nimm eine APK aus einer anderen Quelle.
- **Das Gerät ist immer wieder kurz nicht verfügbar:** Schließ die Philips-App auf
  dem Handy. App und Home Assistant können sich gegenseitig trennen. Home
  Assistant verbindet sich von selbst wieder.
- **Home Assistant verlangt eine neue Anmeldung:** Philips hat die Anmeldung
  abgelehnt. Gib E-Mail und neuen Code ein. Ist die Cloud nur
  nicht erreichbar, versucht Home Assistant es von selbst noch einmal (ab 0.5.0).

## Repository-Aufbau

```
custom_components/philips_airplus/   die Integration (das, was der Marketplace installiert)
examples/                           Beispiel-Dashboard
notes/                              Entwicklungsnotizen (keine Zugangs- oder persönlichen Daten)
scripts/                            Entwicklungs-Helfer, für den Betrieb nicht nötig
tests/                              automatische Tests
```

Die dekompilierte App, die Analyse-Werkzeuge und Netzwerk-Mitschnitte aus der
Entwicklung sind nicht Teil dieses Repositorys.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
