"""Commissioning-year distribution per fuel group (T2.3, T3.2, D17).

Quantitative distribution idiom for A3 ex. 2d. One histogram row per fuel group,
juxtaposed on a shared x-axis (superimposed fills would occlude each other).
y = installed capacity (MW) by default, since T2.3 compares the age profile of each
fuel's capacity; or number of plants. Each row has its own y scale (Renewable has
24,794 plants, Nuclear 195), so rows compare shapes, not heights.

Half the plants have no commissioning year and are not imputed (D10). They
cannot sit on the year axis, so each row states its unknown-year part as text at
the top left, where the early-year bars are low ("year unknown: 40% of capacity"), and,
while a selection exists, how much of the selection has no year. A bar for them
would set the row's y scale and flatten the histogram whose shape the row is for.

Counts are binned on the server (5-year bins), so a highlight patch sends a few
dozen numbers per row, not the years of every plant.
  trace 2*i     all shown plants of fuel group i (grey while a selection exists)
  trace 2*i+1   the selected plants of fuel group i, fuel colour, dark outline

Linking: brushing a year range selects the plants commissioned in it across all
fuel groups (a cohort, so every row shows its part of it); a click on a bar
selects that fuel group's plants in that bin.
"""

import numpy as np
import plotly.graph_objects as go
from dash import Patch, dcc, no_update
from plotly.subplots import make_subplots

from ..config import CONTEXT_COLOR, FUEL_COLORS, OUTLINE_COLOR, OUTLINE_WIDTH
from ..data import FUEL_GROUPS, KEY
from .base import FONT, TITLE_FONT, ZOOM_TOOLS, View

MEASURE_ID = "age-measure"
BIN = 5
EDGES = np.arange(1895, 2025 + BIN, BIN)
CENTRES = (EDGES[:-1] + BIN / 2).tolist()


def _shown(df):
    return df[df["year_known"]]


def _total(sub, measure):
    return sub["capacity_mw"].sum() if measure == "mw" else len(sub)


def _unknown_text(group_df, measure, selected):
    """Label for one row: the part of the row's plants (or of the selection) without a year."""
    what = "capacity" if measure == "mw" else "plants"

    def amount(sub):
        v = _total(sub, measure)
        return f"{v:,.0f} MW" if measure == "mw" else f"{v:,.0f} plants"

    unknown = group_df[~group_df["year_known"]]
    if selected is not None:
        sel_all = group_df[selected.loc[group_df.index]]
        sel_unknown = sel_all[~sel_all["year_known"]]
        if len(sel_all) == 0:
            return ""
        return f"selected: {amount(sel_all)}, year unknown {amount(sel_unknown)}"
    total = _total(group_df, measure)
    if total == 0:
        return ""
    return f"year unknown: {100 * _total(unknown, measure) / total:.0f}% of {what}"


def _binned(sub, measure):
    weights = sub["capacity_mw"] if measure == "mw" else None
    counts, _ = np.histogram(sub["commissioning_year"], bins=EDGES, weights=weights)
    return counts


class AgeView(View):
    control_specs = ((MEASURE_ID, "value", "mw"),)
    events = ("selectedData", "clickData")
    card_class = "card-third"
    tools = (("select2d",), ZOOM_TOOLS)  # only a horizontal box brush makes sense on a year axis

    def make_controls(self):
        return [
            dcc.RadioItems(id=MEASURE_ID, options=[{"label": "MW", "value": "mw"},
                                                   {"label": "plants", "value": "n"}],
                           value="mw", inline=True, className="inline-check"),
        ]

    def build(self, df, ctrl, selection):
        measure = ctrl[MEASURE_ID]
        fig = make_subplots(rows=len(FUEL_GROUPS), cols=1, shared_xaxes=True,
                            vertical_spacing=0.04)
        unit = "MW" if measure == "mw" else "plants"
        for row, group in enumerate(FUEL_GROUPS, start=1):
            for part in ("all", "selected"):
                fig.add_trace(go.Bar(
                    x=CENTRES, y=[0] * len(CENTRES), width=BIN * 0.92, name=group,
                    showlegend=False,
                    customdata=[[group, int(e), int(e) + BIN - 1] for e in EDGES[:-1]],
                    hovertemplate=(f"{group}, %{{customdata[1]}}-%{{customdata[2]}}<br>"
                                   + ("selected: " if part == "selected" else "")
                                   + f"%{{y:,.0f}} {unit}<extra></extra>"),
                    marker=dict(color=FUEL_COLORS[group], line=dict(width=0)),
                ), row=row, col=1)
            fig.update_yaxes(row=row, col=1, gridcolor="#eee", rangemode="tozero",
                             fixedrange=True, nticks=3, tickfont=dict(size=10))
        fig.update_xaxes(gridcolor="#eee", range=[EDGES[0], EDGES[-1]])
        fig.update_xaxes(title=dict(text="Commissioning year", standoff=4, font=TITLE_FONT), row=len(FUEL_GROUPS), col=1)
        fig.update_layout(
            font=FONT, barmode="overlay", dragmode="select", selectdirection="h",
            margin=dict(l=42, r=8, t=18, b=34),
            plot_bgcolor="white",
            annotations=list(fig.layout.annotations) + [dict(
                text=f"{unit} per {BIN}-year bin, own scale per row · "
                     f"{int((~df['year_known']).sum()):,} plants without a year",
                xref="paper", yref="paper", x=0, y=1.0, xshift=-36, xanchor="left", yanchor="bottom",
                showarrow=False, font=dict(size=10, color="#555"))],
            uirevision="age",
        )
        # One label per row, annotations 1..4 (annotation 0 is the note above).
        for row in range(1, len(FUEL_GROUPS) + 1):
            fig.add_annotation(text="", row=row, col=1, xref="x domain", yref="y domain",
                               x=0.01, y=1, xanchor="left", yanchor="top", showarrow=False,
                               font=dict(size=10, color="#333"), bgcolor="rgba(255,255,255,0.8)")
        self._apply(fig, df, measure, selection)
        return fig

    def highlight(self, df, ctrl, selection):
        patch = Patch()
        self._apply(patch, df, ctrl[MEASURE_ID], selection)
        self.clear_other_brush(patch, selection)
        return patch

    def _apply(self, fig, df, measure, selection):
        """Bars and row labels; fig is a go.Figure or a Patch (same indexing)."""
        data = fig["data"]
        labels = fig["layout"]["annotations"]
        all_selected = self.selected_mask(df, selection)
        shown = _shown(df)
        selected = all_selected.loc[shown.index]
        for i, group in enumerate(FUEL_GROUPS):
            # The row's name is dark text with a colour swatch: coloured text would be hard to
            # read (green has less than 3:1 contrast on white, D14).
            note = _unknown_text(df[df["fuel_group"] == group], measure,
                                 all_selected if selection else None)
            labels[1 + i]["text"] = (f'<span style="color:{FUEL_COLORS[group]}">■</span> '
                                     f"<b>{group}</b>  {note}")
            in_group = shown["fuel_group"] == group
            data[2 * i]["y"] = _binned(shown[in_group], measure).tolist()
            data[2 * i]["marker"]["color"] = CONTEXT_COLOR if selection else FUEL_COLORS[group]
            data[2 * i]["selectedpoints"] = None
            data[2 * i + 1]["y"] = _binned(shown[in_group & selected], measure).tolist()
            data[2 * i + 1]["marker"]["line"] = dict(color=OUTLINE_COLOR, width=OUTLINE_WIDTH) \
                if selection else dict(width=0)
            data[2 * i + 1]["selectedpoints"] = None

    def ids_from_event(self, prop, data, df, ctrl):
        shown = _shown(df)
        if prop == "clickData":
            if not data or not data.get("points"):
                return no_update
            custom = data["points"][0].get("customdata")
            if not custom:
                return no_update
            group, lo = custom[0], custom[1]
            year = shown["commissioning_year"]
            ids = shown.loc[(shown["fuel_group"] == group) & (year >= lo) & (year < lo + BIN), KEY]
            return ids.tolist() or no_update
        # selectedData: use the brushed x range, whichever row it was drawn in.
        if not data:
            return None
        ranges = [v for k, v in (data.get("range") or {}).items() if k.startswith("x")]
        if not ranges:
            # No x range (e.g. a lasso): not a year brush, so leave the selection alone.
            return None if not data.get("points") else no_update
        lo, hi = sorted(ranges[0])
        year = shown["commissioning_year"]
        ids = shown.loc[(year >= lo) & (year <= hi), KEY].tolist()
        return ids or None


def make_age_view(df):
    return AgeView("When the capacity was built", "age-view", df)
