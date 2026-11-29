"""Tests for the pure GasCounter calculation logic."""

from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import sys

import pytest

# Load calculator.py directly so the tests don't need Home Assistant installed.
_PATH = Path(__file__).parent.parent / "custom_components" / "gascounter" / "calculator.py"
_spec = importlib.util.spec_from_file_location("gascounter_calculator", _PATH)
_module = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _module
_spec.loader.exec_module(_module)
GasCalculator = _module.GasCalculator

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def make(price: float = 0.10) -> GasCalculator:
    return GasCalculator(
        m3_per_pulse=0.01, kwh_per_m3=11.47, price_per_kwh=price, power_timeout_s=900
    )


def test_first_reading_is_baseline():
    calc = make()
    assert calc.update_counter(1000, T0) is False
    assert calc.energy_kwh == 0


def test_accumulates_energy_volume_cost():
    calc = make()
    calc.update_counter(1000, T0)
    assert calc.update_counter(1010, T0 + timedelta(minutes=1))
    assert calc.volume_m3 == pytest.approx(0.1)
    assert calc.energy_kwh == pytest.approx(1.147)
    assert calc.cost == pytest.approx(0.1147)


def test_live_power_from_pulse_interval():
    calc = make()
    calc.update_counter(0, T0)
    calc.update_counter(1, T0)  # first pulse with a time: no interval yet
    assert calc.power_kw == 0
    # Next pulse 41.29 s later: 0.1147 kWh / (41.29/3600 h) ≈ 10 kW
    calc.update_counter(2, T0 + timedelta(seconds=41.292))
    assert calc.power_kw == pytest.approx(10.0, rel=1e-3)


def test_power_decays_and_times_out():
    calc = make()
    calc.update_counter(0, T0)
    calc.update_counter(1, T0)
    last = T0 + timedelta(seconds=40)
    calc.update_counter(2, last)
    start_power = calc.power_kw
    # Shortly after the pulse nothing changes.
    assert calc.refresh_power(last + timedelta(seconds=10)) is False
    assert calc.power_kw == start_power
    # Long without a pulse: capped at one pulse per elapsed time.
    assert calc.refresh_power(last + timedelta(seconds=120))
    assert calc.power_kw == pytest.approx(0.1147 / (120 / 3600))
    # After the timeout the power is 0.
    assert calc.refresh_power(last + timedelta(seconds=900))
    assert calc.power_kw == 0


def test_counter_reset_counts_new_pulses():
    calc = make()
    calc.update_counter(500, T0)
    calc.update_counter(3, T0 + timedelta(seconds=30))
    assert calc.volume_m3 == pytest.approx(0.03)


def test_unknown_time_counts_but_no_power():
    calc = make()
    calc.update_counter(100, None)
    calc.update_counter(150, None)
    assert calc.volume_m3 == pytest.approx(0.5)
    assert calc.power_kw == 0


def test_price_change_only_affects_new_usage():
    calc = make(price=0.10)
    calc.update_counter(0, T0)
    calc.update_counter(100, T0 + timedelta(minutes=5))  # 11.47 kWh
    calc.price_per_kwh = 0.20
    calc.update_counter(200, T0 + timedelta(minutes=10))
    assert calc.cost == pytest.approx(11.47 * 0.10 + 11.47 * 0.20)


def test_round_trip_persistence():
    calc = make()
    calc.update_counter(0, T0)
    calc.update_counter(42, T0 + timedelta(minutes=1))
    restored = make()
    restored.restore(calc.as_dict())
    assert restored.energy_kwh == pytest.approx(calc.energy_kwh)
    assert restored.cost == pytest.approx(calc.cost)
    assert restored.last_counter == 42
    assert restored.last_pulse_time == calc.last_pulse_time
    # Pulses counted while stopped are added on the next reading.
    restored.update_counter(52, None)
    assert restored.volume_m3 == pytest.approx(0.52)


def test_meter_reading_unknown_until_entered():
    calc = make()
    calc.update_counter(0, T0)
    calc.update_counter(10, T0 + timedelta(minutes=1))
    assert calc.meter_reading_m3 is None


def test_meter_reading_counts_up_from_entered_value():
    calc = make()
    calc.update_counter(0, T0)
    calc.set_meter_reading(12345.678)
    calc.update_counter(25, T0 + timedelta(minutes=1))
    assert calc.meter_reading_m3 == pytest.approx(12345.928)
    assert calc.manual_reading_m3 == 12345.678
    # Usage totals are not affected by entering a reading.
    assert calc.volume_m3 == pytest.approx(0.25)
    # A correction downwards is taken as is.
    calc.set_meter_reading(12340.0)
    calc.update_counter(26, T0 + timedelta(minutes=2))
    assert calc.meter_reading_m3 == pytest.approx(12340.01)


def test_meter_reading_survives_restart():
    calc = make()
    calc.update_counter(0, T0)
    calc.set_meter_reading(100.0)
    calc.update_counter(5, T0 + timedelta(minutes=1))
    restored = make()
    restored.restore(calc.as_dict())
    assert restored.meter_reading_m3 == pytest.approx(100.05)
    assert restored.manual_reading_m3 == 100.0


def test_manual_volume_is_separate_from_pulse_volume():
    calc = make()
    assert calc.manual_volume_m3 is None
    calc.update_counter(0, T0)
    calc.set_meter_reading(1000.0)
    assert calc.manual_volume_m3 == 0
    calc.update_counter(50, T0 + timedelta(minutes=1))  # 0.5 m³ by pulses
    assert calc.manual_volume_m3 == 0  # pulses don't change it
    calc.set_meter_reading(1002.0)
    assert calc.manual_volume_m3 == pytest.approx(2.0)
    assert calc.volume_m3 == pytest.approx(0.5)  # unaffected by readings
    restored = make()
    restored.restore(calc.as_dict())
    assert restored.manual_volume_m3 == pytest.approx(2.0)
