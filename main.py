"""Causal trend bot for btc-race-24h-20261130-0200 (cbBTC/USDC, 1-minute bars).

Strategy, in plain words: a long-only trend follower that only ever looks at
bars it has already seen. It enters on a fast/slow EMA crossover (9 vs 120
one-minute closes) confirmed by trend strength -- the fast EMA must sit at
least 10 bps above the slow EMA and the slow EMA must be rising over the last
10 bars, with the crossover no more than 10 bars old -- or, as a second entry
mode, on a dip-buy: price more than 25 bps below the slow EMA but with the
fast EMA already turning back up and the latest close above the previous one.
Each entry risks 70% of cash. It exits on a cross back down, on a 60 bps
take-profit from entry, on a 60 bps trailing give-back from the peak since
entry, or on an 80 bps stop-loss from entry, and then waits 10 bars before
any re-entry. No shorts, no leverage, no randomness, no clock, no network:
every decision is a deterministic function of the bars seen so far.

Every expected winning move (60+ bps) is far above the ~26 bps round-trip
cost of a full-size trade (4 bps fee + 2 bps slippage + price impact each
way), so the bot chases multi-bar trends, not one-bar noise.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

FAST_SPAN = 9
SLOW_SPAN = 120
CONFIRM_BPS = 10          # fast EMA must exceed slow EMA by this much
CROSS_WINDOW = 10         # crossover must be this recent (bars)
SLOPE_LOOKBACK = 10       # slow EMA must be rising over this many bars
DIP_BPS = 25              # dip-buy: price this far below the slow EMA
SIZE_NUM = 70             # buy spends 70% of cash
SIZE_DEN = 100
TAKE_PROFIT_BPS = 60
TRAIL_BPS = 60
STOP_BPS = 80
COOLDOWN_BARS = 10
MAX_SLIPPAGE_BPS = 200    # fills are at the next bar's open; 1-min moves peaked ~102 bps on dev


class Bot:
    """Keeps the causal indicator state: EMAs and trade bookkeeping only."""

    def __init__(self):
        self.fast_ema = None
        self.slow_ema = None
        self.slow_hist = []
        self.prev_close = None
        self.prev_fast_above = None
        self.last_cross = -10 ** 9
        self.last_exit = -10 ** 9
        self.entry_price = None
        self.peak_price = None
        self.bars_seen = 0

    def _bps(self, a, b):
        return (a - b) * 10000.0 / b if b else 0.0

    def update(self, close):
        """Fold one new close into the EMAs; returns (fast_rising, strength_bps, slope_bps, dip_bps)."""
        k_fast = 2.0 / (FAST_SPAN + 1)
        k_slow = 2.0 / (SLOW_SPAN + 1)
        if self.fast_ema is None:
            self.fast_ema = float(close)
            self.slow_ema = float(close)
            self.prev_fast_above = False
        prev_fast = self.fast_ema
        self.fast_ema = close * k_fast + self.fast_ema * (1.0 - k_fast)
        self.slow_ema = close * k_slow + self.slow_ema * (1.0 - k_slow)
        self.slow_hist.append(self.slow_ema)
        fast_above = self.fast_ema > self.slow_ema
        if fast_above and not self.prev_fast_above:
            self.last_cross = self.bars_seen
        self.prev_fast_above = fast_above
        fast_rising = self.fast_ema > prev_fast
        strength = self._bps(self.fast_ema, self.slow_ema)
        slope = 0.0
        if len(self.slow_hist) > SLOPE_LOOKBACK:
            old = self.slow_hist[-1 - SLOPE_LOOKBACK]
            slope = self._bps(self.slow_ema, old)
        dip = self._bps(self.slow_ema, close)
        self.bars_seen += 1
        return fast_rising, strength, slope, dip

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        close = state.close(SYMBOL)
        if close is None:
            return []
        fast_rising, strength, slope, dip = self.update(close)
        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding is not None else 0
        prev_close = self.prev_close
        self.prev_close = close

        if qty > 0:
            if close > self.peak_price:
                self.peak_price = close
            gain = self._bps(close, self.entry_price)
            giveback = self._bps(self.peak_price, close)
            cross_down = not self.prev_fast_above
            if cross_down or gain >= TAKE_PROFIT_BPS or giveback >= TRAIL_BPS or gain <= -STOP_BPS:
                self.last_exit = self.bars_seen
                self.entry_price = None
                self.peak_price = None
                return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []

        # Flat: wait for enough history, then the cooldown, then an entry signal.
        if self.bars_seen <= SLOW_SPAN + 5:
            return []
        if self.bars_seen - self.last_exit < COOLDOWN_BARS + 1:
            return []
        bars_since_cross = self.bars_seen - 1 - self.last_cross
        confirmed_trend = (
            bars_since_cross <= CROSS_WINDOW
            and strength > CONFIRM_BPS
            and slope > 0
        )
        dip_buy = (
            dip > DIP_BPS
            and fast_rising
            and prev_close is not None
            and close > prev_close
            and strength > -CONFIRM_BPS
        )
        if confirmed_trend or dip_buy:
            notional = state.cash * SIZE_NUM // SIZE_DEN
            if notional >= 1_000_000:
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": notional,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []

    def _entry_from_cost(self, state, holding):
        """Implied per-unit entry price (raw price units) from the fill cost."""
        sym = state.symbols[SYMBOL]
        quote_scale = state.hello["capital"]["quote_scale"]
        num = holding.cost * 10 ** (sym["qty_scale"] + sym["price_scale"])
        den = holding.qty * 10 ** quote_scale
        return num // den if den else None


_BOT = Bot()


def on_batch(state, batch):
    # Learn the true fill price once a new position lands in the account.
    holding = state.positions.get(SYMBOL)
    if holding is not None and holding.qty > 0 and _BOT.entry_price is None:
        price = _BOT._entry_from_cost(state, holding)
        if price is not None:
            _BOT.entry_price = price
            _BOT.peak_price = price
    return _BOT.on_batch(state, batch)


makefun_bars.run(on_batch)
