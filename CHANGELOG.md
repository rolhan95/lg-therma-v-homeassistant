# Changelog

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
