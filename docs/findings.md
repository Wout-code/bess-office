# Findings

Background to the findings in the [README](../README.md): how each one was
checked, with the data behind it. Each section has its own script in
`scripts/`, so the numbers can be reproduced.

---

## Why the LP's peak rises in winter

Script: [`scripts/winter_peaks.py`](../scripts/winter_peaks.py). Run with
`uv run python scripts/winter_peaks.py`; it prints the table below and saves
the figure.

**What the model does.** The RBC holds its 72 kW threshold in every month. The
LP goes above it in October–January (84.6 kW in January) and stays below it in
the other months.

**Two possible explanations.**

1. *Prices:* arbitrage earns more in those months, so the LP spends the
   battery's energy on arbitrage instead of on the peak.
2. *Broad winter peaks:* with little PV in winter, the building imports above
   72 kW for hours at a time. Holding the threshold would take most of the
   battery's energy, so the LP lets the peak rise and uses that energy
   elsewhere.

**How they were compared.** Per month, the script computes:

- the energy above the threshold without a battery on the worst day of the
  month: what the battery would have to deliver to hold 72 kW that day
  (the battery can recharge overnight, so one day is what has to fit);
- the mean daily price spread (highest minus lowest price of the day), as a
  measure of what arbitrage can earn;
- the LP monthly peak minus the RBC monthly peak.

| Month | Energy above 72 kW, worst day (kWh) | Mean daily price spread (EUR/MWh) | Peak LP − RBC (kW) |
|---|---:|---:|---:|
| Jan | 193 | 119 | 13 |
| Feb | 83 | 90 | −1 |
| Mar | 81 | 92 | −6 |
| Apr | 30 | 108 | −17 |
| May | 13 | 121 | −23 |
| Jun | 11 | 95 | −26 |
| Jul | 15 | 121 | −25 |
| Aug | 2 | 108 | −18 |
| Sep | 32 | 151 | −3 |
| Oct | 52 | 124 | 3 |
| Nov | 188 | 91 | 7 |
| Dec | 166 | 70 | 6 |

![Peak difference against energy above the threshold and against price spread](../results/winter_peaks.png)

**Result.** The energy above the threshold explains the pattern; the price
spread does not.

- Spearman correlation with the peak difference: 0.92 for the energy above the
  threshold, −0.24 for the price spread.
- In November–January the worst day comes close to the usable capacity of
  205 kWh (188–193 kWh): holding 72 kW would take nearly the whole battery.
- December has the smallest price spread of the year and the LP still goes
  above 72 kW; September has the largest and the LP stays below it.

**Limits of this check.**

- Twelve points: a strong indication, not proof.
- Spearman, not Pearson, because the relation is not expected to be a straight
  line: the LP only lets the peak rise once holding it takes most of the
  battery. (Pearson gives 0.86 and −0.15, the same conclusion.)
- Season drives several things at once (less sun, higher demand). The
  correlation supports the mechanism; the mechanism itself (energy that does
  not fit in the battery) is what explains it.
- October does not fit neatly: the LP goes 3 kW above the threshold with only
  52 kWh on the worst day. October also has a large price spread (124 EUR/MWh),
  so both may play a role there.

**Side effect in summer.** In May–August the LP stays 18–26 kW below the RBC.
The RBC's single threshold is set by the winter, so in summer it leaves peak
savings unused that a lower threshold could have taken.