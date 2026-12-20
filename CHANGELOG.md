# Changelog

## 0.1.0 – 2026-12-20

First release. Read-only: this version never sends a write request to the heat pump.

- Connection via Modbus TCP, RTU over TCP or a serial RS-485 adapter, set up in the user interface
- Device profile "Therma V R32 Monobloc (2021)" with the register map in its own file
- Sensors and binary sensors for temperatures, flow rate, water pressure, compressor, pump, defrost, error state and the current settings of the heat pump
- Calculated sensors: thermal power, thermal energy, heat extracted (defrost, cooling) and optionally the COP with an external power sensor
- Gentle polling: five block requests per cycle, one request at a time, interval 10 to 120 s
- Reconnect with increasing interval after connection errors
- Diagnostics with a raw dump of all registers and the service `lg_therma_v.read_register` to check addresses on the device
- German and English translations

---

## 0.1.0 – 20.12.2026

Erste Version. Nur lesend: Diese Version sendet nie einen Schreibbefehl an die Wärmepumpe.

- Verbindung über Modbus TCP, RTU über TCP oder einen seriellen RS-485-Adapter, Einrichtung in der Oberfläche
- Geräteprofil „Therma V R32 Monobloc (2021)“ mit der Registertabelle in einer eigenen Datei
- Sensoren und Binärsensoren für Temperaturen, Durchfluss, Wasserdruck, Verdichter, Pumpe, Abtauung, Störung und die aktuellen Einstellungen der Wärmepumpe
- Berechnete Sensoren: Wärmeleistung, Wärmeenergie, entnommene Wärme (Abtauung, Kühlen) und optional die Leistungszahl (COP) mit einem externen Leistungssensor
- Schonende Abfrage: fünf Blockanfragen je Zyklus, immer nur eine Anfrage gleichzeitig, Intervall 10 bis 120 s
- Neuverbindung mit wachsendem Abstand nach Verbindungsfehlern
- Diagnose mit Rohdaten-Dump aller Register und der Service `lg_therma_v.read_register`, um Adressen am Gerät zu prüfen
- Übersetzungen auf Deutsch und Englisch
