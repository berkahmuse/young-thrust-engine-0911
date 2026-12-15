"""Second-wind reclaim engine for the pump.fun 6h paper sprint.

Idea, in one paragraph: most fresh pump.fun coins die, a few thrust hard,
retrace, and then either bleed out or reclaim. This bot only buys the
reclaim. A coin must first prove demand (a large thrust off its launch
price into a curve with real SOL depth), then pull back far enough to
shake out late buyers without collapsing, then turn back up: price
bouncing off the post-peak trough, the fast tape EMA back above the slow
one, and a recent trade window that is net-buying across many distinct
wallets with no single wallet dominating. Entries are laddered in clips
under the harness per-order cap while flow stays positive, sized by a
score that mixes thrust, net flow, buyer breadth and curve depth.

Exits bank in stages instead of one take-profit: part at +9% spot value
versus cost, more at +22%, and the remainder rides a trailing stop
toward a hard ceiling. A hard stop, a stale-position stop, a flow stop
(sell-dominated tape while underwater) and a maximum holding time sit
underneath, so capital recycles into fresh setups inside a 6-hour final
window instead of sitting in dead coins.

Guardrail pacing: the final window needs round trips on at least 20
distinct coins. The bot tracks distinct coins entered against elapsed
slots; if it falls behind the pace that guardrail needs, entry gates
ease in two tiers at reduced size (never full size), and late in the
window small probe round trips on liquid net-buying coins top the count
up. Easing is capped so a long development window does not turn the bot
into a sprayer.

Deterministic: no clock, no randomness, no network, no environment.
All iteration that can affect orders is over sorted or insertion-ordered
structures with explicit tie-breaks.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402  (after the sys.path line: -P leaves the script dir off sys.path)

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- tape / signal windows (slots) -------------------------------------
TAPE_WINDOW = 180          # recent-flow window for entry and flow exits
EMA_FAST_ALPHA = 0.18       # per-trade EMA weights
EMA_SLOW_ALPHA = 0.05

# --- main entry gates ---------------------------------------------------
MIN_AGE = 350               # slots since create (or first sight)
MAX_AGE = 9000
MIN_RESERVE_SOL = 18.0      # real SOL reserves: depth before we touch it
MIN_THRUST = 2.6            # peak price / launch price
MIN_RETRACE = 0.18          # pullback from peak, fraction
MAX_RETRACE = 0.50
MIN_BOUNCE = 0.10           # rise off the post-peak trough, fraction
MIN_NET_FLOW_SOL = 0.35     # net buy SOL inside the tape window
MAX_SELL_SHARE = 0.55       # sell SOL / total SOL inside the tape window
MIN_BUYERS = 5              # distinct buyer wallets in the tape window
MAX_BUYER_SHARE = 0.60      # largest single buyer / total buy SOL
MIN_TRADES = 25

# --- sizing / ladder ----------------------------------------------------
BASE_BUDGET_SOL = 0.55
SCORE_BUDGET_SOL = 1.35     # added on top, scaled by the entry score
MAX_BUDGET_RESERVE_FRAC = 0.12
MAX_BUDGET_CASH_FRAC = 0.35
MAX_CLIPS = 6
LADDER_SLOTS = 1200         # stop adding this long after the first clip
LADDER_MAX_RUNUP = 1.18     # stop adding if price ran this far past clip 1
MIN_CLIP_SOL = 0.03

# --- exits --------------------------------------------------------------
VALUE_HAIRCUT = 0.97        # spot value overstates sell proceeds; haircut it
STAGE1_RATIO = 1.09         # bank part here ...
STAGE1_FRACTION = 0.45
STAGE2_RATIO = 1.22         # ... more here ...
STAGE2_FRACTION = 0.60      # of what remains
CEILING_RATIO = 1.45        # ... and everything at the ceiling
TRAIL_ARM_RATIO = 1.15      # trailing stop arms once peak value is here
TRAIL_GIVEBACK = 0.12       # sell the remainder this far below peak value
HARD_STOP_RATIO = 0.92
POST_STAGE_STOP_RATIO = 0.98
STALE_SLOTS = 1800          # exit if still below +3% after this long
STALE_RATIO = 1.03
MAX_HOLD_SLOTS = 9000
FLOW_EXIT_SELL_SHARE = 0.72
FLOW_EXIT_MAX_RATIO = 1.02
FLOW_EXIT_MIN_AGE = 800

# --- guardrail pacing ---------------------------------------------------
PACE_SLOTS_PER_COIN = 4500  # 20 distinct coins inside ~72k slots
PACE_TARGET_CAP = 36        # never demand more than this (long dev window)
PACE_WARMUP_SLOTS = 9000    # no easing at the very start
PROBE_AFTER_SLOTS = 85000   # late-window guardrail probes
PROBE_BUDGET_SOL = 0.05
PROBE_TP_RATIO = 1.06
PROBE_STOP_RATIO = 0.92
PROBE_MAX_HOLD = 2500

BUY_SLIPPAGE_BPS = 1200
SELL_SLIPPAGE_BPS = 1500


class Coin:
    """Per-mint tape state the strategy keeps for itself."""

    __slots__ = (
        "mint", "created_slot", "launch_price", "peak_price", "trough_price",
        "ema_fast", "ema_slow", "trades", "last_slot", "tape", "entered",
        "complete",
    )

    def __init__(self, mint, slot, price):
        self.mint = mint
        self.created_slot = slot
        self.launch_price = price
        self.peak_price = price
        self.trough_price = price
        self.ema_fast = price
        self.ema_slow = price
        self.trades = 0
        self.last_slot = slot
        self.tape = deque()   # (slot, is_buy, sol_lamports, user)
        self.entered = False  # one entry per coin, ever: distinct-count honest
        self.complete = False


class Position:
    """Bookkeeping for one open (or laddering) position."""

    __slots__ = (
        "mint", "budget_lamports", "spent_lamports", "clips", "first_slot",
        "first_price", "stage", "peak_ratio", "probe",
    )

    def __init__(self, mint, budget_lamports, slot, price, probe):
        self.mint = mint
        self.budget_lamports = budget_lamports
        self.spent_lamports = 0
        self.clips = 0
        self.first_slot = slot
        self.first_price = price
        self.stage = 0        # 0 = full, 1 = banked stage 1, 2 = banked stage 2
        self.peak_ratio = 1.0
        self.probe = probe


coins = {}        # mint -> Coin, insertion ordered
positions = {}    # mint -> Position (ours; the account is the truth for tokens)
first_slot = None
distinct_entered = 0


def price_of(curve):
    if curve is None or curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def observe(state, batch):
    """Fold this batch's events into per-coin tape state.

    Returns the set of mints that traded in this batch (fresh signals).
    The vendored shim has already updated curve reserves before we run.
    """
    traded = set()
    for e in batch["events"]:
        mint = e["mint"]
        curve = state.curves.get(mint)
        price = price_of(curve)
        coin = coins.get(mint)
        if coin is None:
            if price <= 0:
                continue
            coin = Coin(mint, e["slot"], price)
            coins[mint] = coin
        if e["event"] == "CreateEvent":
            coin.created_slot = e["slot"]
            if price > 0:
                coin.launch_price = price
                coin.peak_price = price
                coin.trough_price = price
                coin.ema_fast = price
                coin.ema_slow = price
            continue
        if e["event"] == "CompleteEvent":
            coin.complete = True
            continue
        # TradeEvent
        traded.add(mint)
        coin.trades += 1
        coin.last_slot = e["slot"]
        if price > 0:
            if price >= coin.peak_price:
                coin.peak_price = price
                coin.trough_price = price
            elif price < coin.trough_price:
                coin.trough_price = price
            coin.ema_fast += EMA_FAST_ALPHA * (price - coin.ema_fast)
            coin.ema_slow += EMA_SLOW_ALPHA * (price - coin.ema_slow)
        sol = int(e.get("quote_amount") or e.get("sol_amount") or 0)
        coin.tape.append((e["slot"], bool(e["is_buy"]), sol, e["user"]))
        cutoff = e["slot"] - TAPE_WINDOW
        while coin.tape and coin.tape[0][0] < cutoff:
            coin.tape.popleft()
    return traded


def tape_stats(coin, slot, window=TAPE_WINDOW):
    """Net flow, sell share, buyer breadth and concentration, recent tape."""
    cutoff = slot - window
    buy_sol = 0
    sell_sol = 0
    buyers = {}
    for t_slot, is_buy, sol, user in coin.tape:
        if t_slot < cutoff:
            continue
        if is_buy:
            buy_sol += sol
            buyers[user] = buyers.get(user, 0) + sol
        else:
            sell_sol += sol
    total = buy_sol + sell_sol
    sell_share = (sell_sol / total) if total > 0 else 1.0
    top_buyer_share = (max(buyers.values()) / buy_sol) if buy_sol > 0 else 1.0
    return {
        "net_sol": (buy_sol - sell_sol) / SOL,
        "sell_share": sell_share,
        "buyers": len(buyers),
        "top_buyer_share": top_buyer_share,
    }


def pace_tier(slot):
    """0 = on pace (strict gates), 1/2 = behind (eased gates, smaller size)."""
    if first_slot is None:
        return 0
    elapsed = slot - first_slot
    if elapsed < PACE_WARMUP_SLOTS:
        return 0
    target = min(PACE_TARGET_CAP, elapsed // PACE_SLOTS_PER_COIN)
    deficit = target - distinct_entered
    if deficit >= 6:
        return 2
    if deficit >= 3:
        return 1
    return 0


def entry_signal(state, coin, slot, tier):
    """Return (score, budget_lamports) if the coin is a buy now, else None."""
    curve = state.curves.get(coin.mint)
    if curve is None or curve.complete or coin.complete or coin.entered:
        return None
    price = price_of(curve)
    if price <= 0 or coin.launch_price <= 0 or coin.peak_price <= 0:
        return None
    age = slot - coin.created_slot
    reserve_sol = curve.real_quote_reserves / SOL
    thrust = coin.peak_price / coin.launch_price
    retrace = 1.0 - price / coin.peak_price
    bounce = (price / coin.trough_price - 1.0) if coin.trough_price > 0 else 0.0

    if tier == 0:
        gates = dict(min_age=MIN_AGE, max_age=MAX_AGE, reserve=MIN_RESERVE_SOL,
                     thrust=MIN_THRUST, min_retrace=MIN_RETRACE,
                     max_retrace=MAX_RETRACE, bounce=MIN_BOUNCE,
                     net=MIN_NET_FLOW_SOL, sell=MAX_SELL_SHARE,
                     buyers=MIN_BUYERS, size_mult=1.0)
    elif tier == 1:
        gates = dict(min_age=300, max_age=11000, reserve=9.0, thrust=2.2,
                     min_retrace=0.12, max_retrace=0.55, bounce=0.08,
                     net=0.10, sell=0.58, buyers=5, size_mult=0.55)
    else:
        gates = dict(min_age=250, max_age=14000, reserve=6.0, thrust=1.8,
                     min_retrace=0.08, max_retrace=0.60, bounce=0.06,
                     net=0.0, sell=0.62, buyers=4, size_mult=0.35)

    if not (gates["min_age"] <= age <= gates["max_age"]):
        return None
    if reserve_sol < gates["reserve"] or thrust < gates["thrust"]:
        return None
    if not (gates["min_retrace"] <= retrace <= gates["max_retrace"]):
        return None
    if bounce < gates["bounce"] or coin.trades < MIN_TRADES:
        return None
    if coin.ema_fast <= coin.ema_slow:
        return None
    stats = tape_stats(coin, slot)
    flow = stats
    if flow["net_sol"] <= gates["net"]:
        return None
    if stats["sell_share"] > gates["sell"]:
        return None
    if stats["buyers"] < gates["buyers"]:
        return None
    if stats["top_buyer_share"] > MAX_BUYER_SHARE:
        return None

    score = (
        0.35 * min(thrust, 6.0) / 6.0
        + 0.25 * min(max(flow["net_sol"], 0.0), 2.0) / 2.0
        + 0.20 * min(stats["buyers"], 25) / 25.0
        + 0.20 * min(reserve_sol, 45.0) / 45.0
    )
    budget_sol = (BASE_BUDGET_SOL + SCORE_BUDGET_SOL * score) * gates["size_mult"]
    budget_sol = min(budget_sol, reserve_sol * MAX_BUDGET_RESERVE_FRAC)
    return score, int(budget_sol * SOL)


def probe_signal(state, coin, slot):
    """Late-window guardrail probe: liquid, net-buying, nothing fancy."""
    curve = state.curves.get(coin.mint)
    if curve is None or curve.complete or coin.complete or coin.entered:
        return None
    if slot - coin.created_slot > 20000 or coin.trades < 15:
        return None
    if curve.real_quote_reserves < 8 * SOL:
        return None
    stats = tape_stats(coin, slot)
    if stats["net_sol"] <= 0.2 or stats["sell_share"] > 0.50:
        return None
    if stats["buyers"] < 5:
        return None
    return 0.0, int(PROBE_BUDGET_SOL * SOL)


def pending_sides(state):
    """mint -> set of sides with an order still in flight."""
    sides = {}
    for pending in state.pending.values():
        sides.setdefault(pending.order["mint"], set()).add(pending.order["side"])
    return sides


def exit_orders(state, slot, in_flight):
    """Sell orders for open positions whose exit rule fired this batch."""
    orders = []
    for mint in sorted(positions):
        pos = positions[mint]
        holding = state.positions.get(mint)
        if holding is None or holding.token_amount <= 0:
            continue
        if "sell" in in_flight.get(mint, ()):
            continue
        curve = state.curves.get(mint)
        price = price_of(curve)
        if price <= 0 or holding.cost_lamports <= 0:
            continue
        ratio = holding.token_amount * price * VALUE_HAIRCUT / holding.cost_lamports
        if ratio > pos.peak_ratio:
            pos.peak_ratio = ratio
        held = slot - pos.first_slot
        fraction = None
        if pos.probe:
            if ratio >= PROBE_TP_RATIO or ratio <= PROBE_STOP_RATIO or held >= PROBE_MAX_HOLD:
                fraction = 1.0
        elif ratio >= CEILING_RATIO:
            fraction = 1.0
        elif pos.stage == 0 and ratio >= STAGE1_RATIO:
            fraction = STAGE1_FRACTION
            pos.stage = 1
        elif pos.stage == 1 and ratio >= STAGE2_RATIO:
            fraction = STAGE2_FRACTION
            pos.stage = 2
        elif (pos.peak_ratio >= TRAIL_ARM_RATIO
              and ratio <= pos.peak_ratio * (1.0 - TRAIL_GIVEBACK)):
            fraction = 1.0
        elif pos.stage == 0 and ratio <= HARD_STOP_RATIO:
            fraction = 1.0
        elif pos.stage >= 1 and ratio <= POST_STAGE_STOP_RATIO:
            fraction = 1.0
        elif held >= MAX_HOLD_SLOTS:
            fraction = 1.0
        elif held >= STALE_SLOTS and ratio < STALE_RATIO:
            fraction = 1.0
        elif held >= FLOW_EXIT_MIN_AGE and ratio < FLOW_EXIT_MAX_RATIO:
            coin = coins.get(mint)
            if coin is not None and tape_stats(coin, slot)["sell_share"] > FLOW_EXIT_SELL_SHARE:
                fraction = 1.0
        if fraction is None:
            continue
        tokens = int(holding.token_amount * fraction)
        if tokens <= 0:
            continue
        orders.append({
            "side": "sell",
            "mint": mint,
            "token_amount": tokens,
            "max_slippage_bps": SELL_SLIPPAGE_BPS,
        })
        if fraction >= 1.0:
            pos.budget_lamports = pos.spent_lamports  # stop laddering a closed book
    return orders


def ladder_orders(state, slot, in_flight, free_cash, tx_fee):
    """Next clip for positions still building toward their budget."""
    orders = []
    for mint in sorted(positions):
        pos = positions[mint]
        if pos.spent_lamports >= pos.budget_lamports or pos.clips >= MAX_CLIPS:
            continue
        if slot - pos.first_slot > LADDER_SLOTS:
            continue
        if "sell" in in_flight.get(mint, ()):
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        price = price_of(curve)
        if price <= 0 or price > pos.first_price * LADDER_MAX_RUNUP:
            continue
        coin = coins.get(mint)
        if coin is not None and not pos.probe:
            if tape_stats(coin, slot)["net_sol"] <= 0:
                continue
        cap = state.max_buy_lamports(mint)
        remaining = pos.budget_lamports - pos.spent_lamports
        clip = min(cap, remaining, max(int(MIN_CLIP_SOL * SOL), pos.budget_lamports // 3))
        if clip < int(MIN_CLIP_SOL * SOL):
            continue
        if free_cash < clip + tx_fee:
            continue
        orders.append({
            "side": "buy",
            "mint": mint,
            "quote_lamports": clip,
            "max_slippage_bps": BUY_SLIPPAGE_BPS,
        })
        pos.spent_lamports += clip
        pos.clips += 1
        free_cash -= clip + tx_fee
    return orders, free_cash


def on_batch(state, batch):
    global first_slot, distinct_entered
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    traded = observe(state, batch)

    # Drop bookkeeping for positions the account no longer holds and that
    # have nothing in flight (fully sold, completed, or flattened).
    in_flight = pending_sides(state)
    for mint in list(positions):
        if mint not in state.positions and mint not in in_flight:
            del positions[mint]

    caps = state.hello["caps"]
    max_orders = caps["max_orders_per_batch"]
    tx_fee = state.tx_fee_lamports()
    free_cash = state.free_cash_lamports()

    orders = exit_orders(state, slot, in_flight)
    in_flight = pending_sides(state)
    for order in orders:
        in_flight.setdefault(order["mint"], set()).add("sell")

    ladder, free_cash = ladder_orders(state, slot, in_flight, free_cash, tx_fee)
    orders.extend(ladder)

    # Fresh entries, only on coins that traded this batch (fresh signal),
    # best score first with a mint tie-break for determinism.
    slots_open = caps["max_open_positions"] - state.committed_position_count()
    # Ladder clips above reuse held mints; only brand-new mints eat a slot.
    tier = pace_tier(slot)
    elapsed = slot - first_slot
    candidates = []
    for mint in traded:
        if mint in positions or mint in state.positions:
            continue
        coin = coins.get(mint)
        if coin is None:
            continue
        signal = entry_signal(state, coin, slot, tier)
        probe = False
        if signal is None and elapsed >= PROBE_AFTER_SLOTS and distinct_entered < 20:
            signal = probe_signal(state, coin, slot)
            probe = signal is not None
        if signal is not None:
            score, budget = signal
            candidates.append((-score, mint, budget, probe))
    candidates.sort()

    for _neg_score, mint, budget, probe in candidates:
        if slots_open <= 0 or len(orders) >= max_orders:
            break
        budget = min(budget, int(free_cash * MAX_BUDGET_CASH_FRAC))
        if budget < int(MIN_CLIP_SOL * SOL):
            continue
        coin = coins[mint]
        price = price_of(state.curves.get(mint))
        pos = Position(mint, budget, slot, price, probe)
        positions[mint] = pos
        coin.entered = True
        distinct_entered += 1
        slots_open -= 1
        # First clip goes out in the same reply as the decision.
        cap = state.max_buy_lamports(mint)
        clip = min(cap, budget, max(int(MIN_CLIP_SOL * SOL), budget // 3))
        if clip >= int(MIN_CLIP_SOL * SOL) and free_cash >= clip + tx_fee:
            orders.append({
                "side": "buy",
                "mint": mint,
                "quote_lamports": clip,
                "max_slippage_bps": BUY_SLIPPAGE_BPS,
            })
            pos.spent_lamports += clip
            pos.clips += 1
            free_cash -= clip + tx_fee

    return orders[:max_orders]


if __name__ == "__main__":
    makefun_bot.run(on_batch)
