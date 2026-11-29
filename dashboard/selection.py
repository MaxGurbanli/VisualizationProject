"""Shared selection that links all views.

One dcc.Store holds the current selection: None when nothing is selected,
otherwise {"source": <graph id of the view it was made in>, "ids": [plant ids]}
with ids from data.KEY. Every view writes to it (brush or click, see each view's
`events`) and every view reads it to highlight the same plants. So linking is
multi-directional: a selection in any view highlights in all the others (D12).

The input-panel filters (filters.py) are a separate store. A selection is a set
of plants and survives filter changes; plants that are filtered out are simply
not drawn.

Each view has one figure callback (register_callbacks below):
  - only the selection changed  -> view.highlight(...) returns a dash.Patch (D8)
  - filters or the view's own controls changed -> view.build(...) returns a new figure

Adding a view (see views/base.py):
  1. subclass View; give plant marks customdata=<plant id> (or map an event to
     plant ids in ids_from_event, as the bar views do),
  2. implement build(), highlight() and, if needed, ids_from_event(),
  3. add the view to the list in app.py.
"""

import time
from itertools import count

from dash import Input, Output, State, ctx, dcc, no_update

from .data import filtered_data
from .filters import FILTER_STORE_ID

STORE_ID = "selected-plants"
RESET_ID = "reset-selection"

# Each figure rebuild stamps the server time in the view's "built" store, and each
# selection records when it was made ("at") and whether it came from a brush or a
# click ("kind"). See update_selection for how empty events are judged.
_selection_revision = count(1)


def built_store_id(view):
    return f"{view.graph_id}-built"


def make_store(views):
    """The stores; put them once anywhere in the layout."""
    return [dcc.Store(id=STORE_ID, data=None)] + [
        dcc.Store(id=built_store_id(v), data=0) for v in views]


def ids_from_selected_data(selected_data):
    """Plant ids in a Plotly selectedData event, or None if the selection was cleared."""
    if not selected_data or not selected_data.get("points"):
        return None
    ids = {p["customdata"] for p in selected_data["points"]
           if isinstance(p.get("customdata"), str)}
    return sorted(ids) if ids else None


def _control_states(view):
    return [State(cid, prop) for cid, prop, _default in view.control_specs]


def _control_dict(view, values):
    return {cid: v for (cid, _prop, _d), v in zip(view.control_specs, values)}


def register_callbacks(app, views, timing_log=None):
    """Wire the stores to every view.

    timing_log: optional list; each figure callback appends (name, seconds) for testing speed.
    """
    event_inputs = [(v, prop) for v in views for prop in v.events]
    n_events = len(event_inputs)
    control_states = [s for v in views for s in _control_states(v)]
    by_id = {v.graph_id: v for v in views}
    control_slice, start = {}, 0
    for v in views:
        control_slice[v.graph_id] = slice(start, start + len(v.control_specs))
        start += len(v.control_specs)

    @app.callback(
        Output(STORE_ID, "data"),
        [Input(v.graph_id, prop) for v, prop in event_inputs] + [Input(RESET_ID, "n_clicks")],
        [State(FILTER_STORE_ID, "data"), State(STORE_ID, "data")]
        + [State(built_store_id(v), "data") for v in views] + control_states,
        prevent_initial_call=True,
    )
    def update_selection(*args):
        event_values = dict(zip(((v.graph_id, p) for v, p in event_inputs), args[:n_events]))
        filters, current = args[n_events + 1], args[n_events + 2]
        built_at = dict(zip(by_id, args[n_events + 3:n_events + 3 + len(views)]))
        control_values = list(args[n_events + 3 + len(views):])
        if ctx.triggered_id == RESET_ID:
            return None

        # A click on a mark can fire together with an empty selectedData from the
        # same graph; the click is what the user meant, so it goes first.
        triggered = sorted(ctx.triggered_prop_ids, key=lambda k: not k.endswith("clickData"))
        df = None
        for key in triggered:
            graph_id, prop = key.rsplit(".", 1)
            view = by_id[graph_id]
            ctrl = _control_dict(view, control_values[control_slice[graph_id]])
            if df is None:
                df = filtered_data(filters)
            ids = view.ids_from_event(prop, event_values[(graph_id, prop)], df, ctrl)
            if ids is no_update:
                continue
            if ids:
                kind = "click" if prop == "clickData" else "brush"
                return {"source": view.graph_id, "ids": list(ids), "kind": kind,
                        "at": time.time()}
            # An empty selection clears the store only when the user removed the brush
            # that made the current selection, i.e. when all of these hold:
            #  - it comes from the view that made the selection; otherwise it is the
            #    side effect of highlight() removing this view's old brush rectangle,
            #    and a brush in view A would be wiped out by view B straight away;
            #  - that selection was a brush; after a click there is no brush to remove,
            #    and a Plotly deselect that follows the click is ignored;
            #  - the view was not rebuilt after the selection was made; a rebuild
            #    (filter or control change) removes the brush and Plotly then reports
            #    an empty selection. Both times are server times, so a slow browser
            #    does not change the outcome.
            # The "Clear selection" button always clears.
            brush_still_shown = (
                current is not None
                and current["source"] == view.graph_id
                and current.get("kind") == "brush"
                and (built_at[graph_id] or 0) < current.get("at", 0)
            )
            if brush_still_shown:
                return None
        return no_update

    for view in views:
        _register_figure(app, view, timing_log)
        view.register_callbacks(app)


def _register_figure(app, view, timing_log):
    # Separate function so each callback closes over its own view.
    @app.callback(
        Output(view.graph_id, "figure"),
        Output(built_store_id(view), "data"),
        Input(FILTER_STORE_ID, "data"),
        Input(STORE_ID, "data"),
        [Input(cid, prop) for cid, prop, _d in view.control_specs],
        prevent_initial_call=True,
    )
    def update_figure(filters, selection, *control_values):
        start = time.perf_counter()
        df = filtered_data(filters)
        ctrl = _control_dict(view, control_values)
        if ctx.triggered_id == STORE_ID:
            out, built = view.highlight(df, ctrl, selection), no_update
        else:
            out, built = view.build(df, ctrl, selection), time.time()
            # A new selectionrevision drops Plotly's own state of an old brush.
            out.layout.selectionrevision = next(_selection_revision)
        if timing_log is not None:
            timing_log.append((view.graph_id, time.perf_counter() - start))
        return out, built
