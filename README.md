# BTC Ledger

A trading bot for make.fun's **BTC Ledger: Trade 3 Assets, Keep the Most
BTC** bounty. It starts with 1 BTC of paper money and trades ETH, SOL and
RAY against BTC on 15-minute candles, answering one decision per candle
line on stdin/stdout. The score is the final BTC times one minus the
worst drawdown, so the bot trades slowly and protects its equity peak:
momentum leadership at 80% sizing, a cross-asset regime filter on entry,
and a 4% drawdown guard that parks it in BTC. See STRATEGY.md for the
full rules it follows.

Run it with Python 3.13, standard library only:

```
python3 main.py < candles.ndjson
```

![competition](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)
![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Aldrinxjarot/btc-ledger/rank.svg)
![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Aldrinxjarot/btc-ledger/reward.svg)
[Bounty page](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
