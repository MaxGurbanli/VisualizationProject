"""Base class for a linked view: a card with a title, optional controls and one graph.

A view never keeps state between callbacks. Each callback gets the filter dict,
the view's own control values and the shared selection, and recomputes what it
needs from the data (filtering 35k rows takes a few ms), so several browser tabs
do not interfere.

Subclasses implement:
  build(df, ctrl, selection) -> go.Figure   full figure, highlight already applied
  highlight(df, ctrl, selection) -> Patch   only the highlight changes (D8)
  ids_from_event(prop, data, df, ctrl)      plant ids for a graph event, None for
                                            "the user cleared the selection here",
                                            or dash.no_update to ignore the event
and may override:
  events         what writes the selection: names of graph properties, or (component id,
                 property) for another component of the card, such as a button. The name
                 or id is the `prop` that ids_from_event gets.
  extra_states   list of (component id, property) read along with the controls, without
                 triggering anything
  control_specs  list of (component id, property, default) for the view's controls
  make_controls  the control components shown above the graph
df is always the filtered data (data.apply_filters), ctrl a dict {component id: value}.
"""

import base64

import numpy as np
import pandas as pd
from dash import dcc, html, no_update

from ..config import CONTEXT_COLOR, CONTEXT_OPACITY
from ..data import KEY, selection_mask
from ..selection import ids_from_selected_data

# Text size of all figures: seven views share one screen.
FONT = dict(size=11)
TITLE_FONT = dict(size=11)  # axis titles; Plotly would enlarge them

# Toolbar buttons of a graph. The list is explicit because Plotly's default toolbar also has
# a "Share chart" button, which uploads the chart's data to an outside service.
BRUSH_TOOLS = ("select2d", "lasso2d")
ZOOM_TOOLS = ("zoom2d", "pan2d", "resetScale2d")


def packed(values, dtype="f4"):
    """An array in Plotly's binary form: a third of the size of the numbers as text. Plotly
    packs the arrays of a go.Figure itself, but not those of a dash.Patch."""
    data = np.asarray(values, dtype=dtype).tobytes()
    return {"dtype": dtype, "bdata": base64.b64encode(data).decode("ascii")}


class View(html.Div):
    events = ("selectedData",)
    control_specs = ()
    extra_states = ()
    tools = (BRUSH_TOOLS, ZOOM_TOOLS)  # groups of toolbar buttons; () for no toolbar
    card_class = ""  # CSS class that gives the card its place in the grid

    def __init__(self, title, graph_id, default_df):
        self.title = title
        self.graph_id = graph_id
        ctrl = {cid: default for cid, _prop, default in self.control_specs}
        figure = self.build(default_df, ctrl, None)
        super().__init__(
            className=f"graph_card {self.card_class}",
            children=[
                html.Div(className="card-header",
                         children=[html.H6(title), html.Div(className="card-controls",
                                                            children=self.make_controls())]),
                self.make_graph(figure),
            ],
        )

    def make_graph(self, figure):
        """The graph component of the card; a view may wrap it, e.g. to add a legend."""
        return dcc.Graph(id=self.graph_id, figure=figure, config=self.graph_config(),
                         className="card-graph")

    def graph_config(self):
        if not self.tools:
            return {"displayModeBar": False}
        return {"displaylogo": False, "modeBarButtons": [list(group) for group in self.tools]}

    # -- to implement -------------------------------------------------------
    def make_controls(self):
        return []

    def register_callbacks(self, app):
        """Callbacks among the view's own controls, if any."""

    def build(self, df, ctrl, selection):
        raise NotImplementedError

    def highlight(self, df, ctrl, selection):
        raise NotImplementedError

    def ids_from_event(self, prop, data, df, ctrl):
        """Default: a brush or lasso over marks that carry the plant id as customdata."""
        if prop == "selectedData":
            return ids_from_selected_data(data)
        return no_update

    # -- helpers ------------------------------------------------------------
    @classmethod
    def show_plants(cls, trace, plants, selection, opacity):
        """Colour of all plants of a WebGL trace: by fuel group, or grey context if there
        is a selection. plants has the rows of the trace, in the trace's order.

        The grey is one constant and not a colour per point, because Plotly turns every
        value of a colour array into a colour, which takes 110 ms for 35,000 points."""
        trace["marker"]["color"] = CONTEXT_COLOR if selection else packed(plants["fuel_code"], "i1")
        cls.set_opacity(trace, CONTEXT_OPACITY if selection else opacity)

    @classmethod
    def show_selected(cls, trace, plants, x, y):
        """Put the selected plants in the overlay trace, x and y being column names."""
        trace["x"], trace["y"] = packed(plants[x]), packed(plants[y])
        trace["customdata"] = plants[KEY].tolist()
        trace["text"] = plants["hover_name"].tolist()
        trace["marker"]["color"] = packed(plants["fuel_code"], "i1")
        cls.set_opacity(trace, 1)

    @staticmethod
    def set_opacity(trace, opacity):
        """Opacity of a WebGL trace, with Plotly's own selection styling switched off.

        The views show a selection themselves (grey context, selected marks on top), so
        brushed and unbrushed points get the same style. The empty selectedpoints list is
        needed: without it Plotly keeps the point numbers of an old brush, also after its
        rectangle is gone, and applies them to the next data, so points vanish. (It only
        takes effect with a new layout.selectionrevision, which selection.py sets.)
        """
        trace["marker"]["opacity"] = opacity
        trace["selected"] = trace["unselected"] = dict(marker=dict(opacity=opacity))
        trace["selectedpoints"] = []

    @staticmethod
    def selected_mask(df, selection):
        """Boolean Series: which rows of df are in the selection (all False if none).
        df is a part of get_data(), whose index is the row number."""
        return pd.Series(selection_mask(selection)[df.index], index=df.index)

    def brush_outdated(self, selection):
        """True if a brush rectangle in this view no longer matches the selection: after
        a selection in another view, or after a click in this view."""
        return (selection is None or selection["source"] != self.graph_id
                or selection.get("kind") == "click")

    def clear_other_brush(self, patch, selection):
        """Remove a brush rectangle here that no longer matches the selection."""
        if self.brush_outdated(selection):
            patch["layout"]["selections"] = []
