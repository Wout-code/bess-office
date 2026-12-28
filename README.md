# bess-office

An open, transparent model for operating a battery in an SME office building: rule-based peak
shaving versus LP optimization, on a full year of public data. An independent side project, not
part of my study program.

> **Status:** finished (v1.1). The follow-up project,
> [one-ems-fits-all](https://github.com/Wout-code/one-ems-fits-all), tests whether battery control
> strategies also work across many different companies.

## Results (2023)

**Same battery, different control: with battery wear priced in, rule-based peak shaving saves
€461/year, while optimization saves up to €5,304 (upper bound), mostly by shifting energy to
cheaper hours.**

At quarter-hour resolution over 2023, the model compares:

- **no battery**: the reference;
- **RBC** (rule-based control): peak shaving with grid charging, using the threshold between
  50 and 98 kW with the lowest annual cost;
- **LP**: linear optimization (Pyomo + HiGHS) that minimizes all cost components simultaneously.

Codes like (BAT-10) refer to the assumptions in [assumptions.md](docs/assumptions.md): DATA (input
data), BAT (battery), TIME (time and foresight), NET (grid and market), ARCH (model structure).

The strategies are compared on annual net cost:

> **Net cost** = energy + transport + energy tax + monthly peak + battery wear − export revenue

Battery wear is €0.04 per kWh discharged (BAT-10). The savings are the net cost without a battery
minus the net cost with one. Costs that are the same in every scenario are left out (NET-5, NET-8):
this makes the absolute costs too low, but does not affect the savings.

| | No battery | RBC (72 kW) | LP |
|---|---:|---:|---:|
| Net cost | €64,623 | €64,163 | €59,320 |
| of which battery wear | – | €262 | €2,194 |
| **Savings** | – | **€461** | **€5,304** |
| Annual peak import | 96.5 kW | 72.0 kW | 84.6 kW |
| Full cycles/year | – | 32 | 268 |

The LP knows the entire year in advance: **€5,304 is a theoretical upper bound**, not an
achievable saving. A payback period is not calculated: it needs the full investment (battery,
installation, grid connection, EMS), and those costs are not public and depend on the specific
project. The ~€200/kWh behind the wear cost (BAT-10) is an estimate for the hardware only, and
since wear is already in the savings, investment ÷ savings would count part of the battery twice.

**The RBC here is peak shaving only.** A simpler strategy, self-consumption, saves more: €2,194/year.
It stores PV surplus and uses it as soon as the building needs it, instead of keeping the battery
full for peaks. It does not lower the annual peak. It was run separately and is not in the table or
the plots.

![Savings per component versus no battery](results/savings_breakdown.png)

### Dispatch on two example days

![Dispatch of the RBC and the LP on 5 January and 2 July 2023](results/dispatch_days.png)

- **5 January (winter):** with no PV to charge from, the LP raises its import peak once to charge
  cheaply every night, and discharges in the expensive morning and evening hours
  ([details](docs/findings.md#step-3-what-the-lp-does-on-one-day)).
- **2 July (−500 EUR/MWh):** the LP keeps room for the negative midday prices and charges then; the
  RBC keeps its battery full for the next peak and exports the PV surplus at a negative price
  ([details](docs/findings.md#2-july-why-the-rbc-exports-at-a-negative-price)).

## Findings

- **The control strategy makes the difference.** Most of the gap between RBC and LP is arbitrage,
  which the RBC does not attempt: it never looks at prices (ARCH-1). Self-consumption instead
  of peak shaving closes ~€1,700 of the ~€4,800 gap. A price-aware rule might close more; that is
  not tested.
- **The LP's value lies mostly in shifting energy, not in peak reduction.** Of its savings, ~€5,300
  comes from day-ahead energy (cheaper import minus lost export revenue) and ~€1,000 from the monthly
  peak. The peak tariff is only ~6% of the annual cost without a battery, against ~60% for
  electricity bought, so even eliminating all peak costs would save at most €3,776/year.

  ![Annual cost per component](results/cost_breakdown.png)

- **The LP raises its peak in winter to charge at night.** In October–January it goes above the
  RBC's 72 kW so it can charge from the grid every night at low prices; that pays off when there
  is no PV to charge from, not because price spreads are larger then
  ([how this was found](docs/findings.md#why-the-lps-peak-rises-in-winter)).
- **The RBC keeps the battery full for peaks, so it stores no PV.** The share of PV used on site
  stays at 78.3%, the same as without a battery; with the self-consumption strategy it is 92.9%. The
  LP weighs both uses of the battery in euros per timestep.

## Limitations

- **Perfect foresight:** the LP result is an upper bound (TIME-2).
- **GTV (contracted grid capacity) not modeled:** a lower annual peak would allow contracting less
  capacity, worth roughly €1,100/year for the RBC, more than its modeled savings, and €530/year
  for the LP. It is left out because lowering the GTV is a contract decision with risk (NET-8).
- **No curtailment and no import limit:** PV is never switched off, so surplus that is not stored is
  exported even at negative prices, and import is not capped at the contracted capacity (NET-3).
- **Export at the full day-ahead price:** large consumers are usually paid less for the electricity
  they export, so the model overestimates export revenue. Storing PV instead of exporting it is
  therefore probably worth more than shown here (NET-9).
- **One price year, in-sample:** not tested whether other years turn out higher or lower (NET-4).
- **Smoothed consumption profile:** an average of many buildings, so the value of peak reduction
  is probably underestimated (DATA-7).
- **Battery's own consumption not modeled:** cooling and control electronics also use electricity,
  so the savings are overestimated. This matters most for the RBC, whose savings are small (BAT-11).
- **Constant efficiency:** in reality, inverter efficiency depends on power and is usually lower at
  low power. The effect on the savings has not been tested (BAT-5).

All other assumptions and simplifications, with their justification, are in
[assumptions.md](docs/assumptions.md).

## How it works

### Reference case

A hypothetical office building with a large-consumer grid connection (grootverbruik), not a real
site: consumption comes from a standard profile scaled to a typical Dutch office (DATA-8), PV is
simulated for Delft with PVGIS (fetched via pvlib). The battery is a commercially available
product, the Boltainer BOLT-241; its efficiency and SoC limits are typical LFP values (DATA-9).

| Component | Value |
|---|---|
| Building | 4,500 m² office, 517.5 MWh/year, peak demand 99.4 kW |
| PV | 190 kWp, south, 12° → 186.6 MWh/year |
| Battery | Boltainer BOLT-241: 241 kWh / 99 kW, 90% round-trip efficiency (loss applied on charging), SoC 10–95% |
| Prices | ENTSO-E day-ahead NL 2023; assumes a dynamic contract, so the arbitrage does not apply to a fixed-price contract (NET-7) |
| Tariffs | transport €0.0226/kWh, monthly peak €3.57/kW, energy tax (energiebelasting) €0.03735/kWh (marginal bracket, 2026 rate); GTV (contracted grid capacity) €3.74/kW not modeled (NET-8) |
| Battery wear | €0.04 per kWh discharged (BAT-10) |

### Data

The inputs are public data, and those for the 2023 reference case are included in `data/raw/`, so
the model runs without downloads or API keys:

| File | Source |
|---|---|
| `KO_KANTOOR_ONDERWIJS_clean_2023_semicolon.csv` | [Liander open data](https://www.liander.nl/over-ons/open-data), dataset "Verbruiksprofielen grootverbruikaansluitingen elektriciteit": K&O standard profile for offices |
| `pvgis_*.csv` | [PVGIS](https://joint-research-centre.ec.europa.eu/pvgis-online-tool_en) (EU JRC), simulated PV for the reference system |
| `entsoe_prices_NL_*.csv` | [ENTSO-E Transparency Platform](https://transparency.entsoe.eu/), day-ahead prices NL |

For other PV configurations, PVGIS is queried automatically (no key needed). Other price years
require a free ENTSO-E API key: register on the Transparency Platform, request API access by email
to the Transparency helpdesk, and set it as `ENTSOE_API_KEY`.

## Sensitivity analysis: degradation cost (BAT-10)

Battery wear is priced per kWh discharged, with the same formula for RBC and LP. A cost per kWh
fits because, at this battery's low charging rate, LFP ageing is driven mainly by time,
temperature and throughput rather than depth of discharge (Wang et al., 2011; BAT-3). The base
case of €0.04/kWh is the cost of replacing the battery hardware (~€200/kWh × 241 kWh = ~€48,200),
spread over all the energy it can deliver in its life (6,000 cycles × 204.85 usable kWh). The
table below repeats the run for other wear costs:

- €0/kWh: wear is free (calendar ageing dominates), the upper bound on the savings;
- €0.04/kWh: base case;
- €0.06/kWh: stress case, e.g. a cycle life of 4,000 instead of 6,000 cycles.

For each wear cost the LP is solved again, and the RBC threshold is chosen again with the same
scan from 50 to 98 kW (lowest annual net cost, including wear at that cost). Self-consumption saves
more than peak shaving at every wear cost in the table: from €3,179 (free wear) to €1,701
(€0.06/kWh).

| Degradation cost | RBC threshold | Savings RBC | Savings LP | LP cycles/year |
|---:|---:|---:|---:|---:|
| €0.00/kWh (free wear) | 52 kW | €1,066 | €8,264 | 486 |
| €0.02/kWh | 52 kW | €646 | €6,571 | 358 |
| **€0.04/kWh (base case)** | **72 kW** | **€461** | **€5,304** | **268** |
| €0.06/kWh (stress) | 72 kW | €330 | €4,313 | 218 |

- **The RBC threshold jumps from 52 to 72 kW between €0.02 and €0.04/kWh.** At 52 kW an
  office's broad winter peak empties the battery before the end of the working day, so the threshold
  holds only in April–August while the battery cycles far more; at 72 kW it holds in every month.
- **The LP adapts to wear cost better than the RBC.** It drops exactly the cycles that earn less
  than the wear they cause, so it keeps a larger share of its savings; the RBC can only raise its
  threshold.

## What comes next

I am not developing this model any further. There is still plenty to improve (see
[Limitations](#limitations)), but the load is a standard profile for one hypothetical office,
smoother than a real building (DATA-7). I would rather put that work into a model with measured data.

That is why I started [one-ems-fits-all](https://github.com/Wout-code/one-ems-fits-all), which uses
quarter-hourly measurements from German company sites
([VEA dataset](https://zenodo.org/records/13910298)). There I want to find out **whether one control
strategy works for many companies, or has to be tuned for each one**. I will test strategies from a
commercial energy management system (Sungrow EMS300CP), and possibly a rolling-horizon LP that plans
ahead without knowing the whole year.

## Running

Requirements: [uv](https://docs.astral.sh/uv/) and Python ≥ 3.12. All dependencies, including the
HiGHS solver, are installed by `uv sync`.

```bash
uv sync
uv run main.py         # no battery, RBC, LP + degradation sensitivity → costs + plots
uv run pytest          # fast tests
uv run pytest -m slow  # checks the 2023 savings of the RBC and the LP (~25 s)
```

`main.py` takes about 2 minutes. The plots open in a window; close them to let the script finish.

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

What I learned about working with AI is in
[lessons-learned.md](docs/lessons-learned.md#what-i-learned-about-working-with-ai).