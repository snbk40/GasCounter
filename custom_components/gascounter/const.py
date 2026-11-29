"""Constants for the GasCounter integration."""

from __future__ import annotations

DOMAIN = "gascounter"

CONF_COUNTER_ENTITY = "counter_entity"
CONF_PRICE_PER_KWH = "price_per_kwh"
CONF_KWH_PER_M3 = "kwh_per_m3"
CONF_M3_PER_PULSE = "m3_per_pulse"

DEFAULT_NAME = "GasCounter"
DEFAULT_PRICE_PER_KWH = 0.0
DEFAULT_KWH_PER_M3 = 11.47
DEFAULT_M3_PER_PULSE = 0.01

# Live power falls back to 0 kW when no pulse has arrived for this long.
POWER_TIMEOUT_SECONDS = 15 * 60
# How often the live power value is re-evaluated between pulses.
POWER_REFRESH_SECONDS = 10

STORAGE_VERSION = 1
# Delay before accumulated values are written to disk after a change.
STORAGE_SAVE_DELAY_SECONDS = 30

# Domains whose numeric state can serve as a pulse counter.
COUNTER_DOMAINS = ["counter", "sensor", "input_number", "number"]
