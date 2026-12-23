"""Build translations/en.json and translations/de.json from one table.

Version 1.5.0 (2026-12-23): COP over 24 hours, compressor speed.
Version 1.4.1 (2026-12-23): flow status named neutrally.
Version 1.4.0 (2026-12-23): energy state, heaters, solar pump; names of
    the flow status and the disinfection corrected after the LG manual.
Version 1.3.0 (2026-12-23): options for the flow rate, names of four sensors of
    the refrigerant circuit.
Version 1.2.0 (2026-12-20): error message when a read_register call is refused
    because another one is still running.
Version 1.1.0 (2026-12-20): texts for write access (options, switch, number,
    select, climate, repair issues, error messages).
Version 1.0.0 (2026-12-20): first version.

Keeping both languages side by side makes sure that no key is missing in
one of them. Run: python tools/build_translations.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TARGET = Path(__file__).parent.parent / "custom_components" / "lg_therma_v"

# Used by the sensors and the select of the energy state.
ENERGY_STATES: dict[str, Any] = {
    "not_used": ("Not used", "Nicht verwendet"),
    "forced_off": ("Forced off (SG Ready 1)", "Zwangsabschaltung (SG Ready 1)"),
    "normal": ("Normal operation (SG Ready 2)", "Normalbetrieb (SG Ready 2)"),
    "on_recommendation": (
        "On recommendation (SG Ready 3)",
        "Einschaltempfehlung (SG Ready 3)",
    ),
    "on_command": ("On command (SG Ready 4)", "Einschaltbefehl (SG Ready 4)"),
    "on_command_step2": ("On command step 2", "Einschaltbefehl Stufe 2"),
    "on_recommendation_step1": (
        "On recommendation step 1",
        "Einschaltempfehlung Stufe 1",
    ),
    "energy_saving": ("Energy saving", "Energiesparen"),
    "super_energy_saving": ("Super energy saving", "Starkes Energiesparen"),
}

# Every leaf is a tuple (English, German).
T: dict[str, Any] = {
    "config": {
        "step": {
            "user": {
                "title": ("LG Therma V (Modbus)", "LG Therma V (Modbus)"),
                "description": (
                    "Connect an LG Therma V heat pump via Modbus. Without write access the integration only reads values and never sends a write request to the heat pump.",
                    "Binden Sie eine LG-Therma-V-Wärmepumpe über Modbus an. Ohne Schreibzugriff liest die Integration nur Werte und sendet nie einen Schreibbefehl an die Wärmepumpe.",
                ),
                "data": {
                    "connection_type": ("Connection type", "Verbindungsart"),
                    "slave_id": ("Slave ID", "Slave-ID"),
                    "profile": ("Device profile", "Geräteprofil"),
                    "scan_interval": ("Poll interval", "Abfrageintervall"),
                    "allow_write": ("Allow write access", "Schreibzugriff erlauben"),
                },
                "data_description": {
                    "connection_type": (
                        "Modbus TCP: the gateway converts Modbus TCP to RTU. RTU over TCP: the gateway forwards the serial data unchanged (transparent mode). Serial: a USB RS-485 adapter on the Home Assistant host.",
                        "Modbus TCP: Das Gateway setzt Modbus TCP in RTU um. RTU über TCP: Das Gateway leitet die seriellen Daten unverändert weiter (transparenter Modus). Seriell: ein USB-RS-485-Adapter am Home-Assistant-Rechner.",
                    ),
                    "slave_id": (
                        "Modbus address of the heat pump, 1 to 247. The factory setting is 1.",
                        "Modbus-Adresse der Wärmepumpe, 1 bis 247. Die Werkseinstellung ist 1.",
                    ),
                    "profile": (
                        "Register map of your model series. Example: Therma V R32 Monobloc (2021) for the HM121M U33.",
                        "Registertabelle Ihrer Baureihe. Beispiel: Therma V R32 Monobloc (2021) für die HM121M U33.",
                    ),
                    "scan_interval": (
                        "How often all values are read, 10 to 120 seconds. Example: 30. Short intervals put more load on the heat pump's bus.",
                        "So oft werden alle Werte gelesen, 10 bis 120 Sekunden. Beispiel: 30. Kurze Intervalle belasten den Bus der Wärmepumpe stärker.",
                    ),
                    "allow_write": (
                        "Off: the integration only reads. On: heating/cooling, hot water and silent mode become switches. Recommended: leave it off until you have checked the values that are read. You can change this later in the options.",
                        "Aus: Die Integration liest nur. An: Heizen/Kühlen, Warmwasser und leiser Betrieb werden zu Schaltern. Empfehlung: erst ausgeschaltet lassen, bis Sie die gelesenen Werte geprüft haben. Sie können das später in den Optionen ändern.",
                    ),
                },
            },
            "network": {
                "title": ("RS-485 gateway", "RS-485-Gateway"),
                "description": (
                    "The connection is tested by reading the water outlet temperature.",
                    "Die Verbindung wird geprüft, indem die Vorlauftemperatur gelesen wird.",
                ),
                "data": {
                    "host": ("Host", "Host"),
                    "port": ("Port", "Port"),
                },
                "data_description": {
                    "host": (
                        "IP address or host name of the RS-485 to LAN gateway. Example: 192.168.1.50",
                        "IP-Adresse oder Hostname des RS-485-zu-LAN-Gateways. Beispiel: 192.168.1.50",
                    ),
                    "port": (
                        "TCP port of the gateway. Example: 502 for Modbus TCP; in transparent mode the port set in the gateway.",
                        "TCP-Port des Gateways. Beispiel: 502 bei Modbus TCP; im transparenten Modus der im Gateway eingestellte Port.",
                    ),
                },
            },
            "serial": {
                "title": ("Serial port", "Serieller Anschluss"),
                "description": (
                    "The connection is tested by reading the water outlet temperature. Data format: 8 data bits, no parity, 1 stop bit.",
                    "Die Verbindung wird geprüft, indem die Vorlauftemperatur gelesen wird. Datenformat: 8 Datenbits, keine Parität, 1 Stoppbit.",
                ),
                "data": {
                    "serial_port": ("Serial port", "Serieller Anschluss"),
                    "baudrate": ("Baud rate", "Baudrate"),
                },
                "data_description": {
                    "serial_port": (
                        "Device path of the USB RS-485 adapter. Example: /dev/ttyUSB0 or /dev/serial/by-id/usb-…",
                        "Gerätepfad des USB-RS-485-Adapters. Beispiel: /dev/ttyUSB0 oder /dev/serial/by-id/usb-…",
                    ),
                    "baudrate": (
                        "Speed of the serial connection. The heat pump uses 9600.",
                        "Geschwindigkeit der seriellen Verbindung. Die Wärmepumpe nutzt 9600.",
                    ),
                },
            },
        },
        "error": {
            "cannot_connect": (
                "The connection could not be opened. Check the host, the port and whether the gateway is switched on and reachable in the network.",
                "Die Verbindung konnte nicht aufgebaut werden. Prüfen Sie Host, Port und ob das Gateway eingeschaltet und im Netzwerk erreichbar ist.",
            ),
            "no_response": (
                "The connection is open, but the heat pump does not answer. Check the connection type (Modbus TCP or RTU over TCP must match the gateway setting), the slave ID, the baud rate 9600 8N1 and the wiring of A and B.",
                "Die Verbindung steht, aber die Wärmepumpe antwortet nicht. Prüfen Sie die Verbindungsart (Modbus TCP oder RTU über TCP muss zur Einstellung des Gateways passen), die Slave-ID, die Baudrate 9600 8N1 und die Verdrahtung von A und B.",
            ),
            "invalid_response": (
                "The heat pump rejected the test register (water outlet temperature). The selected device profile probably does not match this model.",
                "Die Wärmepumpe hat das Testregister (Vorlauftemperatur) abgelehnt. Das gewählte Geräteprofil passt vermutlich nicht zu diesem Modell.",
            ),
        },
        "abort": {
            "already_configured": (
                "This heat pump is already set up.",
                "Diese Wärmepumpe ist bereits eingerichtet.",
            ),
            "reconfigure_successful": (
                "The connection settings were saved.",
                "Die Verbindungseinstellungen wurden gespeichert.",
            ),
        },
    },
    "options": {
        "error": {
            "one_flow_source": (
                "Select either a flow rate sensor or a fixed flow rate, not both. Clear one of the two fields.",
                "Wählen Sie entweder einen Sensor für den Durchfluss oder einen festen Durchfluss, nicht beides. Leeren Sie eines der beiden Felder.",
            )
        },
        "step": {
            "init": {
                "title": ("Options", "Optionen"),
                "data": {
                    "scan_interval": ("Poll interval", "Abfrageintervall"),
                    "power_sensor": (
                        "Electrical power sensor (optional)",
                        "Sensor für elektrische Leistung (optional)",
                    ),
                    "flow_sensor": (
                        "Flow rate sensor (optional)",
                        "Sensor für den Durchfluss (optional)",
                    ),
                    "fixed_flow_rate": (
                        "Fixed flow rate (optional)",
                        "Fester Durchfluss (optional)",
                    ),
                    "allow_write": ("Allow write access", "Schreibzugriff erlauben"),
                },
                "data_description": {
                    "scan_interval": (
                        "How often all values are read, 10 to 120 seconds. Example: 30. Short intervals put more load on the heat pump's bus.",
                        "So oft werden alle Werte gelesen, 10 bis 120 Sekunden. Beispiel: 30. Kurze Intervalle belasten den Bus der Wärmepumpe stärker.",
                    ),
                    "power_sensor": (
                        "Sensor that measures the electrical power of the heat pump, for example a power meter. If set, the COP sensor is created. Leave empty to remove it.",
                        "Sensor, der die elektrische Leistung der Wärmepumpe misst, zum Beispiel ein Stromzähler. Ist er gesetzt, wird der Sensor für die Leistungszahl (COP) angelegt. Leer lassen, um ihn zu entfernen.",
                    ),
                    "flow_sensor": (
                        "Only needed if the heat pump does not report a flow rate. Sensor that measures the water flow of the heat pump, for example a heat meter. It replaces the value of the heat pump in the calculation of thermal power, energy and COP. Leave empty to use the value of the heat pump.",
                        "Nur nötig, wenn die Wärmepumpe keinen Durchfluss meldet. Sensor, der den Wasserdurchfluss der Wärmepumpe misst, zum Beispiel ein Wärmemengenzähler. Er ersetzt den Wert der Wärmepumpe bei der Berechnung von Wärmeleistung, Energie und Leistungszahl. Leer lassen, um den Wert der Wärmepumpe zu verwenden.",
                    ),
                    "fixed_flow_rate": (
                        "Only needed if the heat pump does not report a flow rate and you have no sensor for it, 1 to 100 l/min. Example: 20. It applies while the water pump runs. Thermal power, energy and COP are then only approximate values.",
                        "Nur nötig, wenn die Wärmepumpe keinen Durchfluss meldet und Sie keinen Sensor dafür haben, 1 bis 100 l/min. Beispiel: 20. Er gilt, solange die Wasserpumpe läuft. Wärmeleistung, Energie und Leistungszahl sind dann nur Näherungswerte.",
                    ),
                    "allow_write": (
                        "Off: the integration only reads and never sends a write request. On: heating/cooling, hot water and silent mode become switches. Every write is read back and checked.",
                        "Aus: Die Integration liest nur und sendet nie einen Schreibbefehl. An: Heizen/Kühlen, Warmwasser und leiser Betrieb werden zu Schaltern. Jeder geschriebene Wert wird zurückgelesen und geprüft.",
                    ),
                },
            },
            "write": {
                "title": ("Set points", "Sollwerte"),
                "description": (
                    "Writing set points, the operating mode and the energy state is not confirmed for all devices of this series. Some heat pumps reject these writes. If that happens, you get an error message and a repair notice, and nothing is changed.",
                    "Das Schreiben von Sollwerten, Betriebsart und Energiezustand ist nicht für alle Geräte dieser Baureihe bestätigt. Manche Wärmepumpen lehnen diese Schreibbefehle ab. Dann erhalten Sie eine Fehlermeldung und einen Reparaturhinweis, und es wird nichts geändert.",
                ),
                "data": {
                    "experimental_setpoints": (
                        "Allow writing set points, operating mode and energy state (experimental)",
                        "Sollwerte, Betriebsart und Energiezustand schreiben (experimentell)",
                    ),
                },
                "data_description": {
                    "experimental_setpoints": (
                        "On: target temperature circuit 1, auto mode offset and hot water target temperature become number fields with fixed limits, operating mode and energy state become selections. The heat pump only follows the energy state if it is set to Modbus on its remote. Off: these values stay read-only sensors.",
                        "An: Solltemperatur Kreis 1, Sollwertverschiebung Auto und Warmwasser-Solltemperatur werden zu Zahlenfeldern mit festen Grenzen, Betriebsart und Energiezustand werden zu Auswahlfeldern. Dem Energiezustand folgt die Wärmepumpe nur, wenn er an ihrer Fernbedienung auf Modbus gestellt ist. Aus: Diese Werte bleiben Sensoren, die nur gelesen werden.",
                    ),
                },
            },
            "setpoints": {
                "title": (
                    "Protection when writing set points",
                    "Schutz beim Schreiben der Sollwerte",
                ),
                "description": (
                    "These limits keep automations from writing to the heat pump too often.",
                    "Diese Grenzen verhindern, dass Automationen zu oft in die Wärmepumpe schreiben.",
                ),
                "data": {
                    "setpoint_interval": (
                        "Minimum time between two writes of a set point",
                        "Mindestabstand zwischen zwei Schreibvorgängen eines Sollwerts",
                    ),
                    "setpoint_min_change": (
                        "Minimum change of a set point",
                        "Mindeständerung eines Sollwerts",
                    ),
                    "climate": (
                        "Create a climate entity for circuit 1",
                        "Klima-Entität für Kreis 1 anlegen",
                    ),
                },
                "data_description": {
                    "setpoint_interval": (
                        "Each set point is written at most once in this time, 1 to 240 minutes. Example: 15. An earlier change is refused with a message.",
                        "Jeder Sollwert wird in dieser Zeit höchstens einmal geschrieben, 1 bis 240 Minuten. Beispiel: 15. Eine frühere Änderung wird mit einer Meldung abgelehnt.",
                    ),
                    "setpoint_min_change": (
                        "A set point is only written if it differs from the current value by at least this much, 0.5 to 5 K. Example: 1.",
                        "Ein Sollwert wird nur geschrieben, wenn er sich um mindestens diesen Betrag vom aktuellen Wert unterscheidet, 0,5 bis 5 K. Beispiel: 1.",
                    ),
                    "climate": (
                        "On: an additional thermostat entity combines on/off, operating mode and target temperature of circuit 1. It uses the same limits and checks.",
                        "An: Eine zusätzliche Thermostat-Entität fasst Ein/Aus, Betriebsart und Solltemperatur von Kreis 1 zusammen. Sie nutzt dieselben Grenzen und Prüfungen.",
                    ),
                },
            },
        },
    },
    "selector": {
        "connection_type": {
            "options": {
                "tcp": ("Modbus TCP", "Modbus TCP"),
                "rtuovertcp": ("RTU over TCP", "RTU über TCP"),
                "serial": ("Serial", "Seriell"),
            }
        },
        "register_type": {
            "options": {
                "coil": ("Coil", "Coil"),
                "discrete": ("Discrete input", "Discrete Input"),
                "holding": ("Holding register", "Holding-Register"),
                "input": ("Input register", "Input-Register"),
            }
        },
    },
    "entity": {
        "binary_sensor": {
            "heating_cooling_enabled": {
                "name": ("Heating/cooling enabled", "Heizen/Kühlen eingeschaltet")
            },
            "dhw_enabled": {"name": ("Hot water enabled", "Warmwasser eingeschaltet")},
            "silent_mode": {"name": ("Silent mode", "Leiser Betrieb")},
            "water_flow_status": {"name": ("Water flow status", "Durchflussstatus")},
            "water_pump": {"name": ("Water pump", "Wasserpumpe")},
            "external_pump": {"name": ("External pump", "Externe Pumpe")},
            "compressor": {"name": ("Compressor", "Verdichter")},
            "defrost": {"name": ("Defrosting", "Abtauung")},
            "dhw_heating": {"name": ("Hot water heating", "Warmwasserbereitung")},
            "dhw_tank_heater": {
                "name": ("Hot water disinfection", "Warmwasser-Desinfektion")
            },
            "silent_mode_status": {
                "name": ("Silent mode active", "Leiser Betrieb aktiv")
            },
            "solar_pump": {"name": ("Solar pump", "Solarpumpe")},
            "backup_heater_step1": {
                "name": ("Backup heater step 1", "Heizstab Stufe 1")
            },
            "backup_heater_step2": {
                "name": ("Backup heater step 2", "Heizstab Stufe 2")
            },
            "dhw_booster_heater": {
                "name": ("Hot water tank heater", "Heizstab Warmwasserspeicher")
            },
            "error": {"name": ("Error", "Störung")},
        },
        "sensor": {
            "error_code": {"name": ("Error code", "Fehlercode")},
            "operation_state": {
                "name": ("Operating state", "Betriebszustand"),
                "state": {
                    "standby": ("Standby", "Bereitschaft"),
                    "cooling": ("Cooling", "Kühlen"),
                    "heating": ("Heating", "Heizen"),
                },
            },
            "water_inlet_temperature": {
                "name": ("Water inlet temperature", "Rücklauftemperatur")
            },
            "water_outlet_temperature": {
                "name": ("Water outlet temperature", "Vorlauftemperatur")
            },
            "backup_heater_outlet_temperature": {
                "name": ("Backup heater outlet temperature", "Temperatur nach Heizstab")
            },
            "dhw_tank_temperature": {
                "name": ("Hot water tank temperature", "Warmwasserspeicher")
            },
            "solar_collector_temperature": {
                "name": ("Solar collector temperature", "Solarkollektor")
            },
            "room_temperature": {
                "name": ("Room temperature circuit 1", "Raumtemperatur Kreis 1")
            },
            "flow_rate": {"name": ("Flow rate", "Durchfluss")},
            "circuit2_flow_temperature": {
                "name": ("Flow temperature circuit 2", "Vorlauftemperatur Kreis 2")
            },
            "circuit2_room_temperature": {
                "name": ("Room temperature circuit 2", "Raumtemperatur Kreis 2")
            },
            "outdoor_temperature": {"name": ("Outdoor temperature", "Außentemperatur")},
            "water_pressure": {"name": ("Water pressure", "Wasserdruck")},
            "refrigerant_pipe_inlet_temperature": {
                "name": (
                    "Refrigerant pipe inlet temperature",
                    "Kältemittelleitung Eintritt",
                )
            },
            "refrigerant_pipe_outlet_temperature": {
                "name": (
                    "Refrigerant pipe outlet temperature",
                    "Kältemittelleitung Austritt",
                )
            },
            "evaporator_inlet_temperature": {
                "name": (
                    "Evaporator inlet temperature",
                    "Verdampfertemperatur Eintritt",
                )
            },
            "evaporator_outlet_temperature": {
                "name": (
                    "Evaporator outlet temperature",
                    "Verdampfertemperatur Austritt",
                )
            },
            "suction_temperature": {
                "name": ("Suction gas temperature", "Sauggastemperatur")
            },
            "discharge_temperature": {
                "name": ("Discharge gas temperature", "Heißgastemperatur")
            },
            "refrigerant_high_pressure": {
                "name": ("Refrigerant high pressure", "Hochdruck Kältekreis")
            },
            "refrigerant_low_pressure": {
                "name": ("Refrigerant low pressure", "Niederdruck Kältekreis")
            },
            "compressor_frequency": {
                "name": ("Compressor speed", "Verdichterdrehzahl")
            },
            "operation_mode": {
                "name": ("Operating mode", "Betriebsart"),
                "state": {
                    "cool": ("Cooling", "Kühlen"),
                    "auto": ("Auto", "Auto"),
                    "heat": ("Heating", "Heizen"),
                },
            },
            "control_method": {
                "name": ("Control method", "Regelart"),
                "state": {
                    "water_outlet": ("Water outlet temperature", "Vorlauftemperatur"),
                    "water_inlet": ("Water inlet temperature", "Rücklauftemperatur"),
                    "room_air": ("Room temperature", "Raumtemperatur"),
                },
            },
            "target_temperature_circuit1": {
                "name": ("Target temperature circuit 1", "Solltemperatur Kreis 1")
            },
            "auto_mode_offset_circuit1": {
                "name": (
                    "Auto mode offset circuit 1",
                    "Sollwertverschiebung Auto Kreis 1",
                )
            },
            "target_temperature_circuit2": {
                "name": ("Target temperature circuit 2", "Solltemperatur Kreis 2")
            },
            "auto_mode_offset_circuit2": {
                "name": (
                    "Auto mode offset circuit 2",
                    "Sollwertverschiebung Auto Kreis 2",
                )
            },
            "dhw_target_temperature": {
                "name": ("Hot water target temperature", "Warmwasser-Solltemperatur")
            },
            "energy_state": {
                "name": ("Energy state", "Energiezustand"),
                "state": ENERGY_STATES,
            },
            "energy_state_input": {
                "name": ("Energy state input", "Energiezustand Eingang"),
                "state": ENERGY_STATES,
            },
            "thermal_power": {"name": ("Thermal power", "Wärmeleistung")},
            "thermal_energy": {"name": ("Thermal energy", "Wärmeenergie")},
            "extracted_energy": {"name": ("Heat extracted", "Entnommene Wärme")},
            "cop": {"name": ("COP", "Leistungszahl (COP)")},
            "cop_24h": {
                "name": ("COP (24 h)", "Leistungszahl 24 h (COP)"),
                "state_attributes": {
                    "thermal_energy": {"name": ("Net heat (kWh)", "Netto-Wärme (kWh)")},
                    "electrical_energy": {
                        "name": ("Electrical energy (kWh)", "Elektrische Energie (kWh)")
                    },
                    "hours_covered": {"name": ("Hours covered", "Erfasste Stunden")},
                },
            },
        },
        "switch": {
            "heating_cooling_enabled": {"name": ("Heating/cooling", "Heizen/Kühlen")},
            "dhw_enabled": {"name": ("Hot water", "Warmwasser")},
            "silent_mode": {"name": ("Silent mode", "Leiser Betrieb")},
        },
        "number": {
            "target_temperature_circuit1": {
                "name": ("Target temperature circuit 1", "Solltemperatur Kreis 1")
            },
            "auto_mode_offset_circuit1": {
                "name": (
                    "Auto mode offset circuit 1",
                    "Sollwertverschiebung Auto Kreis 1",
                )
            },
            "dhw_target_temperature": {
                "name": ("Hot water target temperature", "Warmwasser-Solltemperatur")
            },
        },
        "select": {
            "operation_mode": {
                "name": ("Operating mode", "Betriebsart"),
                "state": {
                    "cool": ("Cooling", "Kühlen"),
                    "auto": ("Auto", "Auto"),
                    "heat": ("Heating", "Heizen"),
                },
            },
            "energy_state": {
                "name": ("Energy state", "Energiezustand"),
                "state": ENERGY_STATES,
            },
        },
        "climate": {
            "circuit1": {"name": ("Circuit 1", "Heizkreis 1")},
        },
    },
    "issues": {
        "write_mismatch": {
            "title": (
                "{name}: a written value was not accepted",
                "{name}: Ein geschriebener Wert wurde nicht übernommen",
            ),
            "description": (
                "The integration wrote the value {expected} to register {register}, but read back {actual}. The heat pump did not accept the value, or its wired remote changed it back. Check the setting on the remote of the heat pump. If this register cannot be written on your device, switch off the set points or the write access in the options of the integration. This notice disappears with the next successful write of this register.",
                "Die Integration hat den Wert {expected} in das Register {register} geschrieben, zurückgelesen wurde aber {actual}. Die Wärmepumpe hat den Wert nicht übernommen, oder die Kabelfernbedienung hat ihn zurückgestellt. Prüfen Sie die Einstellung an der Fernbedienung der Wärmepumpe. Lässt sich dieses Register an Ihrem Gerät nicht schreiben, schalten Sie die Sollwerte oder den Schreibzugriff in den Optionen der Integration aus. Dieser Hinweis verschwindet beim nächsten erfolgreichen Schreiben dieses Registers.",
            ),
        },
        "write_rejected": {
            "title": (
                "{name}: the heat pump rejected a write",
                "{name}: Die Wärmepumpe hat einen Schreibbefehl abgelehnt",
            ),
            "description": (
                "The heat pump answered the write to register {register} with Modbus error {code}. Nothing was changed. Codes 1 to 3 mean that your device does not allow writing this register or this value. In that case switch off the set points or the write access in the options of the integration. This notice disappears with the next successful write of this register.",
                "Die Wärmepumpe hat das Schreiben in das Register {register} mit dem Modbus-Fehler {code} beantwortet. Es wurde nichts geändert. Die Codes 1 bis 3 bedeuten, dass Ihr Gerät das Schreiben dieses Registers oder dieses Werts nicht zulässt. Schalten Sie dann die Sollwerte oder den Schreibzugriff in den Optionen der Integration aus. Dieser Hinweis verschwindet beim nächsten erfolgreichen Schreiben dieses Registers.",
            ),
        },
    },
    "services": {
        "read_register": {
            "name": ("Read register", "Register lesen"),
            "description": (
                "Reads one or more Modbus addresses directly from the heat pump and returns the raw values. Use it to check addresses on your device. Nothing is written.",
                "Liest eine oder mehrere Modbus-Adressen direkt von der Wärmepumpe und gibt die Rohwerte zurück. Damit prüfen Sie Adressen an Ihrem Gerät. Es wird nichts geschrieben.",
            ),
            "fields": {
                "config_entry_id": {
                    "name": ("Heat pump", "Wärmepumpe"),
                    "description": (
                        "The heat pump to read from. Only needed if more than one is set up.",
                        "Die Wärmepumpe, von der gelesen wird. Nur nötig, wenn mehr als eine eingerichtet ist.",
                    ),
                },
                "register_type": {
                    "name": ("Register type", "Registertyp"),
                    "description": (
                        "The Modbus table: coil, discrete input, holding register or input register.",
                        "Die Modbus-Tabelle: Coil, Discrete Input, Holding-Register oder Input-Register.",
                    ),
                },
                "address": {
                    "name": ("Address", "Adresse"),
                    "description": (
                        "First address, counted from 0. Example: 3 for the water outlet temperature (number 30004 in the LG manual).",
                        "Erste Adresse, ab 0 gezählt. Beispiel: 3 für die Vorlauftemperatur (Nummer 30004 im LG-Handbuch).",
                    ),
                },
                "count": {
                    "name": ("Count", "Anzahl"),
                    "description": (
                        "How many consecutive addresses are read, 1 to 32.",
                        "So viele aufeinanderfolgende Adressen werden gelesen, 1 bis 32.",
                    ),
                },
            },
        }
    },
    "exceptions": {
        "unknown_profile": {
            "message": (
                "The device profile {profile} does not exist in this version of the integration. Remove the entry and set up the heat pump again.",
                "Das Geräteprofil {profile} gibt es in dieser Version der Integration nicht. Entfernen Sie den Eintrag und richten Sie die Wärmepumpe neu ein.",
            )
        },
        "entry_not_loaded": {
            "message": (
                "No heat pump is loaded. Check under Settings > Devices & services whether the integration is set up and connected.",
                "Es ist keine Wärmepumpe geladen. Prüfen Sie unter Einstellungen > Geräte & Dienste, ob die Integration eingerichtet und verbunden ist.",
            )
        },
        "entry_required": {
            "message": (
                "More than one heat pump is set up. Select the heat pump in the field 'Heat pump'.",
                "Es sind mehrere Wärmepumpen eingerichtet. Wählen Sie im Feld „Wärmepumpe“ aus, von welcher gelesen wird.",
            )
        },
        "write_mismatch": {
            "message": (
                "The value was not accepted: wrote {expected} to register {register}, but read back {actual}. Check the setting on the remote of the heat pump.",
                "Der Wert wurde nicht übernommen: {expected} in das Register {register} geschrieben, aber {actual} zurückgelesen. Prüfen Sie die Einstellung an der Fernbedienung der Wärmepumpe.",
            )
        },
        "write_rejected": {
            "message": (
                "The heat pump rejected the write to register {register} with Modbus error {code}. Nothing was changed.",
                "Die Wärmepumpe hat das Schreiben in das Register {register} mit dem Modbus-Fehler {code} abgelehnt. Es wurde nichts geändert.",
            )
        },
        "write_failed": {
            "message": (
                "Register {register} could not be written because the heat pump did not answer: {error}",
                "Das Register {register} konnte nicht geschrieben werden, weil die Wärmepumpe nicht geantwortet hat: {error}",
            )
        },
        "setpoint_out_of_range": {
            "message": (
                "The value {value} is outside the allowed range of {min} to {max}. Nothing was written.",
                "Der Wert {value} liegt außerhalb des erlaubten Bereichs von {min} bis {max}. Es wurde nichts geschrieben.",
            )
        },
        "setpoint_change_too_small": {
            "message": (
                "The set point was not written: it differs from the current value {current} by less than {min_change} K. Choose a larger change, or lower the minimum change in the options of the integration.",
                "Der Sollwert wurde nicht geschrieben: Er weicht um weniger als {min_change} K vom aktuellen Wert {current} ab. Wählen Sie eine größere Änderung oder verringern Sie die Mindeständerung in den Optionen der Integration.",
            )
        },
        "setpoint_locked": {
            "message": (
                "The set point was not written: it was already written within the last {minutes} minutes. The next write is possible from {time}. You can change the minimum time in the options of the integration.",
                "Der Sollwert wurde nicht geschrieben: Er wurde in den letzten {minutes} Minuten bereits geschrieben. Das nächste Schreiben ist ab {time} Uhr möglich. Den Mindestabstand ändern Sie in den Optionen der Integration.",
            )
        },
        "invalid_option": {
            "message": (
                "The option {option} does not exist for this setting.",
                "Die Option {option} gibt es für diese Einstellung nicht.",
            )
        },
        "read_failed": {
            "message": (
                "The register could not be read: {error}",
                "Das Register konnte nicht gelesen werden: {error}",
            )
        },
        "read_busy": {
            "message": (
                "Another read of this heat pump is still running. Wait until it has finished and try again.",
                "Für diese Wärmepumpe läuft noch ein anderer Lesevorgang. Warten Sie, bis er abgeschlossen ist, und versuchen Sie es erneut.",
            )
        },
    },
}


def pick(node: Any, index: int) -> Any:
    """Return the tree with only one language."""
    if isinstance(node, tuple):
        return node[index]
    return {key: pick(value, index) for key, value in node.items()}


def main() -> None:
    """Write both translation files."""
    for index, language in enumerate(("en", "de")):
        path = TARGET / "translations" / f"{language}.json"
        path.write_text(
            json.dumps(pick(T, index), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"written {path}")


if __name__ == "__main__":
    main()
