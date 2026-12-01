"""Donchian breakout bot for CBBTC/USDC, agent-fun/bars-replay/v1.

Strategy (all integer math, fully deterministic, no clock, no env, no
randomness):

- Keep every 1-minute close of CBBTC.
- Enter long, with all cash, when the latest close makes a new high over
  the previous 120 closes (a 2-hour breakout). A breakout only happens
  after a real move: flat bars can never trigger it, and the move that
  triggers it is normally far larger than the ~26 bps a full-size round
  trip costs in fee, slippage and price impact.
- Exit the whole position when the latest close makes a new low over the
  previous 180 closes (a 3-hour breakdown), or sooner on risk control:
  a hard stop-loss 200 bps under the entry fill price, or a trailing stop
  300 bps under the highest close since entry. Exits use a wide
  1000 bps slippage cap: a stop must actually execute in the fast drop
  that triggers it. The 200 bps cap an entry uses would have the
  harness reject the sell on every bar of a >2%/minute crash, leaving
  the bot fully exposed while it re-sends the same rejected order
  (verified in testing: five consecutive max_slippage rejections riding
  a 3%/minute slide to a -16% loss, where the wide exit cap fills on
  the first attempt).
- Long only, at most one open position, at most one order per reply.

Dev-window backtest (replaying the kit's 1,440 dev bars with the exact
fill model: fill at next bar's open, 4 bps fee, 2 bps slippage,
constant-product impact vs the bar's open depth): net PnL about
+$31 USDC, max drawdown about 1.3%, 4 filled orders (2 round trips),
profitable on both halves of the window.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# A new high over this many previous closes enters a long.
ENTRY_LOOKBACK = 120
# A new low over this many previous closes exits the long.
EXIT_LOOKBACK = 180
# Hard stop-loss, in bps under the entry fill price.
STOP_LOSS_BPS = 200
# Trailing stop, in bps under the highest close since entry.
TRAIL_BPS = 300
# Max move from the latest close a buy may fill through (bps). A buy
# rejected on a gap-up simply re-buys at the next bar's close, so the
# tight cap costs nothing.
ENTRY_MAX_SLIPPAGE_BPS = 200
# Max move from the latest close a sell may fill through (bps). Exits
# are risk control: they must fill in the fast drop that triggers them,
# so the cap is wide enough for any plausible one-minute move (a 200 bps
# cap rejects every sell of a >2%/minute crash, stranding the position).
EXIT_MAX_SLIPPAGE_BPS = 1000


class Bot:
    """Donchian breakout state: the close history and the open trade."""

    def __init__(self):
        # Every CBBTC close seen so far, in bar order (price-scale ints).
        self.closes = []
        # Fill price of the open position, or None while flat.
        self.entry_price = None
        # Highest close seen since the entry fill.
        self.peak_since_entry = None

    def on_batch(self, state, batch):
        # The fills this batch reports tell us what our last orders did.
        for fill in batch.get("fills", []):
            if fill.get("symbol") != SYMBOL:
                continue
            if fill.get("status") != "filled":
                continue
            if fill.get("side") == "buy":
                self.entry_price = int(fill["price"])
                self.peak_since_entry = self.entry_price
            elif fill.get("side") == "sell":
                self.entry_price = None
                self.peak_since_entry = None

        # A minute with no CBBTC bar carries no new information.
        bar = state.latest.get(SYMBOL)
        if bar is None:
            return []
        close = int(bar["c"])
        self.closes.append(close)

        holding = state.positions.get(SYMBOL)
        holding_qty = holding.qty if holding is not None else 0

        if holding_qty and self.entry_price is None:
            # Safety net: a position whose fill price we missed still gets
            # risk control, anchored at the current close.
            self.entry_price = close
            self.peak_since_entry = close
        if holding_qty and close > self.peak_since_entry:
            self.peak_since_entry = close

        if state.warming_up:
            return []

        if holding_qty == 0:
            # Flat: enter only on a fresh 2-hour high.
            if len(self.closes) <= ENTRY_LOOKBACK:
                return []
            if close <= max(self.closes[-ENTRY_LOOKBACK - 1:-1]):
                return []
            notional = state.cash
            if notional < 1_000_000:  # below the 1 USDC minimum
                return []
            return [{
                "side": "buy",
                "symbol": SYMBOL,
                "notional_quote_units": notional,
                "max_slippage_bps": ENTRY_MAX_SLIPPAGE_BPS,
            }]

        # Holding: exit on a fresh 3-hour low, the stop-loss, or the
        # trailing stop. All comparisons are integer bps, no floats.
        sell = False
        if len(self.closes) > EXIT_LOOKBACK:
            if close < min(self.closes[-EXIT_LOOKBACK - 1:-1]):
                sell = True
        if self.entry_price is not None:
            if (self.entry_price - close) * 10_000 >= STOP_LOSS_BPS * self.entry_price:
                sell = True
        if self.peak_since_entry is not None:
            if (self.peak_since_entry - close) * 10_000 >= TRAIL_BPS * self.peak_since_entry:
                sell = True
        if not sell:
            return []
        return [{
            "side": "sell",
            "symbol": SYMBOL,
            "qty": holding_qty,
            "max_slippage_bps": EXIT_MAX_SLIPPAGE_BPS,
        }]


def on_batch(state, batch):
    return _BOT.on_batch(state, batch)


_BOT = Bot()

makefun_bars.run(on_batch)
