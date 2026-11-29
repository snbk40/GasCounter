"""Sensors for the GasCounter integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy, UnitOfPower, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GasCounterConfigEntry
from .calculator import GasCalculator
from .meter import GasMeter, device_info


@dataclass(frozen=True, kw_only=True)
class GasCounterSensorDescription(SensorEntityDescription):
    """Describes a GasCounter sensor."""

    value_fn: Callable[[GasCalculator], float | None]


SENSORS: tuple[GasCounterSensorDescription, ...] = (
    GasCounterSensorDescription(
        key="energy",
        translation_key="energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=3,
        value_fn=lambda calc: calc.energy_kwh,
    ),
    GasCounterSensorDescription(
        key="power",
        translation_key="power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=2,
        value_fn=lambda calc: calc.power_kw,
    ),
    GasCounterSensorDescription(
        key="volume",
        translation_key="volume",
        device_class=SensorDeviceClass.GAS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        suggested_display_precision=3,
        value_fn=lambda calc: calc.volume_m3,
    ),
    GasCounterSensorDescription(
        key="cost",
        translation_key="cost",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda calc: calc.cost,
    ),
    GasCounterSensorDescription(
        key="meter_reading",
        translation_key="meter_reading",
        device_class=SensorDeviceClass.GAS,
        # TOTAL rather than TOTAL_INCREASING: correcting the reading
        # downwards must not be mistaken for a meter reset.
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        suggested_display_precision=3,
        value_fn=lambda calc: calc.meter_reading_m3,
    ),
    GasCounterSensorDescription(
        key="manual_volume",
        translation_key="manual_volume",
        device_class=SensorDeviceClass.GAS,
        # TOTAL: a corrected (lower) reading lowers this volume again.
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        suggested_display_precision=3,
        value_fn=lambda calc: calc.manual_volume_m3,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GasCounterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the GasCounter sensors."""
    meter = entry.runtime_data
    async_add_entities(GasCounterSensor(meter, description) for description in SENSORS)


class GasCounterSensor(SensorEntity):
    """A value calculated from the gas pulse counter."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: GasCounterSensorDescription

    def __init__(self, meter: GasMeter, description: GasCounterSensorDescription) -> None:
        """Initialize the sensor."""
        self.entity_description = description
        self._meter = meter
        entry = meter.entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = device_info(entry)
        if description.device_class is SensorDeviceClass.MONETARY:
            self._attr_native_unit_of_measurement = meter.hass.config.currency

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self.entity_description.value_fn(self._meter.calc)

    async def async_added_to_hass(self) -> None:
        """Update whenever the meter reports a change."""
        self.async_on_remove(self._meter.async_add_listener(self.async_write_ha_state))
