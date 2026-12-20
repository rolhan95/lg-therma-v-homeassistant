"""Build translations/en.json and translations/de.json from one table.

Version 1.0.0 (2026-12-20): first version.

Keeping both languages side by side makes sure that no key is missing in
one of them. Run: python tools/build_translations.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TARGET = Path(__file__).parent.parent / "custom_components" / "lg_therma_v"

# Every leaf is a tuple (English, German).
T: dict[str, Any] = {
    "config": {
        "step": {
            "user": {
                "title": ("LG Therma V (Modbus)", "LG Therma V (Modbus)"),
                "description": (
                    "Connect an LG Therma V heat pump via Modbus. This version only reads values and never sends a write request to the heat pump.",
                    "Binden Sie eine LG-Therma-V-Wärmepumpe über Modbus an. Diese Version liest nur Werte und sendet nie einen Schreibbefehl an die Wärmepumpe.",
                ),
                "data": {
                    "connection_type": ("Connection type", "Verbindungsart"),
                    "slave_id": ("Slave ID", "Slave-ID"),
                    "profile": ("Device profile", "Geräteprofil"),
                    "scan_interval": ("Poll interval", "Abfrageintervall"),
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
        "step": {
            "init": {
                "title": ("Options", "Optionen"),
                "data": {
                    "scan_interval": ("Poll interval", "Abfrageintervall"),
                    "power_sensor": (
                        "Electrical power sensor (optional)",
                        "Sensor für elektrische Leistung (optional)",
                    ),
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
                },
            }
        }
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
            "water_flow_status": {"name": ("Water flow", "Durchfluss vorhanden")},
            "water_pump": {"name": ("Water pump", "Wasserpumpe")},
            "external_pump": {"name": ("External pump", "Externe Pumpe")},
            "compressor": {"name": ("Compressor", "Verdichter")},
            "defrost": {"name": ("Defrosting", "Abtauung")},
            "dhw_heating": {"name": ("Hot water heating", "Warmwasserbereitung")},
            "dhw_tank_heater": {
                "name": ("Hot water tank heater", "Heizstab Warmwasserspeicher")
            },
            "silent_mode_status": {
                "name": ("Silent mode active", "Leiser Betrieb aktiv")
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
                "name": ("Compressor frequency", "Verdichterfrequenz")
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
            "energy_state": {"name": ("Energy state", "Energiezustand")},
            "thermal_power": {"name": ("Thermal power", "Wärmeleistung")},
            "thermal_energy": {"name": ("Thermal energy", "Wärmeenergie")},
            "extracted_energy": {"name": ("Heat extracted", "Entnommene Wärme")},
            "cop": {"name": ("COP", "Leistungszahl (COP)")},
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
        "read_failed": {
            "message": (
                "The register could not be read: {error}",
                "Das Register konnte nicht gelesen werden: {error}",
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
