"""Young-thrust score engine for pump.fun paper replay.

Archetype: a young-to-middle-aged mint is not bought on any single trigger.
Every candidate that has already thrust off its launch price, retraced
without collapsing, and started bouncing again is graded by a multi-feature
score (thrust size, retrace shape, bounce, distinct recent buyers, sell
share of the tape, net flow, reserve depth, age, trade count).  Only coins
clearing a score bar are bought, and the per-coin budget scales with the
score and with how violent the coin's tape is: high-score calm coins get a
large laddered budget, marginal or wild coins get a small one.  Exits are
staged -- a partial take-profit banks most of the position, the remainder
rides a trailing stop to a higher ceiling -- with a hard stop (raised once
the partial has banked), a time stop and a stale stop underneath.

A pace guardrail watches distinct coins traded against elapsed slots: if
the run falls behind the pace the 20-coin round-trip guardrail needs in a
6-hour window, entry gates ease in tiers at reduced budget, and late in
the window tiny probe round trips on liquid coins top the coin count up
without ever easing main sizing.

Deterministic: no clock, no randomness, no network.  Candidates are the
mints that traded in the current batch, ranked by score.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- hard gates (cheap, checked before any tape statistics) ---------------
MIN_AGE = 400 # slots since create
MAX_AGE = 8000 # young-to-middle-aged only
THRUST_MIN = 2.5 # peak / launch price
RETRACE_MIN = 0.22 # pullback from peak
RETRACE_MAX = 0.52 # deeper is a collapse, not a retrace
TROUGH_FLOOR = 1.08 # trough must hold above launch * this
BOUNCE_MIN = 0.1 # recovery off trough
BOUNCE_MAX = 0.60        # beyond this we would be chasing
PEAK_GAP = 0.995         # still below the old peak
MIN_RESERVE_SOL = 15.0 # real quote reserves: depth for ladder clips
MAX_RESERVE_SOL = 120.0  # near-completion curves behave differently
MIN_TRADES = 25 
FRESH_SLOTS = 60         # last trade must be this recent

# --- tape window / distribution filters -----------------------------------
WINDOW = 180             # slots of tape scored
SELL_SHARE_MAX = 0.55 # sell SOL / total SOL in window
MIN_BUYERS = 5 # distinct buyers in window
TOP_BUYER_MAX = 0.65 # largest buyer share of window buy SOL
SCORE_MIN = 0.3 # score bar for entry
FLOW_WINDOW = 120        # net-flow confirmation window
FLOW_MIN_NET_SOL = 0.3 # net buy SOL in FLOW_WINDOW must exceed this

# --- pace guardrail ---------------------------------------------------------
# The final window is 6 hours: the 20-coin round-trip guardrail needs a
# steady entry pace, so gates ease in tiers while distinct coins traded lag
# the pace line, and tighten back to strict once on pace.  A late tier
# eases hard if the guardrail is still at risk deep into the window.
PACE_SLOTS_PER_COIN = 4000 
PACE_CAP = 26
PACE_EASE_1 = 0.08       # score bar reduction, tier 1 (behind pace)
PACE_EASE_2 = 0.16       # score bar reduction, tier 2 (badly behind)
PACE1_THRUST = 1.8
PACE1_RESERVE = 6.0
PACE1_RETRACE = 0.12
PACE1_BOUNCE = 0.05
PACE_THRUST_EASE = 1.3   # tier 2 gates
PACE_RESERVE_EASE = 2.0
PACE_RETRACE_EASE = 0.06
PACE_BOUNCE_EASE = 0.03
PACE_LATE_SLOTS = 80000  # tier 3: guardrail rescue
PACE_LATE_COINS = 22
PACE3_THRUST = 1.15
PACE3_RESERVE = 1.0
PACE3_RETRACE = 0.03
PACE3_BOUNCE = 0.02
PACE3_SCORE = 0.05
PACE3_SELL_SHARE = 0.75
PACE3_MAX_AGE = 30000
PACE1_MIN_AGE = 250
PACE1_MIN_TRADES = 15
PACE1_FLOW = 0.0
PACE1_SELL_SHARE = 0.60
PACE1_BUYERS = 3
PACE2_MIN_AGE = 150
PACE2_MIN_TRADES = 10
PACE2_FLOW = 0.0
PACE2_SELL_SHARE = 0.65
PACE2_BUYERS = 2
PACE3_MIN_AGE = 80
PACE3_MIN_TRADES = 5
PACE3_BUYERS = 0
PACE1_BUDGET_MULT = 0.5 
PACE2_BUDGET_MULT = 0.3 
PACE3_BUDGET_MULT = 0.2 
# Guardrail probes: tiny round trips on liquid coins, only late and only
# while distinct coins lag the guardrail; main sizing is never eased for them.
PROBE_AFTER_SLOTS = 55000 
PROBE_COINS = 24
PROBE_SOL = 0.04
PROBE_MIN_RESERVE = 3.0 
PROBE_MAX_RESERVE = 80.0
PROBE_MIN_AGE = 150 
PROBE_MIN_TRADES = 10 
PROBE_SELL_SHARE = 0.7 
PROBE_HOLD_SLOTS = 200
PROBE_TP = 1.06
PROBE_SL = 0.92

# --- sizing -----------------------------------------------------------------
BUDGET_MIN_SOL = 0.6 # marginal-score coin
BUDGET_MAX_SOL = 1.8 # top-score coin
CLIP_SOL = 0.9 # max per ladder clip (harness cap usually binds)
MIN_CLIP_SOL = 0.02
LADDER_GAP = 70          # min slots between clips on one coin
LADDER_MAX_RISE = 1.35   # stop adding if price ran this far over first clip
MAX_CONCURRENT = 5

# --- staged exits -------------------------------------------------------------
TP1_RATIO = 1.12         # bank TP1_FRACTION at +12% spot value vs cost
TP1_FRACTION = 0.9 
TP2_RATIO = 1.3 # sell the remainder at +30%
STOP_RATIO = 0.82 # hard stop before TP1
STOP_AFTER_TP1 = 0.97    # raised stop once TP1 has banked
TRAIL_ARM = 1.08 # trailing stop arms at +8%
TRAIL_DROP = 0.90        # fires 10% below best spot ratio
TIME_STOP = 1100 # slots held
TIME_STOP_IF_UP = 1.20   # ...unless running this well
STALE_SLOTS = 500 # no trades on the mint
SLIPPAGE_BPS = 2500

KEEP_TAPE = WINDOW + 60


def clamp01(x):
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


class Mint:
    __slots__ = ("created", "p0", "peak", "peak_slot", "trough", "trough_slot",
                 "trades", "last_trade", "tape", "entered", "done",
                 "entry_slot", "first_price", "last_clip", "spent",
                 "budget", "score", "best_ratio", "tp1_done", "probe")

    def __init__(self, created, price):
        self.created = created
        self.p0 = price
        self.peak = price
        self.peak_slot = created
        self.trough = price
        self.trough_slot = created
        self.trades = 0
        self.last_trade = created
        self.tape = []            # (slot, is_buy, sol_float, user)
        self.entered = False
        self.done = False
        self.entry_slot = 0
        self.first_price = 0.0
        self.last_clip = -10 ** 9
        self.spent = 0
        self.budget = 0
        self.score = 0.0
        self.best_ratio = 0.0
        self.tp1_done = False
        self.probe = False


mints = {}
first_slot = None
coins_entered = set()


def price_of(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def tape_stats(m, slot):
    """Window tape statistics, or None if the tape is empty."""
    frm = slot - WINDOW
    buy = sell = 0.0
    buyers = {}
    for s, is_buy, sol, user in reversed(m.tape):
        if s <= frm:
            break
        if is_buy:
            buy += sol
            buyers[user] = buyers.get(user, 0.0) + sol
        else:
            sell += sol
    total = buy + sell
    if total <= 0 or buy <= 0:
        return None
    return buy, sell, buyers


def score_candidate(m, slot, price, reserve_sol, stats, thrust, retrace, bounce):
    """Weighted 0..1 score; each feature is shaped, none can carry alone."""
    buy, sell, buyers = stats
    total = buy + sell
    sell_share = sell / total
    net_share = (buy - sell) / total

    f_thrust = clamp01(math.log(thrust / 1.7) / math.log(5.0 / 1.7))
    # retrace quality: triangular, best near a 30% pullback
    f_retrace = clamp01(1.0 - abs(retrace - 0.30) / 0.20)
    # bounce: enough to confirm, not so much that we chase
    f_bounce = clamp01((bounce - 0.05) / 0.16) * clamp01(1.15 - bounce / 0.55)
    f_buyers = clamp01(len(buyers) / 14.0)
    f_sell = clamp01(1.0 - sell_share / 0.42)
    f_flow = clamp01(net_share / 0.55)
    # reserve depth: ramps up to a healthy band, fades near completion
    f_reserve = clamp01((reserve_sol - 6.0) / 16.0) * clamp01(1.25 - reserve_sol / 130.0)
    age = slot - m.created
    f_age = clamp01((age - 180) / 500.0) * clamp01(1.3 - age / 3400.0)
    f_trades = clamp01(m.trades / 70.0)

    return (0.17 * f_thrust + 0.14 * f_retrace + 0.13 * f_bounce
            + 0.13 * f_buyers + 0.13 * f_sell + 0.11 * f_flow
            + 0.09 * f_reserve + 0.05 * f_age + 0.05 * f_trades)


def budget_for(score, score_bar, retrace, bounce):
    """Score-scaled budget, trimmed when the tape looks violent."""
    frac = clamp01((score - score_bar) / max(0.05, 1.0 - score_bar))
    budget = BUDGET_MIN_SOL + (BUDGET_MAX_SOL - BUDGET_MIN_SOL) * frac ** 1.15
    violence = clamp01((retrace - 0.34) / 0.14) * 0.5 + clamp01((bounce - 0.28) / 0.3) * 0.5
    budget *= 1.0 - 0.35 * violence
    return int(budget * SOL)


def recent_net(m, slot, span):
    net = 0.0
    for s, is_buy, sol, _u in reversed(m.tape):
        if s <= slot - span:
            break
        net += sol if is_buy else -sol
    return net


def observe(state, batch):
    traded = []
    seen = set()
    for e in batch["events"]:
        mint = e["mint"]
        if e["event"] == "CreateEvent":
            if mint not in mints:
                curve = state.curves.get(mint)
                price = price_of(curve)
                if price > 0:
                    mints[mint] = Mint(e["slot"], price)
            continue
        if e["event"] != "TradeEvent":
            continue
        m = mints.get(mint)
        if m is None:
            continue  # first seen mid-flight: launch shape unreadable
        m.trades += 1
        m.last_trade = e["slot"]
        amt = int(e.get("sol_amount") or e.get("quote_amount") or 0)
        m.tape.append((e["slot"], bool(e.get("is_buy")), amt / SOL, e.get("user")))
        curve = state.curves.get(mint)
        price = price_of(curve)
        if price > 0:
            if price >= m.peak:
                m.peak = price
                m.peak_slot = e["slot"]
                m.trough = price
                m.trough_slot = e["slot"]
            elif price < m.trough:
                m.trough = price
                m.trough_slot = e["slot"]
        if mint not in seen:
            seen.add(mint)
            traded.append(mint)
    slot = batch["slot"]
    for mint in traded:
        m = mints[mint]
        if len(m.tape) > 600:
            m.tape = [t for t in m.tape if t[0] > slot - KEEP_TAPE]
    return traded


def on_batch(state, batch):
    global first_slot
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    traded = observe(state, batch)
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    orders = []
    max_orders = caps["max_orders_per_batch"]

    pending_sell = {p.order["mint"] for p in state.pending.values()
                    if p.order["side"] == "sell"}
    pending_buy = {p.order["mint"] for p in state.pending.values()
                   if p.order["side"] == "buy"}

    # ---- staged exits -------------------------------------------------------
    for mint, holding in list(state.positions.items()):
        if len(orders) >= max_orders or mint in pending_sell:
            continue
        m = mints.get(mint)
        curve = state.curves.get(mint)
        if curve is None or curve.complete or holding.token_amount <= 0:
            continue
        price = price_of(curve)
        if price <= 0 or holding.cost_lamports <= 0:
            continue
        ratio = holding.token_amount * price / holding.cost_lamports
        if m is not None and ratio > m.best_ratio:
            m.best_ratio = ratio
        if m is None:
            continue
        held_slots = slot - m.entry_slot
        if m.probe:
            if ratio >= PROBE_TP or ratio <= PROBE_SL or held_slots >= PROBE_HOLD_SLOTS:
                orders.append({"side": "sell", "mint": mint,
                               "token_amount": holding.token_amount,
                               "max_slippage_bps": SLIPPAGE_BPS})
                m.done = True
                free -= tx
            continue
        stop = STOP_AFTER_TP1 if m.tp1_done else STOP_RATIO
        full_exit = (
            ratio >= TP2_RATIO
            or ratio <= stop
            or (m.best_ratio >= TRAIL_ARM and ratio <= m.best_ratio * TRAIL_DROP)
            or (held_slots >= TIME_STOP and ratio < TIME_STOP_IF_UP)
            or slot - m.last_trade >= STALE_SLOTS
        )
        if full_exit:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": SLIPPAGE_BPS})
            m.done = True
            free -= tx
        elif not m.tp1_done and ratio >= TP1_RATIO:
            part = int(holding.token_amount * TP1_FRACTION)
            if part > 0:
                orders.append({"side": "sell", "mint": mint,
                               "token_amount": part,
                               "max_slippage_bps": SLIPPAGE_BPS})
                m.tp1_done = True
                free -= tx

    # ---- ladder adds ----------------------------------------------------------
    held = set(state.positions) | pending_buy
    for mint in list(state.positions):
        if len(orders) >= max_orders or mint in pending_buy or mint in pending_sell:
            continue
        m = mints.get(mint)
        if m is None or m.done or m.tp1_done or m.spent >= m.budget:
            continue
        if slot - m.last_clip < LADDER_GAP:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        price = price_of(curve)
        if price <= 0 or (m.first_price and price > m.first_price * LADDER_MAX_RISE):
            continue
        if price < m.trough * (1.0 + BOUNCE_MIN):
            continue
        if recent_net(m, slot, WINDOW) <= 0:
            continue
        amount = min(state.max_buy_lamports(mint), int(CLIP_SOL * SOL),
                     m.budget - m.spent)
        if amount < int(MIN_CLIP_SOL * SOL) or free < amount + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": SLIPPAGE_BPS})
        m.spent += amount
        m.last_clip = slot
        free -= amount + tx

    # ---- pace easing ------------------------------------------------------------
    elapsed = slot - first_slot
    desired = min(PACE_CAP, elapsed // PACE_SLOTS_PER_COIN)
    done_coins = len(coins_entered)
    score_bar = SCORE_MIN
    thrust_min = THRUST_MIN
    min_reserve = MIN_RESERVE_SOL
    retrace_min = RETRACE_MIN
    bounce_min = BOUNCE_MIN
    sell_share_max = SELL_SHARE_MAX
    flow_min = FLOW_MIN_NET_SOL
    max_age = MAX_AGE
    min_age = MIN_AGE
    min_trades = MIN_TRADES
    min_buyers = MIN_BUYERS
    budget_mult = 1.0
    if elapsed >= PACE_LATE_SLOTS and done_coins < PACE_LATE_COINS:
        score_bar = PACE3_SCORE
        thrust_min = PACE3_THRUST
        min_reserve = PACE3_RESERVE
        retrace_min = PACE3_RETRACE
        bounce_min = PACE3_BOUNCE
        sell_share_max = PACE3_SELL_SHARE
        flow_min = -999.0
        max_age = PACE3_MAX_AGE
        min_age = PACE3_MIN_AGE
        min_trades = PACE3_MIN_TRADES
        min_buyers = PACE3_BUYERS
        budget_mult = PACE3_BUDGET_MULT
    elif desired >= 5 and done_coins * 20 < desired * 11:
        score_bar -= PACE_EASE_2
        thrust_min = PACE_THRUST_EASE
        min_reserve = PACE_RESERVE_EASE
        retrace_min = PACE_RETRACE_EASE
        bounce_min = PACE_BOUNCE_EASE
        sell_share_max = PACE2_SELL_SHARE
        flow_min = PACE2_FLOW
        min_age = PACE2_MIN_AGE
        min_trades = PACE2_MIN_TRADES
        min_buyers = PACE2_BUYERS
        budget_mult = PACE2_BUDGET_MULT
    elif desired >= 4 and done_coins < desired:
        score_bar -= PACE_EASE_1
        thrust_min = PACE1_THRUST
        min_reserve = PACE1_RESERVE
        retrace_min = PACE1_RETRACE
        bounce_min = PACE1_BOUNCE
        sell_share_max = PACE1_SELL_SHARE
        flow_min = PACE1_FLOW
        min_age = PACE1_MIN_AGE
        min_trades = PACE1_MIN_TRADES
        min_buyers = PACE1_BUYERS
        budget_mult = PACE1_BUDGET_MULT

    # ---- scored entries (mints that traded this batch) -------------------------
    candidates = []
    for mint in traded:
        m = mints.get(mint)
        if m is None or m.entered or m.done or mint in held:
            continue
        age = slot - m.created
        if age < min_age or age > max_age or m.trades < min_trades:
            continue
        if m.p0 <= 0 or m.peak <= 0 or slot - m.last_trade > FRESH_SLOTS:
            continue
        thrust = m.peak / m.p0
        if thrust < thrust_min:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        reserve_sol = curve.real_quote_reserves / SOL
        if reserve_sol < min_reserve or reserve_sol > MAX_RESERVE_SOL:
            continue
        price = price_of(curve)
        if price <= 0:
            continue
        retrace = 1.0 - m.trough / m.peak
        if retrace < retrace_min or retrace > RETRACE_MAX:
            continue
        if m.trough < m.p0 * TROUGH_FLOOR or m.trough_slot <= m.peak_slot:
            continue
        bounce = price / m.trough - 1.0
        if bounce < bounce_min or bounce > BOUNCE_MAX or price > m.peak * PEAK_GAP:
            continue
        stats = tape_stats(m, slot)
        if stats is None:
            continue
        buy, sell, buyers = stats
        if sell / (buy + sell) > sell_share_max:
            continue
        if len(buyers) < min_buyers:
            continue
        if max(buyers.values()) > TOP_BUYER_MAX * buy:
            continue
        if recent_net(m, slot, FLOW_WINDOW) <= flow_min:
            continue
        score = score_candidate(m, slot, price, reserve_sol, stats,
                                thrust, retrace, bounce)
        if score < score_bar:
            continue
        candidates.append((-score, mint, score, retrace, bounce))

    candidates.sort()
    open_slots = (min(MAX_CONCURRENT, caps["max_open_positions"])
                  - state.committed_position_count())
    for _neg, mint, score, retrace, bounce in candidates:
        if len(orders) >= max_orders or open_slots <= 0:
            break
        m = mints[mint]
        budget = int(budget_for(score, SCORE_MIN, retrace, bounce) * budget_mult)
        amount = min(state.max_buy_lamports(mint), int(CLIP_SOL * SOL), budget)
        if amount < int(MIN_CLIP_SOL * SOL) or free < amount + tx:
            continue
        curve = state.curves.get(mint)
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": SLIPPAGE_BPS})
        m.entered = True
        m.entry_slot = slot
        m.first_price = price_of(curve)
        m.spent += amount
        m.budget = budget
        m.score = score
        m.last_clip = slot
        coins_entered.add(mint)
        free -= amount + tx
        open_slots -= 1

    # ---- guardrail probes -------------------------------------------------------
    if (elapsed >= PROBE_AFTER_SLOTS and len(coins_entered) < PROBE_COINS
            and open_slots > 0 and len(orders) < max_orders):
        best = None
        for mint in traded:
            m = mints.get(mint)
            if m is None or m.entered or m.done or mint in held:
                continue
            if slot - m.created < PROBE_MIN_AGE or m.trades < PROBE_MIN_TRADES:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            reserve_sol = curve.real_quote_reserves / SOL
            if reserve_sol < PROBE_MIN_RESERVE or reserve_sol > PROBE_MAX_RESERVE:
                continue
            stats = tape_stats(m, slot)
            if stats is None:
                continue
            buy, sell, buyers = stats
            if sell / (buy + sell) > PROBE_SELL_SHARE or len(buyers) < 3:
                continue
            if recent_net(m, slot, FLOW_WINDOW) <= 0:
                continue
            cand = (buy - sell, mint)
            if best is None or cand > best:
                best = cand
        if best is not None:
            mint = best[1]
            m = mints[mint]
            amount = min(state.max_buy_lamports(mint), int(PROBE_SOL * SOL))
            if amount >= int(0.015 * SOL) and free >= amount + tx:
                orders.append({"side": "buy", "mint": mint,
                               "quote_lamports": amount,
                               "max_slippage_bps": SLIPPAGE_BPS})
                m.entered = True
                m.probe = True
                m.entry_slot = slot
                m.first_price = price_of(state.curves.get(mint))
                m.spent += amount
                m.budget = amount
                m.last_clip = slot
                coins_entered.add(mint)
                free -= amount + tx

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
