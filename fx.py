from decimal import Decimal, ROUND_FLOOR

from datamodel import Portfolio


FX_CURRENCIES = ("USD", "EUR", "JPY", "GBP")
FX_PAIRS = {
    "EUR_USD": ("EUR", "USD"),
    "GBP_USD": ("GBP", "USD"),
    "USD_JPY": ("USD", "JPY"),
    "EUR_GBP": ("EUR", "GBP"),
    "EUR_JPY": ("EUR", "JPY"),
    "GBP_JPY": ("GBP", "JPY"),
}
FX_PRICE_SCALE = 10_000
FX_LOT_SIZE = 100_000
FX_POSITION_LIMIT = 10_000 * FX_LOT_SIZE


def decimal(value):
    return Decimal(str(value))


class FXPortfolio(Portfolio):
    def __init__(self):
        super().__init__()
        self.quantity = {currency: Decimal(0) for currency in FX_CURRENCIES}
        self.currency_pairs = FX_PAIRS.copy()
        self.price_scale = FX_PRICE_SCALE
        self.lot_size = FX_LOT_SIZE
        self.pnl = Decimal(0)

    @property
    def cash(self):
        return self.quantity["USD"]

    @cash.setter
    def cash(self, value):
        self.quantity["USD"] = decimal(value)

    def validate_order(self, order):
        if not order.is_valid():
            raise ValueError("FX orders require positive integer price ticks and nonzero integer quantities")
        if order.product not in self.currency_pairs:
            raise ValueError(f"Unknown FX pair: {order.product}")

    def _rate(self, price):
        ticks = decimal(price)
        if not ticks.is_finite() or ticks <= 0 or ticks != ticks.to_integral_value():
            raise ValueError("FX prices must be positive integer ticks")
        return ticks / self.price_scale

    def fill_capacity(self, product, price, side, pos_limit):
        base, quote = self.currency_pairs[product]
        rate = self._rate(price)
        base_room = decimal(pos_limit[base]) - side * self.quantity[base]
        quote_room = decimal(pos_limit[quote]) + side * self.quantity[quote]
        room = min(base_room, quote_room / rate) / self.lot_size
        return max(0, int(room.to_integral_value(rounding=ROUND_FLOOR)))

    def apply_fill(self, product, price, signed_quantity):
        base, quote = self.currency_pairs[product]
        lots = decimal(signed_quantity)
        if not lots.is_finite() or lots != lots.to_integral_value():
            raise ValueError("FX fill quantities must be whole lots")
        quantity = lots * self.lot_size
        rate = self._rate(price)
        self.quantity[base] += quantity
        self.quantity[quote] -= quantity * rate

    def mark_to_market(self, orderbook):
        def midpoint(product):
            book = orderbook[product]
            return (self._rate(max(book["BUY"])) + self._rate(min(book["SELL"]))) / 2

        usd_values = {
            "USD": Decimal(1),
            "EUR": midpoint("EUR_USD"),
            "GBP": midpoint("GBP_USD"),
            "JPY": Decimal(1) / midpoint("USD_JPY"),
        }
        self.pnl = sum(self.quantity[currency] * value for currency, value in usd_values.items())
