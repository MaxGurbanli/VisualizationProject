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


# One number per point and a colour scale with one step per fuel group, so that one scatter
# trace can hold all groups and the draw order is free (D33).
def stepped_scale(colors):
    """Plotly colour scale with one flat step per colour (no blending between them)."""
    n = len(colors)
    return [[(i + end) / n, c] for i, c in enumerate(colors) for end in (0, 1)]


FUEL_SCALE = stepped_scale(list(FUEL_COLORS.values()))
FUEL_RANGE = dict(cmin=-0.5, cmax=len(FUEL_COLORS) - 0.5)  # data.fuel_code 0..3 mid-step

# Marks that stand for countries, not fuels (parallel coordinates, clusters): one dark
# slate, so they cannot be mistaken for a fuel group or for a step of the blue ramp.
COUNTRY_COLOR = "#37474f"
# 72 crossing lines in the dark slate are too heavy when none is selected (the axis values
# drown), so they are a lighter step of the same hue until a selection picks some out.
COUNTRY_COLOR_REST = "#78909c"

# Choropleth: single-hue sequential blue ramp, light = low renewable share (D15), in seven
# discrete classes of equal width (D32): people tell only a few luminance steps apart
# between separated regions (Munzner p.223), and a class can be matched with the legend.
# ColorBrewer Blues classes 2-8 (CIE L* 92 to 35). The lightest class is left out so that
# 0% stays distinct from the white ocean, and the darkest (#08306b, L* 21) because it reads
# as black next to the other countries.
SHARE_COLORS = ["#deebf7", "#c6dbef", "#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#08519c"]
SHARE_SCALE = stepped_scale(SHARE_COLORS)


def share_color(share):
    """Class colour of a renewable share between 0 and 1."""
    return SHARE_COLORS[min(int(share * len(SHARE_COLORS)), len(SHARE_COLORS) - 1)]


# Countries with no plants in the current filter: neutral grey, named in a legend
# entry, so "no data" does not read as "0% renewable" (the ramp's light end).
NO_DATA_COLOR = "#c8c8c8"
# Base land in the plants mode of the map (D31): neutral, encodes nothing.
LAND_COLOR = "#f2f2f2"

# Marker symbol by source of generation_2017_best (D18, keeps D6).
SOURCE_SYMBOL = {"reported": "circle", "estimated": "x", None: "circle-open"}
