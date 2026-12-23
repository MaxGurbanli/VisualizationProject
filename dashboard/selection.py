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
A patch only fits the figure it was made for, so the view's "built" store records with which
filters and controls the figure on screen was built. If they differ from the current ones
(the user selected something while a filter was still loading), the view is built again.

Adding a view (see views/base.py):
  1. subclass View; give plant marks customdata=<plant id> (or map an event to
     plant ids in ids_from_event, as the bar views do),
  2. implement build(), highlight() and, if needed, ids_from_event(),
  3. add the view to the list in app.py.
"""

import json
import time
from itertools import count

from dash import Input, Output, State, ctx, dcc, no_update

from .data import DEFAULT_FILTERS, filtered_data
from .filters import FILTER_STORE_ID

STORE_ID = "selected-plants"
RESET_ID = "reset-selection"

# Each figure rebuild writes the server time ("at") and the filters and controls it used
# ("state") in the view's "built" store, and each selection records when it was made ("at") and whether it came from a brush or a
# click ("kind"). See update_selection for how empty events are judged.
_selection_revision = count(1)


def _state_key(filters, control_values):
    """Text that is equal for equal filters and control values."""
    return json.dumps([filters, control_values], sort_keys=True)


def built_store_id(view):
    return f"{view.graph_id}-built"


def brushed_store_id(view):
    return f"{view.graph_id}-brushed"


def make_store(views):
    """The stores; put them once anywhere in the layout."""
    return ([dcc.Store(id=STORE_ID, data=None)]
            + [dcc.Store(id=built_store_id(v), data={
                "at": 0, "state": _state_key(DEFAULT_FILTERS, [c[2] for c in v.control_specs])})
               for v in views]
            + [dcc.Store(id=brushed_store_id(v)) for v in views
               if any(e in _COMPACTED for e in v.events)])


# A brush event reduced in the browser to what the server reads from it: the
# distinct plant ids (customdata) and the brushed range. Plotly's selectedData has
# coordinates, text and indices for every point (2.3 MB for a 12k-plant brush on the
# map), and the selection callback would upload it on every trigger.
_COMPACT_SELECTED_DATA = """function (data) {
    if (!data) { return null; }
    var seen = {}, points = [], other = false;
    (data.points || []).forEach(function (p) {
        var c = p.customdata;
        if (typeof c === "string") {
            if (!seen[c]) { seen[c] = true; points.push({customdata: c}); }
        } else if (!other) {
            other = true;  // a non-plant mark (e.g. a bar): one is enough to say "not empty"
            points.push({customdata: c === undefined ? null : c});
        }
    });
    return {points: points, range: data.range || null};
}"""


# Parallel coordinates report a change as "constraintrange of dimension 2", but dimension 2
# is another attribute after the user drags an axis. So read the axes from the graph itself,
# in their current order: [{name: attribute, range: brushed range(s) or null}].
_AXES_AND_RANGES = """function (restyle) {
    var gd = document.querySelector("#%s .js-plotly-plot");
    if (!restyle || !gd || !gd.data) { return window.dash_clientside.no_update; }
    return gd.data[0].dimensions.map(function (d) {
        return {name: d.name, range: d.constraintrange || null};
    });
}"""

# Events that are reduced in the browser first, into the view's "brushed" store.
_COMPACTED = {"selectedData": _COMPACT_SELECTED_DATA, "restyleData": _AXES_AND_RANGES}


def _event_input(view, event):
    """The input a view event reaches the selection callback through."""
    if isinstance(event, tuple):
        return Input(*event)
    if event in _COMPACTED:
        return Input(brushed_store_id(view), "data")
    return Input(view.graph_id, event)


def _event_name(event):
    return event[0] if isinstance(event, tuple) else event


def ids_from_selected_data(selected_data):
    """Plant ids in a Plotly selectedData event, or None if the selection was cleared."""
    if not selected_data or not selected_data.get("points"):
        return None
    ids = {p["customdata"] for p in selected_data["points"]
           if isinstance(p.get("customdata"), str)}
    return sorted(ids) if ids else None


def _control_states(view):
    return ([State(cid, prop) for cid, prop, _default in view.control_specs]
            + [State(cid, prop) for cid, prop in view.extra_states])


def _control_dict(view, values):
    ids = [c[0] for c in view.control_specs] + [c[0] for c in view.extra_states]
    return dict(zip(ids, values))


def register_callbacks(app, views, timing_log=None):
    """Wire the stores to every view.

    timing_log: optional list; each figure callback appends (name, seconds) for testing speed.
    """
    event_inputs = [(v, prop) for v in views for prop in v.events]
    n_events = len(event_inputs)
    inputs = [_event_input(v, prop) for v, prop in event_inputs]
    event_of = {f"{i.component_id}.{i.component_property}": (v, _event_name(prop))
                for i, (v, prop) in zip(inputs, event_inputs)}
    control_states = [s for v in views for s in _control_states(v)]
    by_id = {v.graph_id: v for v in views}
    control_slice, start = {}, 0
    for v in views:
        control_slice[v.graph_id] = slice(start, start + len(_control_states(v)))
        start += len(_control_states(v))

    @app.callback(
        Output(STORE_ID, "data"),
        inputs + [Input(RESET_ID, "n_clicks")],
        [State(FILTER_STORE_ID, "data"), State(STORE_ID, "data")]
        + [State(built_store_id(v), "data") for v in views] + control_states,
        prevent_initial_call=True,
    )
    def update_selection(*args):
        event_values = dict(zip(((v.graph_id, _event_name(p)) for v, p in event_inputs),
                                args[:n_events]))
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
            if key not in event_of:
                continue
            view, prop = event_of[key]
            graph_id = view.graph_id
            ctrl = _control_dict(view, control_values[control_slice[graph_id]])
            if df is None:
                df = filtered_data(filters)
            ids = view.ids_from_event(prop, event_values[(graph_id, prop)], df, ctrl)
            if ids is no_update:
                continue
            if ids:
                kind = "brush" if prop in _COMPACTED else "click"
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
                and built_at[graph_id]["at"] < current.get("at", 0)
            )
            if brush_still_shown:
                return None
        return no_update

    for view in views:
        for event in view.events:
            if event in _COMPACTED:
                app.clientside_callback(_COMPACTED[event].replace("%s", view.graph_id),
                                        Output(brushed_store_id(view), "data"),
                                        Input(view.graph_id, event),
                                        prevent_initial_call=True)
        _register_figure(app, view, timing_log)
        view.register_callbacks(app)


def _register_figure(app, view, timing_log):
    # Separate function so each callback closes over its own view.
    @app.callback(
        Output(view.graph_id, "figure"),
        Output(built_store_id(view), "data"),
        Input(FILTER_STORE_ID, "data"),
        [Input(cid, prop) for cid, prop, _d in view.control_specs],
        Input(STORE_ID, "data"),
        [State(cid, prop) for cid, prop in view.extra_states],
        State(built_store_id(view), "data"),
        prevent_initial_call=True,
    )
    def update_figure(filters, *args):
        *rest, last_build = args
        n = len(view.control_specs)
        control_values, selection = rest[:n] + rest[n + 1:], rest[n]
        start = time.perf_counter()
        df = filtered_data(filters)
        ctrl = _control_dict(view, control_values)
        state = _state_key(filters, list(rest[:n]))
        if state == last_build["state"]:
            out, built = view.highlight(df, ctrl, selection), no_update
        else:
            out, built = view.build(df, ctrl, selection), {"at": time.time(), "state": state}
        # A new selectionrevision drops Plotly's own state of an old brush (the numbers of the
        # brushed points), which would otherwise be applied to the new data.
        out["layout"]["selectionrevision"] = next(_selection_revision)
        if timing_log is not None:
            timing_log.append((view.graph_id, time.perf_counter() - start))
        return out, built
