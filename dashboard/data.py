"""Data for the dashboard: loaded once at start-up and shared by all views.

prepare() adds the derived attributes (design decisions D9, D10):

- fuel_group: Renewable, Fossil, Nuclear, Residual (our grouping of primary_fuel)
- is_renewable
- generation_2017_best: reported 2017 generation where present, else WRI's estimate,
  with generation_2017_source = "reported" / "estimated" / missing
- capacity_factor_2017 = generation_2017_best / (capacity_mw * 8.76), with
  cf_above_max where it exceeds 1 (more than the physical maximum)
- year_known: whether the plant reports a commissioning year. Missing years are
  not imputed (D10, revised 3 Dec): half the plants have none, mostly outside the
  USA, so a fuel median would be a US-based guess. Views show them as "year unknown".
- renewable_share: renewable MW / total MW of the plant's country (all plants)
- map_x, map_y: the plant's position in the Equal Earth projection (basemap.py)
- fuel_code: position of the fuel group in FUEL_GROUPS, so a scatter trace can colour all
  its points with one small number each
- hover_name: name and primary fuel, for hover labels
- draw_order: a fixed random number, so scatter points of different fuels are drawn mixed
  and the last group in the list does not cover the others (D33)

country_table() has one row per country, with the attributes the parallel coordinates and
the clusters compare. They are computed over all of a country's plants and do not change
with the filters (D26); the filters only decide which countries are shown.
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from powerplants.parsing import load_data

from .basemap import project
from .clustering import CLUSTERS_PATH

# Column that identifies a plant. Every view passes it to Plotly as customdata,
# so a selection is a set of plant ids and not a set of point positions.
# Positions differ per view (a view may drop plants with missing values),
# ids do not.
KEY = "gppd_idnr"

# Order matters: views stack and list the groups in this order, renewable first (D16).
FUEL_GROUPS = ["Renewable", "Fossil", "Nuclear", "Residual"]
FUEL_GROUP_OF = {
    "Solar": "Renewable", "Wind": "Renewable", "Hydro": "Renewable",
    "Geothermal": "Renewable", "Biomass": "Renewable", "Wave and Tidal": "Renewable",
    "Coal": "Fossil", "Gas": "Fossil", "Oil": "Fossil", "Petcoke": "Fossil",
    "Nuclear": "Nuclear",
    "Storage": "Residual", "Waste": "Residual", "Cogeneration": "Residual", "Other": "Residual",
}

# Quantitative attributes offered in the scatterplot dropdowns: column -> axis label.
QUANT_ATTRIBUTES = {
    "capacity_mw": "Capacity (MW)",
    "commissioning_year": "Commissioning year",
    "generation_2017_best": "Generation 2017, best (GWh)",
    "generation_gwh_2017": "Generation 2017, reported (GWh)",
    "estimated_generation_gwh_2017": "Generation 2017, estimated (GWh)",
    "capacity_factor_2017": "Capacity factor 2017",
}
# Attributes that mix reported and estimated values (generation_2017_best and what is
# derived from it). Only when an axis shows one of these does the scatterplot mark the
# source by shape (D6, D30); the other attributes are a single source or none.
MIXED_SOURCE = {"generation_2017_best", "capacity_factor_2017"}
# Attributes whose default scale is logarithmic (skewed, D7).
LOG_BY_DEFAULT = {"capacity_mw", "generation_2017_best", "generation_gwh_2017",
                  "estimated_generation_gwh_2017"}

YEAR_MIN, YEAR_MAX = 1896, 2020
LOG_CAP_MIN, LOG_CAP_MAX = 0.0, float(np.ceil(np.log10(22500) * 10) / 10)  # 1 MW .. ~25,000 MW


def prepare(df):
    """Add the derived attributes listed in the module docstring."""
    df = df.copy()

    group = df["primary_fuel"].astype(str).map(FUEL_GROUP_OF)
    if group.isna().any():
        raise ValueError(f"primary_fuel without a fuel group: {sorted(df.loc[group.isna(), 'primary_fuel'].unique())}")
    df["fuel_group"] = pd.Categorical(group, categories=FUEL_GROUPS, ordered=True)
    df["is_renewable"] = df["fuel_group"] == "Renewable"

    reported = df["generation_gwh_2017"]
    estimated = df["estimated_generation_gwh_2017"]
    df["generation_2017_best"] = reported.where(reported.notna(), estimated)
    df["generation_2017_source"] = pd.Categorical(
        np.select([reported.notna(), estimated.notna()], ["reported", "estimated"], default=None),
        categories=["reported", "estimated"],
    )
    df["capacity_factor_2017"] = df["generation_2017_best"] / (df["capacity_mw"] * 8.76)
    df["cf_above_max"] = df["capacity_factor_2017"] > 1

    df["year_known"] = df["commissioning_year"].notna()

    df["map_x"], df["map_y"] = project(df["longitude"], df["latitude"])
    df["fuel_code"] = df["fuel_group"].cat.codes
    df["draw_order"] = np.random.default_rng(0).permutation(len(df))
    df["hover_name"] = df["name"].astype(str) + " (" + df["primary_fuel"].astype(str) + ")"

    countries = country_table_from(df)
    df["renewable_share"] = df["country"].astype(str).map(countries.set_index("country")["renewable_share"])
    return df


# A country's medians and means only say something about its fleet when enough plants have
# a value, so countries below these limits are left out of the parallel coordinates and
# the clusters instead of being given invented values (D20, D34).
MIN_PLANTS, MIN_YEARS, MIN_CAPACITY_FACTORS = 10, 5, 5


def country_table_from(df):
    """One row per country: code, name, capacity, renewable share and fleet attributes."""
    t = (df.assign(renewable_mw=df["capacity_mw"].where(df["fuel_group"] == "Renewable", 0.0))
         .groupby(["country", "country_long"], observed=True)
         .agg(total_mw=("capacity_mw", "sum"), renewable_mw=("renewable_mw", "sum"),
              n_plants=(KEY, "size"), median_mw=("capacity_mw", "median"),
              mean_year=("commissioning_year", "mean"), n_years=("commissioning_year", "count"),
              median_cf=("capacity_factor_2017", "median"),
              n_cf=("capacity_factor_2017", "count"))
         .reset_index())
    t["country"] = t["country"].astype(str)
    t["country_long"] = t["country_long"].astype(str)
    t["renewable_share"] = t["renewable_mw"] / t["total_mw"]
    t["unknown_year_share"] = 1 - t["n_years"] / t["n_plants"]
    t["eligible"] = ((t["n_plants"] >= MIN_PLANTS) & (t["n_years"] >= MIN_YEARS)
                     & (t["n_cf"] >= MIN_CAPACITY_FACTORS))
    return t


@lru_cache(maxsize=1)
def get_data():
    """Return the prepared DataFrame. Cached, so the CSV is read only once."""
    return prepare(load_data())


@lru_cache(maxsize=1)
def country_table():
    """Per-country table over all plants, with the cluster number (missing if not eligible)."""
    clusters = pd.read_csv(CLUSTERS_PATH, keep_default_na=False)
    return country_table_from(get_data()).merge(clusters[["country", "cluster"]],
                                                on="country", how="left")


def eligible_countries(df):
    """Rows of country_table() that are eligible and have plants in df (the filtered data)."""
    t = country_table()
    return t[t["eligible"] & t["country"].isin(df["country"].cat.categories[df["country"].cat.codes.unique()])]


@lru_cache(maxsize=1)
def _row_of_id():
    return pd.Index(get_data()[KEY])


_last_mask = {}


def selection_mask(selection):
    """Boolean array over all plants: which are selected.

    All views ask for the same selection right after each other, so the last few results
    are kept. The key is the moment the selection was made and its size and ends.
    """
    if not selection or not selection["ids"]:
        return np.zeros(len(get_data()), bool)
    ids = selection["ids"]
    key = (selection.get("source"), selection.get("at"), len(ids), ids[0], ids[-1])
    mask = _last_mask.get(key)
    if mask is None:
        mask = np.zeros(len(get_data()), bool)
        rows = _row_of_id().get_indexer(ids)
        mask[rows[rows >= 0]] = True
        if len(_last_mask) >= 8:
            _last_mask.clear()
        _last_mask[key] = mask
    return mask


DEFAULT_FILTERS = {
    "fuel_groups": FUEL_GROUPS,
    "countries": [],
    "year_range": [YEAR_MIN, YEAR_MAX],
    "log_capacity_range": [LOG_CAP_MIN, LOG_CAP_MAX],
}


def apply_filters(df, filters):
    """Rows of df that pass the input-panel filters (D12: only the input panel filters).

    filters: dict like DEFAULT_FILTERS, or None for no filtering. Plants without a
    commissioning year (D10) are kept only while the year slider spans the full
    range, since nothing is known about their year (D22).
    """
    if not filters:
        return df
    mask = df["fuel_group"].isin(filters.get("fuel_groups") or [])
    countries = filters.get("countries") or []
    if countries:
        mask &= df["country_long"].isin(countries)
    lo, hi = filters.get("year_range") or [YEAR_MIN, YEAR_MAX]
    year = df["commissioning_year"]
    # Slider ends mean "no bound" (some fractional years sit just above 2020).
    in_range = ((year >= lo) | (lo <= YEAR_MIN)) & ((year <= hi) | (hi >= YEAR_MAX))
    if not (lo <= YEAR_MIN and hi >= YEAR_MAX):
        in_range &= year.notna()
    mask &= in_range
    cap_lo, cap_hi = filters.get("log_capacity_range") or [LOG_CAP_MIN, LOG_CAP_MAX]
    mask &= df["capacity_mw"].between(10 ** cap_lo, 10 ** cap_hi)
    return df[mask]


def filtered_data(filters):
    return apply_filters(get_data(), filters)


def slider_histogram(attribute, filters, n_bins=32):
    """Plants per bin along a filter slider, for the scented sliders (D38).

    Counts the plants that pass the *other* filters, so the bars show what moving this
    slider would bring back or remove. attribute: "year_range" or "log_capacity_range".
    Returns (bin edges, counts); plants without a year are in no bin.
    """
    others = {**(filters or DEFAULT_FILTERS), attribute: DEFAULT_FILTERS[attribute]}
    df = filtered_data(others)
    lo, hi = DEFAULT_FILTERS[attribute]
    values = df["commissioning_year"].dropna() if attribute == "year_range" else np.log10(df["capacity_mw"])
    counts, edges = np.histogram(np.clip(values, lo, hi), bins=n_bins, range=(lo, hi))
    return edges, counts
