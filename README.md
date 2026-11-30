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

## Assignment 1, Exercise 1 (c), (d), (f)

```
python assignment1.py            prints the analysis, writes CSV tables to output/a1/
python assignment1.py --plots    also writes one HTML chart per attribute to output/a1/plots/
```

| Part | Code | Output in `output/a1/` |
|---|---|---|
| (c) parsing | `powerplants/parsing.py`: `load_data()`, `get_value(df, row, column)` | printed |
| (d) distributions and frequencies | `powerplants/distribution.py`: `frequencies()`, `numeric_summary()`, `distribution_report()`, `plot_distributions()` | `attribute_overview.csv`, `numeric_summary.csv`, `frequencies/`, `histograms/`, `plots/` |
| (f) missing values and errors | `powerplants/missing.py`: `missing_per_attribute()`, `missing_per_entry()`, `missing_by_group()`, `find_errors()` | `missing_*.csv`, `errors_summary.csv`, `errors/` |

`output/` is generated and not committed.

## Dashboard (interim version)

```
python app.py                    then open http://127.0.0.1:8050 in a browser
```

The first load reads the CSV once (about 1 s). Layout: input panel left, four linked views in the centre, details of the current selection right. The design choices and their justification are in the group's design decision log (D9-D18 and later); this README only says what the code does.

| View | Idiom | Attributes | Task | Writes the selection by |
|---|---|---|---|---|
| Map (`plant_map.py`) | Equal Earth choropleth of renewable share, plants as points (colour = fuel group, area = capacity) | country, renewable share, latitude, longitude, fuel group, capacity | T2, T3 | box or lasso over plants; click a plant; click a country (its plants in the filter) |
| Fuel mix (`fuel_mix.py`) | horizontal stacked bars per country, renewable segment first, top N by total; MW or 100% | country, fuel group, capacity | T1, T3 | click a segment (that country's plants of that fuel group) |
| Scatterplot (`scatterplot.py`) | X and Y from dropdowns, log toggles, colour = fuel group, shape = reported vs estimated generation when an axis mixes the two (`MIXED_SOURCE` in `data.py`) | any two of capacity, commissioning year, generation 2017 (best, reported, estimated), capacity factor | T5 | box or lasso |
| Age view (`age_view.py`) | one commissioning-year histogram per fuel group on a shared x-axis, 5-year bins, MW or plant count; imputed years hidden by default | commissioning year, fuel group, capacity, imputed flag | T4 | horizontal brush (plants commissioned in the range, all fuel groups); click a bar |

Input panel (`views/menu.py`, `filters.py`): fuel groups, countries, commissioning year (reported years only), capacity (log slider), include plants with an imputed year. Only these controls remove plants from the views; everything else highlights. Details panel (`views/details.py`): count, capacity per fuel group and largest countries of the selection, or the facts of a single selected plant.

Derived attributes (`dashboard/data.py`, `prepare()`): fuel group (Renewable: Solar, Wind, Hydro, Geothermal, Biomass, Wave and Tidal; Fossil: Coal, Gas, Oil, Petcoke; Nuclear; Residual: Storage, Waste, Cogeneration, Other), `is_renewable`, `generation_2017_best` (reported 2017 generation where present, else WRI's estimate; 95.6% coverage) with `generation_2017_source`, `capacity_factor_2017` = generation / (capacity x 8.76) with `cf_above_max`, commissioning year filled with the median per primary fuel (17,479 values; 10 Wave and Tidal plants stay missing) with `year_imputed` and the original in `commissioning_year_raw`, and the renewable share of each country's capacity.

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

Highlighting: selected plants keep their fuel colour and get a dark outline; all others turn light grey. Plotly's `selected.marker` has no outline, so each view draws the selection as an extra overlay trace (or, in the bar views, as a separate "selected" bar part).

Known issues found while testing (Dash 4.5, Plotly 7.1):

- Selections are passed as plant ids, not as the template's `pointIndex`. Positions differ per view as soon as a view drops plants (the scatterplot leaves out plants without a value or with a non-positive value on a log axis), so `pointIndex` would highlight the wrong plants.
- On maps, updating `selectedpoints` through a patch does not render reliably, and Plotly keeps its own brush state on the brushed view's traces. The highlight is therefore drawn as an overlay trace, and the map bumps `layout.datarevision` to force the redraw.
- Clearing an old brush rectangle in one view makes Plotly send an empty selection from that view. `selection.py` ignores an empty selection unless it comes from the view that made the current selection. Rebuilding the brushed view after a filter change, and a click in select mode, also send an empty selection. So an empty selection only clears when the current selection is a brush from that view and the view was not rebuilt since (both judged by server time); the Clear button always clears.
- A per-point `marker.symbol` array makes Plotly validate 35k values (0.4 s per rebuild), so the scatterplot uses one trace per fuel group and generation source instead.
- Map context points are dimmed further than in other views (opacity 0.12), since thousands of grey points pile up in the USA, China and India and would hide the choropleth.
- Speed on a laptop with all 34,936 plants, measured on the server on 30 Nov 2026: figure rebuild 14-62 ms per view, highlight patch 2-12 ms. For a selection of 1,309 plants (Germany) the patches are 5-95 KB (largest for the map, which sends the coordinates of the selected plants), against 2.4 MB for the full map figure and 1.8 MB for the scatterplot, so filter changes (which rebuild the figures) are slower than selections.

## Own work, libraries and AI use

Libraries: pandas, NumPy, Plotly, Dash. The dashboard structure (app object, left menu and right column layout, `graph_card` views, CSS in `dashboard/assets/`) is adapted from the course template https://gitlab.tue.nl/JBI100/dashframework.

AI: Claude (Anthropic, Claude Opus 5.5) wrote the first version of `powerplants/` (parsing, distribution, missing) and `assignment1.py` for Assignment 1, Exercise 1 (c), (d), (f). The group reviewed it. The written answers for Assignment 1 are the group's own.

AI: Claude (Anthropic, Claude Opus 5.5) wrote the dashboard skeleton (`app.py`, `dashboard/`): the data loading hook, the shared-selection linking, the `LinkedView` base class (now `View`) and the two placeholder views, and tested the linking in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) wrote the interim version of the dashboard on 29 Nov 2026, from the group's design (A3 briefs and working notes) and the design decision log: the derived attributes and commissioning-year imputation in `dashboard/data.py`, the input panel and filters (`views/menu.py`, `filters.py`), the details panel (`views/details.py`), the rewrite of the view base class and the selection callbacks (`views/base.py`, `selection.py`), the four views (`plant_map.py`, `fuel_mix.py`, `scatterplot.py`, `age_view.py`), the colours and highlight style in `config.py` (it replaced the Residual grey with magenta after a colour-blindness check) and the layout CSS in `style.css`. It tested brushing, clicking, filtering and clearing in the browser. To be reviewed by the group.

AI: Claude (Anthropic, Claude Opus 5.5) made these changes on 30 Nov 2026, after the group agreed the design decisions: the scatterplot marks reported vs estimated generation by shape only when an axis shows an attribute that mixes both (`MIXED_SOURCE` in `dashboard/data.py`, `scatterplot.py`), comment fixes, and the speed figures above. It tested the change in the browser. To be reviewed by the group.
