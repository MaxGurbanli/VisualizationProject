"""Parallel coordinates: the profile of each country over six attributes (T1.1, T2.1, D20).

One line per country and one axis per quantitative attribute. The idiom scales to hundreds
of items but not thousands (Munzner p.164), so the lines are countries and not the 34,936
plants. Only countries with enough known values are drawn (data.MIN_PLANTS etc.); the
others are left out and not given invented values, and the note says so.

Axes: patterns show only between neighbouring axes, so renewable share, year and plant size
come first, the three attributes of hypothesis H1, and any axis can be dragged elsewhere.
Plant size and total capacity are skewed. Plotly has no logarithmic parallel axis, so the
logarithm is drawn and the ticks show MW.

Linking: brushing a range on one or more axes selects the plants (in the filter) of the
countries inside all ranges. A country's line is highlighted when it holds a selected
plant, the same rule as the map's share mode. Selected lines are dark, the rest light grey.

The user can drag axes, and Plotly keeps that order only in the browser. The browser sends
the axes in their current order with every change (selection.py, _AXES_AND_RANGES), and
build() uses it, so an update never undoes the user's order.
"""

import numpy as np
import plotly.graph_objects as go
from dash import html, no_update

from ..config import CONTEXT_COLOR, COUNTRY_COLOR, COUNTRY_COLOR_REST
from ..data import KEY, country_table, eligible_countries
from .base import FONT, View

GRAPH_ID = "parallel-coordinates"
AXES_ID = f"{GRAPH_ID}-brushed"

# attribute: (label, logarithmic, factor to the shown unit)
ATTRIBUTES = {
    "renewable_share": ("Renewable<br>share (%)", False, 100),
    "mean_year": ("Mean known<br>year", False, 1),
    "median_mw": ("Median plant<br>size (MW)", True, 1),
    "median_cf": ("Median capa-<br>city factor", False, 1),
    "total_mw": ("Total capa-<br>city (MW)", True, 1),
    "unknown_year_share": ("Year un-<br>known (%)", False, 100),
}
LOG_TICKS = {1: "1", 10: "10", 100: "100", 1000: "1k", 10_000: "10k", 100_000: "100k", 1_000_000: "1M"}


def axis_values(countries, attribute):
    """The attribute as drawn: in its shown unit, as a base-10 logarithm on a log axis."""
    _label, log, factor = ATTRIBUTES[attribute]
    values = countries[attribute].to_numpy(float) * factor
    return np.log10(values) if log else values


def _ranges(brushed):
    """Plotly gives one [lo, hi], or a list of them when an axis has several brushes."""
    if not brushed:
        return []
    return brushed if isinstance(brushed[0], list) else [brushed]


def countries_in_ranges(countries, axes):
    """Countries inside the brushed ranges of every axis (several on one axis mean 'or')."""
    inside = np.ones(len(countries), bool)
    for axis in axes:
        ranges = _ranges(axis["range"])
        if ranges and axis["name"] in ATTRIBUTES:
            v = axis_values(countries, axis["name"])
            inside &= np.any([(v >= lo) & (v <= hi) for lo, hi in ranges], axis=0)
    return countries[inside]


class ParallelCoordinates(View):
    events = ("restyleData",)
    extra_states = ((AXES_ID, "data"),)
    card_class = "card-half"
    tools = ()

    def make_controls(self):
        return [html.Span("Drag along an axis to select countries, drag its name to move it",
                          className="note")]

    def build(self, df, ctrl, selection):
        axes = ctrl.get(AXES_ID) or [{"name": a, "range": None} for a in ATTRIBUTES]
        own = not self.brush_outdated(selection)  # the brushes made the current selection
        countries = eligible_countries(df)
        holds = set(df.loc[self.selected_mask(df, selection), "country"].astype(str).unique())
        chosen = countries["country"].isin(holds).to_numpy()
        # Selected lines last, so that they are drawn over the grey ones.
        countries = countries.iloc[np.argsort(chosen, kind="stable")]
        lit = np.sort(chosen) if selection else np.ones(len(countries), bool)

        everyone = country_table()[country_table()["eligible"]]
        dimensions = []
        for axis in axes:
            label, log, _factor = ATTRIBUTES[axis["name"]]
            # The range is that of all eligible countries, so an axis does not rescale when
            # a filter changes which countries are shown.
            full = axis_values(everyone, axis["name"])
            pad = 0.02 * (full.max() - full.min())
            d = dict(name=axis["name"], label=label, values=axis_values(countries, axis["name"]).round(4),
                     range=[float(full.min() - pad), float(full.max() + pad)])
            if log:
                ticks = [v for v in LOG_TICKS if full.min() <= np.log10(v) <= full.max()]
                d.update(tickvals=[float(np.log10(v)) for v in ticks], ticktext=[LOG_TICKS[v] for v in ticks])
            elif axis["name"] == "mean_year":
                d.update(tickformat="d")
            if own and axis["range"]:
                d["constraintrange"] = axis["range"]
            dimensions.append(d)

        fig = go.Figure(go.Parcoords(
            dimensions=dimensions,
            line=dict(color=lit.astype(int), cmin=0, cmax=1,
                      colorscale=[[0, CONTEXT_COLOR], [1, COUNTRY_COLOR if selection else COUNTRY_COLOR_REST]]),
            unselected=dict(line=dict(color=CONTEXT_COLOR, opacity=0.35)),
            labelfont=dict(size=11), tickfont=dict(size=10), rangefont=dict(size=1, color="rgba(0,0,0,0)"),
        ))
        n_filter = df["country"].nunique()
        fig.update_layout(
            font=FONT, margin=dict(l=44, r=36, t=42, b=26),
            annotations=[dict(text=f"{len(countries)} of {n_filter} countries: ≥ 10 plants, ≥ 5 known years and "
                                   "≥ 5 capacity factors (UK, Australia and Mexico report no year)",
                              xref="paper", yref="paper", x=0, y=0, yshift=-24, xshift=-34, xanchor="left",
                              yanchor="bottom", showarrow=False, font=dict(size=10, color="#555"))],
        )
        return fig

    def highlight(self, df, ctrl, selection):
        # 72 lines: a full figure is small, and it carries the axis order and the brushes.
        return self.build(df, ctrl, selection)

    def ids_from_event(self, prop, axes, df, ctrl):
        if not axes:
            return no_update
        if not any(a["range"] for a in axes):
            return None  # the last brush was removed
        chosen = countries_in_ranges(eligible_countries(df), axes)
        return df.loc[df["country"].astype(str).isin(set(chosen["country"])), KEY].tolist() or None


def make_parallel_coordinates(df):
    return ParallelCoordinates("Country profiles", GRAPH_ID, df)
