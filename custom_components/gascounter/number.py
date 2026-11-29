"""Input box for entering a reading of the gas meter."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GasCounterConfigEntry
from .meter import GasMeter, device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GasCounterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the meter reading input."""
    async_add_entities([GasCounterMeterReadingInput(entry.runtime_data)])


class GasCounterMeterReadingInput(NumberEntity):
    """Lets the user enter the reading shown on the gas meter.

    Shows the last reading that was entered. The current reading, counted
    up from it, is the "Gas meter reading from pulse counter" sensor.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "manual_meter_reading"
    _attr_device_class = NumberDeviceClass.GAS
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfVolume.CUBIC_METERS
    _attr_native_min_value = 0
    _attr_native_max_value = 99_999_999
    _attr_native_step = 0.001

    def __init__(self, meter: GasMeter) -> None:
        """Initialize the input."""
        self._meter = meter
        self._attr_unique_id = f"{meter.entry.entry_id}_manual_meter_reading"
        self._attr_device_info = device_info(meter.entry)

    @property
    def native_value(self) -> float | None:
        """Return the last reading that was entered."""
        return self._meter.calc.manual_reading_m3

    async def async_set_native_value(self, value: float) -> None:
        """Set the meter reading to the entered value."""
        self._meter.async_set_meter_reading(value)

    async def async_added_to_hass(self) -> None:
        """Update whenever the meter reports a change."""
        self.async_on_remove(self._meter.async_add_listener(self.async_write_ha_state))
