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
## Dashboard

```
python app.py                    then open http://127.0.0.1:8050 in a browser
```

The first load reads the CSV once (about 1 s). Best viewed at 1920 x 1080 (all views fit without scrolling). Layout: input panel left, seven linked views in three rows, details of the current selection right.

| View | Idiom | Attributes | Task | Writes the selection by |
|---|---|---|---|---|
| Map (`plant_map.py`) | Equal Earth map with two modes: *Plants by fuel*, plants as points (colour = fuel group, area = capacity) on neutral land; *Renewable share*, a choropleth in seven classes (countries without plants in the filter in grey) | country, renewable share, latitude, longitude, fuel group, capacity | T1.1, T1.2 | plants mode: box, lasso or click on plants; share mode: box or lasso over countries (by their centre), click a country (its plants in the filter) |
| Fuel mix (`fuel_mix.py`) | horizontal stacked bars per country, largest total first; MW or 100%; all countries, 14 in view, scroll for the rest; menu for the fuel group on the baseline | country, fuel group, capacity | T1.1, T1.3 | click a segment (that country's plants of that fuel group) |
| Scatterplot (`scatterplot.py`) | X and Y from dropdowns, log toggles, colour = fuel group, shape = reported vs estimated generation when an axis mixes the two (`MIXED_SOURCE` in `data.py`) | any two of capacity, commissioning year, generation 2017 (best, reported, estimated), capacity factor | T2.2, T3.1 | box or lasso |
| Parity plot (`parity_plot.py`) | estimated against reported generation 2017 on equal log axes, y = x line and a band of 25% around it | estimated and reported generation, fuel group, estimation method | T3.1 | box or lasso; the menu selects the plants of one estimation method |
| Age view (`age_view.py`) | one commissioning-year histogram per fuel group on a shared x-axis, 5-year bins, MW or plant count; each row states the part of its plants with no commissioning year (not imputed) | commissioning year, fuel group, capacity | T2.3, T3.2 | horizontal brush (plants commissioned in the range, all fuel groups); click a bar |
| Parallel coordinates (`parallel_coordinates.py`) | one line per country, six axes, axes can be dragged to another place | renewable share, mean known year, median plant size, median capacity factor, total capacity, share of plants without a year | T1.1, T2.1 | brush a range on one or more axes |
| Country clusters (`cluster_view.py`) | box plots, one row per cluster and one panel per attribute; the selected countries as dots | the first five attributes of the parallel coordinates, cluster | T1.1, T2.1 | a button per cluster |

Input panel (`views/menu.py`, `filters.py`): fuel groups, countries, commissioning year (plants without a year pass only while the slider spans the full range; a footnote under the slider says so), capacity (log slider). Only these controls remove plants from the views; everything else highlights. A histogram above each slider shows how many plants a range would keep. The button under the country list puts the countries of the current selection in the list, so a selection only becomes a filter when the user asks for it. Details panel (`views/details.py`): count, capacity per fuel group and largest countries of the selection; the attribute values per country after a selection in a country view; or the facts of a single selected plant, with a button that selects similar plants (same fuel group, capacity within 20%).

Derived attributes (`dashboard/data.py`, `prepare()`): fuel group (Renewable: Solar, Wind, Hydro, Geothermal, Biomass, Wave and Tidal; Fossil: Coal, Gas, Oil, Petcoke; Nuclear; Residual: Storage, Waste, Cogeneration, Other), `is_renewable`, `generation_2017_best` (reported 2017 generation where present, else WRI's estimate; 95.6% coverage) with `generation_2017_source`, `capacity_factor_2017` = generation / (capacity x 8.76) with `cf_above_max`, `year_known` (17,489 plants, 50.1%, have no commissioning year; they are not imputed, since a median per fuel would come mostly from US plants, which report every year, while the UK, France and Canada report almost none), and the country table (`country_table()`): renewable share of capacity, total capacity, median plant size, mean known commissioning year, median capacity factor and share of plants without a year. The two country views draw only the 72 of 167 countries with at least 10 plants, 5 known years and 5 capacity factors (85% of the plants, 91% of the capacity); the UK, Australia, Mexico, Norway and Chile are left out because they report no commissioning years.

Precomputed files, both committed, so these commands are only needed after a change of the data or the method:

```
python -m dashboard.clustering --check    writes data/country_clusters.csv and prints how stable the clusters are
python -m dashboard.basemap <folder>      writes data/country_outlines.json from the Natural Earth files
```

| File | What it does |
|---|---|
| `app.py` | builds the layout, registers the callbacks, starts the server |
| `dashboard/main.py`, `config.py`, `assets/` | Dash app object; fuel-group colours and highlight style; CSS (`base.css` from the course template, `style.css` for the three-column layout) |
| `dashboard/data.py` | loads the data once, derived attributes, `apply_filters()` |
| `dashboard/basemap.py` | Equal Earth projection and the country outlines |
| `dashboard/clustering.py` | k-means clusters of the countries (NumPy) |
| `dashboard/filters.py` | the filter store, written by the input panel |
| `dashboard/selection.py` | the shared selection: one `dcc.Store` with the ids (`gppd_idnr`) of the selected plants; every view writes it and highlights it, so linking works in all directions |
| `dashboard/views/base.py` | `View`: a card with controls and one graph; `build()` on filter or control changes, `highlight()` sends only a `dash.Patch` on selection changes |
| `dashboard/views/*.py` | the seven views, the input panel and the details panel |

How linking works, and how to add a view: see the docstrings at the top of `dashboard/selection.py` and `dashboard/views/base.py`.

Highlighting: selected plants keep their fuel colour and get a dark outline; all others turn light grey. Point marks get the outline only when at most 300 are selected (`OUTLINE_MAX_MARKS` in `config.py`): on thousands of small marks the outlines merge into a black band. Plotly's `selected.marker` has no outline, so each view draws the selection as an extra overlay trace (or, in the bar views, as a separate "selected" bar part).

Notes from testing (Dash 4.5, Plotly 7.1):

- Selections are passed as plant ids, not as the template's `pointIndex`. Positions differ per view as soon as a view drops plants (the scatterplot leaves out plants without a value or with a non-positive value on a log axis), so `pointIndex` would highlight the wrong plants.
- Plotly's own map type draws points as SVG and redraws all of them on every change, and its WebGL map has only the Web Mercator projection. `plant_map.py` therefore projects the coordinates itself and draws the plants as one WebGL trace on plain axes.
- Plotly converts every value of a colour array into a colour, 110 ms for 35,000 points. During a selection the context points get one constant grey, which skips that.
- Plotly keeps the point numbers of an old brush after its rectangle is gone and applies them to the next data, so points disappear. Every update sets `selectedpoints` to an empty list and gives a new `selectionrevision`.
- A patch only fits the figure it was made for. Each view's "built" store records the filters and controls of the figure on screen, and a view is built again when they differ (for example after a brush while a filter is still loading).
- Plotly's `selectedData` holds coordinates, text and indices for every brushed point (2.3 MB for a 12,000-plant brush). A clientside callback per view reduces it to the plant ids and the brushed range before it goes to the server (`selection.py`).
- Clearing an old brush rectangle in one view makes Plotly send an empty selection from that view. An empty selection only clears when the current selection is a brush from that view and the view was not rebuilt since; the Clear button always clears.
- Plotly's default toolbar has a "Share chart" button that uploads the chart's data to an outside service. The toolbars list their buttons explicitly (`tools` in `views/base.py`), so it is not shown.

Speed with all 34,936 plants, in headless Chrome on a desktop with an RTX 5070 (median of three, from the request to the last view redrawn). The version before (map drawn by Plotly's map type, four views) was measured in the same way on the same computer:

| Interaction | Before, 4 views | Now, 7 views |
|---|---|---|
| First load | 2.6 s | 2.4 s |
| Select 19 plants | 0.16 s | 0.22 s |
| Select 4,235 plants | 0.32 s | 0.24 s |
| Select 11,646 plants | 0.58 s | 0.35 s |
| Clear the selection | 0.12 s | 0.47 s |
| Fuel filter | 0.85 s | 0.65 s |
| Map to plants mode | 0.62 s | 0.33 s |
| Map to share mode | 0.09 s | 0.25 s |

The brush gesture itself is not included. A graph whose update takes longer than one second shows a moving line at its top.

## Own work, libraries and AI use

Libraries: pandas, NumPy, Plotly, Dash. Country outlines: Natural Earth (public domain), 1:50m admin 0 countries. The dashboard structure (app object, left menu and right column layout, `graph_card` views, CSS in `dashboard/assets/`) is adapted from the course template https://gitlab.tue.nl/JBI100/dashframework.

AI: Claude (Anthropic, Claude Opus 5.5) wrote the first version of `powerplants/` (parsing, distribution, missing) and `assignment1.py` for Assignment 1, Exercise 1 (c), (d), (f). The group reviewed it. The written answers for Assignment 1 are the group's own.

AI: Claude (Anthropic, Claude Opus 5.5) wrote the dashboard skeleton (`app.py`, `dashboard/`): the data loading hook, the shared-selection linking, the `LinkedView` base class (now `View`) and the two placeholder views, and tested the linking in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) wrote the interim version of the dashboard on 29 Nov 2026, from the group's design (A3 briefs and working notes) and the design decision log: the derived attributes and commissioning-year imputation in `dashboard/data.py`, the input panel and filters (`views/menu.py`, `filters.py`), the details panel (`views/details.py`), the rewrite of the view base class and the selection callbacks (`views/base.py`, `selection.py`), the four views (`plant_map.py`, `fuel_mix.py`, `scatterplot.py`, `age_view.py`), the colours and highlight style in `config.py` (it replaced the Residual grey with magenta after a colour-blindness check) and the layout CSS in `style.css`. It tested brushing, clicking, filtering and clearing in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) made these changes on 30 Nov 2026, after the group agreed the design decisions: the scatterplot marks reported vs estimated generation by shape only when an axis shows an attribute that mixes both (`MIXED_SOURCE` in `dashboard/data.py`, `scatterplot.py`), comment fixes, and the speed figures above. It tested the change in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) made the selection faster on 1 Dec 2026: it measured where the time went in the browser, split the map into a base map and a selection overlay (`views/plant_map.py`, `assets/map_overlay.js`, `style.css`), let a view opt out of server-side highlighting (`highlights` in `views/base.py`), and reduced brush events in the browser before upload (`selection.py`). It tested brushing in every view, clicks, Clear selection, filters and zoom in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) removed the commissioning-year imputation on 3 Dec 2026 (design decision D10, revised): `dashboard/data.py` keeps the reported year and adds `year_known`; the age view states the unknown-year part per fuel group instead of the "show imputed years" toggle; the "include plants with imputed year" filter is gone (`views/menu.py`, `filters.py`); the scatterplot and details panel use the reported year (`scatterplot.py`, `details.py`). It tested the views, the selection labels and the filter callback with Dash's test client. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) changed the map on 13 Dec 2026 after the interim feedback (design decision D31): the plant points are no longer drawn on top of the renewable-share choropleth. `views/plant_map.py` has two modes switched by a radio control (renewable share, plants by fuel), a share-mode selection style (selected countries keep their shade, other land grey, no veil) and country brushing in share mode; `config.py` has a wider ColorBrewer Blues ramp, a no-data grey and the outline limit for large selections (also used in `scatterplot.py`); `selection.py` keeps the brushed countries of a choropleth; `style.css` keeps hover labels above the overlay. It tested both modes, mode switches, box selection, country clicks, hover labels and the scatterplot highlight in Chrome. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.6) finished the dashboard on 23 Dec 2026, from the group's How section (version 3) and aggregation document. New: the parallel coordinates, the country clusters with their k-means in NumPy, the parity plot (`parallel_coordinates.py`, `cluster_view.py`, `clustering.py`, `parity_plot.py`), the country table in `data.py`, the scented sliders, the "Keep only selected countries" button, the "Select similar plants" button, and the baseline menu and scrolling of the fuel mix (`menu.py`, `details.py`, `fuel_mix.py`, `assets/fuelmix_scroll.js`). Rewritten: the map as a WebGL plot with its own projection (`plant_map.py`, `basemap.py`), which replaces the base map, overlay and veil of 1 and 13 Dec and `assets/map_overlay.js`; the figure callback in `selection.py`; the three-row layout in `style.css`. The choice of views, attributes, number of clusters and eligibility rule is the group's; Claude checked their numbers against the data and tested every interaction in Chrome. To be reviewed by the group.
