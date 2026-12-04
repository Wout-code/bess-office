# Lessons learned
Mistakes I made while building this model, how I found them, and what I do
differently now.

## Forgetting PV when explaining a result

**What went wrong.** The README said the LP lets its peak rise above 72 kW in
October–January "because arbitrage earns more there". The monthly peaks were
correct, but I explained them with prices only. I forgot that PV generation
changes the net load per season: with little PV in winter, the building's
peaks are broad instead of short.

**How I found it.** Rereading the finding, I noticed that those months are also
the months with the least sun. A short script comparing, per month, the energy
above the threshold with the daily price spread showed that the price spread
did not explain it and the energy above the threshold did (see
[Findings](findings.md#why-the-lps-peak-rises-in-winter)).

**What I do now.** When I explain why the model does something, I go through
all inputs (demand, PV, prices), not just the one that first comes to mind,
and test the explanation if another one fits as well.

## Documentation that fell behind the code

**What went wrong.** The same results were repeated in the README,
`assumptions.md` and code comments. When something changed, I updated some
places and missed others.

**How I found it.** By reading the documentation next to the code, not just the
file I was changing.

**What I do now.** Each kind of information lives in one place, and other files
refer to it. A slow test (`test_results_2023`) fails if a result changes, so the
README cannot fall behind unnoticed.