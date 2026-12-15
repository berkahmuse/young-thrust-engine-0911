# Local grade (dev window)

Command: `node cli/makefun.mjs grade-local --kit . --bot <repo> --driver process --worktree --json`
(with a `python3.13` shim to the system Python 3.12 on PATH)

Final design: second-wind reclaim. Entry only after a coin has thrust
at least 2.6x off launch into a curve with at least 18 SOL of real
reserves, retraced 18–50% from the peak, bounced at least 10% off the
post-peak trough, with the fast tape EMA above the slow one and the
last 180 slots of tape net-buying at least 0.35 SOL across at least
five distinct buyers (sell share at most 55%, largest buyer at most
60% of buy volume). Score-scaled budget of roughly 0.55–1.9 SOL
(thrust, net flow, buyer breadth, reserve depth), laddered in up to
six clips under the 1%-of-reserve order cap while flow stays positive.
Staged exits: bank 45% at +9%, 60% of the remainder at +22%, the rest
trails 12% below peak value (armed at +15%) toward a +45% ceiling;
-8% hard stop raised to -2% after the first bank, stale stop, flow
stop, maximum hold. Pace guardrail eases gates in two tiers at
reduced size when distinct-coin pace falls behind the 20-coin
round-trip bar, with late 0.05 SOL probes; 22 distinct coins were
entered inside the first quarter of the 24h dev window, so a fresh
6-hour final window clears the bar on pace.

Result: net PnL +1.769 SOL, fills 167, distinct coins 38, round
trips 38, counted round-trip mints 38, max drawdown 6.05%, win rate
36.8%, fees 0.607 SOL, rejected 0, guardrails compliant, two
executions reproduced byte-identical action logs. Top-3 coins
contribute 2.244 SOL; net without top-3 is -0.475 SOL, so the edge
is concentrated in a few reclaim winners that run — position sizing
and the staged exits are built around that shape. 90% bootstrap
interval [-0.494, +4.536] SOL; net at 2x fees +0.630 SOL.

Variant history (dev net SOL, one change at a time from the previous
best): first design with a 2200-slot tape window and large clips
-1.821; 240-slot tape and smaller budget -0.095; banking 75% at +10%
-0.550 (winners run far, keep the remainder); looser staged exits
-0.164; tighter entry filters (higher-low floor, bounce cap, score
bar, 140-slot flow) -0.929 (filters out the winners); tape window
120 -0.122, 160 +0.507, 180 +0.512, 200 -0.814 (160–180 plateau);
budget 0.50+1.20x score +1.145, 0.55+1.35x +1.151, 0.65+1.55x +1.080;
hard stop -10% +1.202, -8% +1.584, -6% +0.909; thrust 2.3 -0.046 and
3.0 +0.228 (2.6 kept); reserve floor 15 +1.703, 16 +1.589, 18 +1.742,
22 +0.160 (15–18 plateau, 18 kept); net-flow floor 0.35 +1.769;
sell-share cap 48% +0.242 (55% kept); wider trailing stop +1.523;
four-clip ladder +1.262 (six clips kept). A 12-copy stress run was
started but stopped for time before it produced a result, so no
stress figures are claimed.
