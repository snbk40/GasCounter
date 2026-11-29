"""Runtime engine: follows the counter entity and keeps the totals."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store

from .calculator import GasCalculator
from .const import (
    CONF_COUNTER_ENTITY,
    CONF_KWH_PER_M3,
    CONF_M3_PER_PULSE,
    CONF_PRICE_PER_KWH,
    DOMAIN,
    POWER_REFRESH_SECONDS,
    POWER_TIMEOUT_SECONDS,
    STORAGE_SAVE_DELAY_SECONDS,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)


def device_info(entry: ConfigEntry) -> DeviceInfo:
    """Return the device all GasCounter entities of an entry belong to."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="GasCounter",
        model="Pulse gas meter",
        entry_type=DeviceEntryType.SERVICE,
    )


def storage_key(entry_id: str) -> str:
    """Return the storage key used for a config entry."""
    return f"{DOMAIN}.{entry_id}"


def _counter_value(state: State | None) -> float | None:
    """Return the numeric value of a counter state, or None if not usable."""
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        return float(state.state)
    except (TypeError, ValueError):
        return None


class GasMeter:
    """Follows the pulse counter and notifies the sensors of changes."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the meter from the config entry."""
        self.hass = hass
        self.entry = entry
        config = {**entry.data, **entry.options}
        self.counter_entity: str = config[CONF_COUNTER_ENTITY]
        self.calc = GasCalculator(
            m3_per_pulse=float(config[CONF_M3_PER_PULSE]),
            kwh_per_m3=float(config[CONF_KWH_PER_M3]),
            price_per_kwh=float(config[CONF_PRICE_PER_KWH]),
            power_timeout_s=POWER_TIMEOUT_SECONDS,
        )
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, storage_key(entry.entry_id)
        )
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []

    async def async_start(self) -> None:
        """Restore saved totals and start following the counter."""
        data = await self._store.async_load()
        if data:
            self.calc.restore(data)
            if data.get("counter_entity") != self.counter_entity:
                # A different counter was selected: its readings are not
                # comparable with the old one, so start a new baseline.
                self.calc.last_counter = None
                self.calc.last_pulse_time = None

        # Pick up pulses that arrived while Home Assistant was not running.
        value = _counter_value(self.hass.states.get(self.counter_entity))
        if value is not None and self.calc.update_counter(value, None):
            _LOGGER.debug("Counted pulses that arrived while stopped")
        self._schedule_save()

        self._unsubs.append(
            async_track_state_change_event(
                self.hass, [self.counter_entity], self._handle_counter_change
            )
        )
        self._unsubs.append(
            async_track_time_interval(
                self.hass,
                self._handle_power_refresh,
                timedelta(seconds=POWER_REFRESH_SECONDS),
            )
        )

    async def async_stop(self) -> None:
        """Stop following the counter and save the totals."""
        while self._unsubs:
            self._unsubs.pop()()
        await self._store.async_save(self._data_to_save())

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Register a callback that runs when values change."""
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    @callback
    def async_set_meter_reading(self, reading_m3: float) -> None:
        """Set the meter reading to a value read off the gas meter."""
        self.calc.set_meter_reading(reading_m3)
        self._schedule_save()
        self._notify()

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def _data_to_save(self) -> dict[str, Any]:
        return {**self.calc.as_dict(), "counter_entity": self.counter_entity}

    @callback
    def _schedule_save(self) -> None:
        self._store.async_delay_save(self._data_to_save, STORAGE_SAVE_DELAY_SECONDS)

    @callback
    def _handle_counter_change(self, event: Event[EventStateChangedData]) -> None:
        new_state = event.data["new_state"]
        value = _counter_value(new_state)
        if value is None or new_state is None:
            # Unavailable/unknown: keep the last good reading as baseline so
            # pulses counted meanwhile are picked up when it returns.
            return
        if value == self.calc.last_counter:
            return
        # Only time the pulse if the counter was available just before;
        # pulses piled up while it was unavailable say nothing about power.
        timed = _counter_value(event.data["old_state"]) is not None
        changed = self.calc.update_counter(
            value, new_state.last_changed if timed else None
        )
        self._schedule_save()
        if changed:
            self._notify()

    @callback
    def _handle_power_refresh(self, now: datetime) -> None:
        if self.calc.refresh_power(now):
            self._notify()
