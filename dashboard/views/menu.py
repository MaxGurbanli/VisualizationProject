"""Left column: title, description and the input panel (layout adapted from the course template).

The filters here are the only controls that remove plants from the views (D12);
everything else highlights. The two range sliders are scented (D38): a small histogram on
top of each shows how many plants lie where, so the user sees what a range would keep
before moving the handle. Bars outside the chosen range are light.

A selection in a view does not change the country filter by itself, since that would remove
the context the selection is compared with. The button under the country list does it when
the user asks: it puts the countries of the current selection in the list (D43).
"""

from dash import Input, Output, State, dcc, html, no_update

from ..config import FUEL_COLORS
from ..data import (DEFAULT_FILTERS, FUEL_GROUPS, LOG_CAP_MAX, LOG_CAP_MIN, YEAR_MAX, YEAR_MIN,
                    filtered_data, selection_mask, slider_histogram)
from ..filters import CAPACITY_ID, COUNTRY_ID, FILTER_STORE_ID, FUEL_ID, YEAR_ID
from ..selection import RESET_ID, STORE_ID


YEAR_SCENT_ID, CAPACITY_SCENT_ID = "scent-year", "scent-capacity"
KEEP_ID = "keep-selected-countries"
KEEP_TEXT = "Keep only selected countries"


def selected_countries(selection, filters):
    """Names of the countries that hold selected plants in the current filter."""
    if not selection:
        return []
    df = filtered_data(filters)
    return sorted(df.loc[selection_mask(selection)[df.index], "country_long"].astype(str).unique())


def scent(attribute, filters):
    """Bars above a slider: plain HTML, as they need no axes and redraw at every filter change."""
    edges, counts = slider_histogram(attribute, filters)
    lo, hi = (filters or DEFAULT_FILTERS)[attribute]
    top = max(counts.max(), 1)
    return [html.Div(className="scent-bar" + ("" if b > lo and a < hi else " scent-out"),
                     style={"height": f"{100 * n / top:.1f}%"},
                     title=(f"{a:.0f}-{b:.0f}: {n:,} plants" if attribute == "year_range"
                            else f"{10 ** a:,.0f}-{10 ** b:,.0f} MW: {n:,} plants"))
            for a, b, n in zip(edges[:-1], edges[1:], counts)]


def generate_description_card(n_plants, n_countries):
    return html.Div(
        id="description-card",
        children=[
            html.H5("Global Power Plants"),
            html.Div(
                id="intro",
                children=(
                    f"{n_plants:,} plants in {n_countries} countries. Brush or click in any "
                    "view to highlight the same plants in all views. The filters below "
                    "remove plants from all views."
                ),
            ),
        ],
    )


def _swatch_label(group):
    return html.Span([html.Span(className="swatch", style={"backgroundColor": FUEL_COLORS[group]}),
                      group])


def generate_control_card(countries, n_unknown_year):
    log_marks = {0: "1", 1: "10", 2: "100", 3: "1k", 4: "10k"}
    return html.Div(
        id="control-card",
        children=[
            html.Label("Fuel group", htmlFor=FUEL_ID),
            dcc.Checklist(id=FUEL_ID, value=FUEL_GROUPS, className="fuel-checklist",
                          options=[{"label": _swatch_label(g), "value": g} for g in FUEL_GROUPS]),
            html.Label("Country", htmlFor=COUNTRY_ID),
            dcc.Dropdown(id=COUNTRY_ID, options=countries, value=[], multi=True,
                         placeholder="All countries", maxHeight=460, optionHeight=28),
            html.Button(KEEP_TEXT, id=KEEP_ID, n_clicks=0, disabled=True,
                        title="Filter all views to the countries of the current selection"),
            html.Label("Commissioning year", htmlFor=YEAR_ID),
            html.Div(scent("year_range", None), id=YEAR_SCENT_ID, className="scent"),
            dcc.RangeSlider(id=YEAR_ID, min=YEAR_MIN, max=YEAR_MAX, step=1,
                            value=[YEAR_MIN, YEAR_MAX],
                            marks={y: str(y) for y in (1900, 1950, 2000, 2020)},
                            tooltip={"placement": "bottom", "always_visible": False}),
            html.Div(f"Narrowing the range hides the {n_unknown_year:,} plants with no known year.",
                     className="note slider-note"),
            html.Label("Capacity (MW, log scale)", htmlFor=CAPACITY_ID),
            html.Div(scent("log_capacity_range", None), id=CAPACITY_SCENT_ID, className="scent"),
            dcc.RangeSlider(id=CAPACITY_ID, min=LOG_CAP_MIN, max=LOG_CAP_MAX, step=0.1,
                            value=[LOG_CAP_MIN, LOG_CAP_MAX], marks=log_marks),
            html.Button("Clear selection", id=RESET_ID, n_clicks=0),
            html.Div(id="selection-count", style={"marginTop": "10px"}),
        ],
    )


def make_menu_layout(df):
    countries = sorted(df["country_long"].astype(str).unique())
    return [generate_description_card(len(df), len(countries)),
            generate_control_card(countries, int((~df["year_known"]).sum()))]


def register_callbacks(app):
    @app.callback(Output(YEAR_SCENT_ID, "children"), Output(CAPACITY_SCENT_ID, "children"),
                  Input(FILTER_STORE_ID, "data"), prevent_initial_call=True)
    def update_scent(filters):
        return scent("year_range", filters), scent("log_capacity_range", filters)

    @app.callback(Output(KEEP_ID, "children"), Output(KEEP_ID, "disabled"),
                  Input(STORE_ID, "data"), Input(FILTER_STORE_ID, "data"))
    def update_keep_button(selection, filters):
        n = len(selected_countries(selection, filters))
        if not n:
            return KEEP_TEXT, True
        return f"Keep only {n} selected {'country' if n == 1 else 'countries'}", False

    @app.callback(Output(COUNTRY_ID, "value"), Input(KEEP_ID, "n_clicks"),
                  State(STORE_ID, "data"), State(FILTER_STORE_ID, "data"),
                  prevent_initial_call=True)
    def keep_selected_countries(_n, selection, filters):
        return selected_countries(selection, filters) or no_update
