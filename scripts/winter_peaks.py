"""Why does the LP set a higher monthly peak than the RBC in October–January?

Produces the numbers for docs/findings.md ("Why the LP's peak rises in winter").

Step 2 of findings.md: per month it compares

- the energy above the RBC threshold without a battery: what the battery would
  have to deliver to hold the threshold (month total and worst day);
- the average daily price spread (highest minus lowest price of the day);
- the LP monthly peak minus the RBC monthly peak.

It prints the table and the Pearson and Spearman correlations with the peak
difference, and saves a scatter plot to results/winter_peaks.png. The plot
shows Spearman only: the relation is not expected to be a straight line.

Step 4 of findings.md: per month it counts the quarter-hours in which the LP's
import is within 0.5 kW of its monthly peak, and the share of those while the
battery is charging. The same share is printed for a 0.01 and 1 kW margin, to
show that the margin only absorbs solver rounding.

Usage: uv run python scripts/winter_peaks.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from bess_office.config import CONFIG, BatteryConfig
from bess_office.dispatch_sim import run_baseline_dispatch
from bess_office.financials import compute_financial_metrics, select_rbc_threshold
from bess_office.inputs import load_inputs
from bess_office.optimize import run_lp_dispatch

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"

dt = CONFIG.sim.timestep_hours
battery = CONFIG.battery
usable_kwh = (battery.max_soc_fraction - battery.min_soc_fraction) * battery.capacity_kwh

inputs = load_inputs()
pv, load, prices = inputs.pv_kwh, inputs.load_kwh, inputs.prices_eur_mwh

threshold_kw, _ = select_rbc_threshold(pv, load, prices, battery, CONFIG.grid_tariff, dt)
no_battery = run_baseline_dispatch(
    pv, load, BatteryConfig(capacity_kwh=0.0, power_kw=0.0), peak_threshold_kw=threshold_kw, timestep_hours=dt
)
rbc = run_baseline_dispatch(pv, load, battery, peak_threshold_kw=threshold_kw, timestep_hours=dt)
lp = run_lp_dispatch(pv, load, prices, battery, CONFIG.grid_tariff, timestep_hours=dt)


def monthly_peak_kw(result):
    return compute_financial_metrics(result, prices, CONFIG.grid_tariff, battery, dt)["monthly_peak_kw"]


month = no_battery.index.tz_localize(None).to_period("M")

# Energie boven de drempel zonder batterij: wat de batterij moet leveren om op de drempel te blijven.
import_kw = no_battery["grid_import_kwh"] / dt
above_kwh = (import_kw - threshold_kw).clip(lower=0) * dt
above_per_day = above_kwh.groupby(no_battery.index.date).sum()
above_per_day.index = pd.to_datetime(above_per_day.index).to_period("M")

# Prijsverschil binnen een dag: hoogste min laagste prijs.
spread = prices.groupby(prices.index.date).agg(lambda p: p.max() - p.min())
spread.index = pd.to_datetime(spread.index).to_period("M")

ABOVE_MONTH = "kWh above threshold (month)"
ABOVE_DAY = "kWh above threshold (worst day)"
SPREAD = "mean daily price spread (EUR/MWh)"
PEAK_DIFF = "monthly peak LP - RBC (kW)"

summary = pd.DataFrame(
    {
        ABOVE_MONTH: above_kwh.groupby(month).sum(),
        ABOVE_DAY: above_per_day.groupby(level=0).max(),
        SPREAD: spread.groupby(level=0).mean(),
        PEAK_DIFF: monthly_peak_kw(lp) - monthly_peak_kw(rbc),
    }
)

print(f"RBC threshold: {threshold_kw:.0f} kW, usable battery capacity: {usable_kwh:.1f} kWh")
print(summary.round(0).to_string())
print()
# Twaalf maanden: een sterke aanwijzing, geen bewijs. Spearman kijkt alleen naar de volgorde
# en neemt geen rechte lijn aan, wat past bij een verband met een drempel.
correlations = pd.DataFrame(
    {
        method: summary.drop(columns=PEAK_DIFF).corrwith(summary[PEAK_DIFF], method=method)
        for method in ("pearson", "spearman")
    }
)
print(f"Correlation with '{PEAK_DIFF}' (n = {len(summary)} months):")
print(correlations.round(2).to_string())

# --- Scatter plot: one point per month, energy above threshold vs. price spread ---
fig, axes = plt.subplots(1, 2, figsize=(10, 4.5), sharey=True)
panels = [
    (axes[0], ABOVE_DAY, "Energy above threshold on the worst day,\nno battery (kWh)"),
    (axes[1], SPREAD, "Mean daily price spread (EUR/MWh)"),
]
for ax, column, xlabel in panels:
    ax.scatter(summary[column], summary[PEAK_DIFF], color="#2a78d6")
    for period, row in summary.iterrows():
        ax.annotate(
            period.strftime("%b"),
            (row[column], row[PEAK_DIFF]),
            xytext=(4, 4),
            textcoords="offset points",
            fontsize=8,
        )
    ax.axhline(0, color="grey", linewidth=0.8)
    ax.set_xlabel(xlabel)
    ax.set_title(f"Spearman correlation {correlations.loc[column, 'spearman']:.2f}", fontsize=10)
axes[0].axvline(usable_kwh, color="grey", linestyle="--", linewidth=0.8)
axes[0].annotate(
    "usable capacity",
    (usable_kwh, axes[0].get_ylim()[0]),
    xytext=(-4, 4),
    textcoords="offset points",
    ha="right",
    fontsize=8,
    color="grey",
)
axes[0].set_ylabel(f"Monthly peak LP − RBC (kW)\n(> 0: LP above the {threshold_kw:.0f} kW threshold)")
fig.suptitle("Why the LP's peak rises in winter (2023, one point per month)")
fig.tight_layout()

RESULTS_DIR.mkdir(parents=True, exist_ok=True)
plot_path = RESULTS_DIR / "winter_peaks.png"
fig.savefig(plot_path, dpi=150)
print(f"\nPlot saved: {plot_path}")

# Step 4: how many quarter-hours is the LP at its monthly peak, and which share of those while charging?
# The margin absorbs solver rounding; the shares for 0.01 and 1 kW show the result does not depend on it.
MARGINS_KW = (0.01, 0.5, 1.0)


def at_peak_and_charging(group, margin_kw):
    lp_import_kw = group["grid_import_kwh"] / dt
    at_peak = lp_import_kw >= lp_import_kw.max() - margin_kw
    charging = (group.loc[at_peak, "charge_kwh"] / dt) > 1
    return at_peak.sum(), charging.mean()


print()
print("Charging share at margin: " + ", ".join(f"{m} kW" for m in MARGINS_KW))
for m, group in lp.groupby(month):
    peak_kw = (group["grid_import_kwh"] / dt).max()
    n_at_peak, _ = at_peak_and_charging(group, 0.5)
    shares = [at_peak_and_charging(group, margin)[1] for margin in MARGINS_KW]
    print(
        f"{m}: peak {peak_kw:.0f} kW, {n_at_peak} quarter-hours at the peak (0.5 kW), "
        f"charging share " + " / ".join(f"{100 * s:.0f}%" for s in shares)
    )
