# bess-office

> **Status: v1.1 is done; now v1.2 is in development** (see the [Roadmap](#roadmap)).
> Dispatch with perfect foresight, so the LP savings are an upper bound.

**Same battery, different control: with battery wear priced in, rule-based peak shaving saves
€461/year, while optimization saves up to €5,304 (upper bound), mostly by shifting energy to
cheaper hours.**

An independent side project, not part of my study program.

An open, transparent model for operating a battery (BESS) in an SME office building with a
large-consumer grid connection (grootverbruik). At quarter-hour resolution over a full year, it compares:

- **no battery**: the reference;
- **RBC** (rule-based control): peak shaving with grid charging, with the threshold chosen for the lowest annual cost;
- **LP**: linear optimization (Pyomo + HiGHS) that minimizes all cost components simultaneously.

The inputs are public data: PVGIS (simulated PV), ENTSO-E (actual day-ahead prices NL) and the Liander
standard profile for large-consumer offices (consumption). Every assumption has an ID in
[`assumptions.md`](docs/assumptions.md), grouped by topic: DATA (input data), BAT (battery), TIME (time
and foresight), NET (grid and market) and ARCH (model structure). The text refers to them as, for
example, (BAT-10).

## Reference case

A hypothetical office building, not a real site: consumption comes from a standard profile scaled to
a typical Dutch office (DATA-8), PV is simulated for Delft with PVGIS (fetched via pvlib). The battery
is a commercially available product, the Boltainer BOLT-241; its efficiency and SoC limits are
typical LFP values (DATA-9).

| Component | Value |
|---|---|
| Building | 4,500 m² office, 517.5 MWh/year, peak demand 99.4 kW |
| PV | 190 kWp, south, 12° → 186.6 MWh/year |
| Battery | Boltainer BOLT-241: 241 kWh / 99 kW, 90% round-trip efficiency (loss applied on charging), SoC 10–95% |
| Prices | ENTSO-E day-ahead NL 2023 |
| Tariffs | transport €0.0226/kWh, monthly peak €3.57/kW, energy tax (energiebelasting) €0.03735/kWh (marginal bracket, 2026 rate); GTV €3.74/kW not modeled (NET-8) |
| Battery wear | €0.04 per kWh discharged (BAT-10) |

## Results (2023)

Net annual cost = energy + transport + energy tax + monthly peak + battery wear − export. Battery
wear is priced at €0.04 per kWh discharged (BAT-10). Costs that are the same in every scenario
(fixed charges, the higher tax brackets and VAT) are left out (NET-5, NET-8), so absolute costs
are understated but the savings are not.

| | No battery | RBC (72 kW) | LP |
|---|---:|---:|---:|
| Net cost | €64,623 | €64,163 | €59,320 |
| of which battery wear | – | €262 | €2,194 |
| **Savings** | – | **€461** | **€5,304** |
| Annual peak import | 96.5 kW | 72.0 kW | 84.6 kW |
| Full cycles/year | – | 32 | 268 |

The LP knows the entire year in advance: **€5,304 is a theoretical upper bound**, not an
achievable saving. Because battery wear is priced as the hardware cost spread over the cycle life
(BAT-10), part of the investment is already in these savings; how much depends on how many cycles
the battery reaches before it ages out. A payback period is therefore not simply investment ÷
savings, and is not calculated here.

### Dispatch on two example days

![Dispatch of the RBC and the LP on 5 January and 2 July 2023](results/dispatch_days.png)

- **5 January (winter, the LP's highest import peak of the year):** the LP charges the battery overnight
  from about 14% to 95% at prices near 0 EUR/MWh, importing 85 kW, and discharges in the expensive
  morning and evening hours. The RBC holds import at 72 kW during the day and its battery barely
  drops below full. With no PV to charge from, the LP raises its monthly peak once so it can charge
  fast every night. The higher peak is paid once per month (about €46 in January), while the
  cheap night charging pays off every day.
- **2 July (lowest price of the year, −500 EUR/MWh):** the LP starts the day nearly empty and
  charges during the negative prices around midday, then discharges in the evening when prices
  are positive again. The RBC keeps its battery full for the next peak, so it cannot take the PV
  surplus and the building exports it at a negative price. The LP knows the negative prices are
  coming and keeps room for them; the RBC does not look at prices.

### Sensitivity analysis: degradation cost (BAT-10)

Battery wear is priced per kWh discharged, with the same formula for RBC and LP. A cost per kWh fits because, at this battery's low charging rate, LFP ageing is driven mainly by time, temperature and throughput rather than depth of discharge (Wang et al., 2011; BAT-3). The base case of
€0.04/kWh is the cost of replacing the battery hardware (~€200/kWh × 241 kWh = ~€48,200), spread
over all the energy it can deliver in its life (6,000 cycles × 204.85 usable kWh). The table
below repeats the run for other wear costs:

- €0/kWh: wear is free (calendar ageing dominates), the upper bound on the savings;
- €0.04/kWh: base case;
- €0.06/kWh: stress case, e.g. a cycle life of 4,000 instead of 6,000 cycles.

For each wear cost the LP is solved again, and the RBC threshold is chosen again with the same
scan (lowest annual net cost, including wear at that cost).

| Degradation cost | RBC threshold | Savings RBC | Savings LP | LP cycles/year |
|---:|---:|---:|---:|---:|
| €0.00/kWh (free wear) | 52 kW | €1,066 | €8,264 | 486 |
| €0.02/kWh | 52 kW | €646 | €6,571 | 358 |
| **€0.04/kWh (base case)** | **72 kW** | **€461** | **€5,304** | **268** |
| €0.06/kWh (stress) | 72 kW | €330 | €4,313 | 218 |

![Savings per component versus no battery](results/savings_breakdown.png)

![Annual cost per component](results/cost_breakdown.png)

Battery wear (€0.04/kWh discharged) is counted as a separate cost component; see the sensitivity analysis for other values.

## Findings

- **The control strategy makes the difference.** With the same battery, the peak-shaving RBC saves
  €461 and the LP €5,304. Most of the gap is arbitrage, which the RBC does not attempt: it never
  looks at prices (ARCH-1). A price-aware rule would close part of the gap; how much is not tested.
- **The LP's value lies mostly in shifting energy, not in peak reduction.** Of the LP savings, ~€5,800 comes from
  day-ahead energy, minus ~€500 lower export revenue (the battery stores PV instead of exporting
  it), ~€1,200 from transport and tax, and ~€1,000 from the monthly peak; battery wear costs
  ~€2,200. The peak tariff is only ~6% of the annual cost without a battery, against ~60% for
  electricity bought, so even eliminating all peak costs would yield at most €3,776/year (the
  peak cost without a battery: the 12 monthly peaks × €3.57/kW).
- **With wear priced, the RBC raises its threshold and cycles less (52 → 72 kW, 102 → 32 cycles).**
  At 52 kW an office's broad winter peak empties the usable 205 kWh before the end of the working
  day, so the RBC keeps grid import below 52 kW only in April–August, while discharging far more
  often. At 72 kW it keeps import below the threshold in every month (annual peak 96.5 → 72 kW) and
  discharges only at the highest peaks. A separate threshold per season would probably do better;
  this is not tested.
- **The LP raises its peak in winter to charge for arbitrage.** In October–January the LP goes
  above the RBC's 72 kW (84.6 kW in January); in the other months it stays below, so its total
  peak cost is still lower. Raising the monthly peak costs about €46 once in January, but lets the
  LP charge the battery from the grid every night at low prices. That pays off in winter, when
  there is no PV to charge from, not because price spreads are larger then
  ([how this was found](docs/findings.md#why-the-lps-peak-rises-in-winter)).
- **The RBC keeps the battery full for peaks, so it stores no PV.** At 72 kW the RBC charges from
  the grid to be ready for the next peak, which leaves no room for PV: self-consumption stays at
  78.3%, the same as without a battery. Without grid charging it would store some PV (79.2%) but
  no longer keep import below 72 kW, at almost the same modeled net cost; the lower annual peak
  with grid charging would also allow a smaller contracted capacity, which is not modeled (NET-8).
  In the RBC this choice is fixed by its rules; the LP weighs both uses of the battery in euros
  and picks per timestep.
- **The LP adapts to wear cost better than the RBC.** Going from free wear to €0.04/kWh, the LP
  cycles 45% less (486 → 268) yet keeps 64% of its savings: it drops exactly the cycles that
  earned less than the wear they cause. The RBC can only raise its threshold (see above), which
  cuts its cycles by 69% and leaves 43% of its savings (€1,066 → €461).

## Limitations

- **Dynamic (day-ahead) contract assumed:** the logical contract for arbitrage. Behind a fixed-price
  contract the ~€5,300 arbitrage component does not apply (NET-7).
- **Perfect foresight:** the LP result is an upper bound (TIME-2).
- **Wear as a fixed cost per kWh:** the base case prices wear at €0.04/kWh discharged (BAT-10).
  That value counts hardware only and attributes all wear to cycling, an upper bound if calendar
  ageing dominates; with free wear the savings rise to €1,066 (RBC) and €8,264 (LP). Capacity fade
  itself is not modeled (BAT-3).
- **GTV not modeled:** with a lower annual peak, the building could contract less grid capacity
  (GTV). That saving is not counted, which undervalues the RBC most: it lowers the annual peak from
  96.5 to 72 kW (LP: 84.6 kW), worth roughly €1,100/year (RBC) and €530/year (LP) before a safety
  margin. It is left out because lowering the GTV is a contract decision with risk: the LP only
  reaches 84.6 kW because it knows the whole year in advance, so in practice the peak could be
  higher, and with grid congestion the capacity may not be available again later (NET-8).
- **One price year, in-sample:** not tested whether other years turn out higher or lower (NET-4).
- **Smoothed consumption profile:** an average of many buildings, so the value of peak reduction
  is probably underestimated (DATA-7).
- **Energy tax at the marginal rate:** the higher rates on the first 50,000 kWh are paid in every
  scenario, so savings are unaffected, but absolute net costs are understated (NET-5).
- **Battery efficiency and SoC range:** capacity and power come from the BOLT-241 datasheet;
  efficiency and SoC range are not in it, and the manufacturer said they depend on the
  application. The model uses typical LFP values (DATA-9). Grid tariffs are verified against the
  Liander 2026 tariff sheet (NET-8).
- **Not modeled:** export is paid at the full day-ahead price, while large consumers usually get
  less in practice (NET-9). Simultaneous charging and discharging at negative prices is measured
  but not excluded (BAT-8, ≤ €8/year).

## Roadmap
 
The project continues. Each version changes the model and is tagged when done; the work is tracked
in the [milestones](https://github.com/Wout-code/bess-office/milestones). The order is deliberate:
first the model itself (grid connection, losses), then new control strategies, so that those are
implemented and tuned once, on the final model.
 
- **v1.2 – Grid connection.** PV is curtailed when exporting does not pay, export earns a
  realistic feed-in price (NET-9), and import is capped at the contracted capacity. Two findings
  are re-checked: where the LP's savings come from, and why its peak rises in winter.
- **v1.3 – Losses.** The battery's own power consumption, and whether the efficiency should depend
  on power.
- **v1.4 – Sungrow strategies.** The control strategies from the Sungrow EMS300CP manual,
  implemented as documented: a baseline from a real EMS.
- **v1.5 – Tuning, tested on 2024.** The Sungrow strategies tuned on 2023, then run on 2024
  without changes, next to the original versions. Ends with a comparison of the rule-based
  strategies (RBC and Sungrow, original and tuned) against the LP upper bound.
- **v2.0 – Rolling horizon.** The LP plans over a moving window instead of the whole year at once,
  like a real controller (TIME-2). This is the realistic benchmark; the final comparison of all
  strategies is made here.


## Data

The input data for the 2023 reference case is included in `data/raw/`, so the model runs without
downloads or API keys:

| File | Source |
|---|---|
| `KO_KANTOOR_ONDERWIJS_clean_2023_semicolon.csv` | [Liander open data](https://www.liander.nl/over-ons/open-data), dataset "Verbruiksprofielen grootverbruikaansluitingen elektriciteit": K&O standard profile for offices |
| `pvgis_*.csv` | [PVGIS](https://joint-research-centre.ec.europa.eu/pvgis-online-tool_en) (EU JRC), simulated PV for the reference system |
| `entsoe_prices_NL_*.csv` | [ENTSO-E Transparency Platform](https://transparency.entsoe.eu/), day-ahead prices NL |

For other PV configurations, PVGIS is queried automatically (no key needed). Other price years
require a free ENTSO-E API key: register on the Transparency Platform, request API access by email
to the Transparency helpdesk, and set it as `ENTSOE_API_KEY`.

## Running

Requirements: [uv](https://docs.astral.sh/uv/) and Python ≥ 3.12. All dependencies, including the
HiGHS solver, are installed by `uv sync`.

```bash
uv sync
uv run main.py         # no battery, RBC, LP + degradation sensitivity → costs + plots
uv run pytest          # fast tests
uv run pytest -m slow  # checks the 2023 results in this README (~25 s)
```

`main.py` takes about 2 minutes. The plots open in a window; close them to let the script finish.

## Why forecasting is not the next step

An obvious next step would be to replace perfect foresight with dispatch on forecasts. I first measured
how predictable the inputs are, using naive forecasts that copy an earlier value
(`scripts/forecast_error.py`, mean absolute error / mean):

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

## How this project was built

The problem definition, the reference case, the
choice of RBC vs. LP, the degradation sensitivity and the interpretation of the
results are my own. I used Claude as a programming assistant for part of the
implementation, tests and documentation. I have checked every modeling choice
and assumption (see [assumptions.md](docs/assumptions.md)) myself and can
justify them.

An example: the first explanations for why the LP raises its peak in winter,
including ones suggested by AI, did not hold up. A dispatch plot and a count of
quarter-hours at the peak showed the actual mechanism: night-time charging for
arbitrage. The full analysis is in [findings.md](docs/findings.md); the mistakes
I made along the way are in [lessons-learned.md](docs/lessons-learned.md).

### What I learned about working with AI

- **It is not always up to date.** It does not always know the current rules
  or the latest API versions.
- **It states things too firmly.** It finds one example online and then
  presents it as the way it should be done.
- **It gives numbers without a source.** It will say 30% or 50% without
  explaining where the figure comes from, and when I asked, the number did not
  always hold.
- **It makes assumptions without making clear that they are assumptions.**
- **It sometimes writes too much code and too many tests for what is needed.**
- **Its writing reads badly.** It is too compact and sometimes puts the
  emphasis on the wrong things. What it writes, for example in an assumption,
  often points in the right direction, but is still wrong.
- **Tunnel vision: it stays inside the frame I give it.** It answers the
  question as I asked it, but rarely asks whether it is the right question.
  If I ask "how do I do X", it explains how to do X. It does not say that Y
  would make more sense. Once it has chosen an approach, it keeps building on
  it and refining it, instead of stepping back to check whether the direction
  is still right. Alternatives come up only when I ask for them explicitly. Part of this is me
  because a narrow question gives an narrow answer
  