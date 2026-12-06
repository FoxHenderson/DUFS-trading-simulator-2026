"""Headless backtester: same matching engine as main.py, no charts.

Usage:
    python tools/backtest.py --round Data/Round_1.csv --algo my_strategy.py
    python tools/backtest.py --round Data/Round_1.csv --algo my_strategy.py --all-windows

By default it simulates exactly what main.py simulates (timestamps 100..149,900,
i.e. 1,499 ticks), which is what the official score uses. --all-windows also
runs the strategy on every other 1,499-tick window of the dataset, so you can
check the edge holds on data it was not tuned on.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pandas as pd  # noqa: E402

import main as sim  # noqa: E402
from datamodel import State  # noqa: E402
from dataimport import build_book_index, orders_from_index, bot_orders_from_index  # noqa: E402


def run(round_path, algo_path, timestamps, book_index=None, bot_index=None, products=None):
    if book_index is None:
        df = pd.read_csv(round_path)
        products = df["product"].unique().tolist()
        book_index = build_book_index(df)
        bot_index = build_book_index(pd.read_csv(round_path[:-4] + "_bots.csv"), levels=1)
    portfolio = sim.initialise_portfolio(products)
    pos_limit = {p: sim.POSITION_LIMIT for p in products}
    algo = sim.import_trader(algo_path)()
    max_abs = {p: 0 for p in products}
    pnl_path = []
    for ts in timestamps:
        orderbook = {p: orders_from_index(book_index, ts, p) for p in products}
        bots = {p: bot_orders_from_index(bot_index, ts, p) for p in products}
        state = State(orderbook, portfolio.quantity, products, pos_limit)
        sim.process_tick(state, bots, algo, portfolio)
        pnl_path.append(float(portfolio.pnl))
        for p in products:
            max_abs[p] = max(max_abs[p], abs(portfolio.quantity[p]))
    # per-product PnL = cash attributable is not tracked separately; report totals
    return {
        "pnl": float(portfolio.pnl),
        "max_abs_pos": max_abs,
        "final_pos": dict(portfolio.quantity),
        "worst_drawdown": max_drawdown(pnl_path),
    }


def max_drawdown(path):
    peak, dd = float("-inf"), 0.0
    for v in path:
        peak = max(peak, v)
        dd = max(dd, peak - v)
    return dd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", required=True)
    ap.add_argument("--algo", required=True)
    ap.add_argument("--all-windows", action="store_true")
    args = ap.parse_args()

    df = pd.read_csv(args.round)
    products = df["product"].unique().tolist()
    book_index = build_book_index(df)
    bot_index = build_book_index(pd.read_csv(args.round[:-4] + "_bots.csv"), levels=1)
    all_ts = sorted(df["timestamp"].unique())
    n = sim.MAX_TICKS - 1  # main.py runs 0 < ts < MAX_TICKS*100 -> 1,499 ticks

    official = [t for t in all_ts if 0 < t < sim.MAX_TICKS * 100]
    r = run(args.round, args.algo, official, book_index, bot_index, products)
    print(f"Official window ({len(official)} ticks): PnL {r['pnl']:.0f}  "
          f"max|pos| {r['max_abs_pos']}  max drawdown {r['worst_drawdown']:.0f}")

    if args.all_windows:
        start = len(official)
        while start + n <= len(all_ts):
            window = all_ts[start:start + n]
            r = run(args.round, args.algo, window, book_index, bot_index, products)
            print(f"Ticks {start}-{start + n}: PnL {r['pnl']:.0f}  max|pos| {r['max_abs_pos']}  "
                  f"max drawdown {r['worst_drawdown']:.0f}")
            start += n


if __name__ == "__main__":
    main()
