"""Right column: details of the current selection (output panel, A3 ex. 2a; T7 later).

Many plants selected: count, capacity per fuel group, largest countries.
One plant selected: its facts. Plants outside the current filter are counted
separately, since the views do not draw them.
"""

import math

from dash import Input, Output, html

from ..config import FUEL_COLORS
from ..data import FUEL_GROUPS, KEY, filtered_data, get_data
from ..filters import FILTER_STORE_ID
from ..selection import STORE_ID

DETAILS_ID = "details"


def make_details_layout():
    return [html.H5("Details"), html.Div(id=DETAILS_ID)]


def _fmt(v, unit="", digits=0):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "no value"
    return f"{v:,.{digits}f}{unit}"


def _row(label, value):
    return html.Tr([html.Th(label), html.Td(value)])


def _one_plant(p):
    year = _fmt(p["commissioning_year"], digits=0).replace(",", "")
    if p["year_imputed"]:
        year += " (imputed: median of its fuel)"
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


def _many(sel):
    total = sel["capacity_mw"].sum()
    by_group = sel.groupby("fuel_group", observed=False)["capacity_mw"].agg(["sum", "size"])
    top = sel.groupby("country_long", observed=True)["capacity_mw"].sum().nlargest(5)
    return [
        html.P(f"{len(sel):,} plants, {total:,.0f} MW"),
        html.Table(className="facts", children=[
            html.Tr([html.Th(html.Span([html.Span(className="swatch",
                                                  style={"backgroundColor": FUEL_COLORS[g]}), g])),
                     html.Td(f"{by_group.loc[g, 'sum']:,.0f} MW"),
                     html.Td(f"{int(by_group.loc[g, 'size']):,}")])
            for g in FUEL_GROUPS if by_group.loc[g, "size"] > 0
        ]),
        html.P("Largest countries in the selection", className="small-head"),
        html.Table(className="facts", children=[
            html.Tr([html.Th(c), html.Td(f"{mw:,.0f} MW")]) for c, mw in top.items()
        ]),
    ]


def register_callbacks(app):
    @app.callback(Output(DETAILS_ID, "children"), Output("selection-count", "children"),
                  Input(STORE_ID, "data"), Input(FILTER_STORE_ID, "data"))
    def show_details(selection, filters):
        if selection is None:
            return ([html.P("Nothing selected. Brush or click plants in a view; "
                            "click a bar segment or a country to select its plants.")],
                    "No selection")
        df = filtered_data(filters)
        ids = set(selection["ids"])
        sel = df[df[KEY].isin(ids)]
        outside = len(ids) - len(sel)
        count = f"{len(ids):,} plant{'s' if len(ids) != 1 else ''} selected" + (f", {outside:,} outside the filter" if outside else "")
        if len(ids) == 1:
            plant = get_data().loc[get_data()[KEY].isin(ids)].iloc[0]
            body = _one_plant(plant)
        elif len(sel) == 0:
            body = [html.P("All selected plants are outside the current filter.")]
        else:
            body = _many(sel)
        if outside and len(ids) > 1 and len(sel) > 0:
            body.append(html.P(f"{outside:,} selected plants are outside the current filter "
                               "and not shown.", className="note"))
        return body, count
