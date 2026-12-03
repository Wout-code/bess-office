# Model

Two ways to dispatch the same battery over one year of quarter-hours, with the
same demand, PV and prices:

- **LP**: one linear program over the whole year. It knows all prices, demand
  and PV in advance (TIME-2) and minimizes the annual cost.
- **RBC**: three fixed rules, applied to each quarter-hour separately, in time
  order, using only that quarter-hour's demand, PV and battery state. The rules
  never look at prices or ahead in time; prices only enter afterwards, to cost
  the result and to choose the threshold (NET-4). The baseline the LP is
  compared against.

Both are costed with the same formula (`compute_financial_metrics` in
[`main.py`](../main.py)), so the comparison is fair. Parameter values are in
[`config.py`](../src/bess_office/config.py); the reasoning behind them is in
[`assumptions.md`](assumptions.md) under the IDs below.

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

**Objective**: minimize the annual cost

$$
\min \; \sum_t \Big[ \lambda_t\,(g^+_t - g^-_t) + (k^{\text{tr}} + k^{\text{tax}})\,g^+_t + k^{\text{deg}}\,d_t \Big] \;+\; k^{\text{pk}} \sum_m \hat P_m
$$

Equivalently, the LP maximizes the savings versus no battery: the no-battery
cost does not depend on the dispatch, so it is a constant.

**Constraints**

$$
\begin{aligned}
D_t + c_t &= S_t + d_t + g^+_t - g^-_t && \text{energy balance} \\
e_t &= e_{t-1} + \eta\,c_t - d_t && \text{storage, loss on charging (BAT-2)} \\
e^{\min} &\le e_t \le e^{\max} && \text{storage limits} \\
0 &\le c_t,\ d_t \le P\,\Delta t && \text{power limit (BAT-1)} \\
0 &\le g^+_t,\ g^-_t && \text{no grid limit (NET-3)} \\
\hat P_m &\ge g^+_t / \Delta t \quad \forall\, t \in m && \text{monthly peak (NET-4)} \\
e_T &\ge e_0 && \text{end state (BAT-9)}
\end{aligned}
$$

**Why two of the constraints look the way they do**

- **Monthly peak:** a maximum is not linear, so each month gets one auxiliary
  variable $\hat P_m$ that must be at least every import in that month. The
  solver pushes it down to the actual highest import, because it costs money.
  Dividing by $\Delta t$ turns kWh per step into kW.
- **End state:** the battery must end the year at least as full as it started.
  Otherwise the LP would sell the free starting charge and count it as savings.

The model is a pure LP: no binary variables, so charging and discharging in the
same quarter-hour is not excluded; it is measured afterwards instead (BAT-8).
Not modeled: battery ageing (BAT-3), minimum on/off time (BAT-4), efficiency
depending on SoC or temperature (BAT-5), self-discharge (BAT-6).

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

**Threshold:** one $\theta$ for the whole year. `main.py` runs the RBC for
every threshold in the scan range of `DispatchConfig` and keeps the one with
the lowest annual cost (NET-4).

---

## LP vs RBC at a glance

| | LP | RBC |
|---|---|---|
| Decides by | minimizing the annual cost | three fixed rules |
| Uses prices | to decide every quarter-hour | only to choose the threshold (ARCH-1, NET-4) |
| Looks ahead | whole year (TIME-2) | no (TIME-1) |
| Monthly peak | own target per month | one threshold for the year |
| Grid charging | when the solver finds it worth it | whenever import is below $\theta$ (ARCH-3) |
| End state | at least the start state (BAT-9) | free |
| Battery model | same (BAT-1, BAT-2) | same |