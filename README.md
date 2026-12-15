# Young-Thrust Engine 0911

[![make.fun](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/berkahmuse/young-thrust-engine-0911/rank.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/berkahmuse/young-thrust-engine-0911/reward.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

Entry for the make.fun bounty [Pump.fun 6H Paper Sprint (Dec 15)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815) — paper trading only, no real funds.

## Strategy: young-thrust score engine

A young-to-middle-aged mint is never bought on a single trigger. A coin that
has thrust well off its launch price, retraced without collapsing, and
started bouncing again is graded by a multi-feature score: thrust size,
retrace shape, bounce, distinct recent buyers, sell share of the tape, net
flow, reserve depth, age and trade count. Hard gates reject distribution
(sell share above 55% of the recent tape), thin curves and one-wallet tapes
before scoring. Only coins clearing the score bar are bought, ranked by
score, and the per-coin budget (0.6–1.8 SOL) scales with the score, trimmed
when the tape looks violent, laddered in clips under the harness per-order
cap and only while net flow stays positive.

Exits are staged: at +12% spot value versus cost, 90% of the position is
banked and the remainder rides a trailing stop (armed at +8%, firing 10%
below the best value) toward a +30% ceiling. A hard stop at −18% (raised
to −3% after the partial), a time stop and a stale-flow stop sit underneath.

Because the final window is only 6 hours, a pace guardrail tracks distinct
coins traded against elapsed slots. If the run falls behind the pace the
20-coin round-trip guardrail needs, entry gates ease in tiers at reduced
budget (never at full size), and late in the window tiny 0.04 SOL probe
round trips on liquid, net-buying coins top the coin count up.

Deterministic: no clock, no unseeded randomness, no network. Python
entrypoint at `main.py`, using the vendored make.fun bot shim in
`vendor/makefun_bot.py`.

## License

MIT — see [LICENSE](LICENSE).
