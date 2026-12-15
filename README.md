# Young-Thrust Engine 0911

[![make.fun](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/berkahmuse/young-thrust-engine-0911/rank.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/berkahmuse/young-thrust-engine-0911/reward.svg)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

Entry for the make.fun bounty [Pump.fun 6H Paper Sprint (Dec 15)](https://make.fun/c/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815) — paper trading only, no real funds.

## Strategy: second-wind reclaim

Most fresh pump.fun coins die. A few thrust hard, retrace, and then
either bleed out or reclaim — this bot only buys the reclaim. A coin
must first prove demand (peak at least 2.6x its launch price into a
curve holding at least 18 SOL of real reserves), pull back 18–50% from
that peak without collapsing, and then turn back up: price bouncing at
least 10% off the post-peak trough, the fast tape EMA back above the
slow one, and the last 180 slots of tape net-buying by at least
0.35 SOL across at least five distinct buyer wallets, with sells under
55% of tape volume and no single buyer above 60% of buy volume.

Entries are laddered in up to six clips under the harness per-order cap
(1% of real reserves) while recent flow stays positive and price has
not run more than 18% past the first clip. The per-coin budget
(roughly 0.55–1.9 SOL) scales with a score mixing thrust, net flow,
buyer breadth and curve depth, capped by reserve depth and free cash.
One entry per coin, ever.

Exits bank in stages: 45% at +9% spot value versus cost, 60% of the
remainder at +22%, and the rest rides a trailing stop (armed at +15%,
firing 12% below peak value) toward a +45% ceiling. Underneath sit an
-8% hard stop (raised to -2% after the first bank), a stale stop, a
flow stop when the tape turns sell-dominated while underwater, and a
maximum holding time, so capital recycles into fresh setups inside the
6-hour final window.

Because the final window needs round trips on at least 20 distinct
coins, a pace guardrail tracks distinct coins entered against elapsed
slots. Falling behind eases entry gates in two tiers at reduced size
(never full size), and late in the window small 0.05 SOL probe round
trips on liquid net-buying coins top the count up.

Deterministic: no clock, no randomness, no network, no environment.
Python entrypoint at `main.py`, using the vendored make.fun bot shim in
`vendor/makefun_bot.py`. Local development-window grade and the variant
history behind these parameters are recorded in [GRADE.md](GRADE.md).

## License

MIT — see [LICENSE](LICENSE).
