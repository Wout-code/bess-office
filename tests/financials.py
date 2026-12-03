import pandas as pd
import pytest

from bess_office.config import BatteryConfig, GridTariffConfig
from bess_office.financials import compute_financial_metrics

def test_financials_hand_calculated():
    index = pd.date_range("2023-01-10 12:00", periods=2, freq="15min", tz="Europe/Amsterdam")
    result = pd.DataFrame(
        {
            "grid_import_kwh": [10.0, 0.0],
            "grid_export_kwh": [0.0, 4.0],
            "discharge_kwh": [0.0, 5.0],
        },
        index=index,
    )
    prices = pd.Series([100.0, 50.0], index=index)  # EUR/MWh
    tariff = GridTariffConfig(
        transport_tariff_eur_per_kwh=0.02,
        energy_tax_eur_per_kwh=0.04,
        monthly_peak_tariff_eur_per_kw=4.0,
    )
    battery = BatteryConfig(degradation_cost_eur_per_kwh=0.05)

    fin = compute_financial_metrics(result, prices, tariff, battery, timestep_hours=0.25)

  
    energy = 10 * 0.10          # 10 kWh at 100 EUR/MWh
    export = 4 * 0.05           # 4 kWh at 50 EUR/MWh
    transport = 10 * 0.02
    tax = 10 * 0.04             
    wear = 5 * 0.05
    peak = (10 / 0.25) * 4.0    # 40 kW in January
    assert fin["import_cost_eur"] == pytest.approx(energy)
    assert fin["export_revenue_eur"] == pytest.approx(export)
    assert fin["transport_cost_eur"] == pytest.approx(transport)
    assert fin["energy_tax_cost_eur"] == pytest.approx(tax)
    assert fin["degradation_cost_eur"] == pytest.approx(wear)
    assert fin["peak_cost_eur"] == pytest.approx(peak)
    assert fin["net_cost_eur"] == pytest.approx(energy + transport + tax + wear + peak - export)