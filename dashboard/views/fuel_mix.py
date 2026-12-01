"""Fuel mix per country: horizontal stacked bars of installed capacity (T1, T3, D16).

Categorical distribution idiom for A3 ex. 2d (fuel group per country). Segments in
the order Renewable, Fossil, Nuclear, Residual, so the renewable segment sits on
the common baseline (only the first segment is aligned). Countries sorted by total
capacity in the current filter, top N shown. Toggle: absolute MW or 100%.

Each fuel group has two traces, stacked next to each other: the selected part of
the segment (fuel colour, dark outline) and the rest (fuel colour without a
selection, light grey with one), so a selection shows up as a part of each bar.
  trace 2*i     selected part of fuel group i
  trace 2*i+1   rest of fuel group i

Linking: a click on a segment selects that country's plants of that fuel group
(within the current filter).
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Patch, dcc, html, no_update

from ..config import CONTEXT_COLOR, FUEL_COLORS, OUTLINE_COLOR, OUTLINE_WIDTH
from ..data import FUEL_GROUPS, KEY
from .base import View

MODE_ID, TOP_ID = "fuelmix-mode", "fuelmix-top"


def _table(df, selection, top):
    """Countries shown (largest first), and per (country, group) total and selected MW."""
    totals = df.groupby("country_long", observed=True)["capacity_mw"].sum().sort_values(ascending=False)
    countries = list(totals.index[:top])
    shown = df[df["country_long"].isin(countries)]
    sel = shown["capacity_mw"].where(View.selected_mask(shown, selection), 0.0)
    t = (shown.assign(sel_mw=sel)
         .groupby(["country_long", "fuel_group"], observed=False)
         .agg(mw=("capacity_mw", "sum"), sel_mw=("sel_mw", "sum")))
    index = pd.MultiIndex.from_product([countries, FUEL_GROUPS], names=["country_long", "fuel_group"])
    t = t.reindex(index, fill_value=0.0)
    return countries, t, totals.reindex(countries), len(totals)


class FuelMix(View):
    events = ("clickData",)
    remove_buttons = ("lasso2d", "select2d")  # bars are selected by clicking
    control_specs = ((MODE_ID, "value", "abs"), (TOP_ID, "value", 15))

    def make_controls(self):
        return [
            dcc.RadioItems(id=MODE_ID, options=[{"label": "MW", "value": "abs"},
                                                {"label": "100%", "value": "pct"}],
                           value="abs", inline=True, className="inline-check"),
            html.Label("Countries", htmlFor=TOP_ID),
            dcc.Dropdown(id=TOP_ID, options=[{"label": f"top {n}", "value": n} for n in (10, 15, 25, 40)],
                         value=15, clearable=False, className="small-dropdown"),
        ]

    def build(self, df, ctrl, selection):
        countries, t, totals, n_countries = _table(df, selection, ctrl[TOP_ID])
        fig = go.Figure()
        for group in FUEL_GROUPS:
            for part in ("selected", "rest"):
                fig.add_trace(go.Bar(
                    y=countries, x=[0] * len(countries), orientation="h", name=group,
                    legendgroup=group, showlegend=part == "selected",
                    marker=dict(color=FUEL_COLORS[group],
                                line=dict(color="white", width=1)),
                    hovertemplate="%{y}<br>" + group + ": %{customdata[2]:,.0f} MW"
                                  " (%{customdata[3]:.0f}% of the country)"
                                  + ("<br>selected: %{customdata[4]:,.0f} MW" if part == "selected" else "")
                                  + "<extra></extra>",
                ))
        pct = ctrl[MODE_ID] == "pct"
        note = (f"{len(countries)} of {n_countries} countries, by total capacity"
                if n_countries > len(countries) else f"{n_countries} countries")
        fig.update_layout(
            barmode="stack", bargap=0.25, dragmode=False,
            margin=dict(l=10, r=10, t=10, b=58),
            xaxis=dict(title=dict(text=("Share of the country's capacity (%)" if pct
                                        else "Installed capacity (MW)")
                                  + f"<br><span style='font-size:11px;color:#555'>{note}"
                                    " · click a segment to select its plants</span>"),
                       gridcolor="#eee", range=[0, 100] if pct else None, fixedrange=True),
            yaxis=dict(categoryorder="array", categoryarray=countries, autorange="reversed",
                       automargin=True, fixedrange=True),
            legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, itemclick=False,
                        itemdoubleclick=False),
            plot_bgcolor="white",
        )
        self._apply(fig, countries, t, totals, pct, selection)
        return fig

    def highlight(self, df, ctrl, selection):
        countries, t, totals, _n = _table(df, selection, ctrl[TOP_ID])
        patch = Patch()
        self._apply(patch, countries, t, totals, ctrl[MODE_ID] == "pct", selection)
        return patch

    def _apply(self, fig, countries, t, totals, pct, selection):
        data = fig["data"]
        scale = (100.0 / totals.to_numpy()) if pct else np.ones(len(countries))
        scale = np.where(np.isfinite(scale), scale, 0.0)
        for i, group in enumerate(FUEL_GROUPS):
            g = t.xs(group, level="fuel_group").reindex(countries)
            mw, sel = g["mw"].to_numpy(), g["sel_mw"].to_numpy()
            share = np.nan_to_num(mw * 100.0 / totals.to_numpy())
            custom = [[c, group, m, s, sm] for c, m, s, sm in zip(countries, mw, share, sel)]
            # selected part
            data[2 * i]["x"] = (sel * scale).tolist()
            data[2 * i]["customdata"] = custom
            data[2 * i]["marker"]["line"] = dict(color=OUTLINE_COLOR, width=OUTLINE_WIDTH) if selection \
                else dict(color="white", width=1)
            # rest
            data[2 * i + 1]["x"] = ((mw - sel) * scale).tolist()
            data[2 * i + 1]["customdata"] = custom
            data[2 * i + 1]["marker"]["color"] = CONTEXT_COLOR if selection else FUEL_COLORS[group]

    def ids_from_event(self, prop, data, df, ctrl):
        if not data or not data.get("points"):
            return no_update
        custom = data["points"][0].get("customdata")
        if not custom:
            return no_update
        country, group = custom[0], custom[1]
        ids = df.loc[(df["country_long"] == country) & (df["fuel_group"] == group), KEY].tolist()
        return ids or no_update


def make_fuel_mix(df):
    return FuelMix("Fuel mix per country", "fuel-mix", df)
