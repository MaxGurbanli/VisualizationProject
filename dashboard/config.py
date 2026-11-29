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

# Choropleth: single-hue sequential blue ramp, light = low renewable share (D15).
# Kept to the lighter half of the ramp so the plant points on top stay visible.
SHARE_COLORSCALE = [[0.0, "#eef5fd"], [0.5, "#9dc8f7"], [1.0, "#2370cd"]]

# Marker symbol by source of generation_2017_best (D18, keeps D6).
SOURCE_SYMBOL = {"reported": "circle", "estimated": "x", None: "circle-open"}
