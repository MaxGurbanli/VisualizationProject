"""Left column: title, description and the input panel (layout adapted from the course template).

The filters here are the only controls that remove plants from the views (D12);
everything else highlights.
"""

from dash import dcc, html

from ..config import FUEL_COLORS
from ..data import FUEL_GROUPS, LOG_CAP_MAX, LOG_CAP_MIN, YEAR_MAX, YEAR_MIN
from ..filters import CAPACITY_ID, COUNTRY_ID, FUEL_ID, IMPUTED_ID, YEAR_ID
from ..selection import RESET_ID


def generate_description_card(n_plants, n_countries):
    return html.Div(
        id="description-card",
        children=[
            html.H5("Global Power Plants"),
            html.Div(
                id="intro",
                children=(
                    f"{n_plants:,} plants in {n_countries} countries (WRI Global Power Plant "
                    "Database 1.3.0). Brush or click in any view to select plants; the same "
                    "plants are highlighted in every view. The filters below apply to all views."
                ),
            ),
        ],
    )


def _swatch_label(group):
    return html.Span([html.Span(className="swatch", style={"backgroundColor": FUEL_COLORS[group]}),
                      group])


def generate_control_card(countries):
    log_marks = {0: "1", 1: "10", 2: "100", 3: "1k", 4: "10k"}
    return html.Div(
        id="control-card",
        children=[
            html.Label("Fuel group", htmlFor=FUEL_ID),
            dcc.Checklist(id=FUEL_ID, value=FUEL_GROUPS, className="fuel-checklist",
                          options=[{"label": _swatch_label(g), "value": g} for g in FUEL_GROUPS]),
            html.Label("Country", htmlFor=COUNTRY_ID),
            dcc.Dropdown(id=COUNTRY_ID, options=countries, value=[], multi=True,
                         placeholder="All countries"),
            html.Label("Commissioning year (reported years only)", htmlFor=YEAR_ID),
            dcc.RangeSlider(id=YEAR_ID, min=YEAR_MIN, max=YEAR_MAX, step=1,
                            value=[YEAR_MIN, YEAR_MAX],
                            marks={y: str(y) for y in (1900, 1950, 2000, 2020)},
                            tooltip={"placement": "bottom", "always_visible": False}),
            dcc.Checklist(id=IMPUTED_ID, value=["on"], className="inline-check",
                          options=[{"label": "include plants with imputed year", "value": "on"}]),
            html.Label("Capacity (MW, log scale)", htmlFor=CAPACITY_ID),
            dcc.RangeSlider(id=CAPACITY_ID, min=LOG_CAP_MIN, max=LOG_CAP_MAX, step=0.1,
                            value=[LOG_CAP_MIN, LOG_CAP_MAX], marks=log_marks),
            html.Button("Clear selection", id=RESET_ID, n_clicks=0),
            html.Div(id="selection-count", style={"marginTop": "10px"}),
        ],
    )


def make_menu_layout(df):
    countries = sorted(df["country_long"].astype(str).unique())
    return [generate_description_card(len(df), len(countries)), generate_control_card(countries)]
