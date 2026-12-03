"""LP-based battery dispatch optimization, using Pyomo.

Same physical battery model and input format as dispatch_sim.py, but
decides charge/discharge by solving a single linear program over the
full horizon at once, instead of applying reactive priority rules.
Differences from the rule-based model (see assumptions.md): grid charging
is free, the solver decides (ARCH-3); the monthly peaks are optimized
per month instead of following one fixed threshold (NET-4); costs sit
inside the objective (ARCH-4); and the horizon is a perfect forecast
(TIME-2), so the result is an upper bound on what any controller could
achieve within this model (same data, tariffs and value streams).

The objective is the total annual cost in EUR, with five components:
- energy: (import - export) x day-ahead price (NET-7),
- transport: tariff per kWh of grid import,
- energy tax: tariff per kWh of grid import, no netting (NET-5),
- degradation: cost per kWh discharged from the battery (BAT-10),
- monthly peak: tariff per kW of the highest quarter-hour import in
  each calendar month (NET-4).
All components are already in EUR, so this is a single-objective LP
with a richer cost function, not a multi-objective optimization.

Solver: HiGHS via highspy, installed by `uv sync` like the other dependencies.
"""

# Known simplifications in this file (see assumptions.md):
# - BAT-1: symmetric power, power_kw is used for both directions.
# - BAT-3: no physical degradation -- capacity and efficiency stay constant.
#   Wear is priced as a cost per kWh discharged instead (BAT-10).
# - BAT-4: no minimum on/off time, the battery can switch every quarter-hour.
# - BAT-8: simultaneous charging/discharging is not excluded (no binaries).
# - NET-8: the GTV/annual-exceedance component is not modeled, only the
#   monthly peak.

import pandas as pd
import pyomo.environ as pyo

from bess_office.config import BatteryConfig, GridTariffConfig


def run_lp_dispatch(
    pv_kwh: pd.Series,
    load_kwh: pd.Series,
    prices_eur_mwh: pd.Series,
    battery: BatteryConfig,
    grid_tariff: GridTariffConfig,
    timestep_hours: float,
) -> pd.DataFrame:
    """
    Solve a single linear program for battery dispatch over the full
    horizon, minimizing total cost (energy + transport + energy tax +
    degradation + monthly peak).

    The battery starts at initial_soc_fraction and must end the horizon at
    least that full (BAT-9). The monthly peak is taken per calendar month in
    local time (NET-4, DATA-1).

    Parameters
    ----------
    pv_kwh, load_kwh : pd.Series
        Energy in kWh per timestep, same index. These are FIXED inputs, not
        decision variables: the LP never reshapes load or PV, it only
        decides charge/discharge/import/export around them.
    prices_eur_mwh : pd.Series
        Day-ahead prices in EUR/MWh, same index as pv_kwh/load_kwh.
    battery : BatteryConfig
        Same battery model as dispatch_sim.py. power_kw is used for both
        charging and discharging (BAT-1); degradation_cost_eur_per_kwh is
        charged per kWh discharged (BAT-10).
    grid_tariff : GridTariffConfig
        Uses transport_tariff_eur_per_kwh, energy_tax_eur_per_kwh and
        monthly_peak_tariff_eur_per_kw; see GridTariffConfig.
    timestep_hours : float
        Length of each timestep in hours, e.g. 0.25 for quarter-hour data.

    Returns
    -------
    pd.DataFrame
        One row per timestep, in kWh per timestep: pv_kwh, load_kwh,
        soc_kwh (end of step), charge_kwh, discharge_kwh, grid_import_kwh,
        grid_export_kwh. Same columns as run_baseline_dispatch.

    Raises
    ------
    ValueError
        If the three input series do not share the same index, or if
        transport_tariff_eur_per_kwh or monthly_peak_tariff_eur_per_kw is None.
    RuntimeError
        If the solver does not return an optimal solution.
    """
    if not (pv_kwh.index.equals(load_kwh.index) and pv_kwh.index.equals(prices_eur_mwh.index)):
        raise ValueError(
            "pv_kwh, load_kwh and prices_eur_mwh must share the same index."
        )
    if grid_tariff.transport_tariff_eur_per_kwh is None:
        raise ValueError(
            "grid_tariff.transport_tariff_eur_per_kwh is None "
            "-- set it in GridTariffConfig before running the LP."
        )
    if grid_tariff.monthly_peak_tariff_eur_per_kw is None:
        raise ValueError(
            "grid_tariff.monthly_peak_tariff_eur_per_kw is None "
            "-- set it in GridTariffConfig before running the LP."
        )

    timestamps = list(pv_kwh.index)
    prices_eur_kwh = (prices_eur_mwh / 1000).to_numpy()  # EUR/MWh -> EUR/kWh
    pv = pv_kwh.to_numpy()
    load = load_kwh.to_numpy()

    # Calendar month per timestep, for the monthly peak constraint. timestamps
    # are tz-aware Europe/Amsterdam, so this follows local clock time, not UTC
    # (DATA-1).
    months = pd.Series(timestamps).dt.tz_localize(None).dt.to_period("M").astype(str)
    unique_months = sorted(months.unique())

    min_soc = battery.min_soc_fraction * battery.capacity_kwh
    max_soc = battery.max_soc_fraction * battery.capacity_kwh
    initial_soc = battery.initial_soc_fraction * battery.capacity_kwh
    max_energy_per_step = battery.power_kw * timestep_hours

    model = pyo.ConcreteModel()
    model.T = pyo.RangeSet(0, len(timestamps) - 1)
    model.M = pyo.Set(initialize=unique_months)

    # Decision variables
    model.charge = pyo.Var(model.T, bounds=(0, max_energy_per_step))
    model.discharge = pyo.Var(model.T, bounds=(0, max_energy_per_step))
    model.soc = pyo.Var(model.T, bounds=(min_soc, max_soc))
    model.grid_import = pyo.Var(model.T, bounds=(0, None))
    model.grid_export = pyo.Var(model.T, bounds=(0, None))
    # One peak variable per calendar month -- Liander's "kW max. mnd"
    # component. No floor at a contracted capacity: the GTV is not
    # modeled (NET-8).
    model.peak_import_kw = pyo.Var(model.M, bounds=(0, None))

    def soc_rule(m, t):
        prev_soc = initial_soc if t == 0 else m.soc[t - 1]
        # charging loss occurs only when charging (assumptions.md BAT-2)
        return m.soc[t] == prev_soc + m.charge[t] * battery.round_trip_efficiency - m.discharge[t]

    model.soc_dynamics = pyo.Constraint(model.T, rule=soc_rule)

    # End SoC at least initial SoC (BAT-9): otherwise the LP drains the battery
    # for free at the end of the horizon and counts that energy as profit.
    model.terminal_soc = pyo.Constraint(expr=model.soc[len(timestamps) - 1] >= initial_soc)

    def balance_rule(m, t):
        # (load + charge) covered by (pv + discharge + import), remainder exported.
        return load[t] + m.charge[t] == pv[t] + m.discharge[t] + m.grid_import[t] - m.grid_export[t]

    model.energy_balance = pyo.Constraint(model.T, rule=balance_rule)

    def peak_rule(m, t):
        # peak_import_kw of the month that timestep t falls in must be at least
        # this import -- the solver pushes it as low as possible per month,
        # because each month costs money separately in the objective.
        month = months.iloc[t]
        return m.peak_import_kw[month] >= m.grid_import[t] / timestep_hours

    model.peak_constraint = pyo.Constraint(model.T, rule=peak_rule)

    def objective_rule(m):
        energy_cost = sum(
            (m.grid_import[t] - m.grid_export[t]) * prices_eur_kwh[t]
            + m.grid_import[t] * grid_tariff.transport_tariff_eur_per_kwh
            # energy tax only on import, no net metering (NET-5)
            + m.grid_import[t] * grid_tariff.energy_tax_eur_per_kwh
            # degradation cost per kWh discharged (BAT-10)
            + m.discharge[t] * battery.degradation_cost_eur_per_kwh
            for t in m.T
        )
        peak_cost = sum(m.peak_import_kw[month] for month in m.M) * grid_tariff.monthly_peak_tariff_eur_per_kw
        return energy_cost + peak_cost

    model.objective = pyo.Objective(rule=objective_rule, sense=pyo.minimize)

    solver = pyo.SolverFactory("appsi_highs")
    solver_result = solver.solve(model, tee=False)

    if solver_result.solver.termination_condition != pyo.TerminationCondition.optimal:
        raise RuntimeError(
            f"LP not solved to optimality: {solver_result.solver.termination_condition}"
        )

    records = []
    for t, timestamp in enumerate(timestamps):
        records.append(
            {
                "timestamp": timestamp,
                "pv_kwh": pv[t],
                "load_kwh": load[t],
                "soc_kwh": pyo.value(model.soc[t]),
                "charge_kwh": pyo.value(model.charge[t]),
                "discharge_kwh": pyo.value(model.discharge[t]),
                "grid_import_kwh": pyo.value(model.grid_import[t]),
                "grid_export_kwh": pyo.value(model.grid_export[t]),
            }
        )

    return pd.DataFrame(records).set_index("timestamp")


def simultaneous_charge_discharge(
    result: pd.DataFrame,
    prices_eur_mwh: pd.Series,
    battery: BatteryConfig,
    threshold_kwh: float = 1e-6,
) -> dict:
    """
    Measure simultaneous charging and discharging in an LP result (BAT-8).

    A quarter-hour counts when both charge_kwh and discharge_kwh exceed
    threshold_kwh. The energy lost there is min(charge, discharge) x
    (1 - round-trip efficiency); the EUR bound values that loss at the lowest
    price in prices_eur_mwh, so it is an upper bound.

    Returns
    -------
    dict
        n_quarter_hours, n_at_negative_price, max_price_eur_mwh (NaN if none),
        lost_kwh, max_cost_eur.
    """
    mask = (result["charge_kwh"] > threshold_kwh) & (result["discharge_kwh"] > threshold_kwh)
    overlap_kwh = result[["charge_kwh", "discharge_kwh"]].min(axis=1)[mask]
    lost_kwh = (overlap_kwh * (1 - battery.round_trip_efficiency)).sum()
    prices_at_overlap = prices_eur_mwh[mask]
    return {
        "n_quarter_hours": int(mask.sum()),
        "n_at_negative_price": int((prices_at_overlap < 0).sum()),
        "max_price_eur_mwh": prices_at_overlap.max() if mask.any() else float("nan"),
        "lost_kwh": lost_kwh,
        "max_cost_eur": lost_kwh * abs(prices_eur_mwh.min()) / 1000,  # EUR/MWh -> EUR/kWh
    }


if __name__ == "__main__":
    # Small, synthetic test -- own __main__ block: standalone logic check
    # with small, verifiable data, no real data sources. Covers multiple
    # months, otherwise the monthly peak logic is not meaningfully tested.
    import numpy as np

    hours = pd.date_range("2023-06-25", periods=24 * 10, freq="1h", tz="Europe/Amsterdam")
    hour_of_day = hours.hour.to_numpy()
    day_pattern = np.clip(5 * np.sin((hour_of_day - 6) / 12 * np.pi), 0, None)
    pv = pd.Series(day_pattern, index=hours)

    load_pattern = np.array(
        [2, 2, 2, 2, 2, 3, 5, 6, 4, 3, 3, 3, 3, 3, 3, 4, 6, 7, 6, 4, 3, 2, 2, 2]
    )
    load = pd.Series(np.tile(load_pattern, 10), index=hours)

    rng = np.random.default_rng(seed=0)
    price_pattern = np.array(
        [50, 48, 45, 44, 45, 50, 70, 90, 80, 60, 55, 50,
         48, 50, 55, 65, 100, 120, 95, 70, 60, 55, 52, 50]
    )
    prices = pd.Series(
        np.tile(price_pattern, 10) + rng.normal(0, 3, 24 * 10), index=hours
    )

    battery = BatteryConfig(capacity_kwh=10, power_kw=5)
    grid_tariff = GridTariffConfig(
        transport_tariff_eur_per_kwh=0.02,       # placeholder, NOT a real Liander tariff
        monthly_peak_tariff_eur_per_kw=5.0,      # placeholder, NOT a real Liander tariff
    )

    result = run_lp_dispatch(pv, load, prices, battery, grid_tariff, timestep_hours=1.0)
    print(result)

    energy_cost = (
        (result["grid_import_kwh"] - result["grid_export_kwh"]) * prices.values / 1000
        + result["grid_import_kwh"] * grid_tariff.transport_tariff_eur_per_kwh
    )
    monthly_peak = (result["grid_import_kwh"] / 1.0).groupby(result.index.to_period("M")).max()
    peak_cost = monthly_peak.sum() * grid_tariff.monthly_peak_tariff_eur_per_kw

    print(f"\nPeak import per month (kW):\n{monthly_peak}")
    print(f"\nEnergy + transport cost: €{energy_cost.sum():.2f}")
    print(f"Peak cost (all months):  €{peak_cost:.2f}")