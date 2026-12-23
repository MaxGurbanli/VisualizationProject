"""Right column: details of the current selection (details on demand, T3.3).

One plant selected: its facts, and a "Select similar plants" button (connect, D39) that
selects the plants of the same fuel group with a capacity within 20% of this plant's.
Many plants selected: count, capacity per fuel group, and
  - after a selection made in a country view (parallel coordinates, clusters): each
    country with its six attribute values, since lines carry no hover labels;
  - otherwise the largest countries.
Plants outside the current filter are counted separately, since the views do not draw them.
"""

import math
import time

from dash import Input, Output, State, html, no_update

from ..config import FUEL_COLORS
from ..data import FUEL_GROUPS, KEY, eligible_countries, filtered_data, get_data, selection_mask
from ..filters import FILTER_STORE_ID
from ..selection import STORE_ID

DETAILS_ID = "details"
SIMILAR_ID = "select-similar"
SIMILAR_RANGE = 0.20
# Views whose marks are countries: a selection made there is listed country by country.
COUNTRY_VIEWS = {"parallel-coordinates", "cluster-view"}


def make_details_layout():
    # The button is always in the page (hidden unless one plant is selected), because Dash
    # needs a callback's components to exist.
    return [html.H5("Details"), html.Div(id=DETAILS_ID),
            html.Button("Select similar plants", id=SIMILAR_ID, n_clicks=0, style={"display": "none"},
                        title="Same fuel group and a capacity within 20% of this plant's")]


def similar_plants(df, plant_id):
    """Ids of the plants like this one: same fuel group, capacity within SIMILAR_RANGE."""
    plant = get_data().loc[get_data()[KEY] == plant_id].iloc[0]
    near = df["capacity_mw"].between((1 - SIMILAR_RANGE) * plant["capacity_mw"],
                                     (1 + SIMILAR_RANGE) * plant["capacity_mw"])
    ids = df.loc[near & (df["fuel_group"] == plant["fuel_group"]), KEY].tolist()
    return ids if plant_id in ids else [plant_id] + ids


def _fmt(v, unit="", digits=0):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "no value"
    return f"{v:,.{digits}f}{unit}"


def _row(label, value):
    return html.Tr([html.Th(label), html.Td(value)])


def _one_plant(p):
    year = _fmt(p["commissioning_year"], digits=0).replace(",", "") if p["year_known"] else "unknown"
    src = p["generation_2017_source"]
    gen = _fmt(p["generation_2017_best"], " GWh") + (f" ({src})" if isinstance(src, str) else "")
    cf = _fmt(p["capacity_factor_2017"], digits=2)
    if p["cf_above_max"]:
        cf += " (above the physical maximum of 1)"
    return [
        html.H6(p["name"]),
        html.Table(className="facts", children=[
            _row("Country", p["country_long"]),
            _row("Fuel", html.Span([html.Span(className="swatch",
                                              style={"backgroundColor": FUEL_COLORS[p["fuel_group"]]}),
                                    f"{p['primary_fuel']} ({p['fuel_group']})"])),
            _row("Capacity", _fmt(p["capacity_mw"], " MW", 1)),
            _row("Commissioned", year),
            _row("Generation 2017", gen),
            _row("Capacity factor 2017", cf),
            _row("Owner", p["owner"] if isinstance(p["owner"], str) else "no value"),
            _row("Id", p[KEY]),
        ]),
    ]


def _country_profiles(df, sel):
    """The six attributes of the parallel coordinates for each selected country."""
    t = eligible_countries(df)
    t = t[t["country"].isin(sel["country"].astype(str).unique())].sort_values("renewable_share", ascending=False)
    head = html.Tr([html.Th(h, title=full) for h, full in (
        ("Country", ""), ("Ren. %", "Renewable share of capacity"), ("Year", "Mean known commissioning year"),
        ("Med. MW", "Median plant size"), ("CF", "Median capacity factor 2017"),
        ("GW", "Total capacity"), ("Unk. %", "Plants without a commissioning year"))])
    return [
        html.P(f"Profiles of {len(t)} countries", className="small-head"),
        html.Div(className="profile-scroll", children=html.Table(className="facts profiles", children=[head] + [
            html.Tr([html.Th(r.country_long), html.Td(f"{100 * r.renewable_share:.0f}"),
                     html.Td(f"{r.mean_year:.0f}"), html.Td(f"{r.median_mw:,.0f}"),
                     html.Td(f"{r.median_cf:.2f}"), html.Td(f"{r.total_mw / 1000:,.0f}"),
                     html.Td(f"{100 * r.unknown_year_share:.0f}")]) for r in t.itertuples()])),
    ]


def _many(sel):
    """Two parts: the totals per fuel group, and the largest countries."""
    total = sel["capacity_mw"].sum()
    by_group = sel.groupby("fuel_group", observed=False)["capacity_mw"].agg(["sum", "size"])
    top = sel.groupby("country_long", observed=True)["capacity_mw"].sum().nlargest(5)
    return [
        html.P(f"{len(sel):,} plants, {total:,.0f} MW"),
        html.Table(className="facts", children=[
            html.Tr([html.Th(html.Span([html.Span(className="swatch",
                                                  style={"backgroundColor": FUEL_COLORS[g]}), g])),
                     html.Td(f"{by_group.loc[g, 'sum']:,.0f} MW"),
                     html.Td(f"{int(by_group.loc[g, 'size']):,} plants")])
            for g in FUEL_GROUPS if by_group.loc[g, "size"] > 0
        ]),
    ], [
        html.P("Largest countries in the selection", className="small-head"),
        html.Table(className="facts", children=[
            html.Tr([html.Th(c), html.Td(f"{mw:,.0f} MW")]) for c, mw in top.items()
        ]),
    ]


def register_callbacks(app):
    @app.callback(Output(DETAILS_ID, "children"), Output("selection-count", "children"),
                  Output(SIMILAR_ID, "style"),
                  Input(STORE_ID, "data"), Input(FILTER_STORE_ID, "data"))
    def show_details(selection, filters):
        hidden, visible = {"display": "none"}, {"display": "block"}
        if selection is None:
            return ([html.P("Nothing selected. Brush or click plants in a view; "
                            "click a bar segment or a country to select its plants.")],
                    "No selection", hidden)
        df = filtered_data(filters)
        ids = set(selection["ids"])
        sel = df[selection_mask(selection)[df.index]]
        outside = len(ids) - len(sel)
        count = f"{len(ids):,} plant{'s' if len(ids) != 1 else ''} selected" + (f", {outside:,} outside the filter" if outside else "")
        if len(ids) == 1:
            plant = get_data().loc[get_data()[KEY].isin(ids)].iloc[0]
            body = _one_plant(plant)
        elif len(sel) == 0:
            body = [html.P("All selected plants are outside the current filter.")]
        else:
            totals, largest = _many(sel)
            body = totals + (_country_profiles(df, sel) if selection["source"] in COUNTRY_VIEWS else largest)
        if outside and len(ids) > 1 and len(sel) > 0:
            body.append(html.P(f"{outside:,} selected plants are outside the current filter "
                               "and not shown.", className="note"))
        return body, count, visible if len(ids) == 1 else hidden

    @app.callback(Output(STORE_ID, "data", allow_duplicate=True), Input(SIMILAR_ID, "n_clicks"),
                  State(STORE_ID, "data"), State(FILTER_STORE_ID, "data"), prevent_initial_call=True)
    def select_similar(n_clicks, selection, filters):
        if not n_clicks or not selection or len(selection["ids"]) != 1:
            return no_update
        return {"source": "details", "kind": "click", "at": time.time(),
                "ids": similar_plants(filtered_data(filters), selection["ids"][0])}
