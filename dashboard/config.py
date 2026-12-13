"""Colours and highlight style shared by all views (design decisions D13, D14, D15)."""

# Fuel-group key, the one categorical colour key across views (D14).
# Residual was grey #888780: it failed the colour-blind check against Renewable
# green (deutan dE 5.2) and doubled as the "not selected" grey, so it is magenta
# now. All pairs pass (worst deutan dE 9.2). Green is below 3:1 contrast on
# white, so fuel groups are always also named (legends, swatch labels, hover).
FUEL_COLORS = {
    "Renewable": "#1baf7a",
    "Fossil": "#eb6834",
    "Nuclear": "#6250d6",
    "Residual": "#c2459a",
}

# Highlight (D13): selected marks keep their fuel colour and get a dark outline;
# everything else is pushed back to light grey at low opacity. Plotly's
# selected.marker has no outline, so every view draws the selection as an
# overlay (an extra trace of the selected plants or bar parts) with marker.line.
CONTEXT_COLOR = "#cfcfcf"
CONTEXT_OPACITY = 0.35
OUTLINE_COLOR = "#1a1a1a"
OUTLINE_WIDTH = 1.2
# Outlines only help when few marks are selected. On thousands of small marks they
# merge into a black band and hide the fuel colour, while the fuel hue against the
# grey context already makes the selection pop out. So point marks get the outline
# only up to this many selected marks.
OUTLINE_MAX_MARKS = 300


def outline_width(n_selected, width=OUTLINE_WIDTH):
    return width if n_selected <= OUTLINE_MAX_MARKS else 0

# Choropleth: single-hue sequential blue ramp, light = low renewable share (D15).
# Since D31 nothing is drawn on top of the shaded countries, so the ramp uses the
# wider lightness range of ColorBrewer Blues (classes 2-8, CIE L* 92 to 35) instead
# of the lighter half (L* 96 to 47) it was limited to while plant points covered it.
# The lightest class is left out so that 0% stays distinct from the white ocean, and
# the darkest (#08306b, L* 21) because it reads as black next to the other countries.
SHARE_COLORSCALE = [[i / 6, c] for i, c in enumerate(
    ["#deebf7", "#c6dbef", "#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#08519c"])]
# Countries with no plants in the current filter: neutral grey, named in a legend
# entry, so "no data" does not read as "0% renewable" (the ramp's light end).
NO_DATA_COLOR = "#c8c8c8"
# Base land in the plants mode of the map (D31): neutral, encodes nothing.
LAND_COLOR = "#f2f2f2"

# Marker symbol by source of generation_2017_best (D18, keeps D6).
SOURCE_SYMBOL = {"reported": "circle", "estimated": "x", None: "circle-open"}
