import pandas as pd
import plotly.express as px
from plotly.subplots import make_subplots
from math import ceil


class Visualiser:
    def __init__(self, dataframe, products, volume_data, *, pnl_currency=None):
        self.df = dataframe
        self.products = products
        self.volume_data = volume_data.copy()
        self.pnl_currency = pnl_currency
        new_cols = [col + "_pos" for col in self.volume_data.columns]
        self.volume_data.columns = new_cols

    def __create_graphs(self):
        pnl_label = f"PnL ({self.pnl_currency})" if self.pnl_currency else "PnL"
        subplot_titles = (pnl_label, "Positions", *self.products)
        fig = make_subplots(ceil(len(self.products) / 2) + 1, 2, subplot_titles=subplot_titles)

        # PnL plot
        pnl_plot = px.line(self.df, x=self.df.index, y="pnl")
        for trace in pnl_plot.data:
            trace.name = pnl_label
            if self.pnl_currency == "USD":
                trace.hovertemplate = "tick=%{x}<br>PnL (USD)=$%{y:,.2f}<extra></extra>"
            trace.showlegend = True
            fig.add_trace(trace, col=1, row=1)

        if self.pnl_currency == "USD":
            fig.update_yaxes(title_text="USD", tickprefix="$", row=1, col=1)

        # Positions plot
        # FX charts have six pair prices but four currency positions.
        labels = list(self.volume_data.columns)
        pos_plot = px.line(self.volume_data, x=self.volume_data.index, y=labels)
        for trace in pos_plot.data:
            fig.add_trace(trace, row=1, col=2)

        fig.add_hline(y=0, line_dash="dash", line_color="gray", row=1, col=2)

        # Product price plots
        prod_idx = 0
        for i in range(ceil(len(self.products) / 2)):
            for j in range(2):
                if prod_idx >= len(self.products):
                    break
                graph_labels = [self.products[prod_idx], self.products[prod_idx] + "_bid",
                                self.products[prod_idx] + "_offer"]
                prod_plot = px.line(self.df, x=self.df.index, y=graph_labels)
                for trace_idx, trace in enumerate(prod_plot.data):
                    if trace_idx == 0:
                        trace.name = f"{self.products[prod_idx]} Mid"
                    elif trace_idx == 1:
                        trace.name = f"{self.products[prod_idx]} Bid"
                    else:
                        trace.name = f"{self.products[prod_idx]} Offer"
                    fig.add_trace(trace, row=i + 2, col=j + 1)
                prod_idx += 1

        fig.update_layout(height=300 * (ceil(len(self.products) / 2) + 1))

        return fig

    def display_visualisation(self):
        fig = self.__create_graphs()
        fig.show()
