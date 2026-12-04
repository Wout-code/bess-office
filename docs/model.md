# Model

Two ways to dispatch the same battery over one year of quarter-hours, with the
same demand, PV and prices:

- **LP**: one linear program over the whole year. It has perfect foresight, so it knows all prices, demand
  and PV in advance (TIME-2) and minimizes the annual cost.
- **RBC**: three fixed rules, applied to each quarter-hour separately, in time
  order, using only that quarter-hour's demand, PV and battery state. The rules
  never look at prices or ahead in time; prices only enter afterwards, to cost
  the result and to choose the threshold (NET-4). This is the baseline the LP is
  compared against.

Both are costed with the same formula (`compute_financial_metrics` in
[`financials.py`](../src/bess_office/financials.py)), so the comparison is fair. Parameter values are in
[`config.py`](../src/bess_office/config.py); the reasoning behind them is in
[`assumptions.md`](assumptions.md) under the IDs below.

## LP vs RBC
| | LP | RBC |
|---|---|---|
| Decides by | one LP for the whole year, minimizing cost | three fixed rules, one quarter-hour at a time |
| Knows | all prices, demand and PV of the year (TIME-2) | only the current quarter-hour (TIME-1) |
| Uses prices | in every decision | only to choose $\theta$ (ARCH-1, NET-4) |
| Monthly peak | own target per month, set with hindsight | one $\theta$ for the whole year |
| Grid charging | when it pays off | whenever import is below $\theta$ (ARCH-3) |
| Charge and discharge at once | possible at strongly negative prices (BAT-8) | never |
| End of year | at least as full as the start (BAT-9) | no condition |
| What the result means | upper bound: no controller does better in this model | baseline: a simple controller, $\theta$ chosen in-sample |
---

## LP

Implementation: `run_lp_dispatch` in [`optimize.py`](../src/bess_office/optimize.py).

**Decision variables** (chosen by the LP), per quarter-hour $t$ and calendar month $m$:

| Symbol | Meaning | Unit |
|---|---|---|
| $c_t,\ d_t$ | battery charge, discharge | kWh |
| $g^+_t,\ g^-_t$ | grid import, export (at the connection) | kWh |
| $e_t$ | stored energy at the end of $t$ | kWh |
| $\hat P_m$ | highest import in month $m$ | kW |

**Inputs** (fixed before the LP runs). $\lambda_t$ is the day-ahead price; the $k$'s are
fixed tariffs and costs.

| Symbol | Meaning | Unit |
|---|---|---|
| $D_t,\ S_t$ | demand, PV generation | kWh |
| $\lambda_t$ | day-ahead price (NET-7) | EUR/kWh |
| $k^{\text{tr}}$ | transport tariff, per kWh imported (NET-8) | EUR/kWh |
| $k^{\text{tax}}$ | energy tax, per kWh imported (NET-5) | EUR/kWh |
| $k^{\text{deg}}$ | wear cost, per kWh discharged (BAT-10) | EUR/kWh |
| $k^{\text{pk}}$ | monthly peak tariff (NET-4, NET-8) | EUR/kW per month |
| $\eta$ | round-trip efficiency, applied on charging | – |
| $P$ | battery power | kW |
| $e^{\min},\ e^{\max}$ | storage limits | kWh |
| $e_0$ | stored energy at the start of the year | kWh |
| $\Delta t$ | step length, 0.25 h | h |

**The objective function minimizes the cost**

$$
\min \; \sum_t \Big[ \lambda_t\,(g^+_t - g^-_t) + (k^{\text{tr}} + k^{\text{tax}})\,g^+_t + k^{\text{deg}}\,d_t \Big] \;+\; k^{\text{pk}} \sum_m \hat P_m
$$

**Constraints**

$$
\begin{aligned}
D_t + c_t &= S_t + d_t + g^+_t - g^-_t && \text{energy balance per quarter-hour} \\
e_t &= e_{t-1} + \eta\,c_t - d_t && \text{stored energy, loss on charging (BAT-2)} \\
e^{\min} &\le e_t \le e^{\max} && \text{storage limits (10–95\% of capacity)} \\
0 &\le c_t,\ d_t \le P\,\Delta t && \text{battery power limit (BAT-1)} \\
0 &\le g^+_t,\ g^-_t && \text{grid flows non-negative; no upper limit (NET-3)} \\
\hat P_m &\ge g^+_t / \Delta t \quad \forall\, t \in m && \text{monthly peak: at least every import in month } m \text{ (NET-4)} \\
e_T &\ge e_0 && \text{end of year at least as full as the start (BAT-9)}
\end{aligned}
$$

--- 

**Why two of the constraints look the way they do**

- **Monthly peak:** the tariff is charged on the highest import of each month,
  but a maximum cannot be written in an LP because it's not liniear. So each month gets one variable
  $\hat P_m$ that must be at least every import in that month. Because it costs
  money, the solver pushes it down to exactly the highest import: the result is
  exact, not an approximation. Dividing by $\Delta t$ turns kWh per step into kW.
- **End state:** the battery must end the year at least as full as it started.
  Otherwise the LP would sell the free starting charge and count it as savings.

The model is an LP, not a MILP: there are no binary variables, so charging and
discharging in the same quarter-hour is not excluded. After solving, `main.py`
counts how often it happens (charging and discharging at the same time) and what it can cost at most (BAT-8).
Not modeled: loss of capacity and efficiency over the year (BAT-3; wear is
priced per kWh discharged instead, BAT-10), minimum on/off time (BAT-4),
efficiency depending on SoC or temperature (BAT-5), self-discharge (BAT-6).

---

## RBC

Implementation: `run_baseline_dispatch` in [`dispatch_sim.py`](../src/bess_office/dispatch_sim.py).

Each quarter-hour, with threshold $\theta$ (kW) and surplus $S_t - D_t$:

1. **PV surplus → charge.** Charge with the surplus, capped by the power limit
   and the room up to $e^{\max}$ (divided by $\eta$ for the loss).
2. **Import above $\theta$ → discharge.** Discharge just enough to bring import
   down to $\theta$, capped by the power limit and the energy above $e^{\min}$.
   Below $\theta$ the battery never discharges.
3. **No discharge → charge from the grid** (ARCH-3). Top up as long as import
   stays at or below $\theta$, capped by the power left after PV charging and
   the room up to $e^{\max}$. This keeps the battery full for the next peak.

Whatever is left is imported or exported. Storage and limits follow the same
equations as in the LP.

The rules are reactive (TIME-1): they cannot see when a peak is coming, how
large it will be, or whether a cheaper moment to charge is ahead. That
look-ahead is what the LP adds.

**Threshold:** $\theta$ is the import level (kW) the RBC tries to stay under.
Above it, the battery discharges to bring import down to $\theta$ (rule 2);
below it, the battery charges from the grid, but only up to $\theta$ (rule 3).
So $\theta$ sets both when the battery discharges and how hard it may recharge.

A low $\theta$ shaves more, but the battery empties during long peaks and
cycles more; a high $\theta$ shaves less, but the battery is almost always
full when a peak comes. There is one $\theta$ for the whole year:
`select_rbc_threshold` in [`financials.py`](../src/bess_office/financials.py)
runs the RBC for every threshold from 50 to 98 kW in steps of 2 kW and keeps
the one with the lowest annual cost, including wear (NET-4).

---
