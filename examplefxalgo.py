from datamodel import Order


class Trader:
    def run(self, state):
        orders = []
        for product in state.products:
            book = state.orderbook[product]
            best_bid = max(book["BUY"])
            best_ask = min(book["SELL"])
            if best_ask - best_bid > 2:
                orders.append(Order(product, int(best_bid + 1), 5))
                orders.append(Order(product, int(best_ask - 1), -5))
        return orders
