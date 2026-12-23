"""Input-panel filters (D12: only the input panel filters; views only highlight).

The widgets in views/menu.py write one dict into the filter store; every view and
the selection callback read it and call data.apply_filters().
"""

from dash import Input, Output, dcc

from .data import DEFAULT_FILTERS

FILTER_STORE_ID = "filters"

FUEL_ID = "filter-fuel"
COUNTRY_ID = "filter-country"
YEAR_ID = "filter-year"
CAPACITY_ID = "filter-capacity"


def make_store():
    return dcc.Store(id=FILTER_STORE_ID, data=DEFAULT_FILTERS)


def register_callbacks(app):
    @app.callback(
        Output(FILTER_STORE_ID, "data"),
        Input(FUEL_ID, "value"),
        Input(COUNTRY_ID, "value"),
        Input(YEAR_ID, "value"),
        Input(CAPACITY_ID, "value"),
        prevent_initial_call=True,
    )
    def update_filters(fuels, countries, years, capacity):
        return {
            "fuel_groups": fuels or [],
            "countries": countries or [],
            "year_range": years,
            "log_capacity_range": capacity,
        }
