"""World map in two modes: renewable-share choropleth, or plants as points (T2, T3, D15, D31).

Equal Earth projection, an equal-area projection, so shaded country areas are
comparable (Mercator inflates high latitudes).

The two encodings are shown one at a time, switched by a radio control (D31):
  Renewable share  countries shaded by renewable share of installed capacity (a rate,
                   so country size does not drive the shade), single-hue sequential
                   ramp over its full lightness range; countries without plants in the
                   filter are neutral grey with a legend entry. Nothing with a data
                   colour is drawn on top, so the luminance that encodes the share is
                   not covered. During a selection the countries that hold selected
                   plants keep their shade and all other land turns grey (D13), by
                   recolouring, without a veil.
  Plants           plants as points, colour = fuel group, area proportional to capacity,
                   on a neutral grey base map that encodes nothing. A selection is
                   shown as before (D29): selected plants (outlined when few) above a
                   white veil that fades the rest.
Why: the interim map drew the plant points on top of the choropleth. Two superimposed
layers both using colour cannot be told apart (Munzner p.289), the points hid the
share where plants are dense, and the veil laid transparency over luminance coding
(p.225). Changing between the two views over time gives each its own view (p.244).

Two stacked graphs (D8, D13):
  plant-map          the base map: a choropleth (trace 0; transparent in plants mode,
                     where it only carries country hover and clicks) and, in plants
                     mode, one Scattergeo trace per fuel group (traces 1..4). It handles
                     brushing, clicks, hover and zoom, and is redrawn only when the
                     filters or the mode change.
  plant-map-overlay  drawn on top with the same projection and margins, without
                     mouse events: the selection, in the style of the current mode.
Why: Plotly draws geo points as SVG and redraws every trace of a geo subplot on any
change. With all 34,936 plants that takes about 4.5 s in the browser, even when only
the selected plants change; the overlay holds only the selection and redraws in
about 0.1 s. Plotly's WebGL map (Scattermap) would be fast but only has the Web
Mercator projection.

assets/map_overlay.js copies the base map's zoom and pan to the overlay. An outdated
brush rectangle on the base map is removed in the browser (clientside callback):
any figure update from the server, even a Patch of one layout key, makes Dash hand
Plotly a new figure and Plotly redraws all 35k points.

Linking: in plants mode a box or lasso over plants selects them; in share mode a box
or lasso selects the countries whose centre it contains, which selects their plants
in the current filter. In both modes a click on a plant selects it and a click on a
country selects that country's plants in the current filter (D28).
"""

import numpy as np
import plotly.graph_objects as go
from dash import Input, Output, dcc, html, no_update

from ..config import (CONTEXT_COLOR, FUEL_COLORS, LAND_COLOR, NO_DATA_COLOR, OUTLINE_COLOR,
                      SHARE_COLORSCALE, outline_width)
from ..data import FUEL_GROUPS, KEY, country_table, filtered_data, get_data
from ..filters import FILTER_STORE_ID
from ..selection import STORE_ID, ids_from_selected_data
from .base import View

OVERLAY_ID = "plant-map-overlay"
BRUSH_CLEARED_ID = "plant-map-brush-cleared"  # dummy output of the clientside callback
MODE_ID = "map-mode"
SHARE, PLANTS = "share", "plants"

POINT_OPACITY = 0.75  # plants mode only: there is no luminance coding underneath
# White veil over the base map while a selection exists, plants mode only: the
# context fades (D13) without redrawing its 35k points.
VEIL = "rgba(255,255,255,0.78)"
MAX_DIAMETER = 22  # px for the largest plant in the database
MIN_DIAMETER = 2
_SIZEREF = 2.0 * float(get_data()["capacity_mw"].max()) / MAX_DIAMETER ** 2
# Share mode: the marks are countries, so a selection is shown at country level with
# the dashboard's highlight rule (D13): the countries that hold selected plants keep
# their shade, all other land turns the context grey. This recolours instead of laying
# a veil or outlines over the ramp, so the selected countries keep their exact shade.
# Where exactly the plants are is what plants mode shows.

TRANSPARENT = "rgba(0,0,0,0)"
TRANSPARENT_SCALE = [[0, TRANSPARENT], [1, TRANSPARENT]]

# Both graphs must project identically, so they share the geo settings and use fixed
# margins (Plotly would otherwise widen the base map's right margin for the colorbar).
GEO = dict(projection=dict(type="equal earth"), showframe=False, showcoastlines=False,
           lataxis=dict(range=[-60, 85]), domain=dict(x=[0, 1], y=[0, 1]))
MARGIN = dict(l=0, r=80, t=0, b=0, autoexpand=False)

PLANT_HOVER = "%{text}<br>%{customdata}<br>%{marker.size:,.0f} MW<extra>%{fullData.name}</extra>"
COUNTRY_HOVER = ("%{customdata[0]}<br>Renewable share %{customdata[2]:.0f}%"
                 "<br>Total %{customdata[1]:,.0f} MW<extra></extra>")


def _swatch(color, symbol="■"):
    return f'<span style="color:{color}">{symbol}</span>'


def _corner_note(text, x, xanchor):
    return dict(text=text, xref="paper", yref="paper", x=x, y=0, xanchor=xanchor,
                yanchor="bottom", showarrow=False, align="left",
                font=dict(size=11, color="#555"), bgcolor="rgba(255,255,255,0.7)")


def _countries(df):
    """Countries that have plants in the current filter; the share itself is over
    all of a country's plants (D9)."""
    countries = country_table()
    return countries[countries["country"].isin(df["country"].astype(str).unique())]


def _shaded_countries(codes):
    """The given countries in their renewable-share shade (overlay, share mode)."""
    countries = country_table().set_index("country").loc[codes]
    return go.Choropleth(locations=codes, z=countries["renewable_share"] * 100, zmin=0,
                         zmax=100, colorscale=SHARE_COLORSCALE, showscale=False,
                         hoverinfo="skip", marker=dict(line=dict(color="white", width=0.4)))


def _overlay_figure(df, selection, mode):
    """The selection (within the filter) on a transparent map, in the mode's style."""
    sub = df[View.selected_mask(df, selection)]
    # An empty geo trace first: a figure without traces would get Plotly's default
    # cartesian axes, whose opaque grey plot area hides the base map.
    fig = go.Figure(go.Scattergeo(lat=[None], lon=[None], mode="markers", showlegend=False,
                                  hoverinfo="skip"))
    if mode == PLANTS:
        fig.add_trace(go.Scattergeo(
            lat=sub["latitude"], lon=sub["longitude"], mode="markers", showlegend=False,
            hoverinfo="skip",
            marker=dict(size=sub["capacity_mw"], sizemode="area", sizeref=_SIZEREF,
                        sizemin=MIN_DIAMETER + 1, color=[FUEL_COLORS[g] for g in sub["fuel_group"]],
                        line=dict(color=OUTLINE_COLOR, width=outline_width(len(sub), 0.7))),
        ))
        # The key and the size note sit on this top layer, so the veil does not fade them.
        View.add_fuel_legend(fig, go.Scattergeo, lat=[None], lon=[None])
        notes = [_corner_note("Point area ∝ capacity", 1, "right")]
        bgcolor = VEIL if selection else TRANSPARENT
        grey_land = False
    else:
        grey_land = len(sub) > 0
        notes = []
        if grey_land:
            fig.add_trace(_shaded_countries(sorted(sub["country"].astype(str).unique())))
            notes = [_corner_note(f"{_swatch(CONTEXT_COLOR)} countries without selected plants",
                                  1, "right")]
        bgcolor = TRANSPARENT  # no veil: it would change every country's shade (D31)
    fig.update_layout(
        margin=MARGIN,
        paper_bgcolor=TRANSPARENT,
        # showcountries is always on (invisible without a selection) so that Plotly loads
        # the country shapes when the overlay is first drawn; a choropleth added later
        # would otherwise fail to draw.
        geo=dict(**GEO, showland=grey_land, landcolor=CONTEXT_COLOR, showcountries=True,
                 countrycolor="white" if grey_land else TRANSPARENT, showocean=False,
                 showlakes=False, showrivers=False, bgcolor=bgcolor),
        legend=dict(orientation="h", y=0, yanchor="bottom", x=0, itemclick=False,
                    itemdoubleclick=False, bgcolor="rgba(255,255,255,0.7)"),
        annotations=notes,
    )
    return fig


class PlantMap(View):
    events = ("selectedData", "clickData")
    control_specs = ((MODE_ID, "value", PLANTS),)
    # The base map does not change with the selection: the overlay shows it, and the
    # clientside callback in register_callbacks removes an outdated brush outline.
    highlights = False

    def make_controls(self):
        return [html.Span("Show", className="control-label"),
                dcc.RadioItems(id=MODE_ID, value=PLANTS, inline=True, className="inline-check",
                               options=[{"label": "Plants by fuel", "value": PLANTS},
                                        {"label": "Renewable share by country", "value": SHARE}])]

    def make_graph(self, figure):
        return html.Div(className="card-graph map-stack", children=[
            dcc.Graph(id=self.graph_id, figure=figure, config=self.graph_config(),
                      className="map-layer"),
            dcc.Graph(id=OVERLAY_ID, figure=_overlay_figure(get_data(), None, PLANTS),
                      config={"staticPlot": True}, className="map-layer map-overlay"),
            dcc.Store(id=BRUSH_CLEARED_ID),
        ])

    def build(self, df, ctrl, selection):
        share = ctrl[MODE_ID] == SHARE
        countries = _countries(df)
        pct = countries["renewable_share"] * 100
        fig = go.Figure()
        # In plants mode the countries are transparent: they only give hover and clicks.
        fig.add_trace(go.Choropleth(
            locations=countries["country"], z=pct if share else np.zeros(len(countries)),
            zmin=0, zmax=100, colorscale=SHARE_COLORSCALE if share else TRANSPARENT_SCALE,
            showscale=share,
            customdata=np.stack([countries["country_long"], countries["total_mw"], pct], axis=-1),
            hovertemplate=COUNTRY_HOVER,
            marker=dict(line=dict(color="white", width=0.4)),
            colorbar=dict(title=dict(text="Renewable<br>share (%)", font=dict(size=11)),
                          thickness=10, len=0.6, x=1.0, ticksuffix=""),
            # Plotly's own brush styling is switched off: the overlay shows the selection.
            selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)),
            name="countries",
        ))
        if not share:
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
            geo=dict(**GEO, showcountries=True, countrycolor="white", showland=True,
                     landcolor=NO_DATA_COLOR if share else LAND_COLOR),
            # In share mode every land area without a shade has no plants in the filter.
            annotations=([_corner_note(f"{_swatch(NO_DATA_COLOR)} no plants in the filter", 0, "left")]
                         if share else []),
            uirevision="map",  # zoom and pan survive filter and mode changes
        )
        return fig

    def register_callbacks(self, app):
        @app.callback(Output(OVERLAY_ID, "figure"),
                      Input(FILTER_STORE_ID, "data"), Input(STORE_ID, "data"),
                      Input(MODE_ID, "value"))
        def update_overlay(filters, selection, mode):
            return _overlay_figure(filtered_data(filters), selection, mode)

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

    @staticmethod
    def _plants_of(df, codes):
        ids = df.loc[df["country"].astype(str).isin(codes), KEY].tolist()
        return ids or no_update

    def ids_from_event(self, prop, data, df, ctrl):
        if prop == "selectedData":
            ids = ids_from_selected_data(data)
            if ids or ctrl[MODE_ID] == PLANTS:
                return ids
            # Share mode: a brush selects countries (by their centre), i.e. their plants.
            codes = {p["location"] for p in (data or {}).get("points", []) if p.get("location")}
            return self._plants_of(df, codes) if codes else None
        if not data or not data.get("points"):
            return no_update
        point = data["points"][0]
        if isinstance(point.get("customdata"), str):  # a plant
            return [point["customdata"]]
        if "location" in point:  # a country: its plants in the current filter
            return self._plants_of(df, {point["location"]})
        return no_update


def make_plant_map(df):
    return PlantMap("Where the plants are, and each country's renewable share", "plant-map", df)
