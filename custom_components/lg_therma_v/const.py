"""Constants for the LG Therma V (Modbus) integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "lg_therma_v"

# Connection
CONF_CONNECTION_TYPE: Final = "connection_type"
CONF_SERIAL_PORT: Final = "serial_port"
CONF_BAUDRATE: Final = "baudrate"
CONF_SLAVE_ID: Final = "slave_id"
CONF_PROFILE: Final = "profile"

CONNECTION_TCP: Final = "tcp"
CONNECTION_RTU_OVER_TCP: Final = "rtuovertcp"
CONNECTION_SERIAL: Final = "serial"
CONNECTION_TYPES: Final = (CONNECTION_TCP, CONNECTION_RTU_OVER_TCP, CONNECTION_SERIAL)

DEFAULT_PORT: Final = 502
DEFAULT_BAUDRATE: Final = 9600
DEFAULT_SLAVE_ID: Final = 1
MIN_SLAVE_ID: Final = 1
MAX_SLAVE_ID: Final = 247

# Options
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_POWER_SENSOR: Final = "power_sensor"
# Replacement for the flow rate of the heat pump (one of the two)
CONF_FLOW_SENSOR: Final = "flow_sensor"
CONF_FIXED_FLOW_RATE: Final = "fixed_flow_rate"  # l/min

CONF_ALLOW_WRITE: Final = "allow_write"
CONF_EXPERIMENTAL_SETPOINTS: Final = "experimental_setpoints"
CONF_CLIMATE: Final = "climate"
CONF_SETPOINT_INTERVAL: Final = "setpoint_interval"
CONF_SETPOINT_MIN_CHANGE: Final = "setpoint_min_change"

DEFAULT_SCAN_INTERVAL: Final = 30
MIN_SCAN_INTERVAL: Final = 10
MAX_SCAN_INTERVAL: Final = 120

MIN_FIXED_FLOW_RATE: Final = 1.0  # l/min
MAX_FIXED_FLOW_RATE: Final = 100.0

# A set point is written at most once per interval and only if it changes by
# at least the minimum change. Both protect the heat pump from frequent writes.
DEFAULT_SETPOINT_INTERVAL: Final = 15  # minutes
MIN_SETPOINT_INTERVAL: Final = 1
MAX_SETPOINT_INTERVAL: Final = 240
DEFAULT_SETPOINT_MIN_CHANGE: Final = 1.0  # K
MIN_SETPOINT_MIN_CHANGE: Final = 0.5
MAX_SETPOINT_MIN_CHANGE: Final = 5.0

# After a write the value is read back: once after the first delay and, if it
# still differs, once more after the second delay (seconds).
VERIFY_DELAYS: Final = (0.3, 1.0)

# Modbus timing. One request at a time, a short pause between two requests and
# only one retry keep the load on the heat pump's bus low.
REQUEST_TIMEOUT: Final = 5
REQUEST_RETRIES: Final = 1
REQUEST_PAUSE: Final = 0.15

# Reconnect backoff: the poll interval doubles with every failed cycle.
MAX_BACKOFF_INTERVAL: Final = 300

# An address is only taken out of the poll plan after the heat pump rejected
# it in this many cycles in a row. Addresses that were taken out are tried
# again at this interval (seconds) and come back as soon as they answer.
DROP_AFTER_REJECTIONS: Final = 3
REPROBE_INTERVAL: Final = 3600

# Thermal calculation
SPECIFIC_HEAT_WATER: Final = 4.186  # kJ/(kg*K), water at about 1 kg/l
# Below this electrical power no COP is calculated (standby consumption).
MIN_POWER_FOR_COP: Final = 50.0  # W
# COP over 24 hours: energy is collected in time slots of this length, and no
# value is shown below this electrical energy (too little data).
COP_WINDOW_SLOT_SECONDS: Final = 300
COP_WINDOW_SLOTS: Final = 288  # 24 hours
MIN_ENERGY_FOR_COP_24H: Final = 0.1  # kWh

# Service
SERVICE_READ_REGISTER: Final = "read_register"
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"
ATTR_REGISTER_TYPE: Final = "register_type"
ATTR_ADDRESS: Final = "address"
ATTR_COUNT: Final = "count"
MAX_READ_COUNT: Final = 32

# Keys of calculated values
KEY_THERMAL_POWER: Final = "thermal_power"
KEY_THERMAL_ENERGY: Final = "thermal_energy"
KEY_EXTRACTED_ENERGY: Final = "extracted_energy"
KEY_COP: Final = "cop"
KEY_COP_24H: Final = "cop_24h"
