"""Start the dashboard: python app.py, then open the printed http link.

Layout and callback structure adapted from the course template
(https://gitlab.tue.nl/JBI100/dashframework).
"""

from dash import html

from dashboard import filters, selection
from dashboard.data import get_data
from dashboard.main import app
from dashboard.views import details
from dashboard.views.age_view import make_age_view
from dashboard.views.fuel_mix import make_fuel_mix
from dashboard.views.menu import make_menu_layout
from dashboard.views.plant_map import make_plant_map
from dashboard.views.scatterplot import make_scatterplot


def build_app():
    df = get_data()
    views = [make_plant_map(df), make_fuel_mix(df), make_scatterplot(df), make_age_view(df)]

    app.layout = html.Div(
        id="app-container",
        children=[
            *selection.make_store(views),
            filters.make_store(),
            html.Div(id="left-column", children=make_menu_layout(df)),
            html.Div(id="centre-column", children=views),
            html.Div(id="right-column", children=details.make_details_layout()),
        ],
    )

    filters.register_callbacks(app)
    # Linking: every view writes to and reads from the shared selection.
    selection.register_callbacks(app, views)
    details.register_callbacks(app)
    return app


if __name__ == "__main__":
    build_app().run(debug=False, dev_tools_ui=False)
