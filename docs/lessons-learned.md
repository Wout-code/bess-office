# Lessons learned

Mistakes I made while building this model, how I found them, and what I do
differently now. Each lesson answers the same three questions. Most were not
programming errors, but explanations or numbers that looked right and had not
been checked against the model's output.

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

**What went wrong.** Several documents described an older version of the
project: CLAUDE.md still called the grid tariffs unverified and pointed to a
ROADMAP.md that did not exist, and after moving the cost formula out of
`main.py`, three documents still pointed to the old place. The same results
were repeated in the README, `assumptions.md` and code comments, so every
change had to be made in several places, and some were missed.

**How I found it.** By reading the documentation side by side with the code,
not just the file I was changing.

**What I do now.** Each kind of information lives in one place: results in the
README, reasoning in `assumptions.md`, the formulation in `model.md`; code
comments only point to assumption IDs. After a change I search for the old
name or number across the repo. A slow test (`test_results_2023`) fails if a
result changes, so the README cannot silently fall behind.