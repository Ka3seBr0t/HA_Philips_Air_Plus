# Philips Air+ für Home Assistant

[🇬🇧 English](README.md) | 🇩🇪 Deutsch

<img src="https://raw.githubusercontent.com/Ka3seBr0t/HA_Philips_Air_Plus/main/brand/logo.png" alt="Philips Air+ Integrations-Icon" width="96" height="96">

[![Öffne deine Home-Assistant-Instanz und öffne ein Repository in der Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Ka3seBr0t&repository=HA_Philips_Air_Plus&category=integration)

Eine Home-Assistant-Custom-Integration für **Philips-Air+-Cloud-only-Ventilatoren**,
verifiziert am **CX3550/01** (Standventilator "Series 3000", Air-Matters-App).
Diese Ventilatoren haben keine lokale API — sie werden über ein AWS-IoT-Device-Shadow
per MQTT-over-WSS gesteuert, hinter Philips' clientseitig signierter *air-matters/gaoda*-
Auth-Kette.

> **Nicht** die Upstream-Versuni/HomeID-Integration (z.B.
> `ShorMeneses/philips-airplus-homeassistant`). Die liefert "no devices
> found" für den CX3550 — sie zielt auf ein anderes Backend (die
> AC-Luftreiniger-Linie). Diese Integration spricht das tatsächliche
> Cloud-Protokoll des Ventilators.

## Haftungsausschluss

*Inoffiziell, nicht mit Philips/Versuni verbunden. Markennamen werden nur
beschreibend verwendet, um kompatible Geräte zu identifizieren. Diese
Integration betreibt Reverse Engineering ausschließlich zur Interoperabilität
mit dem eigenen Gerät (§§69e, 69g UrhG; Richtlinie 2009/24/EG Art. 6 & 8;
§3 GeschGehG). Keine App-Konstanten, keine dekompilierte APK und keine
persönlichen Daten werden veröffentlicht oder weitergegeben. Jeder Nutzer
extrahiert den Signierwert aus seiner eigenen, rechtmäßig erworbenen Kopie
der App.* Dies ist **keine Rechtsberatung**.

## Warum du eine APK bereitstellen musst

Das Cloud-Backend dieses Ventilators braucht einen clientseitigen
HMAC-Signierwert (`mSecret`), den Philips ausschließlich in der eigenen App
einbettet — es gibt keine API, keinen Konfigurations-Endpunkt und keinen
Account-Flow, der ihn herausgibt. Der einzige Weg, ihn zu bekommen, ist die
Extraktion aus einer Kopie der App, zu deren Nutzung du berechtigt bist —
genau wie bei jedem anderen Interoperabilitäts-Tool.

Dieses Repo liefert diesen Wert daher **niemals mit**. Stattdessen extrahiert
die Integration ihn lokal aus einer APK, die **du** beim Setup bereitstellst,
und speichert ihn ausschließlich in deiner eigenen Home-Assistant-Instanz.
Nichts wird irgendwohin hochgeladen. Siehe
[`custom_components/philips_airplus/apk_extract.py`](custom_components/philips_airplus/apk_extract.py)
für die (winzige, abhängigkeitsfreie) Extraktions-Logik.

## Einrichtung

### 1. Installation via HACS

Klick auf den "In HACS öffnen"-Button oben (fügt dieses Repository
automatisch zu HACS hinzu), installier dann "Philips Air+" aus HACS. Oder
füg es manuell als HACS-Custom-Repository hinzu, oder kopier
`custom_components/philips_airplus/` in deinen HA-Ordner
`config/custom_components/`. Home Assistant neu starten.

### 2. Integration hinzufügen

**Einstellungen → Geräte & Dienste → Integration hinzufügen → "Philips Air+"**, dann:

1. **Lade die Philips-Air+-APK hoch** (`com.philips.ph.homecare`). Jede
   dieser Quellen funktioniert — der Signierwert ist über App-Versionen/
   Regionen hinweg identisch:
   - **Am saubersten / vertrauenswürdigsten:** vom eigenen Handy ziehen —
     `adb shell pm path com.philips.ph.homecare`, dann `adb pull <path>`.
   - **Bequem:** von [APKMirror, Version 3.19.0](https://www.apkmirror.com/apk/versuni-netherlands-b-v/philips-air/philips-air-3-19-0-release/)
     (Juni 2026) im Browser herunterladen. Falls der Link bei dir 404
     liefert, hat Philips eine neuere Version veröffentlicht — nutz
     stattdessen die [App-Übersichtsseite](https://www.apkmirror.com/apk/versuni-netherlands-b-v/philips-air/),
     die immer die aktuelle Version listet. Die Integration liest nur
     Text-Strings aus der Datei — sie führt sie nie aus — aber das eigene
     Gerät ist trotzdem die vertrauenswürdigste Quelle.
   - **iPhone-Nutzer:** Die APK ist nur eine Datei, die einmal hochgeladen
     wird. Ein Android-Gerät ist nicht nötig: am Computer im Browser
     herunterladen und die iOS-App mit demselben Philips-Konto weiter nutzen.
2. **Gib deine Philips-Konto-E-Mail ein.** Du bekommst einen 6-stelligen
   Code per E-Mail.
3. **Gib den Code ein.** Die Integration meldet sich an, entdeckt deine
   gebundenen Geräte und legt den Eintrag an.

Das war's — kein Passwort, keine manuellen IDs, nichts, was aus
Traffic-Mitschnitten rausgesucht werden müsste.

## Was du bekommst (pro Ventilator)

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

Alle Steuer-Writes sind an einem physischen CX3550/01 verifiziert: An/Aus,
Stufe 1/2/3, Schlafen-/Natürlich-Presets, Oszillation, Piepton, Timer An/Aus
und -Dauer.

## Weitere Modelle

Andere in der Air+-App eingebundene Geräte werden an der Modell-ID erkannt:

| Modelle | Haupt-Entität | Stand |
|---|---|---|
| CX3550 | `fan` | verifiziert |
| Heizlüfter CX3120, CX5120, CX7550 | `fan` wie beim CX3550, dazu Raumtemperatur | Temperatur am CX3120/01 verifiziert; keine Heizungssteuerung |
| AC3360 | `fan`: 8 Presets und passender Regler | am AC3360/11 verifiziert (Firmware 0.2.1) |
| AC2210, AC2220, AC2221, AC3210, AC3220, AC3221, AC4220, AC4221 | `fan`: 5 Stufen, Presets Automatisch / Schlafen / Mittel / Turbo | **noch nicht verifiziert** |
| HU5710, HU1509, HU1510, HU4209, HU4210 | `humidifier`: Zielwert 30–70 %, Modi Automatisch / Schlafen / Mittel / Hoch | **noch nicht verifiziert** |
| AC2889, AC3259, AC5659, AC5660 | `fan` + Filter-Protokoll, siehe "Klassische Luftreiniger" | Anzeige am AC2889/10 verifiziert, Steuerung nur kurz getestet |
| alles andere | wird wie ein CX3550 behandelt | An/Aus funktioniert meist |

Die "noch nicht verifiziert"-Zeilen nutzen die Codes, die
[philips-airpurifier-coap](https://github.com/kongo09/philips-airpurifier-coap)
für dieselben Modelle dokumentiert. Wenn etwas nicht stimmt, öffne ein Issue mit
Debug-Log (Einstellungen → Geräte & Dienste → Philips Air+ → Debug-Protokollierung
aktivieren, dann die Funktionen in der Philips-App durchgehen). Geräte-IDs und
-Namen sind im protokollierten Gerätezustand maskiert, prüf die Datei trotzdem
vor dem Hochladen.

Je nach Modell gibt es außerdem einen Schalter für Kinder-/Haustiersperre, eine
Auswahl für die Displayhelligkeit und Sensoren für PM2.5, Allergenindex,
Gasindex, Temperatur, Luftfeuchtigkeit und Filter-Reststunden. Diese Sensoren
erscheinen, sobald das Gerät den Wert meldet.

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
| Luftreiniger | `fan` | an/aus, 5 Stufen (Schlaf / 1 / 2 / 3 / Turbo), Voreinstellung **Automatisch** |
| Automatik-Programm | `select` | Programm für *Automatisch*: Allgemein / Allergen / Bakterien und Viren |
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

## Fehlerbehebung

- **"Could not find the signing value in that file"** — stell sicher, dass
  du die Philips-Air+-/Philips-HomeCare-APK selbst hochgeladen hast, nicht
  einen Sprach-/Density-only-Split. Die Basis-APK (oder ein `.apkm`-/
  `.xapk`-Bundle, das sie enthält) wird gebraucht.
- **"Authentication failed against the Philips cloud"** — selten, aber
  manche APK-Varianten/Regions-Builds können abweichen. Probier eine andere
  Quelle für die APK (z.B. das eigene Gerät via `adb pull` statt einer
  Mirror-Seite).
- **Schließ die Philips-Handy-App, während Home Assistant verbunden ist.**
  Halten beide eine Verbindung mit derselben Client-Identität, trennt AWS
  IoT eine davon (`rc 128`); HA macht Backoff und verbindet neu, aber die
  App kämpft weiter dagegen an.
- Auth-Fehler im laufenden Betrieb (z.B. Account-Änderungen) lösen
  automatisch einen Reauth-Flow aus — E-Mail/Code erneut in der UI eingeben.

## Repository-Aufbau

```
custom_components/philips_airplus/   die Integration (das, was HACS installiert)
notes/                                bereinigte RE-Prozess-Notizen (keine Secrets/persönlichen Daten)
```

Dekompilierte APK-Inhalte, RE-Tooling und rohe Netzwerk-Mitschnitte aus der
Entwicklung sind gitignored und nie Teil der Repository-History.

## Lizenz

MIT — siehe [LICENSE](LICENSE).
