[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/putrisilsi213-boop/btc-race-24h-causal-bot/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/putrisilsi213-boop/btc-race-24h-causal-bot/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

# btc-race-24h-causal-bot

A causal trend bot for make.fun's **“Race a BTC trading bot live for 24 hours”**
(`btc-race-24h-20261130-0200`, $100 in USDC). It trades Coinbase Wrapped BTC
(cbBTC) against USDC on 1-minute on-chain bars, starting from $1,000 of paper
money, long only, no leverage.

## Strategy

A long-only trend follower that uses only bars it has already seen — never a
future bar:

- **Entry:** a fast/slow EMA crossover (9 vs 120 one-minute closes) confirmed
  by trend strength — fast EMA at least 10 bps above slow EMA, slow EMA rising
  over the last 10 bars, crossover no more than 10 bars old — or a dip-buy
  (price >25 bps below the slow EMA with the fast EMA turning back up and the
  latest close above the previous one).
- **Size:** 70% of cash per entry.
- **Exit:** cross back down, +60 bps take-profit from entry, 60 bps trailing
  give-back from the peak since entry, or −80 bps stop-loss; then a 10-bar
  cooldown before any re-entry.

Every expected winning move (60+ bps) is far above the ~26 bps round-trip
cost (4 bps fee + 2 bps slippage + price impact each way), so the bot chases
multi-bar trends, not one-bar noise. Fully deterministic: no randomness, no
wall clock, no network, no files outside the repo.

## Local dev-window grade

Graded with the kit's `grade-local` on the published 1,440-bar dev window:

| Metric | Value |
|---|---|
| Net PnL | **+14.658544 USDC** |
| Net PnL at 2x fees | +12.961304 USDC |
| Max drawdown | 0.389% |
| Trades | 6 (3 round trips, win rate 100%) |
| Split-half PnL (first 720 / last 720 bars) | $0.00 / +$14.66 (full-run attribution; standalone-half sim: $0.00 / +$4.91) |
| Determinism | Two `grade-local` runs, identical `action_log_sha256` |

## Layout

- `main.py` — the bot (Python 3.13 standard library only)
- `vendor/makefun_bars.py` — the kit's `agent-fun/bars-replay/v1` shim, vendored unchanged

## License

MIT — see [LICENSE](LICENSE).
