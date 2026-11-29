from decimal import Decimal
from numbers import Integral
from typing import Dict, List, Union

class Listing:
    """
    A class to represent the
    """
    def __init__(self, orderbook: Dict[str, Dict[int, int]], product: str) -> None:
        self.buy_orders = orderbook["BUY"] #dict of {price: quantity} top is lowest price
        self.sell_orders = orderbook["SELL"] #dict of {price: quantity} top is highest price
        self.product = product

class Order:
    """
    A class to represent an order sent to the matching engine.
    """
    def __init__(self, product: str, price: int, quantity: int):
        self.product = product
        self.price = price
        self.quantity = quantity

    def is_valid(self) -> bool:
        return (
            isinstance(self.product, str) and bool(self.product)
            and isinstance(self.quantity, Integral) and not isinstance(self.quantity, bool)
            and self.quantity != 0
            and isinstance(self.price, Integral) and not isinstance(self.price, bool)
            and self.price > 0
        )

    def __str__(self):
        return f"Order(product={self.product}, price={self.price}, quantity={self.quantity})"

class Portfolio:
    """
    A class to represent the trader's current portfolio.
    """
    def __init__(self):
        self.quantity: Dict[str, Union[int, Decimal]] = {}
        self.cash: float = 0
        self.pnl: float = 0
        self.currency_pairs = {}
        self.price_scale = 1
        self.lot_size = 1

    def validate_order(self, order: Order) -> None:
        """Hook for additional validation by specialised portfolios."""

    def fill_capacity(self, product, price, side, pos_limit) -> int:
        """Maximum whole units that can fill; side is +1 for buys, -1 for sells."""
        return max(0, int(pos_limit[product] - side * self.quantity.get(product, 0)))

    def apply_fill(self, product, price, signed_quantity) -> None:
        self.quantity[product] += signed_quantity
        self.cash -= signed_quantity * price

    def mark_to_market(self, orderbook) -> None:
        self.pnl = self.cash
        for product, quantity in self.quantity.items():
            best_bid = next(iter(orderbook[product]["BUY"]))
            best_ask = next(iter(orderbook[product]["SELL"]))
            self.pnl += quantity * (best_bid + best_ask) / 2

    def __str__(self):
        return f"Portfolio(cash={self.cash}, quantity={self.quantity}, pnl={self.pnl})"

class State:
    """
    A class to represent the state of the market and the trader's portfolio.
    """
    def __init__(
        self,
        orderbook: Dict[str, Dict[str, Dict[int, int]]],
        positions: Dict[str, Union[int, Decimal]],
        products: List[str],
        pos_limit: Dict[str, int],
        *,
        currency_pairs=None,
        price_scale=1,
        lot_size=1,
    ):
        self.orderbook = orderbook
        self.positions = positions
        self.products = products
        self.pos_limit = pos_limit
        self.currency_pairs = dict(currency_pairs or {})
        self.price_scale = price_scale
        self.lot_size = lot_size


