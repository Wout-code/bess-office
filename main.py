"""End-to-end run: no battery, rule-based control (RBC) and LP optimization.

Unlike the __main__ blocks of dispatch_sim.py and optimize.py, which test the
rules and the LP on small synthetic data, this script runs the full pipeline:
load PV (PVGIS), consumption (Liander standard profile, scaled to the
reference building) and day-ahead prices (ENTSO-E), align them to quarter-
hours, run both dispatch methods and translate the results to EUR.

The model code lives in src/bess_office/: inputs.py loads the data,
dispatch_sim.py and optimize.py dispatch the battery, financials.py turns the
results into EUR. This script only calls them, prints and plots.

Output: a comparison of no battery, RBC (dispatch_sim.py) and LP (optimize.py)
on peak reduction and euros at the base-case degradation cost (BAT-10), a
sensitivity analysis over the degradation cost per kWh discharged, the
measurement of simultaneous charging and discharging in the LP (BAT-8), and
cost and savings breakdown plots. Run with `uv run main.py`.
"""

import dataclasses
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from bess_office.config import CONFIG, BatteryConfig
from bess_office.dispatch_sim import compute_dispatch_metrics, run_baseline_dispatch
from bess_office.financials import compute_financial_metrics, equivalent_full_cycles, select_rbc_threshold
from bess_office.inputs import load_inputs
from bess_office.optimize import run_lp_dispatch, simultaneous_charge_discharge
from bess_office.plotting import (
    pick_example_days,
    plot_cost_breakdown,
    plot_dispatch_days,
    plot_savings_breakdown,
)

RESULTS_DIR = Path(__file__).parent / "results"


def print_dispatch_report(label: str, result: pd.DataFrame, metrics: dict, financials: dict) -> None:
    """Print one dispatch method's results, with its name in every line so the
    RBC and LP numbers cannot be mixed up."""
    print(f"=== {label} ===")
    print(f"Peak without battery: {metrics['peak_import_no_battery_kw']:.2f} kW")
    print(f"Peak with battery ({label}): {metrics['peak_import_with_battery_kw']:.2f} kW")
    print(f"Peak shaved ({label}):       {metrics['peak_shaved_kw']:.2f} kW ({metrics['peak_shaved_pct']:.0f}%)")
    print()
    print(f"Self-consumption (no battery):        {metrics['self_consumption_no_battery_pct']:.0f}%")
    print(f"Self-consumption ({label}): {metrics['self_consumption_pct']:.0f}%")
    print(f"Self-consumption gain ({label}):       +{metrics['self_consumption_gain_pct']:.0f} pp")
    print()
    print(f"Total grid import ({label}): {result['grid_import_kwh'].sum():.2f} kWh")
    print(f"Total grid export ({label}): {result['grid_export_kwh'].sum():.2f} kWh")
    print()
    print(f"Import cost ({label}):     €{financials['import_cost_eur']:.2f}")
    print(f"Export revenue ({label}):  €{financials['export_revenue_eur']:.2f}")
    print(f"Transport cost ({label}):  €{financials['transport_cost_eur']:.2f}")
    print(f"Energy tax ({label}):      €{financials['energy_tax_cost_eur']:.2f}")
    print(f"Degradation cost ({label}): €{financials['degradation_cost_eur']:.2f}")
    print(f"Peak/capacity cost ({label}): €{financials['peak_cost_eur']:.2f}")
    print(f"Net cost ({label}):        €{financials['net_cost_eur']:.2f}")
    print()


def main() -> None:
    # PV, demand and prices, aligned to quarter-hours (see inputs.py).
    inputs = load_inputs()
    pv_quarter, load, prices_quarter = inputs.pv_kwh, inputs.load_kwh, inputs.prices_eur_mwh
    peak_kwh_per_quarter = inputs.peak_kwh_per_quarter

    surplus = pv_quarter - load

    print(
        f"Using peak_kwh_per_quarter: {peak_kwh_per_quarter:.2f} kWh "
        f"(from {CONFIG.building.area_m2:.0f} m2 x {CONFIG.building.annual_kwh_per_m2:.0f} kWh/m2/year)"
    )
    print(f"Timesteps with PV surplus: {(surplus > 0).sum()} of {len(surplus)}")
    print()

    # --- RBC: choose the threshold with the lowest annual net cost (NET-4) ---
    rbc_threshold_kw, threshold_scan = select_rbc_threshold(
        pv_quarter, load, prices_quarter, CONFIG.battery, CONFIG.grid_tariff, CONFIG.sim.timestep_hours
    )
    print(
        f"RBC threshold scan {threshold_scan.index.min():.0f}-{threshold_scan.index.max():.0f} kW: "
        f"net cost €{threshold_scan.min():.2f} - €{threshold_scan.max():.2f}"
    )
    print(f"Selected RBC threshold: {rbc_threshold_kw:.0f} kW")
    print()

    # --- Reference: no battery. The RBC function with a 0 kWh / 0 kW battery,
    # so columns and energy balance are identical by construction.
    no_battery_result = run_baseline_dispatch(
        pv_quarter,
        load,
        BatteryConfig(capacity_kwh=0.0, power_kw=0.0),
        peak_threshold_kw=rbc_threshold_kw,
        timestep_hours=CONFIG.sim.timestep_hours,
    )
    no_battery_metrics = compute_dispatch_metrics(
        no_battery_result, peak_threshold_kw=rbc_threshold_kw, timestep_hours=CONFIG.sim.timestep_hours
    )
    no_battery_financials = compute_financial_metrics(
        no_battery_result, prices_quarter, CONFIG.grid_tariff, CONFIG.battery, CONFIG.sim.timestep_hours
    )
    print_dispatch_report("No battery", no_battery_result, no_battery_metrics, no_battery_financials)

    # --- RBC ---
    rbc_result = run_baseline_dispatch(
        pv_quarter,
        load,
        CONFIG.battery,
        peak_threshold_kw=rbc_threshold_kw,
        timestep_hours=CONFIG.sim.timestep_hours,
    )
    rbc_metrics = compute_dispatch_metrics(
        rbc_result,
        peak_threshold_kw=rbc_threshold_kw,
        timestep_hours=CONFIG.sim.timestep_hours,
    )
    rbc_financials = compute_financial_metrics(
        rbc_result, prices_quarter, CONFIG.grid_tariff, CONFIG.battery, CONFIG.sim.timestep_hours
    )
    print_dispatch_report("RBC (baseline)", rbc_result, rbc_metrics, rbc_financials)

    # --- LP: one LP over the full year at quarter-hour resolution (~35,000
    # timesteps); the slowest step of the pipeline.
    lp_result = run_lp_dispatch(
        pv_quarter,
        load,
        prices_quarter,
        CONFIG.battery,
        CONFIG.grid_tariff,
        timestep_hours=CONFIG.sim.timestep_hours,
    )
    # compute_dispatch_metrics only uses the shared columns, so it works for the
    # LP too. The threshold is only echoed back; the LP does not use it.
    lp_metrics = compute_dispatch_metrics(
        lp_result,
        peak_threshold_kw=rbc_threshold_kw,
        timestep_hours=CONFIG.sim.timestep_hours,
    )
    lp_financials = compute_financial_metrics(
        lp_result, prices_quarter, CONFIG.grid_tariff, CONFIG.battery, CONFIG.sim.timestep_hours
    )
    print_dispatch_report("LP optimization", lp_result, lp_metrics, lp_financials)

    # --- Comparison RBC vs. LP ---
    print("=== Comparison RBC vs. LP ===")
    cost_savings = rbc_financials["net_cost_eur"] - lp_financials["net_cost_eur"]
    cost_savings_pct = 100 * cost_savings / rbc_financials["net_cost_eur"] if rbc_financials["net_cost_eur"] else 0.0
    print(
        f"Peak reduction LP vs. RBC: "
        f"{rbc_metrics['peak_import_with_battery_kw'] - lp_metrics['peak_import_with_battery_kw']:.2f} kW"
    )
    print(f"Cost savings LP vs. RBC: €{cost_savings:.2f} ({cost_savings_pct:.1f}%)")
    print(
        f"Equivalent full cycles/year: RBC {equivalent_full_cycles(rbc_result, CONFIG.battery):.0f}, "
        f"LP {equivalent_full_cycles(lp_result, CONFIG.battery):.0f}"
    )
    print()

    # --- Sensitivity: degradation cost per kWh discharged (BAT-10) ---
    # The RBC rule never looks at prices or costs (ARCH-1), but its threshold is
    # chosen on net cost including wear, so the threshold is re-chosen for every
    # value and the RBC re-run at that threshold. The LP is re-solved for every
    # value. The base-case value reuses the results from above. The no-battery
    # reference discharges nothing, so its cost is the same for every value.
    print("=== Sensitivity: degradation cost per kWh discharged (BAT-10) ===")
    print(f"Net cost no battery: €{no_battery_financials['net_cost_eur']:.2f} (independent of degradation cost)")
    print(
        f"{'EUR/kWh':>8}{'RBC thr. kW':>13}{'Net cost RBC':>14}{'Savings RBC':>13}"
        f"{'Net cost LP':>14}{'Savings LP':>12}{'Cycles/yr LP':>14}"
    )
    simultaneous_per_cost = {}  # BAT-8 measurement per degradation cost, printed below
    for degradation_cost in CONFIG.battery.degradation_cost_sensitivity_eur_per_kwh:
        battery_d = dataclasses.replace(CONFIG.battery, degradation_cost_eur_per_kwh=degradation_cost)
        if degradation_cost == CONFIG.battery.degradation_cost_eur_per_kwh:
            # already run above with this value
            rbc_threshold_kw_d, rbc_result_d, lp_result_d = rbc_threshold_kw, rbc_result, lp_result
        else:
            rbc_threshold_kw_d, _ = select_rbc_threshold(
                pv_quarter, load, prices_quarter, battery_d, CONFIG.grid_tariff, CONFIG.sim.timestep_hours
            )
            rbc_result_d = run_baseline_dispatch(
                pv_quarter,
                load,
                battery_d,
                peak_threshold_kw=rbc_threshold_kw_d,
                timestep_hours=CONFIG.sim.timestep_hours,
            )
            lp_result_d = run_lp_dispatch(
                pv_quarter,
                load,
                prices_quarter,
                battery_d,
                CONFIG.grid_tariff,
                timestep_hours=CONFIG.sim.timestep_hours,
            )
        rbc_financials_d = compute_financial_metrics(
            rbc_result_d, prices_quarter, CONFIG.grid_tariff, battery_d, CONFIG.sim.timestep_hours
        )
        lp_financials_d = compute_financial_metrics(
            lp_result_d, prices_quarter, CONFIG.grid_tariff, battery_d, CONFIG.sim.timestep_hours
        )
        print(
            f"{degradation_cost:>8.2f}"
            f"{rbc_threshold_kw_d:>13.0f}"
            f"{rbc_financials_d['net_cost_eur']:>14.2f}"
            f"{no_battery_financials['net_cost_eur'] - rbc_financials_d['net_cost_eur']:>13.2f}"
            f"{lp_financials_d['net_cost_eur']:>14.2f}"
            f"{no_battery_financials['net_cost_eur'] - lp_financials_d['net_cost_eur']:>12.2f}"
            f"{equivalent_full_cycles(lp_result_d, battery_d):>14.0f}"
        )
        simultaneous_per_cost[degradation_cost] = simultaneous_charge_discharge(lp_result_d, prices_quarter, battery_d)
    print()

    # --- BAT-8: simultaneous charging and discharging in the LP, per degradation
    # cost. The LP does not exclude it (no binaries); this measures how often it
    # happens and what it can cost at most.
    print("=== Simultaneous charge/discharge in the LP (BAT-8) ===")
    print(
        f"Quarter-hours: {len(prices_quarter)}, of which at a negative price: {(prices_quarter < 0).sum()}, "
        f"lowest price: {prices_quarter.min():.2f} EUR/MWh"
    )
    print(f"{'EUR/kWh':>8}{'Quarter-hours':>15}{'at price < 0':>14}{'max price':>11}{'kWh lost':>10}{'<= EUR':>8}")
    for degradation_cost, s in simultaneous_per_cost.items():
        print(
            f"{degradation_cost:>8.2f}"
            f"{s['n_quarter_hours']:>15d}"
            f"{s['n_at_negative_price']:>14d}"
            f"{s['max_price_eur_mwh']:>11.2f}"
            f"{s['lost_kwh']:>10.1f}"
            f"{s['max_cost_eur']:>8.1f}"
        )
    print()

    # --- Plots: cost per component and savings per component, at the configured
    # degradation cost (BAT-10); the value is passed on so it appears in the titles.
    plot_path = plot_cost_breakdown(
        {
            "No battery": no_battery_financials,
            f"RBC ({rbc_threshold_kw:.0f} kW)": rbc_financials,
            "LP": lp_financials,
        },
        RESULTS_DIR / "cost_breakdown.png",
        wear_cost_eur_per_kwh=CONFIG.battery.degradation_cost_eur_per_kwh,
    )
    savings_path = plot_savings_breakdown(
        no_battery_financials,
        {f"RBC ({rbc_threshold_kw:.0f} kW)": rbc_financials, "LP": lp_financials},
        RESULTS_DIR / "savings_breakdown.png",
        wear_cost_eur_per_kwh=CONFIG.battery.degradation_cost_eur_per_kwh,
    )
    # Dispatch on two example days, chosen by rule (see pick_example_days).
    example_days = pick_example_days(lp_result, prices_quarter)
    days_path = plot_dispatch_days(
        rbc_result,
        lp_result,
        prices_quarter,
        example_days,
        threshold_kw=rbc_threshold_kw,
        battery=CONFIG.battery,
        timestep_hours=CONFIG.sim.timestep_hours,
        path=RESULTS_DIR / "dispatch_days.png",
    )
    print(f"Example days: {', '.join(str(d) for d in example_days.values())}")
    print(f"Plots saved: {plot_path}, {savings_path}, {days_path}")
    plt.show()  # opens both figures; the script ends when they are closed


if __name__ == "__main__":
    main()
