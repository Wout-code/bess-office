# Findings

Background to findings in the [README](../README.md): how each was checked, with the data
behind it. The script that reproduces the numbers is named in each section.

---

## Why the LP's peak rises in winter

Script: [`scripts/winter_peaks.py`](../scripts/winter_peaks.py) (run with
`uv run python scripts/winter_peaks.py`). The dispatch figure of two example
days comes from `main.py` (`results/dispatch_days.png`).

**What the model does.** The RBC holds its 72 kW threshold in every month. The
LP goes above it in October–January (84.6 kW in January) and stays below it in
the other months.

**Conclusion.** The LP raises its monthly peak in winter so that it can charge
the battery from the grid at night, for arbitrage. Raising the peak costs
about €46 once in January (13 kW × €3.57), and the extra import room can then
be used every night of the month. This pays off in winter because there is no
PV to charge from; it is not because price spreads are larger then.

The way to this conclusion took four steps, and the second one pointed in a
partly wrong direction. The steps are kept here because they show how the
mechanism was found and why a correlation alone was not enough.

### Step 1: the first explanation

The first version of the README said the LP lets its peak rise "because
arbitrage earns more there". The trade-off was right (arbitrage against peak
cost), but it did not say why this happens only in October–January. It reads
as if arbitrage pays more in those months, which was never checked.

### Step 2: a correlation with two candidate causes

Those months are also the months with the least sun. Two explanations were
compared per month:

- *Price spread:* the mean daily price spread (highest minus lowest price of
  the day), as a measure of what arbitrage can earn.
- *Energy above the threshold:* how much energy the building imports above
  72 kW without a battery on the worst day of the month: what the battery
  would have to deliver to hold the threshold that day.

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

Spearman correlation with the peak difference (rank-based: it measures whether both rise
together, without assuming a straight-line relation): 0.92 for the energy above the
threshold, −0.24 for the price spread. December has the smallest price spread
of the year and the LP still goes above 72 kW. **This rules out the price
spread.**

From this, the explanation at the time was: with little PV, winter peaks are
broad, and holding 72 kW during the day would take nearly the whole battery.
That was one possible mechanism, not a proven one. Little PV affects the
battery in two ways: it makes the building's daytime peaks broader, and it
removes the energy the battery could be charged with during the day. Both
predict the same monthly pattern, so the correlation could not tell them apart.

### Step 3: what the LP does on one day

The dispatch figure for Thursday 5 January 2023, the day of the LP's highest
import of the year, showed something else:

![Dispatch of the RBC and the LP on 5 January and 2 July 2023](../results/dispatch_days.png)

- The LP's peak of 85 kW falls **at night**, around 05:45, when the building
  uses about 59 kW and the battery charges about 26 kW. The LP charges from
  about 14% to 95% overnight at prices around 0 EUR/MWh and discharges in the
  expensive morning and evening hours.
- During the day, the LP stays below its night-time peak.
- The RBC holds 72 kW easily that day: its battery stays above about 88%.

So on this day the peak comes from charging, not from a broad daytime peak.

### Step 4: counting over all months

To check whether this holds beyond one day, the script counts, per month, the
quarter-hours in which the LP's import is within 0.5 kW of its monthly peak,
and how many of those fall while the battery is charging.

| Month | Quarter-hours at the peak | Of which while charging |
|---|---:|---:|
| Jan | 702 | 79% |
| Feb | 781 | 57% |
| Mar | 793 | 56% |
| Apr | 553 | 39% |
| May | 504 | 31% |
| Jun | 537 | 25% |
| Jul | 553 | 28% |
| Aug | 510 | 44% |
| Sep | 636 | 73% |
| Oct | 712 | 73% |
| Nov | 739 | 56% |
| Dec | 899 | 50% |

The 0.5 kW margin only absorbs solver rounding: with 0.01 or 1 kW the shares change by at most
2 percentage points.

Two things stand out:

- The LP sits at its monthly peak in 17–30% of all quarter-hours. Once it pays
  for a peak level, importing up to that level costs nothing extra, so it uses
  that room as often as it pays. The peak is a monthly budget, not the result
  of one moment.
- In January, September and October most of that time is charging; in summer
  it is much less, because PV charges the battery. In November and December
  it is about half: the rest of the time the LP lets the building's own demand
  run up to the peak instead of shaving it. Which of the two sets the peak
  level in those months is not measured.

**Limits of this analysis.**

- One year (2023). Running the same checks on other years, with different
  weather and prices, would show whether the pattern holds.
- The count shows how often the LP sits at its peak, not which quarter-hours
  actually decide how high that peak is. The duals of the peak constraints
  would show that, but they are not computed here.

**Side effect in summer.** In May–August the LP stays 18–26 kW below the RBC.
The RBC's single threshold is set by the winter: at 52 kW it already held its
threshold in April–August, but not in winter, so the scan picks 72 kW for the
whole year. A separate threshold per season would probably keep most of the
summer savings.

---

## 2 July: why the RBC exports at a negative price

The dispatch figure of two example days comes from `main.py`
(`results/dispatch_days.png`, see [step 3](#step-3-what-the-lp-does-on-one-day)
for 5 January). 2 July 2023 has the lowest price of the year, −500 EUR/MWh.

- The LP starts the day nearly empty and charges during the negative prices
  around midday, then discharges in the evening when prices are positive again.
- The RBC keeps its battery full for the next peak, so it cannot take the PV
  surplus and the building exports it at a negative price.

The LP knows the negative prices are coming and keeps room for them; the RBC
does not look at prices (ARCH-1).

---

## Why forecasting is not the next step

Script: [`scripts/forecast_error.py`](../scripts/forecast_error.py).

An obvious next step would be to replace perfect foresight with dispatch on
forecasts. I first measured how predictable the inputs are, using naive
forecasts that copy an earlier value (mean absolute error / mean):

| Input | Forecast | Error |
|---|---|---|
| Load | same quarter-hour last week | 5.2% |
| Load | same time yesterday | 8.5% |
| PV | same time yesterday | 47.0% |

The load is a standard profile (DATA-7), smoother than a real building, so its
low forecast error would not carry over to a real office. Prices need no
forecast within the day-ahead window, but that window covers only 11–35 h, so
the optimizer cannot value a full battery at its end. That is a question for
the rolling-horizon LP (v2.0), not for forecasting.

PV is where forecasting could add value: the naive error is large, and a
weather-based forecast would do better. But forecasting pays off more where
errors cost money directly, as in the imbalance market. That is the subject of
a separate project: a simulation of a balance responsible party (BRP) on a
Raspberry Pi, acting on Dutch imbalance prices.
