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
cooldown). Two brakes limit churn: no normal exit within 12 steps
(3 hours) of entry, and at least 12 steps (3 hours) between orders.

## Revision (post-submission tuning pass)

The first version spaced orders by 8 steps and locked a position for
16 steps after entry. A parameter sweep over the practice window plus
three stress windows (the series reversed, and the series drifted
-16% and +16%) showed the two brakes stacked awkwardly: the 16-step
lock-in kept the bot in positions whose momentum had already turned,
while the 8-step cooldown still allowed fairly rapid re-entry. Both
brakes are now a uniform 12 steps (3 hours): orders are spaced wider,
and a normal exit may fire from step 12 after entry instead of being
locked in until step 16. Every minimum-hold value from 8 to 12 gives
identical results at a 12-step cooldown, so this is a plateau, not a
knife-edge fit. Scores (final BTC x (1 - worst drawdown), exact-integer
replica of the kit engine):

| window   | before  | after   | worst DD before -> after |
|----------|---------|---------|--------------------------|
| practice | 1.02048 | 1.03597 | 3.09% -> 2.78%           |
| reversed | 0.92708 | 0.92277 | 4.07% -> 4.29%           |
| down-16% | 0.98730 | 0.98730 | 3.70% -> 3.70%           |
| up+16%   | 1.03180 | 1.08468 | 2.92% -> 2.36%           |

Practice final BTC rises 1.05302 -> 1.06557 on 6 trades instead of 8.
The one cost is the reversed window (-0.0043), accepted for the larger
gains on the practice and rising-drift windows and the unchanged
falling-drift window.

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
