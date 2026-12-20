# LG Therma V (Modbus) for Home Assistant

[Deutsche Fassung](README.de.md)

A Home Assistant integration that reads an LG Therma V air-to-water heat pump via Modbus. It was developed for the Therma V R32 Monobloc HM121M U33 (12 kW, built 2021) with Modbus RTU on the outdoor unit.

**This version only reads.** It never sends a write request to the heat pump. Switching and set points are planned for a later version.

This is a private hobby project. It is not affiliated with LG Electronics.

## Features

- Connection through an RS-485 to LAN gateway in **Modbus TCP** mode or in transparent mode (**RTU over TCP**), or through a **serial** USB RS-485 adapter
- Setup entirely in the user interface, no YAML
- Sensors: water inlet and outlet temperature, hot water tank, room and outdoor temperature, flow rate, water pressure, compressor frequency, operating state, error code
- Binary sensors: water pump, compressor, defrosting, error, heating/cooling enabled, hot water enabled, silent mode
- The current settings of the heat pump as read-only sensors: operating mode, control method, target temperatures, auto mode offset, energy state
- Calculated sensors:
  - **Thermal power** in kW from flow rate and temperature difference
  - **Thermal energy** in kWh, usable in the energy dashboard
  - **Heat extracted** in kWh: the heat taken out of the water while defrosting or cooling
  - **COP**, if you select a sensor for the electrical power of the heat pump
- Gentle polling: all values are read in five block requests, one request at a time, every 10 to 120 seconds (default 30)
- After a connection error all entities become unavailable and the integration reconnects with an increasing interval (up to 5 minutes)
- Diagnostics with a raw dump of every register that was read
- Service `lg_therma_v.read_register` to read any address for testing
- German and English

## Requirements

- Home Assistant 2026.12 or newer
- The heat pump's Modbus interface: RTU, 9600 baud, 8 data bits, no parity, 1 stop bit, slave ID 1 by default
- An RS-485 to LAN gateway (for example a Waveshare RS485 TO POE ETH (B)) or a USB RS-485 adapter

Gateway settings: 9600 baud, 8N1, and one of these modes:

| Gateway mode | Connection type in the integration | Port |
|---|---|---|
| Modbus TCP to RTU | Modbus TCP | usually 502 |
| Transparent (TCP server, no protocol conversion) | RTU over TCP | the port set in the gateway |

Some sources say that Modbus has to be enabled with DIP switches on the heat pump's board before it answers. Check the installation manual of your unit.

## Installation

1. In Home Assistant open the Marketplace (HACS) and add `https://github.com/rolhan95/lg-therma-v-homeassistant` as a custom repository of type "Integration".
2. Install "LG Therma V (Modbus)" and restart Home Assistant if asked.
3. Go to **Settings > Devices & services > Add integration** and select "LG Therma V (Modbus)".

## Setup

1. Choose the connection type, the slave ID (1 to 247), the device profile and the poll interval.
2. Enter host and port of the gateway, or the serial port and baud rate.
3. The integration tests the connection by reading the water outlet temperature (input register 3).

The connection can be changed later with **Reconfigure**. Under **Configure** you set the poll interval and the electrical power sensor for the COP.

## Calculated sensors

**Thermal power** = flow rate [l/min] × (outlet − inlet) [K] × 4.186 / 60, in kW, with water at about 1 kg/l. While the heat pump defrosts, the sensor shows "unknown", so defrost phases do not distort the live value.

**Thermal energy** adds up the thermal power whenever heat is delivered to the water. It never decreases (`total_increasing`).

**Heat extracted** adds up the energy whenever the outlet is colder than the inlet. This happens while defrosting and in cooling mode. Net heat = thermal energy − heat extracted.

Both counters survive restarts. Time without data, for example during a connection loss, is not counted.

**COP** = thermal power / electrical power. It needs a sensor that measures the electrical power of the heat pump, because the heat pump itself does not report it. No COP is shown while defrosting or below 50 W.

## Checking the registers on your device

LG has not published a register list. The register map of this integration was compiled from community sources and may differ on your unit. To check it:

- **Diagnostics**: on the device page choose "Download diagnostics". The file lists every register that was read with its raw value, the signed value and the decoded value.
- **Service** `lg_therma_v.read_register`: reads any address, for example

  ```yaml
  action: lg_therma_v.read_register
  data:
    register_type: input
    address: 12
    count: 1
  ```

If the heat pump rejects an address, the integration stops reading it, the affected entity becomes unavailable and the address is listed in the diagnostics.

## Register map of the profile "Therma V R32 Monobloc (2021)"

Addresses are counted from 0. The LG manual counts from 1 with a leading type digit: manual number 30013 is input register 12. Measurements are read as input registers, settings as holding registers.

| Type | Address | Content | Scale | Sources |
|---|---|---|---|---|
| Coil | 0 / 1 / 2 | Heating/cooling on, hot water on, silent mode | – | agree |
| Discrete | 1 / 3 / 4 / 13 | Water pump, compressor, defrost, error | – | agree |
| Discrete | 0, 2, 5, 6, 7 | Water flow, external pump, hot water heating, tank heater, silent mode active | – | two sources, disabled by default |
| Input | 0 | Error code | – | agree |
| Input | 1 | Operating state (0 standby, 1 cooling, 2 heating) | – | values from one source |
| Input | 2 / 3 / 5 / 7 | Inlet, outlet, hot water tank, room temperature | 0.1 °C, signed | agree |
| Input | 8 | Flow rate | 0.1 l/min | agree |
| Input | 12 | Outdoor temperature | 0.1 °C, signed | agree |
| Input | 13 | Water pressure | 0.1 bar | one source says 0.01 bar |
| Input | 24 | Compressor frequency | Hz | one source converts to rpm |
| Input | 4, 6, 9, 10 | Backup heater outlet, solar collector, circuit 2 | 0.1 °C | two sources, disabled by default |
| Input | 18, 19, 22, 23 | Suction gas, discharge gas, high and low pressure | 0.1 °C, 0.01 bar | scale of the pressures from one source, disabled by default |
| Input | 16, 17, 20, 21 | Named differently by every source | – | diagnostics only |
| Holding | 0 | Operating mode (0 cooling, 3 auto, 4 heating) | – | agree |
| Holding | 1 | Control method (0 outlet, 1 inlet, 2 room air) | – | one source says hot water set point |
| Holding | 2 | Target temperature circuit 1 | 0.1 °C | agree |
| Holding | 4 | Auto mode offset circuit 1 | K, signed | two sources |
| Holding | 8 | Hot water target temperature | 0.1 °C | three sources |
| Holding | 9 | Energy state | raw value | value table unknown |

Units with the external LG module PMBUSB00A use different addresses and need their own profile.

## Adding or changing a profile

The register map lives in its own file: `custom_components/lg_therma_v/profiles/therma_v_r32_2021.py`. To support another model series, copy the file, adjust the tables and add the profile to `PROFILES` in `profiles/__init__.py`. No other code has to change. Pull requests with profiles that were checked on a real unit are welcome.

## Notes

- Polling too often is reported to cause communication errors on the wired remote controller of some units. The default of 30 seconds is a careful value.
- A temperature of −64.9 °C or lower means that no sensor is connected; the entity then shows "unknown".

## License

MIT, see [LICENSE](LICENSE).
