"""Device profiles (register maps) for LG Therma V heat pumps.

A profile describes which Modbus registers are read and how the raw values
become entities. To support another model series, copy an existing profile
file, adjust the tables and add the new profile to ``PROFILES`` below. No other
code has to change.
"""

from __future__ import annotations

from .model import (
    BinarySensorDef,
    ClimateDef,
    ConditionalLimits,
    NumberDef,
    Profile,
    RegisterBlock,
    RegisterRef,
    RegisterType,
    SelectDef,
    SensorDef,
    SwitchDef,
)
from .therma_v_r32_2021 import PROFILE as THERMA_V_R32_2021

PROFILES: dict[str, Profile] = {
    THERMA_V_R32_2021.profile_id: THERMA_V_R32_2021,
}
DEFAULT_PROFILE = THERMA_V_R32_2021.profile_id

__all__ = [
    "DEFAULT_PROFILE",
    "PROFILES",
    "BinarySensorDef",
    "ClimateDef",
    "ConditionalLimits",
    "NumberDef",
    "Profile",
    "RegisterBlock",
    "RegisterRef",
    "RegisterType",
    "SelectDef",
    "SensorDef",
    "SwitchDef",
]
