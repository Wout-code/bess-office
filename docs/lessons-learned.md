# Lessons learned

Mistakes I made while building this model, how I found them, and what I do
differently now.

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

## Documentation that fell behind the code

**What went wrong.** The same results were repeated in the README,
`assumptions.md` and code comments. When something changed, I updated some
places and missed others.

**How I found it.** By reading the documentation next to the code, not just the
file I was changing.

**What I do now.** Each kind of information lives in one place, and other files
refer to it. A slow test (`test_results_2023`) fails if a result changes, so the
README cannot fall behind unnoticed.