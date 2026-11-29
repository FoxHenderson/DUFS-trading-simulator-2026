from typing import Tuple, Dict, List
import pandas as pd

def read_file(file_path: str) -> Tuple[List[str], int, pd.DataFrame]:
    """
    Create a dataframe of all orders.

    :param file_path: File path of CSV containing market data.
    """
    df = pd.read_csv(file_path)
    products = df["product"].unique().tolist()
    ticks = df["timestamp"].nunique()
    return products, ticks, df

def build_book_index(df: pd.DataFrame, levels: int = 3) -> Dict[tuple, tuple]:
    """
    Index a market/bot dataframe by (timestamp, product) in a single pass.

    Each value is (bid_levels, ask_levels), where each side is a tuple of
    (price, volume) pairs in level order. Only the first row for a key is kept,
    matching the ``.iloc[0]`` behaviour of the per-tick lookups below. Values
    keep their numpy scalar types so results are identical to those lookups.

    :param df: Dataframe containing market or bot data.
    :param levels: Number of price levels per side to index.
    """
    timestamps = df["timestamp"].to_numpy()
    products = df["product"].to_numpy()
    sides = [
        [(df[f"{side}_price_{i}"].to_numpy(), df[f"{side}_volume_{i}"].to_numpy())
         for i in range(1, levels + 1)]
        for side in ("bid", "ask")
    ]
    index = {}
    for r in range(len(df)):
        key = (timestamps[r], products[r])
        if key not in index:
            index[key] = tuple(
                tuple((prices[r], volumes[r]) for prices, volumes in side)
                for side in sides
            )
    return index


def orders_from_index(index: Dict[tuple, tuple], timestamp, product: str) -> Dict[str, Dict[float, int]]:
    """
    Fresh orderbook dicts for one product at one timestamp (same as ``extract_orders``).
    """
    bids, asks = index[(timestamp, product)]
    return {"BUY": dict(bids), "SELL": dict(asks)}


def bot_orders_from_index(index: Dict[tuple, tuple], timestamp, product: str) -> Dict[str, Dict[float, int]]:
    """
    Fresh bot order dicts for one product at one timestamp (same as ``extract_bot_orders``).
    """
    bids, asks = index[(timestamp, product)]
    bid_price, bid_volume = bids[0]
    ask_price, ask_volume = asks[0]
    return {"BUY": {bid_price: bid_volume} if bid_volume > 0 else {},
            "SELL": {ask_price: ask_volume} if ask_volume > 0 else {}}


def extract_orders(df: pd.DataFrame, tick: int, product: str, *, timestamp=None) -> Dict[str, Dict[float, int]]:
    """
    Create an orderbook for the specified tick from  dataframe.

    :param df: Dataframe containing market data.
    :param tick: Tick to create orderbook for.
    :param product: Product to create orderbook for.
    """
    row = df[df["timestamp"] == (tick * 100 if timestamp is None else timestamp)]
    row = row[row["product"] == product]
    bid_orders = {} #price:quantity
    ask_orders = {} #price:quantity
    for i in range(1, 4):
        price = row[f"bid_price_{i}"].iloc[0]
        bid_orders[price] = row[f"bid_volume_{i}"].iloc[0]
    for i in range(1, 4):
        price = row[f"ask_price_{i}"].iloc[0]
        ask_orders[price] = row[f"ask_volume_{i}"].iloc[0]

    return {"BUY": bid_orders,
            "SELL": ask_orders}

def extract_bot_orders(df: pd.DataFrame, tick: int, product: str, *, timestamp=None) -> Dict[str, Dict[float, int]]:
    """
    Create an orderbook for the specified tick from bot order dataframe.

    :param df: Dataframe containing market data.
    :param tick: Tick to create orderbook for.
    :param product: Product to create orderbook for.
    """
    row = df[df["timestamp"] == (tick * 100 if timestamp is None else timestamp)]
    row = row[row["product"] == product]
    bid_orders = {}  # price:quantity
    ask_orders = {}  # price:quantity

    bid_price = row["bid_price_1"].iloc[0]
    bid_volume = row["bid_volume_1"].iloc[0]
    if bid_volume > 0:
        bid_orders[bid_price] = bid_volume

    ask_price = row["ask_price_1"].iloc[0]
    ask_volume = row["ask_volume_1"].iloc[0]
    if ask_volume > 0:
        ask_orders[ask_price] = ask_volume

    return {"BUY": bid_orders,
            "SELL": ask_orders}
