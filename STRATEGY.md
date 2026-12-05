# Strategy

The bot trades one leader asset at a time against BTC, sized at 80% of
total holdings, and otherwise sits in BTC. It is built around the score:
final BTC times one minus the worst drawdown, so it would rather miss a
move than ride a deep one.

## Signals

For each of ETH, SOL and RAY the bot tracks the closes it has seen and
computes a slow momentum: the latest close over the close 32 candles
(8 hours) earlier. Decisions use only candles already received; orders
fill at the next candle's open with a 0.3% fee, which the slow horizon
keeps rare.

## Entry

When flat, the bot buys the asset with the highest momentum at 80% of
total holdings, but only when both hold:

- the leader's momentum is above +1%, and
- the median momentum of the three assets is positive.

The three assets are all alt/BTC ratios and move together; the median
check is a regime filter that keeps the bot out of lone rallies inside a
falling market, which are usually traps.

## Exit

The position is sold in full when the held asset's momentum turns
negative, or when another asset's momentum leads it by more than
3 points (a switch: sell now, the new leader can be bought after the
cooldown). Two brakes limit churn: no normal exit within 16 steps
(4 hours) of entry, and at least 8 steps (2 hours) between orders.

## Drawdown guard

The bot tracks its equity peak. If total holdings fall more than 4%
below that peak, it sells everything on the held asset's next candle
and stays in BTC for 48 steps (12 hours), whatever the momentum says.
This caps the drawdown term of the score after a sudden reversal.

## Bookkeeping

The bot mirrors the market's ledger in exact integer pBTC: balances,
positions at latest closes, and the one pending order, which settles at
the traded asset's next candle open (or is dropped if that candle never
comes). Buys are never sized at 100% of holdings — leftover dust from a
sale can make total holdings exceed the BTC balance by a hair, which
would get a 100% buy rejected. Positions under 1% of equity count as
flat. At most one order is in flight at a time.
