"""World map: renewable-share choropleth with plants as points (T2, T3, D15).

Equal Earth projection, an equal-area projection, so shaded country areas are
comparable (Mercator inflates high latitudes). Countries are shaded by renewable
share of installed capacity (a rate, so country size does not drive the shade),
single-hue sequential ramp. Plants are points, colour = fuel group, area
proportional to capacity.

Trace layout (fixed, so patches can address traces by index):
  0     Choropleth of renewable share (countries in the country filter, or all)
  1..4  one Scattergeo trace per fuel group
  5     overlay: the selected plants, fuel colour with a dark outline (D13)

Linking: a box or lasso over plants selects them; a click on a plant selects it,
a click on a country selects that country's plants in the current filter.

The skeleton found that patching `selectedpoints` does not render reliably on a
map (it used Scattermap tiles, Plotly 7.1), and Plotly keeps its own brush state on
the brushed traces. So this Scattergeo map also draws the selection as the overlay
trace and bumps layout.datarevision to force the redraw.
"""

from itertools import count

import numpy as np
import plotly.graph_objects as go
from dash import Patch, no_update

from ..config import CONTEXT_COLOR, FUEL_COLORS, OUTLINE_COLOR, SHARE_COLORSCALE
from ..data import FUEL_GROUPS, KEY, country_table, get_data
from ..selection import ids_from_selected_data
from .base import View

OVERLAY = 1 + len(FUEL_GROUPS)
# Thousands of grey context points pile up in dense regions (USA, China, India) and
# would hide the choropleth, so the map pushes them back further than other views.
MAP_CONTEXT_OPACITY = 0.12
MAX_DIAMETER = 22  # px for the largest plant in the database
MIN_DIAMETER = 2
_SIZEREF = 2.0 * float(get_data()["capacity_mw"].max()) / MAX_DIAMETER ** 2
_revision = count(1)

PLANT_HOVER = "%{text}<br>%{customdata}<br>%{marker.size:,.0f} MW<extra>%{fullData.name}</extra>"


def _countries(df):
    """Countries that have plants in the current filter; the share itself is over
    all of a country's plants (D9)."""
    countries = country_table()
    return countries[countries["country"].isin(df["country"].astype(str).unique())]


class PlantMap(View):
    events = ("selectedData", "clickData")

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
            unselected=dict(marker=dict(opacity=1)),
            name="countries",
        ))
        for group in FUEL_GROUPS:
            sub = df[df["fuel_group"] == group]
            fig.add_trace(go.Scattergeo(
                lat=sub["latitude"], lon=sub["longitude"], customdata=sub[KEY],
                text=sub["name"], mode="markers", name=group, showlegend=False,
                marker=dict(size=sub["capacity_mw"], sizemode="area", sizeref=_SIZEREF,
                            sizemin=MIN_DIAMETER, color=FUEL_COLORS[group], opacity=0.75,
                            line=dict(width=0)),
                hovertemplate=PLANT_HOVER,
            ))
        fig.add_trace(go.Scattergeo(
            lat=[], lon=[], customdata=[], text=[], mode="markers", name="Selected",
            showlegend=False,
            marker=dict(size=[], sizemode="area", sizeref=_SIZEREF, sizemin=MIN_DIAMETER + 1,
                        line=dict(color=OUTLINE_COLOR, width=0.7)),
            hovertemplate=PLANT_HOVER,
        ))
        self.add_fuel_legend(fig, go.Scattergeo, lat=[None], lon=[None])
        fig.update_layout(
            dragmode="select",
            margin=dict(l=0, r=0, t=0, b=0),
            geo=dict(projection=dict(type="equal earth"), showframe=False,
                     showcoastlines=False, showcountries=True, countrycolor="white",
                     showland=True, landcolor="#f2f2f2", lataxis=dict(range=[-60, 85])),
            legend=dict(orientation="h", y=0, yanchor="bottom", x=0, itemclick=False,
                        itemdoubleclick=False, bgcolor="rgba(255,255,255,0.7)"),
            annotations=[dict(text="Point area ∝ capacity", xref="paper", yref="paper",
                              x=1, y=0, xanchor="right", yanchor="bottom", showarrow=False,
                              font=dict(size=11, color="#555"))],
            uirevision="map",
        )
        self._apply(fig, df, selection)
        return fig

    def highlight(self, df, ctrl, selection):
        patch = Patch()
        self._apply(patch, df, selection)
        self.clear_other_brush(patch, selection)
        # Dash applies the patch to the stored figure in place, so Plotly's diff can
        # miss the change on a map; a new datarevision forces the redraw.
        patch["layout"]["datarevision"] = next(_revision)
        return patch

    def _apply(self, fig, df, selection):
        data = fig["data"]
        data[0]["selectedpoints"] = None
        for i, group in enumerate(FUEL_GROUPS, start=1):
            data[i]["marker"]["color"] = CONTEXT_COLOR if selection else FUEL_COLORS[group]
            data[i]["marker"]["opacity"] = MAP_CONTEXT_OPACITY if selection else 0.75
            data[i]["selectedpoints"] = None
        sub = df[self.selected_mask(df, selection)]
        data[OVERLAY]["lat"] = sub["latitude"].tolist()
        data[OVERLAY]["lon"] = sub["longitude"].tolist()
        data[OVERLAY]["customdata"] = sub[KEY].tolist()
        data[OVERLAY]["text"] = sub["name"].tolist()
        data[OVERLAY]["marker"]["size"] = sub["capacity_mw"].tolist()
        data[OVERLAY]["marker"]["color"] = [FUEL_COLORS[g] for g in sub["fuel_group"]]
        data[OVERLAY]["selectedpoints"] = None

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
