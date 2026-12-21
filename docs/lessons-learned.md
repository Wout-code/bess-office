# Lessons learned

Mistakes I made while building this model, how I found them, and what I do
differently now. The last section is about working with AI.

## An explanation that was incomplete

**What went wrong.** The README said the LP lets its peak rise in
October–January "because arbitrage earns more there". The trade-off was
right, but I did not say why it happens only in those months, and the
sentence reads as if arbitrage pays more then, which I had not checked.

**How I found it.** Rereading the finding, I noticed that those months are also
the months with the least sun. A comparison per month showed that the price
spread does not explain it (see
[Findings](findings.md#why-the-lps-peak-rises-in-winter), step 2).

**What I do now.** When the model behaves differently in some periods, I
explain what makes those periods different, not only what the model trades off.

## A correlation is not a mechanism

**What went wrong.** The comparison above confirmed that the winter months
matter, and I then wrote down the mechanism that sounded most logical: broad
daytime peaks that would take the whole battery to shave. But little PV also
means there is nothing to charge the battery with during the day, and the
correlation could not tell the two apart.

**How I found it.** Plotting one day showed that the LP's peak falls at night,
while it charges the battery. Counting over the whole year confirmed that in
winter the LP sits at its peak mostly while charging (see
[Findings](findings.md#why-the-lps-peak-rises-in-winter), steps 3 and 4).

**What I do now.** Before I write down how the model does something, I look at
what it actually does: a plot of a typical day, or a count over the whole year.

## A hand-picked threshold for the baseline

**What went wrong.** The RBC's discharge threshold was a fixed 99.4 kW: the
building's demand peak. But PV lowers the grid import, so the import peak
without a battery is only 96.5 kW, and the RBC almost never discharged. A
hand-picked value like that is easy to get wrong, and a weak baseline makes the
LP look better than it is.

**How I found it.** In a code review of the RBC with Claude Code, together with
a kWh/kW unit error that kept the RBC from ever shaving a peak.

**What I do now.** The threshold is no longer chosen by hand. The RBC runs the
full year for 25 thresholds (50–98 kW, steps of 2 kW) and keeps the one with
the lowest annual cost (`select_rbc_threshold` in `financials.py`). The
baseline gets its best setting, so the comparison is fair.

## Documentation that fell behind the code

**What went wrong.** The same results were repeated in the README,
`assumptions.md` and code comments. When something changed, I updated some
places and missed others.

**How I found it.** By reading the documentation next to the code, not just the
file I was changing.

**What I do now.** Each kind of information lives in one place, and other files
refer to it. A slow test (`test_results_2023`) fails if a result changes, so the
README cannot fall behind unnoticed.

## No architecture for parts that change

**What went wrong.** I split the code into files per task, but did not think
about which parts would later be swapped. The price source, the strategies
and the battery are wired together directly, so using imbalance prices or a
real battery means changing the core code.

**How I found it.** While learning about modular software architecture, I
recognised that my own code was not built that way, and checked it against
the code with Claude.

**What I do now.** Before I start, I name the parts that will change and give
each one an interface (`Protocol` or `ABC`), so a new version is a new class,
not an edit to existing code.

## What I learned about working with AI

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
  because a narrow question gives a narrow answer.
  
