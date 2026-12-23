"""Fuel mix per country: horizontal stacked bars of installed capacity (T1.1, T1.3, D16).

One bar per country, sorted by total capacity in the current filter, one segment per fuel
group. Toggle: absolute MW or 100%.

Only the first segment starts on the common baseline and can be compared precisely between
countries (Munzner p.151). Renewable comes first by default; the "Baseline" menu moves any
other fuel group there (reconfigure, D37).

All countries are in the chart and VISIBLE_ROWS of them are in view. Scrolling or dragging
moves along the country axis (explore, D24); the MW axis stays fixed, so bars keep their
scale. assets/fuelmix_scroll.js turns the mouse wheel into scrolling.

Each fuel group has two traces, stacked next to each other: the selected part of the
segment (fuel colour, dark outline) and the rest (fuel colour without a selection, light
grey with one), so a selection shows up as a part of each bar.
  trace 2*i     selected part of the i-th group in the current stacking order
  trace 2*i+1   rest of that group

Linking: a click on a segment selects that country's plants of that fuel group
(within the current filter).
"""

import numpy as np
import plotly.graph_objects as go
from dash import Patch, dcc, html, no_update

from ..config import CONTEXT_COLOR, FUEL_COLORS, OUTLINE_COLOR, OUTLINE_WIDTH
from ..data import FUEL_GROUPS, KEY
from .base import FONT, TITLE_FONT, View

MODE_ID, BASELINE_ID = "fuelmix-mode", "fuelmix-baseline"
VISIBLE_ROWS = 14


def _stack_order(baseline):
    """The fuel groups in stacking order: the chosen one first, the others as always."""
    return [baseline] + [g for g in FUEL_GROUPS if g != baseline]


def _table(df, selection):
    """Countries (largest first) and two arrays [country, fuel group]: total and selected MW.

    np.bincount on one code per (country, fuel group) replaces a pandas group-by, which
    was the slowest part of this view.
    """
    country, fuel, mw = df["country_long"].cat, df["fuel_code"].to_numpy(), df["capacity_mw"].to_numpy()
    n = len(country.categories)
    cell = country.codes.to_numpy().astype(int) * len(FUEL_GROUPS) + fuel
    size = n * len(FUEL_GROUPS)
    total = np.bincount(cell, weights=mw, minlength=size).reshape(n, -1)
    selected = np.bincount(cell, weights=mw * View.selected_mask(df, selection).to_numpy(),
                           minlength=size).reshape(n, -1)
    sums = total.sum(axis=1)
    order = np.argsort(-sums, kind="stable")
    order = order[sums[order] > 0]
    return [str(country.categories[i]) for i in order], total[order], selected[order]


class FuelMix(View):
    events = ("clickData",)
    tools = (("pan2d", "resetScale2d"),)
    control_specs = ((MODE_ID, "value", "abs"), (BASELINE_ID, "value", FUEL_GROUPS[0]))
    card_class = "card-fuel"

    def make_controls(self):
        return [
            dcc.RadioItems(id=MODE_ID, options=[{"label": "MW", "value": "abs"},
                                                {"label": "100%", "value": "pct"}],
                           value="abs", inline=True, className="inline-check"),
            html.Label("Baseline", htmlFor=BASELINE_ID),
            dcc.Dropdown(id=BASELINE_ID, options=FUEL_GROUPS, value=FUEL_GROUPS[0], clearable=False,
                         searchable=False, className="small-dropdown"),
        ]

    def build(self, df, ctrl, selection):
        countries, total, _selected = _table(df, selection)
        groups = _stack_order(ctrl[BASELINE_ID])
        fig = go.Figure()
        for group in groups:
            for part in ("selected", "rest"):
                fig.add_trace(go.Bar(
                    y=countries, x=[0] * len(countries), orientation="h", name=group,
                    showlegend=False,
                    marker=dict(color=FUEL_COLORS[group],
                                line=dict(color="white", width=1)),
                    hovertemplate="%{y}<br>" + group + ": %{customdata[2]:,.0f} MW"
                                  " (%{customdata[3]:.0f}% of the country)"
                                  + ("<br>selected: %{customdata[4]:,.0f} MW" if part == "selected" else "")
                                  + "<extra></extra>",
                ))
        pct = ctrl[MODE_ID] == "pct"
        # At least one (empty) row: on an axis of length zero Plotly fails, and the graph then
        # ignores every later update.
        rows = min(VISIBLE_ROWS, max(len(countries), 1))
        largest = float(total.sum(axis=1).max()) if len(countries) else 1.0
        fig.update_layout(
            font=FONT, barmode="stack", bargap=0.2, dragmode="pan", hovermode="closest",
            margin=dict(l=10, r=10, t=4, b=46),
            xaxis=dict(title=dict(text=("Share of the country's capacity (%)" if pct
                                        else "Installed capacity (MW)")
                                  + f"<br><span style='font-size:10px;color:#555'>{len(countries)} countries, "
                                    "largest first: scroll for more · click a segment to select its plants</span>",
                                  font=TITLE_FONT),
                       gridcolor="#eee", range=[0, 100] if pct else [0, 1.03 * largest], fixedrange=True),
            yaxis=dict(categoryorder="array", categoryarray=countries, range=[rows - 0.5, -0.5],
                       minallowed=-0.5, maxallowed=max(len(countries), 1) - 0.5, tickmode="linear", dtick=1,
                       tickfont=dict(size=10), automargin=True),
            # Scrolling survives a change of baseline or unit, but starts at the top again
            # when a filter changes the list of countries.
            uirevision=f"{len(countries)}-{countries[:3]}",
            plot_bgcolor="white",
        )
        self._apply(fig, df, ctrl, selection)
        return fig

    def highlight(self, df, ctrl, selection):
        patch = Patch()
        self._apply(patch, df, ctrl, selection)
        return patch

    def _apply(self, fig, df, ctrl, selection):
        countries, total, selected = _table(df, selection)
        share = 100.0 * total / np.maximum(total.sum(axis=1, keepdims=True), 1e-9)
        scale = (100.0 / np.maximum(total.sum(axis=1), 1e-9) if ctrl[MODE_ID] == "pct"
                 else np.ones(len(countries)))
        for i, group in enumerate(_stack_order(ctrl[BASELINE_ID])):
            g = FUEL_GROUPS.index(group)
            mw, sel = total[:, g], selected[:, g]
            custom = [[c, group, round(m, 1), round(s, 1), round(sm, 1)]
                      for c, m, s, sm in zip(countries, mw.tolist(), share[:, g].tolist(), sel.tolist())]
            chosen, rest = fig["data"][2 * i], fig["data"][2 * i + 1]
            chosen["x"] = (sel * scale).round(3).tolist()
            chosen["customdata"] = custom
            chosen["marker"]["line"] = (dict(color=OUTLINE_COLOR, width=OUTLINE_WIDTH) if selection
                                        else dict(color="white", width=1))
            rest["x"] = ((mw - sel) * scale).round(3).tolist()
            rest["customdata"] = custom
            rest["marker"]["color"] = CONTEXT_COLOR if selection else FUEL_COLORS[group]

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
