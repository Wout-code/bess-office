"""Tests for the rule-based dispatch (dispatch_sim.py).

Deliberately run with timestep_hours=0.25: with hourly data kWh == kW and
unit errors stay invisible.
"""

import pandas as pd
import pytest

from bess_office.config import BatteryConfig
from bess_office.dispatch_sim import compute_dispatch_metrics, run_baseline_dispatch

DT = 0.25  # hours per timestep (quarter-hour)
THRESHOLD_KW = 40.0


def _series(values_kw: list[float]) -> pd.Series:
    """Build a quarter-hour kWh series from a list of power values in kW."""
    index = pd.date_range("2023-01-02 08:00", periods=len(values_kw), freq="15min", tz="Europe/Amsterdam")
    return pd.Series([v * DT for v in values_kw], index=index, dtype=float)


@pytest.fixture
def battery() -> BatteryConfig:
    return BatteryConfig(capacity_kwh=100.0, power_kw=50.0)


def test_rbc_discharges_above_threshold_and_not_below(battery):
    load_kw = [60.0, 60.0, 20.0, 20.0, 60.0]
    load = _series(load_kw)
    pv = _series([0.0] * len(load_kw))

    result = run_baseline_dispatch(pv, load, battery, peak_threshold_kw=THRESHOLD_KW, timestep_hours=DT)

    above = [lk > THRESHOLD_KW for lk in load_kw]
    assert (result.loc[above, "discharge_kwh"] > 0).all()
    # Import brought down to exactly the threshold (enough SoC available).
    assert result.loc[above, "grid_import_kwh"].div(DT).to_numpy() == pytest.approx(THRESHOLD_KW)
    below = [not a for a in above]
    assert (result.loc[below, "discharge_kwh"] == 0).all()


def test_metrics_report_peaks_in_kw(battery):
    load = _series([60.0, 20.0, 20.0])
    pv = _series([0.0, 0.0, 0.0])

    result = run_baseline_dispatch(pv, load, battery, peak_threshold_kw=THRESHOLD_KW, timestep_hours=DT)
    metrics = compute_dispatch_metrics(result, peak_threshold_kw=THRESHOLD_KW, timestep_hours=DT)

    assert metrics["peak_import_no_battery_kw"] == pytest.approx(60.0)  # not 15 (kWh/quarter-hour)
    assert metrics["peak_import_with_battery_kw"] == pytest.approx(THRESHOLD_KW)


def test_rbc_grid_charges_up_to_threshold(battery):
    load = _series([20.0, 20.0])
    pv = _series([0.0, 0.0])

    result = run_baseline_dispatch(pv, load, battery, peak_threshold_kw=THRESHOLD_KW, timestep_hours=DT)

    # Headroom to threshold: (40 - 20) kW x 0.25 h = 5 kWh, below power (12.5 kWh/step).
    assert result["charge_kwh"].to_numpy() == pytest.approx([5.0, 5.0])
    assert result["grid_import_kwh"].div(DT).to_numpy() == pytest.approx([THRESHOLD_KW, THRESHOLD_KW])
    initial_soc = battery.initial_soc_fraction * battery.capacity_kwh
    eta = battery.round_trip_efficiency
    assert result["soc_kwh"].to_numpy() == pytest.approx([initial_soc + 5 * eta, initial_soc + 10 * eta])


def test_rbc_grid_charging_respects_power_and_max_soc():
    load = _series([0.0, 0.0])
    pv = _series([0.0, 0.0])

    # Headroom to threshold 40 kW x 0.25 = 10 kWh, but power is 20 kW -> 5 kWh/step.
    small = BatteryConfig(capacity_kwh=100.0, power_kw=20.0)
    result = run_baseline_dispatch(pv, load, small, peak_threshold_kw=THRESHOLD_KW, timestep_hours=DT)
    assert result["charge_kwh"].to_numpy() == pytest.approx([5.0, 5.0])

    full = BatteryConfig(capacity_kwh=100.0, power_kw=50.0, initial_soc_fraction=0.95)
    result = run_baseline_dispatch(pv, load, full, peak_threshold_kw=THRESHOLD_KW, timestep_hours=DT)
    assert (result["charge_kwh"] == 0).all()
    assert (result["soc_kwh"] <= full.max_soc_fraction * full.capacity_kwh + 1e-9).all()


def test_rbc_import_never_exceeds_threshold_with_enough_soc(battery):
    load_kw = [10.0, 35.0, 55.0, 25.0, 45.0, 5.0]
    load = _series(load_kw)
    pv = _series([0.0, 0.0, 0.0, 30.0, 0.0, 10.0])

    result = run_baseline_dispatch(pv, load, battery, peak_threshold_kw=THRESHOLD_KW, timestep_hours=DT)

    assert result["grid_import_kwh"].div(DT).max() <= THRESHOLD_KW + 1e-9
    # Energy balance closes per step.
    balance = (
        result["pv_kwh"]
        + result["discharge_kwh"]
        + result["grid_import_kwh"]
        - result["load_kwh"]
        - result["charge_kwh"]
        - result["grid_export_kwh"]
    )
    assert balance.abs().max() < 1e-9


@pytest.fixture
def full_cycle(battery) -> pd.DataFrame:
    """Empty the battery to min SoC, then fill it to max SoC.

    Battery 100 kWh / 50 kW, starting at 50 kWh (min 10, max 95 kWh).
    - 5 steps of 100 kW load, threshold 40 kW: discharge capped at 50 kW
      = 12.5 kWh/step, so 40 kWh usable is gone after 4 steps.
    - 10 steps of 200 kW PV surplus: charge capped at 12.5 kWh/step
      (11.25 kWh into the battery), so 85 kWh room is full after 8 steps.
    """
    load = _series([100.0] * 5 + [0.0] * 10)
    pv = _series([0.0] * 5 + [200.0] * 10)
    return run_baseline_dispatch(pv, load, battery, peak_threshold_kw=THRESHOLD_KW, timestep_hours=DT)


def test_rbc_energy_balance_closes_every_step(full_cycle):
    balance = (
        full_cycle["pv_kwh"]
        + full_cycle["discharge_kwh"]
        + full_cycle["grid_import_kwh"]
        - full_cycle["load_kwh"]
        - full_cycle["charge_kwh"]
        - full_cycle["grid_export_kwh"]
    )
    assert balance.abs().max() < 1e-9


def test_rbc_soc_within_bounds(full_cycle, battery):
    min_soc = battery.min_soc_fraction * battery.capacity_kwh
    max_soc = battery.max_soc_fraction * battery.capacity_kwh

    assert (full_cycle["soc_kwh"] >= min_soc - 1e-9).all()
    assert (full_cycle["soc_kwh"] <= max_soc + 1e-9).all()
    # Both bounds are actually reached, otherwise this test proves nothing.
    assert full_cycle["soc_kwh"].min() == pytest.approx(min_soc)
    assert full_cycle["soc_kwh"].max() == pytest.approx(max_soc)
    # At the bounds the battery stops: no discharge when empty, no charge when full.
    assert full_cycle["discharge_kwh"].iloc[4] == 0
    assert full_cycle["charge_kwh"].iloc[-1] == 0
