"""World map in two modes: plants as points, or countries by renewable share (T1.1, T1.2).

Equal Earth projection, an equal-area projection, so shaded country areas are comparable
(Mercator inflates high latitudes). basemap.py projects the plants and the outlines.

The two encodings are shown one at a time, switched by a radio control (D31). Two
superimposed layers that both use colour cannot be told apart (Munzner p.289), so:
  Plants           points, hue = fuel group, area proportional to capacity, on neutral grey
                   land that encodes nothing. Large plants are drawn first, so that small
                   ones stay visible and no fuel group covers another by its place in the
                   list (D33).
  Renewable share  countries in seven classes of a single-hue ramp (a rate, so country size
                   does not drive the shade); countries without plants in the filter are
                   neutral grey with a legend entry.

A selection follows the dashboard's rule in both modes (D13): what is selected keeps its
colour, everything else turns light grey. In share mode the marks are countries, so the
countries that hold selected plants keep their shade.

Traces (fixed order, so patches can address them by index):
  Plants           LAND, all land as one shape (SVG); PLANTS_T, all plants in the filter
                   (WebGL); SELECTED, the selected plants again on top (WebGL)
  Renewable share  one filled outline per country, in the order of CODES (SVG), then an
                   invisible point per country, which a box or lasso can catch
Why not Plotly's geo subplot: it draws points as SVG and redraws all of them on every
change. On plain axes the plants are one WebGL trace, and grey context costs one patched
colour (D32).

Linking: a box or lasso selects the plants in it, or in share mode the countries whose
centre it contains. A click selects one plant, or in share mode one country (its plants in
the filter, D28). In plants mode countries are only background, so they do not react.
"""

import numpy as np
import plotly.graph_objects as go
from dash import Input, Output, Patch, dcc, html, no_update

from ..basemap import outlines
from ..config import (CONTEXT_COLOR, FUEL_COLORS, FUEL_RANGE,
                      FUEL_SCALE, LAND_COLOR, NO_DATA_COLOR, OUTLINE_COLOR, SHARE_COLORS,
                      SHARE_SCALE, outline_width, share_color)
from ..data import FUEL_GROUPS, KEY, country_table, get_data
from ..selection import ids_from_selected_data
from .base import FONT, View, packed

MODE_ID, LEGEND_ID = "map-mode", "map-legend"
SHARE, PLANTS = "share", "plants"

CODES = list(outlines())
LAND, PLANTS_T, SELECTED = 0, 1, 2
COUNTRY_PREFIX = "country:"  # tells a country's centre point from a plant id

POINT_OPACITY = 0.75
MAX_DIAMETER = 22  # px for the largest plant in the database
MIN_DIAMETER = 2   # smaller points would lose their hue
_MAX_CAPACITY = float(get_data()["capacity_mw"].max())
_SIZEREF = 2.0 * _MAX_CAPACITY / MAX_DIAMETER ** 2

PLANT_HOVER = "%{text}<br>%{customdata}<br>%{marker.size:,.0f} MW<extra></extra>"


def _size_legend():
    """Circles of the same area scale as the map's points."""
    items = []
    for mw in (1000, 5000, 20000):
        d = MAX_DIAMETER * (mw / _MAX_CAPACITY) ** 0.5
        items += [html.Span(className="size-dot", style={"width": f"{d:.1f}px", "height": f"{d:.1f}px"}),
                  html.Span(f"{mw / 1000:g} GW")]
    return items


def _legend(mode):
    """Key of the current mode, as HTML in the map's corner so that it does not zoom."""
    if mode == PLANTS:
        fuels = [html.Span([html.Span(className="swatch", style={"backgroundColor": c}), g])
                 for g, c in FUEL_COLORS.items()]
        return [html.Div(fuels), html.Div([html.Span("Area = capacity:")] + _size_legend())]
    return [html.Div(html.Span([html.Span(className="swatch", style={"backgroundColor": NO_DATA_COLOR}),
                                "no plants in the filter"]))]


def _joined_outlines(axis):
    """All outlines in one list, with a gap (None) between countries."""
    joined = []
    for code in CODES:
        joined += [*outlines()[code][axis], None]
    return joined[:-1]


def _by_size(plants):
    """Large plants first: small ones are drawn over them, whatever their fuel (D33)."""
    return plants.sort_values("capacity_mw", ascending=False)


def _country_colors(df, selection):
    """Fill of every outline in share mode, in the order of CODES."""
    shares = country_table().set_index("country")["renewable_share"]
    present = set(df["country"].astype(str).unique())
    if selection is None:
        return [share_color(shares[c]) if c in present else NO_DATA_COLOR for c in CODES]
    chosen = set(df.loc[View.selected_mask(df, selection), "country"].astype(str).unique())
    return [share_color(shares[c]) if c in chosen else CONTEXT_COLOR for c in CODES]


class PlantMap(View):
    events = ("selectedData", "clickData")
    control_specs = ((MODE_ID, "value", PLANTS),)
    card_class = "card-map"

    def make_controls(self):
        return [dcc.RadioItems(id=MODE_ID, value=PLANTS, inline=True, className="inline-check",
                               options=[{"label": "Plants by fuel", "value": PLANTS},
                                        {"label": "Renewable share", "value": SHARE}])]

    def make_graph(self, figure):
        return html.Div(className="card-graph map-box", children=[
            dcc.Graph(id=self.graph_id, figure=figure, className="map-graph",
                      config={**self.graph_config(), "scrollZoom": True}),
            html.Div(_legend(PLANTS), id=LEGEND_ID, className="map-legend"),
        ])

    def build(self, df, ctrl, selection):
        fig = go.Figure()
        if ctrl[MODE_ID] == PLANTS:
            self._add_plants(fig, df)
            self._apply_plants(fig, df, selection)
        else:
            self._add_countries(fig, df, selection)
        axis = dict(showgrid=False, zeroline=False, showticklabels=False, ticks="")
        fig.update_layout(
            font=FONT, dragmode="select", hovermode="closest", plot_bgcolor="white",
            margin=dict(l=0, r=0, t=0, b=0),
            xaxis=dict(**axis, range=[-2.72, 2.72]),
            yaxis=dict(**axis, range=[-1.12, 1.32], scaleanchor="x"),
            uirevision="map",  # zoom and pan survive filter and mode changes
        )
        return fig

    @staticmethod
    def _add_countries(fig, df, selection):
        info = country_table().set_index("country")
        present = set(df["country"].astype(str).unique())
        for code, color in zip(CODES, _country_colors(df, selection)):
            shape = outlines()[code]
            hover = {}
            if code in present:
                row = info.loc[code]
                hover = dict(hoveron="fills", hoverinfo="text",
                             text=f"{row['country_long']}<br>Renewable share {100 * row['renewable_share']:.0f}%"
                                  f"<br>Total {row['total_mw']:,.0f} MW")
            fig.add_trace(go.Scatter(x=shape["x"], y=shape["y"], mode="lines", fill="toself",
                                     fillcolor=color, line=dict(color="white", width=0.5),
                                     showlegend=False, **(hover or dict(hoverinfo="skip"))))
        shown = [c for c in CODES if c in present]
        fig.add_trace(go.Scatter(
            x=[outlines()[c]["label"][0] for c in shown], y=[outlines()[c]["label"][1] for c in shown],
            customdata=[COUNTRY_PREFIX + c for c in shown], mode="markers", hoverinfo="skip",
            showlegend=False,
            # The points only exist to be caught by a brush, and to carry the colour bar of the
            # seven classes.
            marker=dict(opacity=0, size=1, color=[0] * len(shown), cmin=0, cmax=100,
                        colorscale=SHARE_SCALE, showscale=True,
                        colorbar=dict(title=dict(text="Renewable share (%)", side="top", font=dict(size=11)),
                                      orientation="h", x=0, xanchor="left", y=0.1,
                                      yanchor="bottom", thickness=8, len=0.3, xpad=6, ypad=0, tickfont=dict(size=9),
                                      tickvals=[100 * i / len(SHARE_COLORS) for i in range(len(SHARE_COLORS) + 1)],
                                      tickformat=".0f")),
            selected=dict(marker=dict(opacity=0)), unselected=dict(marker=dict(opacity=0)),
        ))

    @staticmethod
    def _add_plants(fig, df):
        fig.add_trace(go.Scatter(x=_joined_outlines("x"), y=_joined_outlines("y"), mode="lines",
                                 fill="toself", fillcolor=LAND_COLOR, hoverinfo="skip",
                                 line=dict(color="white", width=0.5), showlegend=False))
        plants = _by_size(df)
        fig.add_trace(go.Scattergl(
            x=plants["map_x"].to_numpy("float32"), y=plants["map_y"].to_numpy("float32"),
            customdata=plants[KEY], text=plants["hover_name"], mode="markers", showlegend=False,
            hovertemplate=PLANT_HOVER,
            marker=dict(size=plants["capacity_mw"].to_numpy("float32"), sizemode="area",
                        sizeref=_SIZEREF, sizemin=MIN_DIAMETER, opacity=POINT_OPACITY,
                        color=plants["fuel_code"].to_numpy("int8"), **FUEL_RANGE,
                        colorscale=FUEL_SCALE, line=dict(width=0)),
        ))
        fig.add_trace(go.Scattergl(
            x=[], y=[], customdata=[], text=[], mode="markers", showlegend=False,
            hovertemplate=PLANT_HOVER,
            marker=dict(size=[], sizemode="area", sizeref=_SIZEREF, sizemin=MIN_DIAMETER + 1,
                        opacity=1, color=[], **FUEL_RANGE, colorscale=FUEL_SCALE,
                        line=dict(color=OUTLINE_COLOR, width=0)),
        ))

    def highlight(self, df, ctrl, selection):
        patch = Patch()
        if ctrl[MODE_ID] == PLANTS:
            self._apply_plants(patch, df, selection)
        else:
            for i, color in enumerate(_country_colors(df, selection)):
                patch["data"][i]["fillcolor"] = color
        self.clear_other_brush(patch, selection)
        return patch

    def _apply_plants(self, fig, df, selection):
        """Grey context and the selected plants on top; fig is a go.Figure or a Patch."""
        data = fig["data"]
        base, top = data[PLANTS_T], data[SELECTED]
        plants = _by_size(df)
        self.show_plants(base, plants, selection, POINT_OPACITY)
        sub = plants[self.selected_mask(plants, selection)]
        self.show_selected(top, sub, "map_x", "map_y")
        top["marker"]["size"] = packed(sub["capacity_mw"])
        top["marker"]["line"]["width"] = outline_width(len(sub), 0.7)

    def register_callbacks(self, app):
        @app.callback(Output(LEGEND_ID, "children"), Input(MODE_ID, "value"),
                      prevent_initial_call=True)
        def update_legend(mode):
            return _legend(mode)

    @staticmethod
    def _plants_of(df, codes):
        return df.loc[df["country"].astype(str).isin(codes), KEY].tolist() or no_update

    def ids_from_event(self, prop, data, df, ctrl):
        if prop == "selectedData":
            ids = ids_from_selected_data(data)
            codes = {i[len(COUNTRY_PREFIX):] for i in ids or [] if i.startswith(COUNTRY_PREFIX)}
            return self._plants_of(df, codes) if codes else ids
        if not data or not data.get("points"):
            return no_update
        point = data["points"][0]
        if ctrl[MODE_ID] == SHARE and point["curveNumber"] < len(CODES):  # the filled outline of a country
            return self._plants_of(df, {CODES[point["curveNumber"]]})
        custom = point.get("customdata")
        return [custom] if isinstance(custom, str) and not custom.startswith(COUNTRY_PREFIX) else no_update


def make_plant_map(df):
    return PlantMap("Plants and renewable share on the map", "plant-map", df)
