# Competition notes (DUFS Quant Fund x Jane Street)

Sources: the competition deck, the website (foxhenderson.github.io/trading-competition-website),
and reading this simulator's code. Last checked 4 Dec 2026.

## Format and deadlines (all times GMT)

| Round | Opens | Closes | Status on 4 Dec |
|---|---|---|---|
| 1 Market Making (ANCHOR, WALK) | Wed 2 Dec, 18:00 | **Fri 4 Dec, 17:00** | open |
| 2 (to be revealed) | Fri 4 Dec, 17:00 | Sun 6 Dec, 17:00 | upcoming |
| 3 (to be revealed) | Sun 6 Dec, 17:00 | Tue 8 Dec, 17:00 | upcoming |
| 4 (to be revealed) | Tue 8 Dec, 17:00 | Thu 10 Dec, 17:00 | upcoming |

- Teams of up to 4; one team per person.
- **Submit:** one `.py` file, zipped, emailed to tsls95@durham.ac.uk with the team name
  (and the round number) before the round closes.
- Python 3.11 + `requirements.txt` (pandas, matplotlib, plotly). No published import
  whitelist or time limit, so stick to the standard library and those packages.
- Not published: how the four rounds combine into an overall ranking, and tie-breaks.

## Scoring

- Your file is run on an **unseen dataset** with the same number of ticks and the same
  generating method as the sample. Score = **final PnL**: cash plus open positions
  marked at the final mid. Overfitting to the sample is punished.
- `main.py` only simulates timestamps `0 < t < MAX_TICKS*100`, i.e. **1,499 ticks**
  (the Round 1 CSV has 5,000; the rest is free out-of-sample data for us).
- Position limit: **40 per product** (`POSITION_LIMIT` in `main.py`). Fills are clipped
  so you never exceed it, both for your aggressive orders and for bot fills.

## The bot API

```python
from datamodel import Order

class Trader:
    def run(self, state):          # called once per tick; same instance all run
        state.products             # ["ANCHOR", "WALK"]
        state.orderbook[p]["BUY"]  # {price: qty}, best bid first (3 levels)
        state.orderbook[p]["SELL"] # {price: qty}, best ask first (3 levels)
        state.positions[p]         # current position
        state.pos_limit[p]         # 40
        return [Order(p, price, qty)]  # qty > 0 buy, < 0 sell; int price > 0, int qty != 0
```

## Matching order within one tick (from the code)

1. The book for the tick is loaded fresh from the CSV (nothing carries over).
2. Your orders are processed in list order. Any part that crosses the book fills
   immediately at the book's prices; the rest rests **for this tick only**.
3. The bots send one buy and one sell (from `_bots.csv`). A bot buy at price P walks
   all sell prices <= P, cheapest first; at each price the market's own volume fills
   before yours. Bot sells mirror this. You get filled at **your** price.
4. PnL is marked at the mid of the (post-trade) book.

## Datasets

- `Data/Round_N.csv`: `timestamp, bid_price_1..3, bid_volume_1..3, ask_price_1..3,
  ask_volume_1..3, product`. Timestamps step by 100.
- `Data/Round_N_bots.csv`: `bid_price_1, bid_volume_1, ask_price_1, ask_volume_1, product,
  timestamp`. The bot's buy (bid) and sell (ask) for that tick. Volume 0 = no order.
- New rounds land in `Data/` upstream (`git pull` from FoxHenderson/DUFS-trading-simulator-2026)
  or on the round page. Keep each CSV next to its `_bots.csv`. Always pass `--round`.

## Round 1 findings

- **ANCHOR:** mid is 10,000 almost always (std 0.7). Spread is 4 (9,998/10,002) 71% of the
  time, otherwise 1 or 2, sometimes offering 9,999 or bidding 10,001.
  Bots **always buy at 10,001 and sell at 9,999**, about 8 lots each side.
- **WALK:** slow random walk around 1,000 (955 to 1,037). Book is always mid +/- 4.
  Bots **always buy at mid + 3 and sell at mid - 3**, 0 to 19 lots (mean 6).
  Mid changes have slight negative autocorrelation (-0.12).

## Baseline strategy (`my_strategy.py`)

- ANCHOR: buy any ask below 10,000 and sell any bid above it, then rest a bid at 9,999
  and an offer at 10,001 for all remaining capacity.
- WALK: rest a bid at mid - 3 and an offer at mid + 3, shrinking the side that adds
  inventory (`WALK_SKEW = 0.25`).

| Window (1,499 ticks) | `examplealgo.py` | `my_strategy.py` |
|---|---|---|
| Official (ticks 1-1,499) | 1,505 | **74,514** |
| Ticks 1,499-2,998 (unseen) | 546 | 76,319 |
| Ticks 2,998-4,497 (unseen) | 215 | 76,912 |

Max drawdown under 75 in every window; max position ANCHOR 39, WALK 31.

## How to run

```sh
python -m venv .venv && .venv/bin/python -m pip install -r requirements.txt   # Windows: py -3.11 -m venv .venv
python main.py --round Data/Round_1.csv --algo my_strategy.py                  # official run + charts
python tools/backtest.py --round Data/Round_1.csv --algo my_strategy.py --all-windows  # headless, + unseen windows
```

## Ideas to try next

- ANCHOR: when the position is near the limit, the adding side stops filling. Flatten
  at 10,000 when the book offers it, or lean quotes, to keep both sides live.
- WALK: use the mean reversion in mid changes to lean quotes or sizes.
- Check that the bot pricing rules hold in each new round's data before reusing them.
