#!/usr/bin/env python3
"""BTC Ledger bot: trade ETH, SOL and RAY against BTC on 15-minute candles.

Strategy (see STRATEGY.md): slow momentum leadership with a market-regime
filter and an equity drawdown guard.

- Track each asset's momentum: its close now over its close 32 candles ago.
- When flat, buy the strongest asset with 80% of total holdings, but only
  when its momentum is above +1% and the median momentum of the three
  assets is positive (the three ratios move together; a lone rally in a
  falling market is usually a trap).
- Hold while the leader's momentum stays positive. Sell everything when
  its momentum turns negative, or when another asset's momentum beats it
  by more than 3 points. No exit (except the guard) in the first 12 steps
  after entry, and at least 12 steps between orders.
- Guard: if total holdings fall more than 4% below their running peak,
  sell everything and stay in BTC for 48 steps.

The bot keeps its own ledger that mirrors the market's rules exactly
(integer pBTC arithmetic, 0.3% fee, fills at the next candle's open), so
its picture of balances, positions and pending orders matches the
replay's. At most one order is ever in flight. A buy never asks for 100%
of holdings: a position's dust can make total holdings exceed the BTC
balance by a hair, which would get a 100% buy rejected.

Protocol: one JSON candle line in on stdin, one JSON decision line out
on stdout, per candle, until EOF. Any internal error answers "hold":
a malformed answer counts as a hold, but a crash would fail the run.
"""

import json
import sys

ASSETS = ("ETH", "SOL", "RAY")
START_PBTC = 10 ** 12
QTY_PER_UNIT = 10 ** 12
FEE_NUM = 9970  # 0.3% fee: keep 9970 / 10000
FEE_DEN = 10000

LOOKBACK = 32        # momentum lookback, in candles of the asset (8 hours)
ENTER_TH = 0.01      # leader momentum must exceed +1% to enter
EXIT_TH = 0.0        # exit when the held asset's momentum goes negative
REGIME_TH = 0.0      # median momentum of the three assets must exceed this
POSITION_PCT = 80    # buy this percent of total holdings
SWITCH_MARGIN = 0.03 # another asset must lead by this much to force a switch
MIN_HOLD = 12        # steps after entry before a normal exit (3 hours)
COOLDOWN = 12        # steps between any two orders (3 hours)
# Revision: both brakes were 16/8 steps. A sweep over the practice window
# and three stress windows (reversed, -16% drift, +16% drift) showed the
# 16-step lock-in overstayed turned positions while the 8-step cooldown
# still allowed quick re-entry; a uniform 12 steps scored better on the
# practice window (1.02048 -> 1.03597) and the rising-drift window, was
# unchanged on the falling-drift window, and any MIN_HOLD in 8..12 gives
# identical results at this cooldown, so the value sits on a plateau.
# See STRATEGY.md, "Revision".
DD_GUARD = 0.04      # sell all when equity is 4% under its peak
GUARD_COOL = 48      # steps to stay in BTC after a guard exit (12 hours)
DUST = 0.01          # positions under 1% of equity count as flat


def value(qty, price):
    return qty * price // QTY_PER_UNIT


def after_fee(x):
    return x * FEE_NUM // FEE_DEN


class Ledger:
    """The bot's own copy of the market's bookkeeping.

    Orders settle when the traded asset's next candle line arrives: if it
    is the very next step, the order filled at that candle's open; if the
    asset skipped a step, the order was rejected and is dropped.
    """

    def __init__(self):
        self.btc = START_PBTC
        self.qty = {}
        self.latest = {}
        self.pending = None  # (asset, side, amount, decided_step)

    def equity(self):
        e = self.btc
        for asset, q in self.qty.items():
            if q > 0 and asset in self.latest:
                e += value(q, self.latest[asset])
        return e

    def settle(self, step, asset, open_price):
        if self.pending is None:
            return
        p_asset, side, amount, decided = self.pending
        if p_asset != asset:
            return
        self.pending = None
        if step != decided + 1:
            return  # no candle at the next step: the order was rejected
        if side == "buy":
            q = after_fee(amount) * QTY_PER_UNIT // open_price
            if q > 0:
                self.btc -= amount
                self.qty[asset] = self.qty.get(asset, 0) + q
        else:
            self.btc += after_fee(value(amount, open_price))
            self.qty[asset] = self.qty.get(asset, 0) - amount

    def place(self, step, asset, action, pct, close):
        """Record an order the way the market accepts it; True if placed."""
        want = self.equity() * pct // 100
        if action == "buy":
            if want > self.btc:
                return False
            self.pending = (asset, "buy", want, step)
            return True
        left = self.qty.get(asset, 0)
        if left <= 0:
            return False
        q = want * QTY_PER_UNIT // close
        if q == 0:
            return False
        self.pending = (asset, "sell", min(q, left), step)
        return True


class Bot:
    def __init__(self):
        self.ledger = Ledger()
        self.hist = {}          # asset -> list of closes, one per candle seen
        self.step = -1          # index of the current step (distinct t values)
        self.last_t = None
        self.last_trade = -10 ** 9
        self.entry_step = None
        self.peak_eq = START_PBTC
        self.cool_until = -1

    def momentum(self, asset):
        h = self.hist.get(asset, [])
        if len(h) <= LOOKBACK:
            return None
        return h[-1] / h[-1 - LOOKBACK] - 1.0

    def held_asset(self, equity):
        for asset, q in self.ledger.qty.items():
            if q > 0 and value(q, self.ledger.latest[asset]) > equity * DUST:
                return asset
        return None

    def decide(self, asset, t, open_price, close):
        if t != self.last_t:
            self.step += 1
            self.last_t = t
        k = self.step
        self.ledger.settle(k, asset, open_price)
        self.ledger.latest[asset] = close
        self.hist.setdefault(asset, []).append(close)

        equity = self.ledger.equity()
        if equity > self.peak_eq:
            self.peak_eq = equity

        # One order in flight at a time; wait until it settles.
        if self.ledger.pending is not None:
            return {"action": "hold"}

        moms = {a: self.momentum(a) for a in ASSETS}
        if any(m is None for m in moms.values()):
            return {"action": "hold"}

        held = self.held_asset(equity)

        # Drawdown guard: dump the position, sit out the cooldown.
        if equity < self.peak_eq * (1.0 - DD_GUARD):
            if held == asset and k > self.cool_until:
                if self.ledger.place(k, asset, "sell", 100, close):
                    self.last_trade = k
                    self.entry_step = None
                    self.cool_until = k + GUARD_COOL
                    return {"action": "sell", "pct": 100}
            return {"action": "hold"}

        if k < self.cool_until or k - self.last_trade < COOLDOWN:
            return {"action": "hold"}

        if held is not None:
            if asset != held:
                return {"action": "hold"}
            if self.entry_step is not None and k - self.entry_step < MIN_HOLD:
                return {"action": "hold"}
            best = max(ASSETS, key=lambda a: moms[a])
            if moms[asset] < EXIT_TH or (
                best != asset and moms[best] > moms[asset] + SWITCH_MARGIN
            ):
                if self.ledger.place(k, asset, "sell", 100, close):
                    self.last_trade = k
                    self.entry_step = None
                    return {"action": "sell", "pct": 100}
            return {"action": "hold"}

        # Flat: enter the leader if it is strong and the market agrees.
        best = max(ASSETS, key=lambda a: moms[a])
        if asset == best and moms[asset] > ENTER_TH:
            median = sorted(moms.values())[1]
            if median > REGIME_TH:
                if self.ledger.place(k, asset, "buy", POSITION_PCT, close):
                    self.last_trade = k
                    self.entry_step = k
                    return {"action": "buy", "pct": POSITION_PCT}
        return {"action": "hold"}


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        try:
            d = json.loads(line)
            decision = bot.decide(
                d["asset"], d["t"], int(d["open"]), int(d["close"])
            )
        except Exception:
            decision = {"action": "hold"}
        out.write(json.dumps(decision) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
