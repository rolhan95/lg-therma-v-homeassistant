# LG Therma V (Modbus) für Home Assistant

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/custom_components/lg_therma_v/brand/dark_logo.png">
    <img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/custom_components/lg_therma_v/brand/logo.png" alt="LG Therma V (Modbus)" height="64">
  </picture>
</p>

[English version](README.md)

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=rolhan95&repository=lg-therma-v-homeassistant&category=integration)

Eine Home-Assistant-Integration, die eine LG-Therma-V-Luft-Wasser-Wärmepumpe über Modbus anbindet. Sie wurde für die Therma V R32 Monobloc HM121M U33 (12 kW, Baujahr 2021) mit Modbus RTU an der Außeneinheit entwickelt.

**Standardmäßig liest die Integration nur.** Sie sendet nie einen Schreibbefehl an die Wärmepumpe, solange Sie den Schreibzugriff nicht in den Optionen erlauben.

Dies ist ein privates Hobbyprojekt. Es steht in keiner Verbindung zu LG Electronics.

## Bilder

Alle Bilder zeigen nachgebildete Geräte und Beispielwerte. Ein Klick vergrößert das Bild.

<a href="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/dashboard.de.png"><img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/dashboard.de.png" alt="Dashboard mit Heizkreis, Temperaturverlauf, Leistungszahl und Wärmeleistung" width="860"></a>

| Einrichtung | Gerät | Optionen |
| :---: | :---: | :---: |
| <a href="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/setup.de.png"><img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/setup.de.png" alt="Einrichtungsdialog mit Verbindungsart, Slave-ID, Geräteprofil, Abfrageintervall und Schreibzugriff" width="270"></a> | <a href="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/device.de.png"><img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/device.de.png" alt="Geräteseite der Wärmepumpe mit Einstellungen und Sensoren" width="270"></a> | <a href="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/options.de.png"><img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/options.de.png" alt="Optionen mit Leistungssensor, Quelle für den Durchfluss und Schreibzugriff" width="270"></a> |

## Funktionen

- Verbindung über ein RS-485-zu-LAN-Gateway im Modus **Modbus TCP** oder im transparenten Modus (**RTU über TCP**) oder über einen **seriellen** USB-RS-485-Adapter
- Einrichtung vollständig in der Oberfläche, ohne YAML
- Sensoren: Vor- und Rücklauftemperatur, Warmwasserspeicher, Raum- und Außentemperatur, Durchfluss, Wasserdruck, Verdichterdrehzahl, Betriebszustand, Fehlercode
- Binärsensoren: Wasserpumpe, Verdichter, Abtauung, Heizstab (zwei Stufen), Heizstab Warmwasserspeicher, Störung, Heizen/Kühlen eingeschaltet, Warmwasser eingeschaltet, leiser Betrieb
- Die aktuellen Einstellungen der Wärmepumpe als reine Anzeige: Betriebsart, Regelart, Solltemperaturen, Sollwertverschiebung im Auto-Modus, Energiezustand
- Berechnete Sensoren:
  - **Wärmeleistung** in kW aus Durchfluss und Temperaturdifferenz
  - **Wärmeenergie** in kWh, nutzbar im Energie-Dashboard
  - **Entnommene Wärme** in kWh: die Wärme, die dem Wasser beim Abtauen oder Kühlen entzogen wird
  - **Leistungszahl (COP)** und **Leistungszahl 24 h (COP)**, wenn Sie einen Sensor für die elektrische Leistung der Wärmepumpe auswählen
- Schonende Abfrage: Alle Werte werden in fünf Blockanfragen gelesen, immer nur eine Anfrage gleichzeitig, alle 10 bis 120 Sekunden (Standard 30)
- Nach einem Verbindungsfehler werden alle Entitäten „nicht verfügbar“, und die Integration verbindet sich mit wachsendem Abstand neu (bis 5 Minuten)
- Diagnose mit einem Rohdaten-Dump aller gelesenen Register
- Service `lg_therma_v.read_register`, um beliebige Adressen zum Testen zu lesen
- Optionaler Schreibzugriff: Schalter für Heizen/Kühlen, Warmwasser und leisen Betrieb; als experimentelle Option Sollwerte, Betriebsart, Energiezustand (SG Ready) und eine Klima-Entität. Jeder geschriebene Wert wird zurückgelesen und geprüft
- Deutsch und Englisch

## Voraussetzungen

- Home Assistant 2026.12 oder neuer
- Die Modbus-Schnittstelle der Wärmepumpe: RTU, 9600 Baud, 8 Datenbits, keine Parität, 1 Stoppbit, Slave-ID standardmäßig 1
- Ein RS-485-zu-LAN-Gateway (zum Beispiel Waveshare RS485 TO POE ETH (B)) oder ein USB-RS-485-Adapter

Einstellungen am Gateway: 9600 Baud, 8N1 und einer dieser Modi:

| Modus des Gateways | Verbindungsart in der Integration | Port |
|---|---|---|
| Modbus TCP zu RTU | Modbus TCP | meist 502 |
| Transparent (TCP-Server, ohne Protokollumsetzung) | RTU über TCP | der im Gateway eingestellte Port |

Einige Quellen nennen DIP-Schalter auf der Platine der Wärmepumpe, die Modbus erst einschalten. Prüfen Sie das im Installationshandbuch Ihres Geräts.

## Installation

**Am schnellsten mit den beiden Knöpfen** (HACS muss installiert sein):

1. Repository in HACS öffnen, **Herunterladen** wählen und Home Assistant neu starten:

   [![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=rolhan95&repository=lg-therma-v-homeassistant&category=integration)

2. Nach dem Neustart die Einrichtung starten:

   [![Integration einrichten](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lg_therma_v)

Beim ersten Mal fragt die Seite von „My Home Assistant“ nach der Adresse Ihres Home Assistant.

Von Hand geht es so:

1. Öffnen Sie in Home Assistant den Marketplace (HACS) und fügen Sie `https://github.com/rolhan95/lg-therma-v-homeassistant` als benutzerdefiniertes Repository vom Typ „Integration“ hinzu.
2. Installieren Sie „LG Therma V (Modbus)“ und starten Sie Home Assistant neu, falls Sie dazu aufgefordert werden.
3. Wählen Sie unter **Einstellungen > Geräte & Dienste > Integration hinzufügen** den Eintrag „LG Therma V (Modbus)“.

## Einrichtung

1. Wählen Sie Verbindungsart, Slave-ID (1 bis 247), Geräteprofil und Abfrageintervall und entscheiden Sie, ob der Schreibzugriff erlaubt ist (standardmäßig aus).
2. Geben Sie Host und Port des Gateways ein oder den seriellen Anschluss und die Baudrate.
3. Die Integration prüft die Verbindung, indem sie die Vorlauftemperatur liest (Input-Register 3).

Die Verbindung ändern Sie später über **Neu konfigurieren**. Unter **Konfigurieren** stellen Sie das Abfrageintervall, den Leistungssensor für die Leistungszahl und den Schreibzugriff ein.

## Schreibzugriff

Der Schreibzugriff ist standardmäßig aus. Er hat drei Stufen, die Sie unter **Konfigurieren** einstellen:

| Stufe | Was Sie erhalten | Register |
|---|---|---|
| Schreibzugriff erlauben | Schalter für Heizen/Kühlen, Warmwasser und leisen Betrieb | Coils 0 bis 2 |
| Sollwerte, Betriebsart und Energiezustand (experimentell) | Zahlenfelder für die Solltemperatur von Kreis 1, die Sollwertverschiebung im Auto-Modus und die Warmwasser-Solltemperatur; Auswahlfelder für Betriebsart und Energiezustand | Holding-Register 0, 2, 4, 8, 9 |
| Klima-Entität für Kreis 1 | Eine Thermostat-Entität, die Ein/Aus, Betriebsart und Solltemperatur zusammenfasst | dieselben Register |

Ein Wert, der geschrieben werden kann, wird nur von einer Entität gezeigt: Der Schalter ersetzt den Binärsensor desselben Coils, das Zahlenfeld ersetzt den Sensor desselben Sollwerts.

Das Schreiben der Sollwerte gilt als experimentell, weil sich die Quellen nicht einig sind, ob diese Baureihe es annimmt. Manche Anwender berichten von Schreibfehlern.

Diese Sicherungen gelten für jeden Schreibvorgang:

- **Nur bekannte Adressen.** Die Integration schreibt nur die oben genannten Adressen und nur die der Stufen, die Sie eingeschaltet haben. Sie schreibt immer nur ein Coil oder ein Register.
- **Feste Grenzen.** Solltemperatur Kreis 1: 30 bis 50 °C (16 bis 30 °C, wenn die Wärmepumpe nach Raumtemperatur regelt). Sollwertverschiebung Auto: −5 bis +5 K. Warmwasser: 40 bis 60 °C. Werte außerhalb der Grenzen werden nie gesendet.
- **Rücklesen.** Nach jedem Schreiben wird der Wert zurückgelesen. Weicht er ab oder lehnt die Wärmepumpe das Schreiben ab, erhalten Sie eine Fehlermeldung und einen Reparaturhinweis. Die Entität zeigt weiter den Wert der Wärmepumpe.
- **Schreibsperre für Sollwerte.** Jeder Sollwert wird höchstens alle 15 Minuten geschrieben und nur, wenn er sich um mindestens 1 K ändert. Beide Werte ändern Sie in den Optionen (1 bis 240 Minuten, 0,5 bis 5 K). Eine Änderung, die zu früh kommt oder zu klein ist, wird mit einer Meldung abgelehnt und nicht später nachgeholt. Automationen, die einen Sollwert anpassen, sollten deshalb nicht öfter laufen, als die Sperre erlaubt.

Schalter, Betriebsart und Energiezustand haben keine Schreibsperre.

### Energiezustand (SG Ready)

Über den Energiezustand kann eine Automation zum Beispiel überschüssigen Solarstrom nutzen. Was die Wärmepumpe in jedem Zustand tut, etwa um wie viel sie die Solltemperaturen anhebt, wird an ihrer Kabelfernbedienung eingestellt.

- Die Wärmepumpe folgt dem Wert nur, wenn der Energiezustand in den Installateureinstellungen der Fernbedienung auf **Modbus** gestellt ist. Bei „Nicht verwenden“ oder „Digitaler Eingang“ hat der Wert keine Wirkung.
- **Zwangsabschaltung** schaltet die Wärmepumpe ab, bis ein anderer Zustand geschrieben wird. Die Integration setzt den Zustand nicht von selbst zurück, auch nicht beim Beenden von Home Assistant. Ihre Automation sollte immer zum **Normalbetrieb** zurückkehren.
- Höhere Zustände können die Warmwassertemperatur anheben. Beachten Sie die Verbrühungsgefahr.

## Berechnete Sensoren

**Wärmeleistung** = Durchfluss [l/min] × (Vorlauf − Rücklauf) [K] × 4,186 / 60, in kW, mit Wasser bei ca. 1 kg/l. Während die Wärmepumpe abtaut, zeigt der Sensor „unbekannt“. So verfälschen Abtauphasen den Live-Wert nicht.

**Durchfluss**: Manche Wärmepumpen melden den Durchfluss 0, obwohl Wasser fließt. Die Sensoren für Durchfluss und Wärmeleistung zeigen dann „unbekannt“. In den Optionen können Sie einen Sensor auswählen, der den Durchfluss misst, oder einen festen Durchfluss in l/min eintragen. Beides ersetzt den Wert der Wärmepumpe in der Berechnung. Der feste Wert gilt, solange die Wasserpumpe läuft; Wärmeleistung, Energie und Leistungszahl sind dann nur Näherungswerte.

**Wärmeenergie** summiert die Wärmeleistung, solange Wärme an das Wasser abgegeben wird. Der Zähler sinkt nie (`total_increasing`).

**Entnommene Wärme** summiert die Energie, solange der Vorlauf kälter ist als der Rücklauf. Das ist beim Abtauen und im Kühlbetrieb der Fall. Netto-Wärme = Wärmeenergie − entnommene Wärme.

Beide Zähler bleiben über Neustarts erhalten. Zeit ohne Daten, etwa bei einem Verbindungsausfall, wird nicht gezählt.

**Leistungszahl (COP)** = Wärmeleistung / elektrische Leistung. Dafür ist ein Sensor nötig, der die elektrische Leistung der Wärmepumpe misst, denn die Wärmepumpe selbst liefert diesen Wert nicht. Beim Abtauen und unter 50 W wird keine Leistungszahl angezeigt.

**Leistungszahl 24 h (COP)** = Netto-Wärme / elektrische Energie der letzten 24 Stunden. Netto-Wärme ist die abgegebene Wärme abzüglich der Wärme, die dem Wasser beim Abtauen entzogen wird. Die elektrische Energie wird aus dem Leistungssensor aufsummiert, einschließlich Bereitschaftsverbrauch. Zeit ohne Daten der Wärmepumpe oder ohne Wert des Leistungssensors wird nicht gezählt. Der Wert erscheint, sobald 0,1 kWh Strom gezählt sind, und umfasst bis dahin weniger als 24 Stunden; das Attribut „Erfasste Stunden“ zeigt, wie viel. Das Zeitfenster bleibt über Neustarts erhalten.

## Register am eigenen Gerät prüfen

Die Registertabelle beruht auf der Modbus-Tabelle in LGs Installationshandbuch zur Therma V Monobloc 3 Series und ist aus Community-Quellen ergänzt. Sie kann an Ihrem Gerät abweichen. So prüfen Sie sie:

- **Diagnose**: Wählen Sie auf der Geräteseite „Diagnose herunterladen“. Die Datei listet jedes gelesene Register mit Rohwert, Wert mit Vorzeichen und umgerechnetem Wert.
- **Service** `lg_therma_v.read_register`: liest eine beliebige Adresse. Er steht Administratoren sowie Automationen und Skripten zur Verfügung, und es läuft immer nur ein Aufruf gleichzeitig. Zum Beispiel

  ```yaml
  action: lg_therma_v.read_register
  data:
    register_type: input
    address: 12
    count: 1
  ```

Lehnt die Wärmepumpe eine Adresse in drei Abfragezyklen hintereinander ab, liest die Integration sie nicht mehr, die betroffene Entität wird „nicht verfügbar“, und die Adresse steht in der Diagnose. Einmal pro Stunde versucht die Integration eine solche Adresse erneut und liest sie wieder, sobald sie antwortet.

## Registertabelle des Profils „Therma V R32 Monobloc (2021)“

Die Adressen zählen ab 0. Das LG-Handbuch zählt ab 1 mit führender Typziffer: Die Handbuchnummer 30013 ist Input-Register 12. Messwerte werden als Input-Register gelesen, Einstellungen als Holding-Register. Geschrieben werden können nur die Coils 0 bis 2 und die Holding-Register 0, 2, 4, 8 und 9, und nur mit Schreibzugriff.

| Typ | Adresse | Inhalt | Skalierung | Quellen |
|---|---|---|---|---|
| Coil | 0 / 1 / 2 | Heizen/Kühlen ein, Warmwasser ein, leiser Betrieb | – | einig |
| Discrete | 1 / 3 / 4 / 13 | Wasserpumpe, Verdichter, Abtauung, Störung | – | einig |
| Discrete | 0 | Durchflussstatus. LG-Handbuch: 1 = Durchfluss zu niedrig. Eine echte HM121M U33 meldet 1 im normalen Betrieb, deshalb zeigt die Entität nur an/aus | – | Bedeutung nicht bestätigt, standardmäßig deaktiviert |
| Discrete | 2, 5, 6, 7, 9 | Externe Pumpe, Warmwasserbereitung, Warmwasser-Desinfektion, leiser Betrieb aktiv, Solarpumpe | – | LG-Handbuch, standardmäßig deaktiviert |
| Discrete | 10 / 11 / 12 | Heizstab Stufe 1, Stufe 2, Heizstab Warmwasserspeicher | – | LG-Handbuch |
| Input | 0 | Fehlercode | – | einig |
| Input | 1 | Betriebszustand (0 Bereitschaft, 1 Kühlen, 2 Heizen) | – | LG-Handbuch |
| Input | 2 / 3 / 5 / 7 | Rücklauf, Vorlauf, Warmwasserspeicher, Raumtemperatur | 0,1 °C, mit Vorzeichen | einig |
| Input | 8 | Durchfluss | 0,1 l/min | einig |
| Input | 11 | Energiezustand Eingang (0 bis 8 wie Holding 9) | – | LG-Handbuch, standardmäßig deaktiviert |
| Input | 12 | Außentemperatur | 0,1 °C, mit Vorzeichen | einig |
| Input | 13 | Wasserdruck | 0,1 bar | eine Quelle nennt 0,01 bar |
| Input | 24 | Verdichterdrehzahl | rps (Umdrehungen pro Sekunde, dieselbe Zahl wie Hz) | nicht im LG-Handbuch; eine Quelle rechnet in U/min um |
| Input | 4, 6, 9, 10 | Temperatur nach Heizstab, Solarkollektor, Kreis 2 | 0,1 °C | zwei Quellen, standardmäßig deaktiviert |
| Input | 18, 19, 22, 23 | Sauggas, Heißgas, Hoch- und Niederdruck | 0,1 °C, 0,01 bar | Skalierung der Drücke aus einer Quelle, standardmäßig deaktiviert |
| Input | 16, 17, 20, 21 | Kältemittelleitung (Eintritt, Austritt), Verdampfer (Eintritt, Austritt) | 0,1 °C | von den Quellen verschieden benannt, standardmäßig deaktiviert |
| Holding | 0 | Betriebsart (0 Kühlen, 3 Auto, 4 Heizen) | – | einig |
| Holding | 1 | Regelart (0 Vorlauf, 1 Rücklauf, 2 Raumluft) | – | LG-Handbuch; eine Quelle nennt Warmwasser-Soll |
| Holding | 2 | Solltemperatur Kreis 1 | 0,1 °C | einig |
| Holding | 4 | Sollwertverschiebung Auto Kreis 1 | K, mit Vorzeichen | zwei Quellen |
| Holding | 8 | Warmwasser-Solltemperatur | 0,1 °C | drei Quellen |
| Holding | 9 | Energiezustand: 0 nicht verwendet, 1 Zwangsabschaltung, 2 Normalbetrieb, 3 Einschaltempfehlung, 4 Einschaltbefehl, 5 Einschaltbefehl Stufe 2, 6 Einschaltempfehlung Stufe 1, 7 Energiesparen, 8 starkes Energiesparen | – | LG-Handbuch |

Geräte mit dem externen LG-Modul PMBUSB00A nutzen andere Adressen und brauchen ein eigenes Profil.

## Profil ergänzen oder ändern

Die Registertabelle liegt in einer eigenen Datei: `custom_components/lg_therma_v/profiles/therma_v_r32_2021.py`. Für eine andere Baureihe kopieren Sie die Datei, passen die Tabellen an und tragen das Profil in `PROFILES` in `profiles/__init__.py` ein. Anderer Code muss nicht geändert werden. Pull Requests mit Profilen, die an einem echten Gerät geprüft wurden, sind willkommen.

## Hinweise

- Zu häufiges Abfragen soll bei manchen Geräten Kommunikationsfehler an der Kabelfernbedienung auslösen. Der Standard von 30 Sekunden ist ein vorsichtiger Wert.
- Eine Temperatur von −64,9 °C oder weniger bedeutet, dass kein Fühler angeschlossen ist. Die Entität zeigt dann „unbekannt“.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
