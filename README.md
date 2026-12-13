# JBI100 Visualization project: Global Power Plant Database

Group project for JBI100 Visualization (TU/e, 2026-27). Data: Global Power Plant Database v1.3.0 by WRI (CC BY 4.0), in `data/` with its data dictionary `data/README.txt`.

## Setup

Requires Python 3.10 or later.

```
python -m venv venv
venv\Scripts\activate          (Windows)
source venv/bin/activate       (macOS/Linux)
pip install -r requirements.txt
```
## Dashboard (interim version)

```
python app.py                    then open http://127.0.0.1:8050 in a browser
```

The first load reads the CSV once (about 1 s). Layout: input panel left, four linked views in the centre, details of the current selection right.

| View | Idiom | Attributes | Task | Writes the selection by |
|---|---|---|---|---|
| Map (`plant_map.py`) | Equal Earth map with two modes (radio control, D31): *Renewable share*, a choropleth of the country's renewable share (countries without plants in the filter in grey); *Plants by fuel*, plants as points (colour = fuel group, area = capacity) on a neutral grey map | country, renewable share, latitude, longitude, fuel group, capacity | T2, T3 | share mode: box or lasso over countries (by their centre), click a country (its plants in the filter); plants mode: box or lasso over plants, click a plant or a country |
| Fuel mix (`fuel_mix.py`) | horizontal stacked bars per country, renewable segment first, top N by total; MW or 100% | country, fuel group, capacity | T1, T3 | click a segment (that country's plants of that fuel group) |
| Scatterplot (`scatterplot.py`) | X and Y from dropdowns, log toggles, colour = fuel group, shape = reported vs estimated generation when an axis mixes the two (`MIXED_SOURCE` in `data.py`) | any two of capacity, commissioning year, generation 2017 (best, reported, estimated), capacity factor | T5 | box or lasso |
| Age view (`age_view.py`) | one commissioning-year histogram per fuel group on a shared x-axis, 5-year bins, MW or plant count; each row states the part of its plants with no commissioning year (not imputed) | commissioning year, fuel group, capacity | T4 | horizontal brush (plants commissioned in the range, all fuel groups); click a bar |

Input panel (`views/menu.py`, `filters.py`): fuel groups, countries, commissioning year (plants without a year pass only while the slider spans the full range; a footnote under the slider says so), capacity (log slider). Only these controls remove plants from the views; everything else highlights. Details panel (`views/details.py`): count, capacity per fuel group and largest countries of the selection, or the facts of a single selected plant.

Derived attributes (`dashboard/data.py`, `prepare()`): fuel group (Renewable: Solar, Wind, Hydro, Geothermal, Biomass, Wave and Tidal; Fossil: Coal, Gas, Oil, Petcoke; Nuclear; Residual: Storage, Waste, Cogeneration, Other), `is_renewable`, `generation_2017_best` (reported 2017 generation where present, else WRI's estimate; 95.6% coverage) with `generation_2017_source`, `capacity_factor_2017` = generation / (capacity x 8.76) with `cf_above_max`, `year_known` (17,489 plants, 50.1%, have no commissioning year; they are not imputed, since a median per fuel would come mostly from US plants, which report every year, while the UK, France and Canada report almost none), and the renewable share of each country's capacity.

| File | What it does |
|---|---|
| `app.py` | builds the layout, registers the callbacks, starts the server |
| `dashboard/main.py`, `config.py`, `assets/` | Dash app object; fuel-group colours and highlight style; CSS (`base.css` from the course template, `style.css` for the three-column layout) |
| `dashboard/data.py` | loads the data once, derived attributes, `apply_filters()` |
| `dashboard/filters.py` | the filter store, written by the input panel |
| `dashboard/selection.py` | the shared selection: one `dcc.Store` with the ids (`gppd_idnr`) of the selected plants; every view writes it and highlights it, so linking works in all directions |
| `dashboard/views/base.py` | `View`: a card with controls and one graph; `build()` on filter or control changes, `highlight()` sends only a `dash.Patch` on selection changes |
| `dashboard/views/*.py` | the four views, the input panel and the details panel |

How linking works, and how to add a view: see the docstrings at the top of `dashboard/selection.py` and `dashboard/views/base.py`.

Highlighting: selected plants keep their fuel colour and get a dark outline; all others turn light grey. Point marks get the outline only when at most 300 are selected (`OUTLINE_MAX_MARKS` in `config.py`): on thousands of small marks the outlines merge into a black band. Plotly's `selected.marker` has no outline, so each view draws the selection as an extra overlay trace (or, in the bar views, as a separate "selected" bar part).

Known issues found while testing (Dash 4.5, Plotly 7.1):

- Selections are passed as plant ids, not as the template's `pointIndex`. Positions differ per view as soon as a view drops plants (the scatterplot leaves out plants without a value or with a non-positive value on a log axis), so `pointIndex` would highlight the wrong plants.
- On maps, updating `selectedpoints` through a patch does not render reliably, and Plotly keeps its own brush state on the brushed view's traces, so the highlight is drawn as an overlay.
- Plotly draws geo points as SVG and redraws every trace of a geo subplot on any change, even one layout key sent as a `dash.Patch`: with all 34,936 plants that took about 4.5 s in the browser per selection, and the other views waited behind it. The map is therefore two stacked graphs (`views/plant_map.py`): the base map with all plants is redrawn only on filter changes, and a transparent overlay on top holds the selected plants and a white veil that fades the rest. `assets/map_overlay.js` keeps the overlay at the base map's zoom and pan, and a clientside callback removes an outdated brush outline on the base map. Plotly's WebGL map (`Scattermap`) would be faster but has only the Web Mercator projection.
- Plotly's `selectedData` holds coordinates, text and indices for every brushed point (2.3 MB for a 12,000-plant brush on the map). A clientside callback per view reduces it to the plant ids and the brushed range before it goes to the server (`selection.py`).
- Clearing an old brush rectangle in one view makes Plotly send an empty selection from that view. `selection.py` ignores an empty selection unless it comes from the view that made the current selection. Rebuilding the brushed view after a filter change, and a click in select mode, also send an empty selection. So an empty selection only clears when the current selection is a brush from that view and the view was not rebuilt since (both judged by server time); the Clear button always clears.
- A per-point `marker.symbol` array makes Plotly validate 35k values (0.4 s per rebuild), so the scatterplot uses one trace per fuel group and generation source instead.
- In plants mode the map context is faded by a white veil (78% opacity) instead of turning grey, since recolouring the 35k base points is what made the map slow. Share mode has no veil (it would change the shade of every country): during a selection the overlay paints all land grey and redraws only the countries that hold selected plants in their shade. Share mode does not draw the 35k plant points at all, so its base figure is 16 KB instead of 2.3 MB and switching to it takes about 0.1 s (back to plants mode about 2 s). Plants mode is the default.
- The map's hover labels are in the base map's top svg, below the overlay; `style.css` lifts that svg and the toolbar above the overlay with a z-index, or the labels are hidden behind it.
- Speed on a laptop with all 34,936 plants, measured in the browser (Chrome) on 1 Dec 2026, from the selection request to the last view redrawn: a scatterplot brush of 1,485 plants 0.5 s, a click on a fuel-mix segment (300 plants) 0.3 s, Clear selection 0.25 s, a year brush of 6,000 plants 0.75 s, a map brush of 12,254 plants 1.5 s (most of it drawing the selected points on the map overlay). Before the overlay a selection took about 5 s. A filter change rebuilds the base map and still takes about 5 s. Server time per callback is 2-60 ms.

## Own work, libraries and AI use

Libraries: pandas, NumPy, Plotly, Dash. The dashboard structure (app object, left menu and right column layout, `graph_card` views, CSS in `dashboard/assets/`) is adapted from the course template https://gitlab.tue.nl/JBI100/dashframework.

AI: Claude (Anthropic, Claude Opus 5.5) wrote the first version of `powerplants/` (parsing, distribution, missing) and `assignment1.py` for Assignment 1, Exercise 1 (c), (d), (f). The group reviewed it. The written answers for Assignment 1 are the group's own.

AI: Claude (Anthropic, Claude Opus 5.5) wrote the dashboard skeleton (`app.py`, `dashboard/`): the data loading hook, the shared-selection linking, the `LinkedView` base class (now `View`) and the two placeholder views, and tested the linking in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) wrote the interim version of the dashboard on 29 Nov 2026, from the group's design (A3 briefs and working notes) and the design decision log: the derived attributes and commissioning-year imputation in `dashboard/data.py`, the input panel and filters (`views/menu.py`, `filters.py`), the details panel (`views/details.py`), the rewrite of the view base class and the selection callbacks (`views/base.py`, `selection.py`), the four views (`plant_map.py`, `fuel_mix.py`, `scatterplot.py`, `age_view.py`), the colours and highlight style in `config.py` (it replaced the Residual grey with magenta after a colour-blindness check) and the layout CSS in `style.css`. It tested brushing, clicking, filtering and clearing in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) made these changes on 30 Nov 2026, after the group agreed the design decisions: the scatterplot marks reported vs estimated generation by shape only when an axis shows an attribute that mixes both (`MIXED_SOURCE` in `dashboard/data.py`, `scatterplot.py`), comment fixes, and the speed figures above. It tested the change in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) made the selection faster on 1 Dec 2026: it measured where the time went in the browser, split the map into a base map and a selection overlay (`views/plant_map.py`, `assets/map_overlay.js`, `style.css`), let a view opt out of server-side highlighting (`highlights` in `views/base.py`), and reduced brush events in the browser before upload (`selection.py`). It tested brushing in every view, clicks, Clear selection, filters and zoom in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) removed the commissioning-year imputation on 3 Dec 2026 (design decision D10, revised): `dashboard/data.py` keeps the reported year and adds `year_known`; the age view states the unknown-year part per fuel group instead of the "show imputed years" toggle; the "include plants with imputed year" filter is gone (`views/menu.py`, `filters.py`); the scatterplot and details panel use the reported year (`scatterplot.py`, `details.py`). It tested the views, the selection labels and the filter callback with Dash's test client. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) changed the map on 13 Dec 2026 after the interim feedback (design decision D31): the plant points are no longer drawn on top of the renewable-share choropleth. `views/plant_map.py` has two modes switched by a radio control (renewable share, plants by fuel), a share-mode selection style (selected countries keep their shade, other land grey, no veil) and country brushing in share mode; `config.py` has a wider ColorBrewer Blues ramp, a no-data grey and the outline limit for large selections (also used in `scatterplot.py`); `selection.py` keeps the brushed countries of a choropleth; `style.css` keeps hover labels above the overlay. It tested both modes, mode switches, box selection, country clicks, hover labels and the scatterplot highlight in Chrome. To be reviewed by the group.
