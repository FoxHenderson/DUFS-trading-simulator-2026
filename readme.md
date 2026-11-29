# Durham University Finance Society trading simulator

This project aims to aid the education of DUFS Quant Fund members in financial markets by providing users an OOP environment to create strategies and test them on artificial market data.

Please pip install all the packages if your IDE tells you to.

To backtest your strategy, run main.py after writing your algo in examplealgo.py


### Accessing Market Data:
Each product has an order book, this will change every timestep. To access the order book for `Underlying`, the code would be as follows
```
state.orderbook[product] # dict of buy order book dict and sell order book dict
state.orderbook[product]["BUY"] # dict of buy orders in the form {price: quantity}
state.orderbook[product]["SELL"] # dict of sell orders in the form {price: quantity}
```

### Sending orders:
On each timestep, `Trader.run()` returns a list of orders. Each order in this list is an object of the class `Order`. The `Order` class requires a product, price, and quantity in the form `Order(product, price, quantity)`. Orders are "bids" (buying) when the quantity is positive, or "asks" (selling) when the quantity is negative. e.g to place an order to buy 1 unit of a call option at price 10, you should create an Order using `Order("Call", 10, 1)`.


### Bots:
On each timestamp, your algorithm will see the current orderbook and place orders. If these orders don't immediately match with a resting order, they will be added to the orderbook. Before the next timestamp, some bot trades may take place that can match with orders left on the orderbook.

### FX rounds

Enable currency accounting with `--fx` when running the backtester from the command line.

```sh
python main.py --round "Round Data/FX_Example/Round_2_v2.csv" --algo examplefxalgo.py --fx
```

Prices are integer ticks scaled by 10,000. For example, `11000` on `EUR_USD` means 1.1000 USD per EUR, and `1500000` on `USD_JPY` means 150 JPY per USD. Order quantities and order-book volumes are **lots**. Each lot represents 100,000 units of the pair's base currency.

```python
from datamodel import Order

# Buy 10 lots at 11000: EUR increases by 1,000,000 and USD decreases by 1,100,000.
order = Order("EUR_USD", 11000, 10)

# A negative quantity sells EUR and receives USD.
order = Order("EUR_USD", 11000, -10)
```

`Trader.run(state)` still returns a list of orders. In FX mode:

```python
state.products                    # Six pair symbols
state.orderbook["EUR_USD"]["BUY"] # Same {integer_price: quantity} structure
state.positions["EUR"]            # Decimal net EUR balance in actual currency units
state.pos_limit["EUR"]            # 1,000,000,000 currency units (10,000 lots)
state.currency_pairs["EUR_USD"]   # ("EUR", "USD")
state.price_scale                 # 10000
state.lot_size                    # 100000 base-currency units per order lot
```

The four balances start at zero. Negative balances represent borrowing. There are
no funding constraints or interest charges. Limits are shared across all pairs
and checked against both currencies at each execution price, for both
immediate trades and bot fills. Fills are clipped to whole lots if either
currency would exceed its limit. P&L is total portfolio equity in **actual USD**, using the current USD-pair midpoints:

```text
PnL (USD) = USD + EUR * EUR_USD + GBP * GBP_USD + JPY / USD_JPY
```

Because starting equity is zero, P&L equals the final USD value of all balances.
This includes the USD value of remaining non-USD holdings; those holdings are
valued at midpoints, not actually liquidated. `Portfolio.cash` is an alias for
the actual USD balance and is not counted twice.