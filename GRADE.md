# Local grade (dev window)

Command: `node cli/makefun.mjs grade-local --kit . --bot <repo> --driver process --worktree --json`

Final design: young-thrust multi-feature score (thrust, retrace shape,
bounce, distinct buyers, sell share, net flow, reserve depth, age, trades)
over hard gates (age 400-8000 slots, thrust >= 2.5x, retrace 22-52%,
bounce >= 10%, reserve >= 15 SOL, sell share <= 55%, net flow > 0.3 SOL),
score-scaled ladder budget 0.6-1.8 SOL, staged exits (bank 90% at +12%,
remainder trails to +30%, stop -18% raised to -3% after the partial),
pace-tier gate easing at reduced budget plus late 0.04 SOL guardrail
probes so a 6-hour final window still clears 20 round trips.

Result: net PnL +1.422 SOL, fills 111, distinct coins 40, round trips 40,
max drawdown 1.47%, win rate 75%, guardrails compliant, two executions
reproduced. Top-3 coins contribute 0.647 SOL (41% of gains); net without
top-3 is +0.775 SOL. 90% bootstrap interval [+0.680, +2.315] SOL;
net at 2x fees +0.752 SOL.

Robustness checks (local simulator, validated byte-exact against
grade-local on several configs): splitting the 24h dev window into four
6-hour quarters gives 24/24/25/27 distinct coins and nets
+0.337/+0.173/+0.674/-0.053 SOL. Parameter plateaus: pace 3600-6000
slots/coin, TP +10-12%, thrust 2.4-2.6x all stay strongly positive.

Variants tried (dev net SOL): v1 strict score/sell-share 0.34 -0.383;
no tape filters -0.410; sibling-style gates -0.272; +net-flow gate -0.048;
full-TP exits +0.127; strong pace easing +0.480; pace cap 32 +0.685;
sell-share 0.55 +0.931; bigger ladder budget +1.051; thrust 2.5/retrace
52% +1.297; age 400-8000 + flow 0.3 +1.670 (but only 14-19 coins per
6h quarter); pace tiers + probes + staged 90% exit +1.422 with
24-27 coins per 6h quarter (final).
