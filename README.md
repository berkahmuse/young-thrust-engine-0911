# Young-Thrust Engine 0911

[![make.fun](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/syukuran/young-thrust-engine-0911/rank.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/syukuran/young-thrust-engine-0911/reward.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

Entry for the make.fun bounty [Pump.fun 6H Paper Sprint (Dec 15)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815) — paper trading only, no real funds.

## Strategy: young-thrust score engine

A young-to-middle-aged mint is never bought on a single trigger. A coin that
has thrust off its launch price, retraced without collapsing, and started
bouncing again is graded by a multi-feature score: thrust size, retrace
shape, bounce, distinct recent buyers, sell share of the tape, net flow,
reserve depth, age and trade count. Only coins clearing the score bar are
bought, and the per-coin budget scales with the score (trimmed when the tape
looks violent), laddered in clips under the harness per-order cap.

Exits are staged: a partial take-profit banks the first leg, the remainder
rides a trailing stop toward a higher ceiling, with a hard stop (raised
after the partial), a distribution sell-flow exit, a time stop and a stale
stop underneath. A pace guardrail eases the score bar in steps if distinct
coins traded fall behind the pace the round-trip guardrail needs.

Deterministic: no clock, no unseeded randomness, no network. Python
entrypoint at `main.py`, using the vendored make.fun bot shim in
`vendor/makefun_bot.py`.

## License

MIT — see [LICENSE](LICENSE).
