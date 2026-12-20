"""Results of the 2023 reference case, as reported in the README.

A safety net: if a change to the code shifts the results, this test fails.
Slow (the RBC threshold scan and the LP over a full year take minutes), so it
is skipped by default. Run it with `uv run pytest -m slow`.

If a result changes on purpose, update the README, assumptions.md and the
expected values below together.
"""

import pytest

from bess_office.config import CONFIG, BatteryConfig
from bess_office.dispatch_sim import run_baseline_dispatch
from bess_office.financials import compute_financial_metrics, select_rbc_threshold
from bess_office.inputs import load_inputs
from bess_office.optimize import run_lp_dispatch

TOL_EUR = 2.0  # the README rounds to whole euros; HiGHS adds tiny differences


@pytest.mark.slow
def test_results_2023():
    inputs = load_inputs()
    pv, load, prices = inputs.pv_kwh, inputs.load_kwh, inputs.prices_eur_mwh
    dt = CONFIG.sim.timestep_hours
    tariff = CONFIG.grid_tariff

    def net_cost(result, battery):
        return compute_financial_metrics(result, prices, tariff, battery, dt)["net_cost_eur"]

    threshold_kw, _ = select_rbc_threshold(pv, load, prices, CONFIG.battery, tariff, dt)

    no_battery = run_baseline_dispatch(
        pv, load, BatteryConfig(capacity_kwh=0.0, power_kw=0.0), peak_threshold_kw=threshold_kw, timestep_hours=dt
    )
    rbc = run_baseline_dispatch(pv, load, CONFIG.battery, peak_threshold_kw=threshold_kw, timestep_hours=dt)
    lp = run_lp_dispatch(pv, load, prices, CONFIG.battery, tariff, timestep_hours=dt)

    cost_no_battery = net_cost(no_battery, CONFIG.battery)
    savings_rbc = cost_no_battery - net_cost(rbc, CONFIG.battery)
    savings_lp = cost_no_battery - net_cost(lp, CONFIG.battery)

    assert threshold_kw == 72.0
    assert cost_no_battery == pytest.approx(64_623, abs=TOL_EUR)
    assert savings_rbc == pytest.approx(461, abs=TOL_EUR)
    assert savings_lp == pytest.approx(5_304, abs=TOL_EUR)
