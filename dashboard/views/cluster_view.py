"""Country clusters as box plots: which kinds of national fleets exist? (T1.1, T2.1, D34)

clustering.py groups the eligible countries into four clusters. Each cluster is one row and
each attribute one panel; a box plot summarises the cluster's countries (item aggregation,
Munzner p.308): the box spans the middle half, the line is the median, whiskers reach 1.5
times the interquartile range, and circles are outliers. The rows have the same order in
every panel, sorted by median renewable share, so one cluster is read along its row.

Hovering a box lists its countries. The buttons at the left name the rows, and a click
selects the plants (in the filter) of the cluster's countries.

A selection turns the boxes light grey and draws the countries that hold selected plants
as dark dots on their cluster's row, so the user sees which kind of fleet they belong to.
Clusters and boxes are over all plants (D26) and do not change with the filters; the dots
follow the filters.

Traces, for panel p: 3p the boxes, 3p+1 an invisible bar over each box (it carries the
list of countries, which Plotly's box plot cannot show), 3p+2 the selected countries.
"""

import plotly.graph_objects as go
from dash import Patch, dcc, html, no_update
from plotly.subplots import make_subplots

from ..clustering import CLUSTER_NAMES
from ..config import CONTEXT_COLOR, COUNTRY_COLOR
from ..data import KEY, country_table
from .base import FONT, View

# attribute: (panel title, logarithmic, factor, format of one value)
PANELS = {
    "renewable_share": ("Renewable<br>share (%)", False, 100, "{:.0f}%"),
    "median_mw": ("Median plant<br>size (MW)", True, 1, "{:,.0f} MW"),
    "mean_year": ("Mean known<br>year", False, 1, "{:.0f}"),
    "median_cf": ("Median capa-<br>city factor", False, 1, "{:.2f}"),
    "total_mw": ("Total capa-<br>city (MW)", True, 1, "{:,.0f} MW"),
}
# Few, round tick values: a panel is about 100 px wide.
TICKS = {
    "renewable_share": dict(dtick=50), "median_mw": dict(dtick=1),
    "mean_year": dict(tickvals=[1960, 2000], tickformat="d"), "median_cf": dict(dtick=0.25, tickformat=".2~f"),
    "total_mw": dict(tickvals=[1e3, 1e5], ticktext=["1k", "100k"]),
}
ROWS = list(range(1, len(CLUSTER_NAMES) + 1))
BOX_FILL = "#b0bec5"


def button_id(cluster):
    return f"select-cluster-{cluster}"


def _clustered():
    t = country_table()
    return t[t["cluster"].notna()]


def _country_list(countries, attribute):
    """All countries of a cluster with their value, largest first, three per line."""
    _title, _log, factor, fmt = PANELS[attribute]
    ordered = countries.sort_values(attribute, ascending=False)
    items = [f"{name} {fmt.format(v * factor)}" for name, v in
             zip(ordered["country_long"], ordered[attribute])]
    return "<br>".join(", ".join(items[i:i + 3]) for i in range(0, len(items), 3))


class ClusterView(View):
    events = tuple((button_id(c), "n_clicks") for c in ROWS)
    card_class = "card-half"
    tools = ()

    def make_controls(self):
        return [html.Span("Click a name to select its countries, hover over a box to list them",
                          className="note")]

    def make_graph(self, figure):
        sizes = _clustered()["cluster"].value_counts()
        buttons = [html.Button([html.B(name), html.Span(f"{sizes[c]} countries")],
                               id=button_id(c), n_clicks=0, className="cluster-button",
                               title=f"Select the plants of the {sizes[c]} countries in this cluster")
                   for c, name in zip(ROWS, CLUSTER_NAMES)]
        return html.Div(className="card-graph cluster-box", children=[
            html.Div(buttons, className="cluster-buttons"),
            dcc.Graph(id=self.graph_id, figure=figure, config=self.graph_config(), className="cluster-graph"),
        ])

    def build(self, df, ctrl, selection):
        t = _clustered()
        fig = make_subplots(rows=1, cols=len(PANELS), shared_yaxes=True, horizontal_spacing=0.03)
        for col, (attribute, (title, log, factor, _fmt)) in enumerate(PANELS.items(), start=1):
            values = t[attribute] * factor
            fig.add_trace(go.Box(
                x=values, y=t["cluster"].astype(int), orientation="h", boxpoints="outliers",
                hoveron="points", text=t["country_long"], hovertemplate="%{text}<extra></extra>",
                fillcolor=BOX_FILL, line=dict(color=COUNTRY_COLOR, width=1.2), width=0.6,
                marker=dict(color="white", size=5, line=dict(color=COUNTRY_COLOR, width=1.2)),
                showlegend=False,
            ), row=1, col=col)
            low, high = (values.groupby(t["cluster"]).quantile(q) for q in (0.25, 0.75))
            fig.add_trace(go.Bar(
                x=(high - low).tolist(), base=low.tolist(), y=ROWS, orientation="h", width=0.6,
                marker=dict(color="rgba(0,0,0,0)"), showlegend=False,
                customdata=[_country_list(t[t["cluster"] == c], attribute) for c in ROWS],
                hovertemplate="%{customdata}<extra></extra>",
            ), row=1, col=col)
            fig.add_trace(go.Scatter(
                x=[], y=[], text=[], mode="markers", showlegend=False,
                marker=dict(color=COUNTRY_COLOR, size=5, opacity=0.8),
                hovertemplate="%{text}<extra></extra>",
            ), row=1, col=col)
            fig.update_xaxes(type="log" if log else "linear", title=dict(text=title, font=dict(size=11), standoff=4),
                             gridcolor="#eee", tickfont=dict(size=10), fixedrange=True,
                             zeroline=False, row=1, col=col, tickangle=0, **TICKS[attribute])
        fig.update_yaxes(range=[len(ROWS) + 0.5, 0.5], showticklabels=False, fixedrange=True,
                         showgrid=False, zeroline=False)
        fig.update_layout(font=FONT, margin=dict(l=8, r=10, t=4, b=48), plot_bgcolor="white", hovermode="closest",
                          dragmode=False, hoverlabel=dict(font=dict(size=11), align="left"))
        self._apply(fig, df, selection)
        return fig

    def highlight(self, df, ctrl, selection):
        patch = Patch()
        self._apply(patch, df, selection)
        return patch

    def _apply(self, fig, df, selection):
        """Grey boxes and the selected countries; fig is a go.Figure or a Patch."""
        t = _clustered()
        holds = set(df.loc[self.selected_mask(df, selection), "country"].astype(str).unique())
        chosen = t[t["country"].isin(holds)]
        for p, (attribute, (_title, _log, factor, _fmt)) in enumerate(PANELS.items()):
            box, dots = fig["data"][3 * p], fig["data"][3 * p + 2]
            box["fillcolor"] = "#f0f0f0" if selection else BOX_FILL
            box["line"]["color"] = CONTEXT_COLOR if selection else COUNTRY_COLOR
            box["marker"]["line"]["color"] = CONTEXT_COLOR if selection else COUNTRY_COLOR
            dots["x"] = (chosen[attribute] * factor).tolist()
            dots["y"] = chosen["cluster"].astype(int).tolist()
            dots["text"] = chosen["country_long"].tolist()

    def ids_from_event(self, prop, n_clicks, df, ctrl):
        if not n_clicks:
            return no_update
        t = _clustered()
        codes = set(t.loc[t["cluster"] == int(prop.rsplit("-", 1)[1]), "country"])
        return df.loc[df["country"].astype(str).isin(codes), KEY].tolist() or no_update


def make_cluster_view(df):
    return ClusterView("Kinds of national fleets", "cluster-view", df)
