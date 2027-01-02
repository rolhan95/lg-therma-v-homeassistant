# LG Therma V (Modbus) for Home Assistant

<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/custom_components/lg_therma_v/brand/dark_logo.png">
    <img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/custom_components/lg_therma_v/brand/logo.png" alt="LG Therma V (Modbus)" height="64">
  </picture>
</p>

[Deutsche Fassung](README.de.md)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=rolhan95&repository=lg-therma-v-homeassistant&category=integration)

A Home Assistant integration that connects an LG Therma V air-to-water heat pump via Modbus. It was developed for the Therma V R32 Monobloc HM121M U33 (12 kW, built 2021) with Modbus RTU on the outdoor unit.

**By default the integration only reads.** It never sends a write request to the heat pump unless you allow write access in the options.

This is a private hobby project. It is not affiliated with LG Electronics.

## Screenshots

All pictures show simulated devices and example values. Select a picture to enlarge it.

<a href="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/dashboard.en.png"><img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/dashboard.en.png" alt="Dashboard with heating circuit, temperature curves, COP and thermal power" width="860"></a>

| Setup | Device | Options |
| :---: | :---: | :---: |
| <a href="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/setup.en.png"><img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/setup.en.png" alt="Setup dialog with connection type, slave ID, device profile, poll interval and write access" width="270"></a> | <a href="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/device.en.png"><img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/device.en.png" alt="Device page of the heat pump with its settings and sensors" width="270"></a> | <a href="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/options.en.png"><img src="https://raw.githubusercontent.com/rolhan95/lg-therma-v-homeassistant/main/docs/images/options.en.png" alt="Options with power sensor, flow rate source and write access" width="270"></a> |

## Features

- Connection through an RS-485 to LAN gateway in **Modbus TCP** mode or in transparent mode (**RTU over TCP**), or through a **serial** USB RS-485 adapter
- Setup entirely in the user interface, no YAML
- Sensors: water inlet and outlet temperature, hot water tank, room and outdoor temperature, flow rate, water pressure, compressor speed, operating state, error code
- Binary sensors: water pump, compressor, defrosting, backup heater (two steps), hot water tank heater, error, heating/cooling enabled, hot water enabled, silent mode
- The current settings of the heat pump as read-only sensors: operating mode, control method, target temperatures, auto mode offset, energy state
- Calculated sensors:
  - **Thermal power** in kW from flow rate and temperature difference
  - **Thermal energy** in kWh, usable in the energy dashboard
  - **Heat extracted** in kWh: the heat taken out of the water while defrosting or cooling
  - **COP** and **COP (24 h)**, if you select a sensor for the electrical power of the heat pump
- Gentle polling: all values are read in five block requests, one request at a time, every 10 to 120 seconds (default 30)
- After a connection error all entities become unavailable and the integration reconnects with an increasing interval (up to 5 minutes)
- Diagnostics with a raw dump of every register that was read
- Service `lg_therma_v.read_register` to read any address for testing
- Optional write access: switches for heating/cooling, hot water and silent mode; as an experimental option set points, operating mode, energy state (SG Ready) and a climate entity. Every write is read back and checked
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

**The quickest way is to use the two buttons** (HACS has to be installed):

1. Open the repository in HACS, choose **Download** and restart Home Assistant:

   [![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=rolhan95&repository=lg-therma-v-homeassistant&category=integration)

2. After the restart, start the setup:

   [![Set up the integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lg_therma_v)

The first time, the "My Home Assistant" page asks for the address of your Home Assistant.

To do it by hand:

1. In Home Assistant open the Marketplace (HACS) and add `https://github.com/rolhan95/lg-therma-v-homeassistant` as a custom repository of type "Integration".
2. Install "LG Therma V (Modbus)" and restart Home Assistant if asked.
3. Go to **Settings > Devices & services > Add integration** and select "LG Therma V (Modbus)".

## Setup

1. Choose the connection type, the slave ID (1 to 247), the device profile and the poll interval, and decide whether write access is allowed (off by default).
2. Enter host and port of the gateway, or the serial port and baud rate.
3. The integration tests the connection by reading the water outlet temperature (input register 3).

The connection can be changed later with **Reconfigure**. Under **Configure** you set the poll interval, the electrical power sensor for the COP and the write access.

## Write access

Write access is off by default. It has three levels, each set under **Configure**:

| Level | What you get | Registers |
|---|---|---|
| Allow write access | Switches for heating/cooling, hot water and silent mode | Coils 0 to 2 |
| Set points, operating mode and energy state (experimental) | Number fields for the target temperature of circuit 1, the auto mode offset and the hot water target temperature; selections for the operating mode and the energy state | Holding registers 0, 2, 4, 8, 9 |
| Climate entity for circuit 1 | A thermostat entity that combines on/off, operating mode and target temperature | the same registers |

A value that can be written is shown by one entity only: the switch replaces the binary sensor of the same coil, the number field replaces the sensor of the same set point.

Writing the set points is marked as experimental because the sources do not agree whether this model series accepts it. Some users report write errors.

These safeguards apply to every write:

- **Only known addresses.** The integration writes only the addresses listed above, and only those of the levels you switched on. It writes one coil or one register at a time.
- **Fixed limits.** Target temperature circuit 1: 30 to 50 °C (16 to 30 °C if the heat pump controls by room temperature). Auto mode offset: −5 to +5 K. Hot water: 40 to 60 °C. Values outside the limits are never sent.
- **Read-back check.** After every write the value is read back. If it differs, or if the heat pump rejects the write, you get an error message and a repair notice. The entity keeps showing the value of the heat pump.
- **Write lock for set points.** Each set point is written at most once every 15 minutes and only if it changes by at least 1 K. Both values can be changed in the options (1 to 240 minutes, 0.5 to 5 K). A change that comes too early or is too small is refused with a message and is not made up for later. Automations that adjust a set point should therefore not run more often than the lock allows.

Switches, the operating mode and the energy state have no write lock.

### Energy state (SG Ready)

With the energy state an automation can, for example, use surplus solar power. What the heat pump does in each state, such as by how much it raises the target temperatures, is set on its wired remote.

- The heat pump only follows the value if the energy state is set to **Modbus** in the installer settings of the remote. With the setting "Not use" or "Digital input" the value has no effect.
- **Forced off** switches the heat pump off until another state is written. The integration does not reset the state by itself, not even when Home Assistant stops. Make sure your automation always returns to **Normal operation**.
- Higher states can raise the hot water temperature. Mind the risk of scalding.

## Calculated sensors

**Thermal power** = flow rate [l/min] × (outlet − inlet) [K] × 4.186 / 60, in kW, with water at about 1 kg/l. While the heat pump defrosts, the sensor shows "unknown", so defrost phases do not distort the live value.

**Flow rate**: Some heat pumps report a flow rate of 0 although water circulates. The sensors for flow rate and thermal power then show "unknown". In the options you can select a sensor that measures the flow, or enter a fixed flow rate in l/min. Either one replaces the value of the heat pump in the calculation. The fixed value applies while the water pump runs; thermal power, energy and COP are then only approximate values.

**Thermal energy** adds up the thermal power whenever heat is delivered to the water. It never decreases (`total_increasing`).

**Heat extracted** adds up the energy whenever the outlet is colder than the inlet. This happens while defrosting and in cooling mode. Net heat = thermal energy − heat extracted.

Both counters survive restarts. Time without data, for example during a connection loss, is not counted.

**COP** = thermal power / electrical power. It needs a sensor that measures the electrical power of the heat pump, because the heat pump itself does not report it. No COP is shown while defrosting or below 50 W.

**COP (24 h)** = net heat / electrical energy of the last 24 hours. Net heat is the heat delivered minus the heat taken out of the water while defrosting. The electrical energy is added up from the power sensor, including standby consumption. Time without data from the heat pump or without a value of the power sensor is not counted. The value appears once 0.1 kWh of electricity were counted, and it covers less than 24 hours until then; the attribute "Hours covered" shows how much. The window survives restarts.

## Checking the registers on your device

The register map is based on the Modbus table in LG's installation manual for the Therma V Monobloc 3 Series and was extended from community sources. It may differ on your unit. To check it:

- **Diagnostics**: on the device page choose "Download diagnostics". The file lists every register that was read with its raw value, the signed value and the decoded value.
- **Service** `lg_therma_v.read_register`: reads any address. It is available to administrators and to automations and scripts, and one call runs at a time. For example

  ```yaml
  action: lg_therma_v.read_register
  data:
    register_type: input
    address: 12
    count: 1
  ```

If the heat pump rejects an address in three poll cycles in a row, the integration stops reading it, the affected entity becomes unavailable and the address is listed in the diagnostics. Once an hour the integration tries such an address again and reads it again as soon as it answers.

## Register map of the profile "Therma V R32 Monobloc (2021)"

Addresses are counted from 0. The LG manual counts from 1 with a leading type digit: manual number 30013 is input register 12. Measurements are read as input registers, settings as holding registers. Only coils 0 to 2 and holding registers 0, 2, 4, 8 and 9 can be written, and only with write access.

| Type | Address | Content | Scale | Sources |
|---|---|---|---|---|
| Coil | 0 / 1 / 2 | Heating/cooling on, hot water on, silent mode | – | agree |
| Discrete | 1 / 3 / 4 / 13 | Water pump, compressor, defrost, error | – | agree |
| Discrete | 0 | Water flow status. LG manual: 1 = flow rate too low. A real HM121M U33 reports 1 in normal operation, so the entity only shows on/off | – | meaning not confirmed, disabled by default |
| Discrete | 2, 5, 6, 7, 9 | External pump, hot water heating, hot water disinfection, silent mode active, solar pump | – | LG manual, disabled by default |
| Discrete | 10 / 11 / 12 | Backup heater step 1, step 2, hot water tank heater | – | LG manual |
| Input | 0 | Error code | – | agree |
| Input | 1 | Operating state (0 standby, 1 cooling, 2 heating) | – | LG manual |
| Input | 2 / 3 / 5 / 7 | Inlet, outlet, hot water tank, room temperature | 0.1 °C, signed | agree |
| Input | 8 | Flow rate | 0.1 l/min | agree |
| Input | 11 | Energy state input (0 to 8 as holding 9) | – | LG manual, disabled by default |
| Input | 12 | Outdoor temperature | 0.1 °C, signed | agree |
| Input | 13 | Water pressure | 0.1 bar | one source says 0.01 bar |
| Input | 24 | Compressor speed | rps (revolutions per second, the same number as Hz) | not in the LG manual; one source converts to rpm |
| Input | 4, 6, 9, 10 | Backup heater outlet, solar collector, circuit 2 | 0.1 °C | two sources, disabled by default |
| Input | 18, 19, 22, 23 | Suction gas, discharge gas, high and low pressure | 0.1 °C, 0.01 bar | scale of the pressures from one source, disabled by default |
| Input | 16, 17, 20, 21 | Refrigerant pipe (inlet, outlet), evaporator (inlet, outlet) | 0.1 °C | named differently by the sources, disabled by default |
| Holding | 0 | Operating mode (0 cooling, 3 auto, 4 heating) | – | agree |
| Holding | 1 | Control method (0 outlet, 1 inlet, 2 room air) | – | LG manual; one source says hot water set point |
| Holding | 2 | Target temperature circuit 1 | 0.1 °C | agree |
| Holding | 4 | Auto mode offset circuit 1 | K, signed | two sources |
| Holding | 8 | Hot water target temperature | 0.1 °C | three sources |
| Holding | 9 | Energy state: 0 not used, 1 forced off, 2 normal, 3 on recommendation, 4 on command, 5 on command step 2, 6 on recommendation step 1, 7 energy saving, 8 super energy saving | – | LG manual |

Units with the external LG module PMBUSB00A use different addresses and need their own profile.

## Adding or changing a profile

The register map lives in its own file: `custom_components/lg_therma_v/profiles/therma_v_r32_2021.py`. To support another model series, copy the file, adjust the tables and add the profile to `PROFILES` in `profiles/__init__.py`. No other code has to change. Pull requests with profiles that were checked on a real unit are welcome.

## Notes

- Polling too often is reported to cause communication errors on the wired remote controller of some units. The default of 30 seconds is a careful value.
- A temperature of −64.9 °C or lower means that no sensor is connected; the entity then shows "unknown".

## License

MIT, see [LICENSE](LICENSE).
