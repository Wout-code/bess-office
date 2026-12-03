"""Tests for the cost formula (financials.py).

The expected values are worked out by hand in each test, independent of the
code: if compute_financial_metrics gives something else, the formula is wrong.
The tariffs are round test values, not the ones in config.py, so a tariff
update does not break these tests; only a change to the formula does.
"""

import pandas as pd
import pytest

from bess_office.config import BatteryConfig, GridTariffConfig
from bess_office.financials import compute_financial_metrics

DT = 0.25  # hours per timestep (quarter-hour)

# Round test tariffs,
TARIFF = GridTariffConfig(
    transport_tariff_eur_per_kwh=0.02,
    energy_tax_eur_per_kwh=0.04,
    monthly_peak_tariff_eur_per_kw=4.0,
)
BATTERY = BatteryConfig(degradation_cost_eur_per_kwh=0.05)


def _result(timestamps, import_kwh, export_kwh, discharge_kwh) -> pd.DataFrame:
    """A dispatch result with only the columns the cost formula uses."""
    index = pd.DatetimeIndex(timestamps, tz="Europe/Amsterdam")
    return pd.DataFrame(
        {"grid_import_kwh": import_kwh, "grid_export_kwh": export_kwh, "discharge_kwh": discharge_kwh},
        index=index,
    )


def test_cost_per_component():
    # Two quarter-hours in the same month:
    # 1. import 10 kWh at 100 EUR/MWh (= 0.10 EUR/kWh)
    # 2. export 4 kWh and discharge 5 kWh at 50 EUR/MWh (= 0.05 EUR/kWh)
    result = _result(
        ["2023-01-10 12:00", "2023-01-10 12:15"],
        import_kwh=[10.0, 0.0],
        export_kwh=[0.0, 4.0],
        discharge_kwh=[0.0, 5.0],
    )
    prices_eur_mwh = pd.Series([100.0, 50.0], index=result.index)

    costs = compute_financial_metrics(result, prices_eur_mwh, TARIFF, BATTERY, timestep_hours=DT)

    # Expected, per component:
    energy = 10 * 0.10           # import x price
    export = 4 * 0.05            # export x price (revenue, subtracted)
    transport = 10 * 0.02        # import only
    tax = 10 * 0.04              # import only, export does not reduce it (NET-5)
    wear = 5 * 0.05              # discharge only (BAT-10)
    peak = (10 / DT) * 4.0       # 10 kWh in a quarter-hour = 40 kW, x 4 EUR/kW

    assert costs["import_cost_eur"] == pytest.approx(energy)
    assert costs["export_revenue_eur"] == pytest.approx(export)
    assert costs["transport_cost_eur"] == pytest.approx(transport)
    assert costs["energy_tax_cost_eur"] == pytest.approx(tax)
    assert costs["degradation_cost_eur"] == pytest.approx(wear)
    assert costs["peak_cost_eur"] == pytest.approx(peak)
    assert costs["net_cost_eur"] == pytest.approx(energy + transport + tax + wear + peak - export)


def test_peak_cost_per_month():
    # One quarter-hour in January (10 kWh = 40 kW) and one in February
    # (5 kWh = 20 kW). Each month pays for its own peak (NET-4), so the peak
    # cost is (40 + 20) x 4, not the yearly maximum 40 x 4.
    result = _result(
        ["2023-01-31 12:00", "2023-02-01 12:00"],
        import_kwh=[10.0, 5.0],
        export_kwh=[0.0, 0.0],
        discharge_kwh=[0.0, 0.0],
    )
    prices_eur_mwh = pd.Series([0.0, 0.0], index=result.index)

    costs = compute_financial_metrics(result, prices_eur_mwh, TARIFF, BATTERY, timestep_hours=DT)

    assert costs["monthly_peak_kw"].to_list() == pytest.approx([40.0, 20.0])
    assert costs["peak_cost_eur"] == pytest.approx((40 + 20) * 4.0)