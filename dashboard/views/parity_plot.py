"""Parity plot: can the 2017 generation estimates be trusted? (T3.1, D19)

Every plant that has both values: WRI's estimate on x, the reported value on y, both on
log axes over the same range. Two values of one quantity compare best as position on a
common scale: on the dark y = x line they are equal, and inside the grey band the estimate
is within 25% of the reported value.

Colour = fuel group, as in every view. The estimation method is neither a colour (that
would be a second meaning for hue) nor a filter (only the input panel filters, D12): the
"Select method" menu selects the plants WRI estimated with one method, so they are
highlighted here and in every other view.

The note counts what is not drawn: plants with a value of zero or less (no place on a log
axis), and plants with a reported value but no estimate.

Traces:  0 the band   1 the y = x line   2 all plants   3 the selected plants on top
"""

import numpy as np
import plotly.graph_objects as go
from dash import Input, Output, Patch, dcc, no_update

from ..config import (FUEL_RANGE, FUEL_SCALE, OUTLINE_COLOR,
                      outline_width)
from ..data import KEY
from ..selection import STORE_ID, ids_from_selected_data
from .base import FONT, TITLE_FONT, View

METHOD_ID = "parity-method"
ESTIMATED, REPORTED = "estimated_generation_gwh_2017", "generation_gwh_2017"
METHOD = "estimated_generation_note_2017"
# WRI's model names, in the words of their documentation (data/README.txt).
METHODS = {
    "CAPACITY-FACTOR-V1": "Average capacity factor",
    "HYDRO-V1": "Hydro model",
    "WIND-V1": "Wind model",
    "SOLAR-V1": "Solar model",
    "SOLAR-V1-NO-AGE": "Solar model, age unknown",
}
LIMITS = (1e-3, 1e5)  # GWh, the same on both axes
BAND = 0.25
MARKER_SIZE, OPACITY = 4, 0.6
HOVER = "%{text}<br>%{customdata}<br>estimated %{x:,.3~g} GWh<br>reported %{y:,.3~g} GWh<extra></extra>"


def _both(df):
    return df[df[ESTIMATED].notna() & df[REPORTED].notna()]


def _drawable(df):
    return df[(df[ESTIMATED] > 0) & (df[REPORTED] > 0)]


def _note(df):
    both, shown = _both(df), _drawable(df)
    if not len(both):
        return "No plant in the filter has both a reported and an estimated value"
    usa = (both["country"] == "USA").mean()
    no_estimate = int((df[REPORTED].notna() & df[ESTIMATED].isna()).sum())
    return (f"{len(shown):,} plants drawn · {100 * usa:.0f}% of the plants with both values are in the USA<br>"
            f"not drawn: {len(both) - len(shown):,} with a value ≤ 0, {no_estimate:,} without an estimate")


class ParityPlot(View):
    events = ("selectedData", (METHOD_ID, "value"))
    card_class = "card-third"

    def make_controls(self):
        return [dcc.Dropdown(id=METHOD_ID, placeholder="Select method", clearable=False,
                             options=[{"label": name, "value": key} for key, name in METHODS.items()],
                             className="method-dropdown")]

    def build(self, df, ctrl, selection):
        lo, hi = LIMITS
        shown = _drawable(df).sort_values("draw_order")
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=[lo, hi, hi, lo], fill="toself", mode="lines", hoverinfo="skip",
                                 y=[lo * (1 - BAND), hi * (1 - BAND), hi * (1 + BAND), lo * (1 + BAND)],
                                 fillcolor="#e3e3e3", line=dict(width=0), showlegend=False))
        fig.add_trace(go.Scatter(x=[lo, hi], y=[lo, hi], mode="lines", hoverinfo="skip",
                                 line=dict(color="#555", width=1), showlegend=False))
        fig.add_trace(go.Scattergl(
            x=shown[ESTIMATED].to_numpy("float32"), y=shown[REPORTED].to_numpy("float32"),
            customdata=shown[KEY], text=shown["hover_name"], mode="markers", showlegend=False,
            marker=dict(size=MARKER_SIZE, opacity=OPACITY, color=shown["fuel_code"].to_numpy("int8"),
                        **FUEL_RANGE, colorscale=FUEL_SCALE),
            hovertemplate=HOVER,
        ))
        fig.add_trace(go.Scattergl(
            x=[], y=[], customdata=[], text=[], mode="markers", showlegend=False,
            marker=dict(size=MARKER_SIZE + 2, color=[], **FUEL_RANGE, colorscale=FUEL_SCALE,
                        line=dict(color=OUTLINE_COLOR, width=0)),
            hovertemplate=HOVER,
        ))
        axis = dict(type="log", range=np.log10(LIMITS).tolist(), gridcolor="#eee", zeroline=False,
                    dtick=2, exponentformat="power")
        fig.update_layout(
            font=FONT, dragmode="select", hovermode="closest", plot_bgcolor="white",
            margin=dict(l=50, r=8, t=6, b=60), uirevision="parity",
            xaxis=dict(**axis, title=dict(text="Estimated generation 2017 (GWh)<br>"
                                               f"<span style='font-size:10px;color:#555'>{_note(df)}</span>", font=TITLE_FONT)),
            yaxis=dict(**axis, title=dict(text="Reported (GWh)", font=TITLE_FONT)),
            annotations=[dict(x=4.6, y=4.6, xref="x", yref="y", text="equal, band ±25%", showarrow=False,
                              xanchor="right", yanchor="bottom", xshift=-14, font=dict(size=10, color="#555"))],
        )
        self._apply(fig, df, selection)
        return fig

    def highlight(self, df, ctrl, selection):
        patch = Patch()
        self._apply(patch, df, selection)
        self.clear_other_brush(patch, selection)
        return patch

    def _apply(self, fig, df, selection):
        base, top = fig["data"][2], fig["data"][3]
        shown = _drawable(df).sort_values("draw_order")
        self.show_plants(base, shown, selection, OPACITY)
        sub = shown[self.selected_mask(shown, selection)]
        self.show_selected(top, sub, ESTIMATED, REPORTED)
        top["marker"]["line"]["width"] = outline_width(len(sub))

    def ids_from_event(self, prop, data, df, ctrl):
        if prop == METHOD_ID:
            return df.loc[df[METHOD] == data, KEY].tolist() or no_update if data else no_update
        return ids_from_selected_data(data)

    def register_callbacks(self, app):
        # The menu is an action, not a state: empty it again when the selection changes to
        # something else, so that it never names a method that is not what is highlighted.
        app.clientside_callback(
            """function (selection) {
                var own = selection && selection.source === "%s" && selection.kind === "click";
                return own ? window.dash_clientside.no_update : null;
            }""" % self.graph_id,
            Output(METHOD_ID, "value"), Input(STORE_ID, "data"), prevent_initial_call=True)


def make_parity_plot(df):
    return ParityPlot("Estimated and reported output", "parity-plot", df)
