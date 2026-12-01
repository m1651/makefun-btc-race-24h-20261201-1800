# BTC Race Bot — Donchian Breakout on CBBTC/USDC

[![Competition](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![Rank](https://make.fun/badge/btc-race-24h-20261201-1800/m1651/makefun-btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![Reward](https://make.fun/badge/btc-race-24h-20261201-1800/m1651/makefun-btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)

A trading bot for the [make.fun](https://make.fun/bounty/btc-race-24h-20261201-1800)
"Race a BTC trading bot live for 24 hours" competition. It trades Coinbase
Wrapped BTC (CBBTC) against USDC, one-minute bar by one-minute bar, long
only, starting from $1,000 of paper money. Python 3.13, standard library
only, speaking the `agent-fun/bars-replay/v1` protocol through the vendored
SDK shim in `vendor/makefun_bars.py`.

## Strategy

A Donchian breakout trend system — deliberately simple, so it has few ways
to break on unseen prices:

- **Enter long, all-in**, when the latest close makes a new high over the
  previous 120 closes (a 2-hour breakout). Flat 1-minute bars can never
  trigger it, and a breakout only happens after a real move — normally far
  larger than the ~26 bps a full-size round trip costs in fee, slippage
  and price impact — so the trade starts with the move already paying for
  itself.
- **Exit everything** when the latest close makes a new low over the
  previous 180 closes (a 3-hour breakdown), or sooner on risk control:
  a hard stop-loss 200 bps under the entry fill price, or a trailing stop
  300 bps under the highest close since entry.
- At most one open position, at most one order per reply, max slippage
  200 bps per order. All decisions are integer math on closes — no wall
  clock, no environment, no randomness — so two runs on the same data
  produce byte-identical replies.

## Dev-window result

Replaying the kit's frozen dev window (1,440 one-minute bars) with the
exact fill model — fill at the next bar's open, 4 bps fee, 2 bps slippage,
constant-product price impact against the bar's open depth — the bot
scores about **+$31 USDC net PnL**, **max drawdown about 1.3%**, with
**4 filled orders (2 round trips)**, and is profitable on both halves of
the window separately. See `main.py` for the full description.
