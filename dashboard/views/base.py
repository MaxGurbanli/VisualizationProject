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
  events         graph properties that write the selection
  control_specs  list of (component id, property, default) for the view's controls
  make_controls  the control components shown above the graph
df is always the filtered data (data.apply_filters), ctrl a dict {component id: value}.
"""

from dash import dcc, html, no_update

from ..config import FUEL_COLORS
from ..data import FUEL_GROUPS, KEY
from ..selection import ids_from_selected_data

GRAPH_CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["autoScale2d", "toImage"]}


class View(html.Div):
    events = ("selectedData",)
    control_specs = ()
    remove_buttons = ()  # extra Plotly modebar buttons to hide, e.g. "lasso2d"
    highlights = True  # False: highlight() is never called (the view shows the selection itself)

    def __init__(self, title, graph_id, default_df):
        self.title = title
        self.graph_id = graph_id
        ctrl = {cid: default for cid, _prop, default in self.control_specs}
        figure = self.build(default_df, ctrl, None)
        super().__init__(
            className="graph_card",
            children=[
                html.Div(className="card-header",
                         children=[html.H6(title), html.Div(className="card-controls",
                                                            children=self.make_controls())]),
                self.make_graph(figure),
            ],
        )

    def make_graph(self, figure):
        """The graph component of the card; a view may wrap it (the map adds a layer)."""
        return dcc.Graph(id=self.graph_id, figure=figure, config=self.graph_config(),
                         className="card-graph")

    def graph_config(self):
        return {**GRAPH_CONFIG, "modeBarButtonsToRemove":
                GRAPH_CONFIG["modeBarButtonsToRemove"] + list(self.remove_buttons)}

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
    @staticmethod
    def add_fuel_legend(fig, trace_cls, **empty):
        """Legend-only traces in the fixed fuel colours, added after all data traces.

        The data traces turn grey while a selection exists, and a legend drawn from
        them would turn grey too; these empty traces keep the key readable.
        """
        for group in FUEL_GROUPS:
            fig.add_trace(trace_cls(**empty, mode="markers", name=group, hoverinfo="skip",
                                    marker=dict(color=FUEL_COLORS[group], size=9)))

    @staticmethod
    def selected_mask(df, selection):
        """Boolean Series: which rows of df are in the selection (all False if none)."""
        if selection is None:
            return df[KEY].isin(())
        return df[KEY].isin(selection["ids"])

    def brush_outdated(self, selection):
        """True if a brush rectangle in this view no longer matches the selection: after
        a selection in another view, or after a click in this view."""
        return (selection is None or selection["source"] != self.graph_id
                or selection.get("kind") == "click")

    def clear_other_brush(self, patch, selection):
        """Remove a brush rectangle here that no longer matches the selection."""
        if self.brush_outdated(selection):
            patch["layout"]["selections"] = []
