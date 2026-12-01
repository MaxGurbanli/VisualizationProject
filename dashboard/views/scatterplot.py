"""Scatterplot with selectable axes (T5, D18).

X and Y are chosen from dropdowns over the quantitative attributes (A3 ex. 2b, 2c),
each with its own log toggle. Colour = fuel group. When an axis shows an attribute
that mixes reported and estimated generation (data.MIXED_SOURCE), marker shape says
which one each plant has (circle vs x), so measurement and model output are never
mixed unmarked (D6, D30); otherwise all markers are circles. Plants that cannot be drawn (missing value,
or zero/negative on a log axis) are counted on the plot (D7).

Trace layout (fixed, so patches can address traces by index):
  0..11 one Scattergl trace per (fuel group, generation source); a scalar symbol
        per trace, since Plotly validates a per-point symbol array slowly (0.4 s)
  12    overlay: the selected plants, fuel colour with a dark outline (D13)
"""

import numpy as np
import plotly.graph_objects as go
from dash import Input, Output, Patch, State, ctx, dcc, html

from ..config import (CONTEXT_COLOR, CONTEXT_OPACITY, FUEL_COLORS, OUTLINE_COLOR,
                      OUTLINE_WIDTH, SOURCE_SYMBOL)
from ..data import FUEL_GROUPS, KEY, LOG_BY_DEFAULT, MIXED_SOURCE, QUANT_ATTRIBUTES
from .base import View

X_ID, Y_ID, LOG_ID = "scatter-x", "scatter-y", "scatter-log"
DEFAULT_X, DEFAULT_Y = "capacity_mw", "generation_2017_best"
SOURCES = ("reported", "estimated", None)
BASE_TRACES = [(g, src) for g in FUEL_GROUPS for src in SOURCES]
OVERLAY = len(BASE_TRACES)
MARKER_SIZE = 5
# Column actually plotted per attribute: commissioning year uses only reported years,
# since imputed years (fuel medians) would draw false vertical stripes (D10).
PLOT_COLUMN = {"commissioning_year": "commissioning_year_raw"}
NOTE_STYLE = "font-size:11px;color:#555"


def _drawable(df, x, y, log):
    ok = df[x].notna() & df[y].notna()
    if "x" in log:
        ok &= df[x] > 0
    if "y" in log:
        ok &= df[y] > 0
    return df[ok]


def _mixed(x, y):
    """True if an axis shows an attribute that mixes reported and estimated values."""
    return x in MIXED_SOURCE or y in MIXED_SOURCE


def _symbols(sub, mixed):
    if not mixed:
        return SOURCE_SYMBOL["reported"]
    src = sub["generation_2017_source"]
    return np.select([src == "reported", src == "estimated"],
                     [SOURCE_SYMBOL["reported"], SOURCE_SYMBOL["estimated"]],
                     SOURCE_SYMBOL[None]).tolist()


def _hover(x, y):
    return ("%{text}<br>%{customdata}<br>"
            f"{QUANT_ATTRIBUTES[x]}: %{{x:,.3~g}}<br>{QUANT_ATTRIBUTES[y]}: %{{y:,.3~g}}"
            "<extra>%{fullData.name}</extra>")


class Scatterplot(View):
    control_specs = (
        (X_ID, "value", DEFAULT_X),
        (Y_ID, "value", DEFAULT_Y),
        (LOG_ID, "value", ["x", "y"]),
    )

    def make_controls(self):
        options = [{"label": label, "value": col} for col, label in QUANT_ATTRIBUTES.items()]
        return [
            html.Label("X", htmlFor=X_ID),
            dcc.Dropdown(id=X_ID, options=options, value=DEFAULT_X, clearable=False,
                         className="axis-dropdown"),
            html.Label("Y", htmlFor=Y_ID),
            dcc.Dropdown(id=Y_ID, options=options, value=DEFAULT_Y, clearable=False,
                         className="axis-dropdown"),
            dcc.Checklist(id=LOG_ID, options=[{"label": "log X", "value": "x"},
                                              {"label": "log Y", "value": "y"}],
                          value=["x", "y"], inline=True, className="inline-check"),
        ]

    def build(self, df, ctrl, selection):
        x, y, log = ctrl[X_ID], ctrl[Y_ID], ctrl[LOG_ID] or []
        hover = _hover(x, y)
        mixed = _mixed(x, y)
        x_label, y_label = QUANT_ATTRIBUTES[x], QUANT_ATTRIBUTES[y]
        x, y = PLOT_COLUMN.get(x, x), PLOT_COLUMN.get(y, y)
        shown = _drawable(df, x, y, log)
        fig = go.Figure()
        source = shown["generation_2017_source"]
        for group, src in BASE_TRACES:
            in_src = source.isna() if src is None else source == src
            sub = shown[(shown["fuel_group"] == group) & in_src]
            fig.add_trace(go.Scattergl(
                x=sub[x], y=sub[y], customdata=sub[KEY], text=sub["name"],
                mode="markers", name=group, showlegend=False,
                marker=dict(size=MARKER_SIZE, color=FUEL_COLORS[group], opacity=0.7,
                            symbol=SOURCE_SYMBOL[src] if mixed else SOURCE_SYMBOL["reported"]),
                hovertemplate=hover,
            ))
        fig.add_trace(go.Scattergl(
            x=[], y=[], customdata=[], text=[], mode="markers", name="Selected",
            showlegend=False,
            marker=dict(size=MARKER_SIZE + 2, line=dict(color=OUTLINE_COLOR, width=OUTLINE_WIDTH)),
            hovertemplate=hover,
        ))
        self.add_fuel_legend(fig, go.Scattergl, x=[None], y=[None])
        n_hidden = len(df) - len(shown)
        reason = "missing" + (" or imputed year" if "commissioning_year_raw" in (x, y) else "")
        note = (f"{n_hidden:,} plants not drawn ({reason}, or ≤ 0 on a log axis)"
                + (" · ● reported  ✕ estimated generation" if mixed else ""))
        fig.update_layout(
            dragmode="select",
            margin=dict(l=55, r=10, t=10, b=58),
            xaxis=dict(title=dict(text=f"{x_label}<br><span style='{NOTE_STYLE}'>{note}</span>"),
                       type="log" if "x" in log else "linear"),
            yaxis=dict(title=y_label, type="log" if "y" in log else "linear"),
            legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, itemclick=False,
                        itemdoubleclick=False),
            uirevision=f"{x}-{y}-{'-'.join(sorted(log))}",
            plot_bgcolor="white",
        )
        fig.update_xaxes(gridcolor="#eee", zeroline=False)
        fig.update_yaxes(gridcolor="#eee", zeroline=False)
        self._apply(fig, shown, x, y, selection, mixed)
        return fig

    def highlight(self, df, ctrl, selection):
        x, y, log = ctrl[X_ID], ctrl[Y_ID], ctrl[LOG_ID] or []
        mixed = _mixed(x, y)
        x, y = PLOT_COLUMN.get(x, x), PLOT_COLUMN.get(y, y)
        patch = Patch()
        self._apply(patch, _drawable(df, x, y, log), x, y, selection, mixed)
        self.clear_other_brush(patch, selection)
        return patch

    def _apply(self, fig, shown, x, y, selection, mixed):
        """Set dimming and the overlay; fig is a go.Figure or a Patch (same indexing)."""
        data = fig["data"]
        for i, (group, _src) in enumerate(BASE_TRACES):
            data[i]["marker"]["color"] = CONTEXT_COLOR if selection else FUEL_COLORS[group]
            data[i]["marker"]["opacity"] = CONTEXT_OPACITY if selection else 0.7
            data[i]["selectedpoints"] = None
        sub = shown[self.selected_mask(shown, selection)]
        data[OVERLAY]["x"] = sub[x].tolist()
        data[OVERLAY]["y"] = sub[y].tolist()
        data[OVERLAY]["customdata"] = sub[KEY].tolist()
        data[OVERLAY]["text"] = sub["name"].tolist()
        data[OVERLAY]["marker"]["color"] = [FUEL_COLORS[g] for g in sub["fuel_group"]]
        data[OVERLAY]["marker"]["symbol"] = _symbols(sub, mixed)
        data[OVERLAY]["selectedpoints"] = None


    def register_callbacks(self, app):
        @app.callback(Output(LOG_ID, "value"), Input(X_ID, "value"), Input(Y_ID, "value"),
                      State(LOG_ID, "value"), prevent_initial_call=True)
        def default_log(x, y, log):
            """Choosing an attribute resets that axis to its default scale (log if skewed)."""
            log = set(log or [])
            axis, col = ("x", x) if ctx.triggered_id == X_ID else ("y", y)
            if col in LOG_BY_DEFAULT:
                log.add(axis)
            else:
                log.discard(axis)
            return sorted(log)


def make_scatterplot(df):
    return Scatterplot("Output against size", "scatterplot", df)
