import logging
from datetime import datetime
import argparse
import sys
from typing import Dict, List
import importlib.util
import pandas as pd
import matplotlib.pyplot as plt
import copy

from datamodel import Portfolio, State
from dataimport import (
    read_file, build_book_index, orders_from_index, bot_orders_from_index,
)
from ordermatching import match_order
from analytics_vis import Visualiser
from bots_functions import clean_resting_orders, add_bot_orders
from fx import FXPortfolio, FX_PAIRS, FX_POSITION_LIMIT

# Set up logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)

# Constants
POSITION_LIMIT = 80
MAX_TICKS = 5000


def import_trader(file_path: str) -> type:
    """
    Import the Trader class from the specified file.

    :param file_path: Trading algo filepath.
    """
    try:
        spec = importlib.util.spec_from_file_location("trader_module", file_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.Trader
    except Exception as e:
        logging.error(f"Error importing Trader class from {file_path}: {str(e)}")
        sys.exit(1)


def initialise_portfolio(products: List[str], fx: bool = False) -> Portfolio:
    """
    Create an empty portfolio.

    :param products: Products to be traded.
    """
    if fx:
        if set(products) != set(FX_PAIRS):
            raise ValueError(f"An FX round must contain these six products: {', '.join(FX_PAIRS)}")
        return FXPortfolio()

    portfolio = Portfolio()
    for product in products:
        portfolio.quantity[product] = 0
    return portfolio


def process_tick(state: State, bot_orders: Dict[str, Dict], algo, portfolio) -> None:
    # Get orders from the trader

    ob_copy = {
        product: {side: orders.copy() for side, orders in ob.items()}
        for product, ob in state.orderbook.items()
    }
    publicstate = State(
        ob_copy, state.positions.copy(), state.products.copy(), state.pos_limit.copy(),
        currency_pairs=portfolio.currency_pairs, price_scale=portfolio.price_scale,
        lot_size=portfolio.lot_size,
    )

    algo_orders = algo.run(publicstate)

    # Process algo orders
    algo_resting_orders = {
        product: {"BUY": {}, "SELL": {}} for product in state.products
    }

    if algo_orders:
        algo_resting_orders = match_order(
            algo_orders, state.orderbook, portfolio, state.pos_limit
        )

    # Add bot orders to the orderbook
    add_bot_orders(
        bot_orders,
        state.orderbook,
        algo_resting_orders,
        portfolio,
        state.pos_limit,
    )

    portfolio.mark_to_market(state.orderbook)


def update_quantity_data(
    quantity_data: pd.DataFrame, tick: int, portfolio: Portfolio, products: List[str]
) -> None:
    quantity_data.loc[tick, "PnL"] = portfolio.pnl
    quantity_data.loc[tick, "Cash"] = portfolio.cash
    for product in (portfolio.quantity if portfolio.currency_pairs else products):
        quantity_data.loc[tick, f"{product}_quantity"] = portfolio.quantity[product]


def prepare_analytics_data(
    quantity_data: pd.DataFrame, products: List[str], market_data: pd.DataFrame,
    *, price_scale: int = 1, timestamps=None, book_index=None,
) -> pd.DataFrame:

    analytics_df = pd.DataFrame(index=quantity_data.index)

    ticks = quantity_data.index
    if book_index is None:
        book_index = build_book_index(market_data, levels=1)

    for product in products:
        mid_prices = []
        bid_prices = []
        offer_prices = []
        for tick in ticks:
            timestamp = tick * 100 if timestamps is None else timestamps[tick]
            book = book_index.get((timestamp, product))
            if book is None:
                # If data missing, use NaN
                mid_prices.append(None)
                bid_prices.append(None)
                offer_prices.append(None)
                continue
            bids, asks = book
            best_bid = bids[0][0] / price_scale
            best_ask = asks[0][0] / price_scale
            mid_price = (best_bid + best_ask) / 2
            bid_prices.append(best_bid)
            offer_prices.append(best_ask)
            mid_prices.append(mid_price)
        analytics_df[product] = mid_prices
        analytics_df[f"{product}_bid"] = bid_prices
        analytics_df[f"{product}_offer"] = offer_prices
    analytics_df["pnl"] = quantity_data["PnL"]

    return analytics_df


def main(round_data_path: str, trading_algo: str, fx: bool = False) -> None:
    products, _, df = read_file(round_data_path)
    bot_df = pd.read_csv(round_data_path[:-4] + "_bots.csv")
    market_data = df.copy()
    portfolio = initialise_portfolio(products, fx=fx)
    position_symbols = list(portfolio.quantity)
    pos_limit = {
        symbol: FX_POSITION_LIMIT if fx else POSITION_LIMIT
        for symbol in position_symbols
    }


    # Import the Trader class
    Trader = import_trader(trading_algo)
    algo = Trader()

    # Keep the legacy start/cutoff, but stop at the available data. FX rounds
    # include timestamp zero and can contain up to MAX_TICKS snapshots.
    run_timestamps = sorted(df["timestamp"].unique())
    if fx:
        run_timestamps = run_timestamps[:MAX_TICKS]
    else:
        run_timestamps = [
            timestamp for timestamp in run_timestamps
            if 0 < timestamp < MAX_TICKS * 100
        ]
    if not run_timestamps:
        raise ValueError("The round contains no timestamps to simulate")
    timestamps_by_tick = {}
    # One pass over each CSV up front; per-tick lookups are then O(1) dict hits
    # instead of a full DataFrame scan per product per tick.
    book_index = build_book_index(df)
    bot_index = build_book_index(bot_df, levels=1)
    start = datetime.now()

    metrics = {"tick": [], "PnL": [], "Cash": []}
    for product in position_symbols:
        metrics[f"{product}_quantity"] = []

    for timestamp in run_timestamps:
        tick = int(timestamp // 100) if timestamp % 100 == 0 else timestamp / 100
        timestamps_by_tick[tick] = timestamp
        if tick % 100 == 0:
            print(tick)

        orderbook = {
            product: orders_from_index(book_index, timestamp, product)
            for product in products
        }
        bot_orders = {
            product: bot_orders_from_index(bot_index, timestamp, product)
            for product in products
        }
        state = State(
            orderbook, portfolio.quantity, products, pos_limit,
            currency_pairs=portfolio.currency_pairs, price_scale=portfolio.price_scale,
            lot_size=portfolio.lot_size,
        )
        # try:
        process_tick(state, bot_orders, algo, portfolio)
        metrics["tick"].append(tick)
        metrics["PnL"].append(float(portfolio.pnl))
        metrics["Cash"].append(float(portfolio.cash))
        for product in position_symbols:
            metrics[f"{product}_quantity"].append(float(portfolio.quantity[product]))

        # except:
        #     break

    end = datetime.now()
    quantity_data = pd.DataFrame(metrics).set_index("tick")

    print(f"Time per tick: {(end-start)/len(run_timestamps)}")

    # Portfolio summary
    print("\n=== Final Portfolio State ===")
    if fx:
        print(f"PnL (USD): ${portfolio.pnl:,.2f}")
    else:
        print(f"PnL: {portfolio.pnl:.2f}")

    analytics_df = prepare_analytics_data(
        quantity_data, products, market_data,
        price_scale=portfolio.price_scale, timestamps=timestamps_by_tick,
        book_index=book_index,
    )
    positions_df = pd.DataFrame(index=quantity_data.index)
    for product in position_symbols:
        positions_df[product] = quantity_data[f"{product}_quantity"]
    vis = Visualiser(
        dataframe=analytics_df, products=products, volume_data=positions_df,
        pnl_currency="USD" if fx else None,
    )
    vis.display_visualisation()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the trading simulation.")
    parser.add_argument(
        "--round",
        default="Round Data/Round_2/Round_2.csv",
        help="Main data file path",
    )
    parser.add_argument(
        "--algo", default="examplealgo.py", help="Trading alngorithm path"
    )
    parser.add_argument(
        "--fx", action="store_true",
        help="Use 100,000-unit FX lots, currency balances, and USD-denominated PnL",
    )
    args = parser.parse_args()

    main(args.round, args.algo, fx=args.fx)




