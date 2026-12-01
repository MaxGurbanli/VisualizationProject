"""World map: renewable-share choropleth with plants as points (T2, T3, D15).

Equal Earth projection, an equal-area projection, so shaded country areas are
comparable (Mercator inflates high latitudes). Countries are shaded by renewable
share of installed capacity (a rate, so country size does not drive the shade),
single-hue sequential ramp. Plants are points, colour = fuel group, area
proportional to capacity.

Two stacked graphs (D8, D13):
  plant-map          the base map: choropleth (trace 0) and one Scattergeo trace per
                     fuel group (traces 1..4). It handles brushing, clicks, hover and
                     zoom, and is redrawn only when the filters change.
  plant-map-overlay  drawn on top with the same projection and margins, without
                     mouse events: the selected plants (fuel colour, dark outline),
                     and a white veil over the base map while a selection exists, so
                     the other plants and countries fade into the background.
Why: Plotly draws geo points as SVG and redraws every trace of a geo subplot on any
change. With all 34,936 plants that takes about 4.5 s in the browser, even when only
the selected plants change; the overlay holds only the selection and redraws in
about 0.1 s. Plotly's WebGL map (Scattermap) would be fast but only has the Web
Mercator projection.

assets/map_overlay.js copies the base map's zoom and pan to the overlay. An outdated
brush rectangle on the base map is removed in the browser (clientside callback):
any figure update from the server, even a Patch of one layout key, makes Dash hand
Plotly a new figure and Plotly redraws all 35k points.

Linking: a box or lasso over plants selects them; a click on a plant selects it,
a click on a country selects that country's plants in the current filter.
"""

import numpy as np
import plotly.graph_objects as go
from dash import Input, Output, dcc, html, no_update

from ..config import FUEL_COLORS, OUTLINE_COLOR, SHARE_COLORSCALE
from ..data import FUEL_GROUPS, KEY, country_table, filtered_data, get_data
from ..filters import FILTER_STORE_ID
from ..selection import STORE_ID, ids_from_selected_data
from .base import View

OVERLAY_ID = "plant-map-overlay"
BRUSH_CLEARED_ID = "plant-map-brush-cleared"  # dummy output of the clientside callback
POINT_OPACITY = 0.75
# White veil over the base map while a selection exists: the context fades (D13)
# without redrawing its 35k points.
VEIL = "rgba(255,255,255,0.78)"
MAX_DIAMETER = 22  # px for the largest plant in the database
MIN_DIAMETER = 2
_SIZEREF = 2.0 * float(get_data()["capacity_mw"].max()) / MAX_DIAMETER ** 2

# Both graphs must project identically, so they share the geo settings and use fixed
# margins (Plotly would otherwise widen the base map's right margin for the colorbar).
GEO = dict(projection=dict(type="equal earth"), showframe=False, showcoastlines=False,
           lataxis=dict(range=[-60, 85]), domain=dict(x=[0, 1], y=[0, 1]))
MARGIN = dict(l=0, r=80, t=0, b=0, autoexpand=False)

PLANT_HOVER = "%{text}<br>%{customdata}<br>%{marker.size:,.0f} MW<extra>%{fullData.name}</extra>"


def _countries(df):
    """Countries that have plants in the current filter; the share itself is over
    all of a country's plants (D9)."""
    countries = country_table()
    return countries[countries["country"].isin(df["country"].astype(str).unique())]


def _overlay_figure(df, selection):
    """Selected plants (within the filter) on a transparent map, plus the veil."""
    sub = df[View.selected_mask(df, selection)]
    fig = go.Figure(go.Scattergeo(
        lat=sub["latitude"], lon=sub["longitude"], mode="markers", showlegend=False,
        hoverinfo="skip",
        marker=dict(size=sub["capacity_mw"], sizemode="area", sizeref=_SIZEREF,
                    sizemin=MIN_DIAMETER + 1, color=[FUEL_COLORS[g] for g in sub["fuel_group"]],
                    line=dict(color=OUTLINE_COLOR, width=0.7)),
    ))
    # The key and the size note sit on this top layer, so the veil does not fade them.
    View.add_fuel_legend(fig, go.Scattergeo, lat=[None], lon=[None])
    fig.update_layout(
        margin=MARGIN,
        paper_bgcolor="rgba(0,0,0,0)",
        geo=dict(**GEO, showland=False, showcountries=False, showocean=False,
                 showlakes=False, showrivers=False,
                 bgcolor=VEIL if selection else "rgba(0,0,0,0)"),
        legend=dict(orientation="h", y=0, yanchor="bottom", x=0, itemclick=False,
                    itemdoubleclick=False, bgcolor="rgba(255,255,255,0.7)"),
        annotations=[dict(text="Point area ∝ capacity", xref="paper", yref="paper",
                          x=1, y=0, xanchor="right", yanchor="bottom", showarrow=False,
                          font=dict(size=11, color="#555"))],
    )
    return fig


class PlantMap(View):
    events = ("selectedData", "clickData")
    # The base map does not change with the selection: the overlay shows it, and the
    # clientside callback in register_callbacks removes an outdated brush outline.
    highlights = False

    def make_graph(self, figure):
        return html.Div(className="card-graph map-stack", children=[
            dcc.Graph(id=self.graph_id, figure=figure, config=self.graph_config(),
                      className="map-layer"),
            dcc.Graph(id=OVERLAY_ID, figure=_overlay_figure(get_data(), None),
                      config={"staticPlot": True}, className="map-layer map-overlay"),
            dcc.Store(id=BRUSH_CLEARED_ID),
        ])

    def build(self, df, ctrl, selection):
        countries = _countries(df)
        fig = go.Figure()
        fig.add_trace(go.Choropleth(
            locations=countries["country"], z=countries["renewable_share"] * 100,
            zmin=0, zmax=100, colorscale=SHARE_COLORSCALE,
            customdata=np.stack([countries["country_long"], countries["total_mw"]], axis=-1),
            hovertemplate=("%{customdata[0]}<br>Renewable share %{z:.0f}%"
                           "<br>Total %{customdata[1]:,.0f} MW<extra></extra>"),
            marker=dict(line=dict(color="white", width=0.4)),
            colorbar=dict(title=dict(text="Renewable<br>share (%)", font=dict(size=11)),
                          thickness=10, len=0.6, x=1.0, ticksuffix=""),
            selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)),
            name="countries",
        ))
        # Plotly's own brush styling is switched off (selected = unselected = normal):
        # the overlay shows the selection.
        same = dict(marker=dict(opacity=POINT_OPACITY))
        for group in FUEL_GROUPS:
            sub = df[df["fuel_group"] == group]
            fig.add_trace(go.Scattergeo(
                lat=sub["latitude"], lon=sub["longitude"], customdata=sub[KEY],
                text=sub["name"], mode="markers", name=group, showlegend=False,
                marker=dict(size=sub["capacity_mw"], sizemode="area", sizeref=_SIZEREF,
                            sizemin=MIN_DIAMETER, color=FUEL_COLORS[group],
                            opacity=POINT_OPACITY, line=dict(width=0)),
                selected=same, unselected=same,
                hovertemplate=PLANT_HOVER,
            ))
        fig.update_layout(
            dragmode="select",
            margin=MARGIN,
            showlegend=False,
            geo=dict(**GEO, showcountries=True, countrycolor="white",
                     showland=True, landcolor="#f2f2f2"),
            uirevision="map",
        )
        return fig

    def register_callbacks(self, app):
        @app.callback(Output(OVERLAY_ID, "figure"),
                      Input(FILTER_STORE_ID, "data"), Input(STORE_ID, "data"))
        def update_overlay(filters, selection):
            return _overlay_figure(filtered_data(filters), selection)

        # Same rule as View.brush_outdated. On a geo subplot Plotly does not keep the
        # brush in layout.selections but draws it as an outline path, so the path is
        # removed directly (the base map's own brush styling is switched off, so
        # nothing else shows the old brush).
        app.clientside_callback(
            """function (selection) {
                var gd = document.querySelector("#%s .js-plotly-plot");
                var outdated = !selection || selection.source !== "%s"
                               || selection.kind === "click";
                if (gd && outdated) {
                    gd.querySelectorAll(".select-outline").forEach(function (el) { el.remove(); });
                }
                return window.dash_clientside.no_update;
            }""" % (self.graph_id, self.graph_id),
            Output(BRUSH_CLEARED_ID, "data"), Input(STORE_ID, "data"),
            prevent_initial_call=True,
        )

    def ids_from_event(self, prop, data, df, ctrl):
        if prop == "selectedData":
            return ids_from_selected_data(data)
        if not data or not data.get("points"):
            return no_update
        point = data["points"][0]
        if isinstance(point.get("customdata"), str):  # a plant
            return [point["customdata"]]
        if "location" in point:  # a country: its plants in the current filter
            ids = df.loc[df["country"].astype(str) == point["location"], KEY].tolist()
            return ids or no_update
        return no_update


def make_plant_map(df):
    return PlantMap("Where the plants are, and each country's renewable share", "plant-map", df)
