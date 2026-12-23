# Changelog

## 0.3.0 – 2026-12-23

- New: sensor "COP (24 h)", net heat divided by electrical energy over the last 24 hours. It needs the sensor for the electrical power, like the COP
- Changed: "Compressor frequency" is now called "Compressor speed" and is shown in rps (revolutions per second) instead of Hz. The number and the entity ID stay the same; Home Assistant asks once to confirm the new unit of the statistics
- Fixed: the binary sensor "Flow rate too low" showed "Problem" on a heat pump that runs normally. It is now called "Water flow status" and only shows on/off, because the meaning of the value is not confirmed for this model series. The entity ID stays the same

## 0.2.0 – 2026-12-23

First version that was checked against a real heat pump (reading only).

- Logo of the integration for light and dark themes, next to the icon
- A flow rate of 0 while the water pump runs and a water pressure of 0 are shown as "unknown", because the heat pump does not provide the value; thermal power and energy no longer show 0 in this case
- New options for heat pumps without a flow rate: a sensor that measures the flow, or a fixed flow rate
- Room temperatures of -40 °C or lower are shown as "unknown" (sensor not connected)
- Four more temperatures of the refrigerant circuit, disabled by default
- Diagnostics additionally show the flow rate used for the calculation and where it comes from
- New: energy state (SG Ready) as a selection, part of the experimental set points; the sensor now shows a text instead of the raw number, so automations that use the number must be adjusted
- New binary sensors: backup heater step 1 and 2, hot water tank heater; disabled by default: solar pump. New sensor, disabled by default: energy state input
- Corrected after the LG manual: "Water flow" is now called "Flow rate too low" (on = too low), and the former "Hot water tank heater" is now "Hot water disinfection"

## 0.1.1 – 2026-12-20

Security and robustness fixes after a security review of version 0.1.0.

- The service `lg_therma_v.read_register` is now available to administrators (and to automations and scripts) only, and one call runs at a time
- The write lock and the minimum change of a set point now also hold when the number field and the climate entity are used at the same moment
- After write access is switched off or the heat pump is removed, requests that were still waiting are no longer sent
- An address the heat pump rejects is only taken out of the polling after three rejections in a row and is tried again once an hour; a single faulty reply no longer makes entities unavailable until a reload
- A block the heat pump only answers in smaller requests is split instead of being asked again in every cycle
- Error messages no longer contain the address of the gateway or the serial port; the debug log still does
- Diagnostics additionally list the addresses that were rejected lately and are still being read

## 0.1.0 – 2026-12-20

First release. By default the integration only reads and never sends a write request to the heat pump.

- Connection via Modbus TCP, RTU over TCP or a serial RS-485 adapter, set up in the user interface
- Device profile "Therma V R32 Monobloc (2021)" with the register map in its own file
- Sensors and binary sensors for temperatures, flow rate, water pressure, compressor, pump, defrost, error state and the current settings of the heat pump
- Calculated sensors: thermal power, thermal energy, heat extracted (defrost, cooling) and optionally the COP with an external power sensor
- Gentle polling: five block requests per cycle, one request at a time, interval 10 to 120 s
- Reconnect with increasing interval after connection errors
- Diagnostics with a raw dump of all registers and the service `lg_therma_v.read_register` to check addresses on the device
- Optional write access (off by default): switches for heating/cooling, hot water and silent mode
- Experimental option: set points as number fields with fixed limits, operating mode as a selection and a climate entity for circuit 1
- Safeguards when writing: only known addresses, read-back check with error message and repair notice, write lock for set points (at most every 15 minutes, only from a change of 1 K, both adjustable)
- German and English translations

---

## 0.3.0 – 23.12.2026

- Neu: Sensor „Leistungszahl 24 h (COP)“, Netto-Wärme geteilt durch elektrische Energie der letzten 24 Stunden. Er braucht wie die Leistungszahl den Sensor für die elektrische Leistung
- Geändert: „Verdichterfrequenz“ heißt jetzt „Verdichterdrehzahl“ und wird in rps (Umdrehungen pro Sekunde) statt in Hz angezeigt. Zahl und Entitäts-ID bleiben gleich; Home Assistant fragt einmal, ob die neue Einheit der Statistik bestätigt werden soll
- Behoben: Der Binärsensor „Durchfluss zu niedrig“ zeigte „Problem“ an einer Wärmepumpe, die normal läuft. Er heißt jetzt „Durchflussstatus“ und zeigt nur an/aus, weil die Bedeutung des Werts für diese Baureihe nicht bestätigt ist. Die Entitäts-ID bleibt gleich

## 0.2.0 – 23.12.2026

Erste Version, die an einer echten Wärmepumpe geprüft wurde (nur Lesen).

- Logo der Integration für helles und dunkles Design, zusätzlich zum Symbol
- Durchfluss 0 bei laufender Wasserpumpe und Wasserdruck 0 werden als „unbekannt“ angezeigt, weil die Wärmepumpe den Wert nicht liefert; Wärmeleistung und Energie zeigen dann nicht mehr 0
- Neue Optionen für Wärmepumpen ohne Durchflusswert: ein Sensor, der den Durchfluss misst, oder ein fester Durchfluss
- Raumtemperaturen von -40 °C oder weniger werden als „unbekannt“ angezeigt (Fühler nicht angeschlossen)
- Vier weitere Temperaturen des Kältekreises, standardmäßig deaktiviert
- Die Diagnose zeigt zusätzlich den für die Berechnung verwendeten Durchfluss und seine Herkunft
- Neu: Energiezustand (SG Ready) als Auswahl, Teil der experimentellen Sollwerte; der Sensor zeigt jetzt einen Text statt der Zahl, Automationen mit der Zahl müssen angepasst werden
- Neue Binärsensoren: Heizstab Stufe 1 und 2, Heizstab Warmwasserspeicher; standardmäßig deaktiviert: Solarpumpe. Neuer Sensor, standardmäßig deaktiviert: Energiezustand Eingang
- Nach dem LG-Handbuch korrigiert: „Durchfluss vorhanden“ heißt jetzt „Durchfluss zu niedrig“ (an = zu niedrig), und der bisherige „Heizstab Warmwasserspeicher“ heißt jetzt „Warmwasser-Desinfektion“

## 0.1.1 – 20.12.2026

Korrekturen für Sicherheit und Robustheit nach einer Sicherheitsprüfung der Version 0.1.0.

- Der Service `lg_therma_v.read_register` steht nur noch Administratoren (sowie Automationen und Skripten) zur Verfügung, und es läuft immer nur ein Aufruf gleichzeitig
- Schreibsperre und Mindeständerung eines Sollwerts gelten jetzt auch, wenn Zahlenfeld und Klima-Entität im selben Moment bedient werden
- Nach dem Abschalten des Schreibzugriffs oder dem Entfernen der Wärmepumpe werden noch wartende Anfragen nicht mehr gesendet
- Eine Adresse, die die Wärmepumpe ablehnt, wird erst nach drei Ablehnungen in Folge aus der Abfrage genommen und einmal pro Stunde erneut versucht; eine einzelne fehlerhafte Antwort macht Entitäten nicht mehr bis zum Neuladen „nicht verfügbar“
- Ein Block, den die Wärmepumpe nur in kleineren Anfragen beantwortet, wird geteilt, statt in jedem Zyklus erneut angefragt zu werden
- Fehlermeldungen enthalten nicht mehr die Adresse des Gateways oder den seriellen Anschluss; im Debug-Log steht sie weiterhin
- Die Diagnose nennt zusätzlich die Adressen, die zuletzt abgelehnt wurden und noch gelesen werden

## 0.1.0 – 20.12.2026

Erste Version. Standardmäßig liest die Integration nur und sendet nie einen Schreibbefehl an die Wärmepumpe.

- Verbindung über Modbus TCP, RTU über TCP oder einen seriellen RS-485-Adapter, Einrichtung in der Oberfläche
- Geräteprofil „Therma V R32 Monobloc (2021)“ mit der Registertabelle in einer eigenen Datei
- Sensoren und Binärsensoren für Temperaturen, Durchfluss, Wasserdruck, Verdichter, Pumpe, Abtauung, Störung und die aktuellen Einstellungen der Wärmepumpe
- Berechnete Sensoren: Wärmeleistung, Wärmeenergie, entnommene Wärme (Abtauung, Kühlen) und optional die Leistungszahl (COP) mit einem externen Leistungssensor
- Schonende Abfrage: fünf Blockanfragen je Zyklus, immer nur eine Anfrage gleichzeitig, Intervall 10 bis 120 s
- Neuverbindung mit wachsendem Abstand nach Verbindungsfehlern
- Diagnose mit Rohdaten-Dump aller Register und der Service `lg_therma_v.read_register`, um Adressen am Gerät zu prüfen
- Optionaler Schreibzugriff (standardmäßig aus): Schalter für Heizen/Kühlen, Warmwasser und leisen Betrieb
- Experimentelle Option: Sollwerte als Zahlenfelder mit festen Grenzen, Betriebsart als Auswahl und eine Klima-Entität für Kreis 1
- Sicherungen beim Schreiben: nur bekannte Adressen, Rücklesen mit Fehlermeldung und Reparaturhinweis, Schreibsperre für Sollwerte (höchstens alle 15 Minuten, erst ab 1 K Änderung, beides einstellbar)
- Übersetzungen auf Deutsch und Englisch
