"""Round 1 baseline market maker (ANCHOR + WALK).

What the Round 1 data shows (see NOTES.md):
- ANCHOR's fair value is 10,000. Bots always buy at 10,001 and sell at 9,999.
- WALK's book is always mid +/- 4. Bots always buy at mid + 3 and sell at mid - 3.

So we quote exactly where the bots trade (the best price we can get filled at),
take any ANCHOR liquidity that is mispriced against 10,000, and control inventory
by shrinking the size on the side that would push us further from flat.
"""
from datamodel import Order

ANCHOR_FAIR = 10000
WALK_SKEW = 0.25   # shrink the side that adds inventory by 2 * WALK_SKEW * |pos|
                   # (0 scores ~1% more in-sample, but leaves WALK inventory unchecked)
WALK_EDGE = 3                          # quote at mid +/- WALK_EDGE


class Trader:
    def run(self, state):
        orders = []
        for product in state.products:
            book = state.orderbook[product]
            pos = int(state.positions.get(product, 0))
            limit = state.pos_limit[product]
            if product == "ANCHOR":
                orders += self.anchor(book, pos, limit)
            else:
                orders += self.walk(product, book, pos, limit)
        return orders

    def anchor(self, book, pos, limit):
        orders = []
        buy_room, sell_room = limit - pos, limit + pos
        # 1. Take anything priced better than fair value.
        for price in sorted(book["SELL"]):
            if price < ANCHOR_FAIR and buy_room > 0:
                q = min(book["SELL"][price], buy_room)
                orders.append(Order("ANCHOR", int(price), int(q)))
                buy_room -= q
        for price in sorted(book["BUY"], reverse=True):
            if price > ANCHOR_FAIR and sell_room > 0:
                q = min(book["BUY"][price], sell_room)
                orders.append(Order("ANCHOR", int(price), -int(q)))
                sell_room -= q
        # 2. Rest quotes where the bots trade.
        if buy_room > 0:
            orders.append(Order("ANCHOR", ANCHOR_FAIR - 1, int(buy_room)))
        if sell_room > 0:
            orders.append(Order("ANCHOR", ANCHOR_FAIR + 1, -int(sell_room)))
        return orders

    def walk(self, product, book, pos, limit):
        best_bid, best_ask = max(book["BUY"]), min(book["SELL"])
        mid = (best_bid + best_ask) / 2
        bid_px, ask_px = int(round(mid - WALK_EDGE)), int(round(mid + WALK_EDGE))
        k = WALK_SKEW
        buy_q = max(0, limit - pos - int(k * max(pos, 0) * 2))
        sell_q = max(0, limit + pos - int(k * max(-pos, 0) * 2))
        orders = []
        if buy_q > 0:
            orders.append(Order(product, bid_px, int(buy_q)))
        if sell_q > 0:
            orders.append(Order(product, ask_px, -int(sell_q)))
        return orders
