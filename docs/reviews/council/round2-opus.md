# Round 2: Opus 5.5

## 1. Contested votes

- **Israel & Gaza separate: yes.** I concede to Fable. Someone who backs Ukraine aid and opposes Israel arms (or the reverse) averages out to a false "centrist" on a single axis, and this is the biggest Democratic split. Score it from votes and cosponsorships only, with no regex.
- **AI & tech: keep narrowed.** I concede to Fable and Neon. Now that the admission test exists, a weak category hides itself and costs little. The condition is that it's scored only from anchored votes (GENIUS Act, AI preemption bills) and the bare `\bai\b` regex is removed.
- **Housing & cost of living: reject.** Neon's YIMBY ↔ rent-control axis is real. But there are almost no federal votes on it, and governor-enacted laws are a known trap for wrong tags (the Beshear veto case). Revisit only if a vote anchor appears.
- **Special elections: skip.** They have a weak record of predicting presidential results, the clean history is short, and Neon's Downballot sheet is personal-use only, which is a ToS problem for a shipped app.
- **Names:** **War & alliances**; **Democracy & civil liberties**; **Religion, gender & schools**. That last one needs a tooltip saying "policy positions, not personal faith".

## 2. Objections

1. **The admission test hides the categories that matter most.** About half of each field are governors with no roll calls. So "≥50% have evidence" would hide Israel & Gaza and War exactly where they split the Democratic primary. **Fix:** show a category for a party when **≥3 tracked candidates** have scored evidence and their scores differ. Everyone else shows "no voting record".
2. **There's no requirement to validate before replacing hand-set values.** Fitting σ(t), softmax k, the recognition discount and the long-shot bias on about 3 to 13 cycles invites overfitting. **Fix:** a fitted parameter replaces the current hand-set value only if it beats it in leave-one-cycle-out cross-validation, on Brier score and log loss, reported in BACKTEST.md.
3. **Double counting on the compass.** Labor and the other vote-anchored scores reuse the same roll calls as DW-NOMINATE. **Fix:** don't sum issue scores with DW-NOMINATE at full weight on the compass x-axis. Use one or the other, or residualise the issue scores first.

## 3. Sign-off

I sign off only if objection 1 (the admission threshold) and objection 2 (leave-one-cycle-out validation before fitted values replace hand-set ones) are adopted. Objection 3 is strongly recommended but not a blocker.
