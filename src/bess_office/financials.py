"""Translate dispatch results into EUR, and choose the RBC threshold on cost.

One cost formula for no battery, RBC and LP alike, so the comparison is fair.
dispatch_sim.py has no prices (ARCH-1); optimize.py has its costs inside the
objective (ARCH-4); this module recomputes both with the same formula.
"""

from typing import cast

import numpy as np
import pandas as pd

from bess_office.config import CONFIG, BatteryConfig
from bess_office.dispatch_sim import run_baseline_dispatch


def compute_financial_metrics(
    result: pd.DataFrame,
    prices_eur_mwh: pd.Series,
    grid_tariff,
    battery: BatteryConfig,
    timestep_hours: float,
) -> dict:
    """Translate a dispatch result (kWh) into EUR.

    dispatch_sim.py has no prices (ARCH-1); optimize.py has its costs inside
    the objective (ARCH-4). This function recomputes the cost of both results
    with one identical formula, so the comparison is fair. Same components as
    the LP objective:

    - import cost and export revenue at the day-ahead price (NET-7, NET-9),
    - transport tariff per kWh imported,
    - energy tax per kWh imported, no netting (NET-5),
    - degradation cost per kWh discharged from the battery (BAT-10),
    - monthly peak tariff per kW of the highest quarter-hour import per
      calendar month (NET-4).

    The GTV/contracted-capacity component is not modeled (NET-8). Works for
    the output of run_baseline_dispatch and run_lp_dispatch alike: both return
    the same columns.
    """
    prices_eur_kwh = prices_eur_mwh / 1000  # ENTSO-E supplies EUR/MWh

    import_cost = (result["grid_import_kwh"] * prices_eur_kwh).sum()
    export_revenue = (result["grid_export_kwh"] * prices_eur_kwh).sum()
    transport_cost = result["grid_import_kwh"].sum() * grid_tariff.transport_tariff_eur_per_kwh
    energy_tax_cost = result["grid_import_kwh"].sum() * grid_tariff.energy_tax_eur_per_kwh
    degradation_cost = result["discharge_kwh"].sum() * battery.degradation_cost_eur_per_kwh

    # Monthly peak: kWh per timestep -> kW, highest per calendar month.
    peak_import_kw_per_step = result["grid_import_kwh"] / timestep_hours
    assert isinstance(result.index, pd.DatetimeIndex)  # tz-aware (DATA-1)
    monthly_peak_kw = peak_import_kw_per_step.groupby(result.index.tz_localize(None).to_period("M")).max()
    peak_cost = monthly_peak_kw.sum() * grid_tariff.monthly_peak_tariff_eur_per_kw

    return {
        "import_cost_eur": import_cost,
        "export_revenue_eur": export_revenue,
        "transport_cost_eur": transport_cost,
        "energy_tax_cost_eur": energy_tax_cost,
        "degradation_cost_eur": degradation_cost,
        "peak_cost_eur": peak_cost,
        "net_cost_eur": (
            import_cost + transport_cost + energy_tax_cost + degradation_cost + peak_cost - export_revenue
        ),
        "monthly_peak_kw": monthly_peak_kw,
    }


def equivalent_full_cycles(result: pd.DataFrame, battery: BatteryConfig) -> float:
    """Equivalent full cycles over the horizon: total discharged energy divided
    by the usable capacity (max - min SoC)."""
    usable_kwh = (battery.max_soc_fraction - battery.min_soc_fraction) * battery.capacity_kwh
    return result["discharge_kwh"].sum() / usable_kwh


def select_rbc_threshold(
    pv_kwh: pd.Series,
    load_kwh: pd.Series,
    prices_eur_mwh: pd.Series,
    battery: BatteryConfig,
    grid_tariff,
    timestep_hours: float,
) -> tuple[float, pd.Series]:
    """Scan RBC thresholds and return the one with the lowest annual net cost,
    plus the net cost per scanned threshold (NET-4).

    Prices stay out of dispatch_sim.py (ARCH-1): the rule itself never looks at
    prices, only the choice of threshold does. The net cost includes battery
    wear, so the chosen threshold depends on battery.degradation_cost_eur_per_kwh
    (BAT-10). The choice is made on the same year it is tested on (in-sample),
    which favours the RBC.
    """
    cfg = CONFIG.dispatch
    thresholds_kw = np.arange(cfg.threshold_scan_min_kw, cfg.threshold_scan_max_kw + 1e-9, cfg.threshold_scan_step_kw)
    net_cost_eur = {}
    for threshold_kw in thresholds_kw:
        result = run_baseline_dispatch(
            pv_kwh, load_kwh, battery, peak_threshold_kw=float(threshold_kw), timestep_hours=timestep_hours
        )
        financials = compute_financial_metrics(result, prices_eur_mwh, grid_tariff, battery, timestep_hours)
        net_cost_eur[float(threshold_kw)] = financials["net_cost_eur"]
    scan = pd.Series(net_cost_eur, name="net_cost_eur")
    return float(cast(float, scan.idxmin())), scan
