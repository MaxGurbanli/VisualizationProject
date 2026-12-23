"""Scatterplot with selectable axes (T2.2, T3.1, D18).

X and Y are chosen from dropdowns over the quantitative attributes (A3 ex. 2b, 2c),
each with its own log toggle. Colour = fuel group. When an axis shows an attribute
that mixes reported and estimated generation (data.MIXED_SOURCE), marker shape says
which one each plant has (circle vs x), so measurement and model output are never
mixed unmarked (D6, D30); otherwise all markers are circles. Plants that cannot be drawn (missing value,
or zero/negative on a log axis) are counted on the plot (D7).

Points are drawn in a fixed random order, so that no fuel group hides the others by being
drawn last (D33).

Trace layout (fixed, so patches can address traces by index):
  0..2  one Scattergl trace per generation source, all fuel groups in it (a scalar symbol
        per trace, since Plotly validates a per-point symbol array slowly)
  3     overlay: the selected plants, fuel colour with a dark outline (D13)
"""

import numpy as np
import plotly.graph_objects as go
from dash import Input, Output, Patch, State, ctx, dcc, html

from ..config import (FUEL_RANGE, FUEL_SCALE, OUTLINE_COLOR,
                      OUTLINE_WIDTH, SOURCE_SYMBOL, outline_width)
from ..data import KEY, LOG_BY_DEFAULT, MIXED_SOURCE, QUANT_ATTRIBUTES
from .base import FONT, TITLE_FONT, View

X_ID, Y_ID, LOG_ID = "scatter-x", "scatter-y", "scatter-log"
DEFAULT_X, DEFAULT_Y = "capacity_mw", "generation_2017_best"
SOURCES = ("reported", "estimated", None)
OVERLAY = len(SOURCES)
MARKER_SIZE = 4
OPACITY = 0.7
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


def _by_source(plants):
    """[(source, its plants in the random draw order)], one entry per trace."""
    source = plants["generation_2017_source"]
    return [(src, plants[source.isna() if src is None else source == src].sort_values("draw_order"))
            for src in SOURCES]


def _hover(x, y):
    return ("%{text}<br>%{customdata}<br>"
            f"{QUANT_ATTRIBUTES[x]}: %{{x:,.3~g}}<br>{QUANT_ATTRIBUTES[y]}: %{{y:,.3~g}}"
            "<extra></extra>")


class Scatterplot(View):
    card_class = "card-third"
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
        shown = _drawable(df, x, y, log)
        fig = go.Figure()
        for src, sub in _by_source(shown):
            fig.add_trace(go.Scattergl(
                x=sub[x].to_numpy("float32"), y=sub[y].to_numpy("float32"), customdata=sub[KEY],
                text=sub["hover_name"], mode="markers", showlegend=False,
                marker=dict(size=MARKER_SIZE, opacity=OPACITY,
                            color=sub["fuel_code"].to_numpy("int8"), **FUEL_RANGE,
                            colorscale=FUEL_SCALE,
                            symbol=SOURCE_SYMBOL[src] if mixed else SOURCE_SYMBOL["reported"]),
                hovertemplate=hover,
            ))
        fig.add_trace(go.Scattergl(
            x=[], y=[], customdata=[], text=[], mode="markers", showlegend=False,
            marker=dict(size=MARKER_SIZE + 2, color=[], **FUEL_RANGE, colorscale=FUEL_SCALE,
                        line=dict(color=OUTLINE_COLOR, width=OUTLINE_WIDTH)),
            hovertemplate=hover,
        ))
        n_hidden = len(df) - len(shown)
        note = (f"{n_hidden:,} plants not drawn (no value, or ≤ 0 on a log axis)"
                + ("<br>● reported  ✕ estimated generation" if mixed else ""))
        fig.update_layout(
            font=FONT, dragmode="select",
            margin=dict(l=50, r=8, t=6, b=60 if mixed else 46),
            xaxis=dict(title=dict(text=f"{x_label}<br><span style='{NOTE_STYLE}'>{note}</span>", font=TITLE_FONT),
                       type="log" if "x" in log else "linear"),
            yaxis=dict(title=dict(text=y_label, font=TITLE_FONT), type="log" if "y" in log else "linear"),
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
        patch = Patch()
        self._apply(patch, _drawable(df, x, y, log), x, y, selection, mixed)
        self.clear_other_brush(patch, selection)
        return patch

    def _apply(self, fig, shown, x, y, selection, mixed):
        """Set dimming and the overlay; fig is a go.Figure or a Patch (same indexing)."""
        data = fig["data"]
        for i, (_src, plants) in enumerate(_by_source(shown)):
            self.show_plants(data[i], plants, selection, OPACITY)
        sub = shown[self.selected_mask(shown, selection)]
        self.show_selected(data[OVERLAY], sub, x, y)
        data[OVERLAY]["marker"]["symbol"] = _symbols(sub, mixed)
        data[OVERLAY]["marker"]["line"]["width"] = outline_width(len(sub))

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
    return Scatterplot("Output and size", "scatterplot", df)
