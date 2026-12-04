"""Round 1 Monte Carlo extension for tools/backtest.py.
Place this file in the repository's tools/ directory. Run from repo root.
Uses only past calibration data; never passes bot orders or future paths to Trader.
Synthetic markets are scenarios, not a reconstruction of the hidden generator.
"""
import argparse
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
import backtest as bt
import main as sim
from dataimport import build_book_index


def prepare(round_path):
    book = pd.read_csv(round_path)
    bots = pd.read_csv(str(round_path)[:-4] + '_bots.csv')
    products = book['product'].unique().tolist()
    if set(products) != {'ANCHOR', 'WALK'}:
        raise ValueError('This tool is for Round 1 (ANCHOR and WALK).')
    if book.duplicated(['timestamp', 'product']).any() or bots.duplicated(['timestamp', 'product']).any():
        raise ValueError('Duplicate timestamp/product rows.')
    times = sorted(set(book.timestamp))
    official = [t for t in times if 0 < t < sim.MAX_TICKS * 100]
    if len(official) < 2:
        raise ValueError('Insufficient official calibration ticks.')
    # Restrict calibration and resampling to official window only.
    cb = book[book.timestamp.isin(official)].copy()
    ct = bots[bots.timestamp.isin(official)].copy()
    full_index = pd.MultiIndex.from_product([official, products], names=['timestamp', 'product'])
    for frame in (cb, ct):
        if not frame.set_index(['timestamp', 'product']).index.sort_values().equals(full_index.sort_values()):
            raise ValueError('Missing calibration book or bot rows.')
    walk = cb[cb['product'].eq('WALK')].sort_values('timestamp')
    mids = ((walk.bid_price_1 + walk.ask_price_1) / 2).to_numpy(float)
    if not np.isfinite(mids).all() or len(mids) < 3:
        raise ValueError('Invalid WALK midpoint series.')
    sigma = float(np.std(np.diff(mids), ddof=1))
    return book, bots, products, times, official, cb, ct, sigma, float(mids[0])


def synthetic(cb, ct, official, products, sigma, start, rng, block=20, scale=1.0):
    n = len(official)
    # Sample contemporaneous market and bot snapshots jointly in contiguous blocks.
    # This retains within-block order-flow correlations and ANCHOR market structure.
    block = min(block, n)
    source_positions = []
    while len(source_positions) < n:
        i = int(rng.integers(0, n - block + 1))
        source_positions.extend(range(i, i + block))
    source_positions = source_positions[:n]
    # Arithmetic Brownian motion, zero drift, one timestep per book snapshot.
    increments = rng.normal(0.0, sigma * scale, n - 1)
    path = np.rint(start + np.r_[0.0, np.cumsum(increments)]).astype(np.int64)
    if (path < 20).any():
        raise ValueError('Synthetic WALK price too low for valid quotes.')
    index = pd.MultiIndex.from_product([official, products], names=['timestamp', 'product'])
    old = cb.set_index(['timestamp', 'product']).loc[index].reset_index()
    old_bots = ct.set_index(['timestamp', 'product']).loc[index].reset_index()
    offsets = (np.asarray(source_positions)[:, None] * len(products) + np.arange(len(products))).ravel()
    b = old.iloc[offsets].copy().reset_index(drop=True)
    t = old_bots.iloc[offsets].copy().reset_index(drop=True)
    # Assign new times; prices move together so all relative order levels survive.
    new_times = np.repeat(np.asarray(official), len(products))
    b['timestamp'] = new_times
    t['timestamp'] = new_times
    mask = b['product'].eq('WALK')
    bot_mask = t['product'].eq('WALK')
    orig_mid = ((b.loc[mask, 'bid_price_1'] + b.loc[mask, 'ask_price_1']) / 2).to_numpy(float)
    shifts = path - orig_mid
    if not np.allclose(shifts, np.rint(shifts)):
        raise ValueError('Non-integer WALK midpoint: tick alignment needs review.')
    shifts = shifts.astype(np.int64)
    for frame, m in [(b, mask), (t, bot_mask)]:
        for col in frame.columns:
            if '_price_' in col:
                vals = frame.loc[m, col].to_numpy(copy=True)
                valid = np.isfinite(vals) & (vals > 0)
                vals[valid] += shifts[valid]
                frame.loc[m, col] = vals
    return b, t


def nonoverlap(times, official):
    n = len(official)
    remaining = [t for t in times if t > official[-1]]
    yield 'official', official
    for i in range(0, len(remaining) - n + 1, n):
        yield f'holdout_{i // n + 1}', remaining[i:i+n]


def evaluate(round_path, algos, timestamps, book, bots, products):
    bi = build_book_index(book)
    ti = build_book_index(bots, levels=1)
    for algo in algos:
        r = bt.run(str(round_path), str(algo), timestamps, bi, ti, products)
        yield {'algo': str(algo), 'pnl': float(r['pnl']),
               'max_drawdown': float(r['worst_drawdown']),
               'anchor_max_pos': r['max_abs_pos']['ANCHOR'],
               'walk_max_pos': r['max_abs_pos']['WALK'],
               'anchor_final_pos': r['final_pos']['ANCHOR'],
               'walk_final_pos': r['final_pos']['WALK']}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--round', default='Data/Round_1.csv', type=Path)
    p.add_argument('--algo', action='append', type=Path, required=True, help='Repeat for comparisons on identical scenarios')
    p.add_argument('--seed', type=int, default=67)
    p.add_argument('--paths', type=int, default=30, help='Number of paths per volatility scale')
    p.add_argument('--block', type=int, default=20)
    p.add_argument('--scales', nargs='+', type=float, default=[0.5, 1.0, 2.0])
    p.add_argument('--output', type=Path, default=Path('brownian_results.csv'))
    args = p.parse_args()
    if args.paths < 1 or args.block < 1 or any(not np.isfinite(s) or s < 0 for s in args.scales):
        p.error('paths and block must be positive; scales must be finite and nonnegative')
    if len(set(args.algo)) != len(args.algo):
        p.error('Provide each algorithm only once.')
    book, bots, products, times, official, cb, ct, sigma, start = prepare(args.round)
    print(f'Seed={args.seed}; calibration ticks={len(official)}; WALK sigma={sigma:.4f} price units/tick^0.5; initial mid={start:.2f}')
    records = []
    for label, ts in nonoverlap(times, official):
        for r in evaluate(args.round, args.algo, ts, book, bots, products):
            records.append(dict(test=label, scale=np.nan, path=-1, **r))
            print(f'{label:12} {r["algo"]}: PnL={r["pnl"]:,.1f}, max DD={r["max_drawdown"]:,.1f}')
    # Common random numbers: same snapshot bootstrap and standard-normal draws
    # for all strategies and volatility scales at each path index.
    children = np.random.SeedSequence(args.seed).spawn(args.paths)
    for scale in args.scales:
        for i, child in enumerate(children):
            rng = np.random.default_rng(child)
            b, t = synthetic(cb, ct, official, products, sigma, start, rng, args.block, scale)
            for r in evaluate(args.round, args.algo, official, b, t, products):
                records.append(dict(test='brownian', scale=scale, path=i, **r))
    df = pd.DataFrame(records)
    if (df[['anchor_max_pos','walk_max_pos']] > sim.POSITION_LIMIT).any().any():
        raise RuntimeError('Position limit breached.')
    mc = df[df.test.eq('brownian')]
    summary = mc.groupby(['algo','scale']).agg(
        mean_pnl=('pnl','mean'), median_pnl=('pnl','median'),
        p05_pnl=('pnl',lambda x: x.quantile(.05)), worst_pnl=('pnl','min'),
        std_pnl=('pnl','std'), loss_rate=('pnl',lambda x: (x < 0).mean()),
        worst_dd=('max_drawdown','max'), max_walk_pos=('walk_max_pos','max'))
    print('\nSynthetic results (not official scores):\n' + summary.round(2).to_string())
    if len(args.algo) > 1:
        paired = mc.pivot(index=['scale','path'], columns='algo', values='pnl')
        base = str(args.algo[0])
        print(f'\nPaired improvement relative to {base}:')
        for candidate in map(str, args.algo[1:]):
            delta = paired[candidate] - paired[base]
            print(candidate)
            print(delta.groupby(level='scale').agg(['mean','min',lambda x: (x>0).mean()]).rename(columns={'<lambda_0>':'win_rate'}).round(2).to_string())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.output, index=False)
    print(f'\nSaved {len(df)} runs to {args.output}')


if __name__ == '__main__':
    main()
