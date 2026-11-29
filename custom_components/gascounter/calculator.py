"""Pure calculation logic for GasCounter (no Home Assistant imports).

Turns readings of a pulse counter into accumulated gas volume, energy and
cost, and estimates the live power from the time between pulses.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class GasCalculator:
    """Accumulates gas usage from successive counter readings."""

    m3_per_pulse: float
    kwh_per_m3: float
    price_per_kwh: float
    power_timeout_s: float

    volume_m3: float = 0.0
    energy_kwh: float = 0.0
    cost: float = 0.0
    power_kw: float = 0.0
    last_counter: float | None = None
    last_pulse_time: datetime | None = None
    # Meter reading: the last manually entered reading plus the gas counted
    # since then. None until a reading has been entered.
    meter_reading_m3: float | None = None
    manual_reading_m3: float | None = None
    # First manually entered reading: the baseline for the volume derived
    # from manual readings only (independent of the pulse counter).
    first_manual_reading_m3: float | None = None

    @property
    def kwh_per_pulse(self) -> float:
        """Energy represented by a single counter pulse."""
        return self.m3_per_pulse * self.kwh_per_m3

    def update_counter(self, value: float, when: datetime | None) -> bool:
        """Process a new counter reading.

        ``when`` is the time the reading changed. Pass ``None`` for readings
        whose timing is unknown (e.g. the first reading after a restart);
        these are added to the totals but not used for live power.

        Returns True if the accumulated totals changed.
        """
        previous = self.last_counter
        self.last_counter = value
        if previous is None:
            # First reading ever: it only sets the baseline.
            return False

        pulses = value - previous
        if pulses < 0:
            # The counter was reset (or wrapped around). Assume it restarted
            # from zero, so everything it shows now are new pulses.
            pulses = value
        if pulses <= 0:
            return False

        volume = pulses * self.m3_per_pulse
        energy = volume * self.kwh_per_m3
        self.volume_m3 += volume
        self.energy_kwh += energy
        self.cost += energy * self.price_per_kwh
        if self.meter_reading_m3 is not None:
            self.meter_reading_m3 += volume

        if when is not None:
            if self.last_pulse_time is not None:
                seconds = (when - self.last_pulse_time).total_seconds()
                if seconds > 0:
                    self.power_kw = energy / (seconds / 3600)
            self.last_pulse_time = when
        return True

    def refresh_power(self, now: datetime) -> bool:
        """Let the live power decay while no pulses arrive.

        If no pulse has arrived for ``elapsed`` seconds, the flow cannot be
        more than one pulse per ``elapsed``, so the power is capped there.
        After ``power_timeout_s`` without a pulse the power drops to 0.

        Returns True if the power value changed.
        """
        if self.power_kw == 0 or self.last_pulse_time is None:
            return False
        elapsed = (now - self.last_pulse_time).total_seconds()
        if elapsed <= 0:
            return False
        if elapsed >= self.power_timeout_s:
            new_power = 0.0
        else:
            new_power = min(self.power_kw, self.kwh_per_pulse / (elapsed / 3600))
        if new_power == self.power_kw:
            return False
        self.power_kw = new_power
        return True

    @property
    def manual_volume_m3(self) -> float | None:
        """Gas used according to manual readings: latest minus first."""
        if self.manual_reading_m3 is None or self.first_manual_reading_m3 is None:
            return None
        return self.manual_reading_m3 - self.first_manual_reading_m3

    def set_meter_reading(self, reading_m3: float) -> None:
        """Set the meter reading to a value read off the gas meter."""
        if self.first_manual_reading_m3 is None:
            self.first_manual_reading_m3 = reading_m3
        self.manual_reading_m3 = reading_m3
        self.meter_reading_m3 = reading_m3

    def as_dict(self) -> dict[str, Any]:
        """Serialize the persistent state."""
        return {
            "volume_m3": self.volume_m3,
            "energy_kwh": self.energy_kwh,
            "cost": self.cost,
            "last_counter": self.last_counter,
            "meter_reading_m3": self.meter_reading_m3,
            "manual_reading_m3": self.manual_reading_m3,
            "first_manual_reading_m3": self.first_manual_reading_m3,
            "last_pulse_time": (
                self.last_pulse_time.isoformat() if self.last_pulse_time else None
            ),
        }

    def restore(self, data: dict[str, Any]) -> None:
        """Restore persistent state saved with ``as_dict``."""
        self.volume_m3 = float(data.get("volume_m3", 0.0))
        self.energy_kwh = float(data.get("energy_kwh", 0.0))
        self.cost = float(data.get("cost", 0.0))
        last_counter = data.get("last_counter")
        self.last_counter = None if last_counter is None else float(last_counter)
        reading = data.get("meter_reading_m3")
        self.meter_reading_m3 = None if reading is None else float(reading)
        manual = data.get("manual_reading_m3")
        self.manual_reading_m3 = None if manual is None else float(manual)
        first = data.get("first_manual_reading_m3", manual)
        self.first_manual_reading_m3 = None if first is None else float(first)
        last_pulse = data.get("last_pulse_time")
        self.last_pulse_time = datetime.fromisoformat(last_pulse) if last_pulse else None
        self.power_kw = 0.0
