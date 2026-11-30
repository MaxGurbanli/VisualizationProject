"""Data for the dashboard: loaded once at start-up and shared by all views.

prepare() adds the derived attributes (design decisions D9, D10):

- fuel_group: Renewable, Fossil, Nuclear, Residual (our grouping of primary_fuel)
- is_renewable
- generation_2017_best: reported 2017 generation where present, else WRI's estimate,
  with generation_2017_source = "reported" / "estimated" / missing
- capacity_factor_2017 = generation_2017_best / (capacity_mw * 8.76), with
  cf_above_max where it exceeds 1 (more than the physical maximum)
- commissioning_year: missing values filled with the median per primary fuel,
  year_imputed flags them, commissioning_year_raw keeps the original
- renewable_share: renewable MW / total MW of the plant's country (all plants)
"""

from functools import lru_cache

import numpy as np
import pandas as pd

from powerplants.parsing import load_data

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

    df["commissioning_year_raw"] = df["commissioning_year"]
    median_year = df.groupby("primary_fuel", observed=True)["commissioning_year"].transform("median")
    df["year_imputed"] = df["commissioning_year"].isna() & median_year.notna()
    df["commissioning_year"] = df["commissioning_year"].fillna(median_year)

    countries = country_table_from(df)
    df["renewable_share"] = df["country"].astype(str).map(countries.set_index("country")["renewable_share"])
    return df


def country_table_from(df):
    """One row per country: ISO-3 code, name, total MW, renewable MW, renewable share."""
    t = (df.assign(renewable_mw=df["capacity_mw"].where(df["fuel_group"] == "Renewable", 0.0))
         .groupby(["country", "country_long"], observed=True)
         .agg(total_mw=("capacity_mw", "sum"), renewable_mw=("renewable_mw", "sum"),
              n_plants=(KEY, "size"))
         .reset_index())
    t["country"] = t["country"].astype(str)
    t["country_long"] = t["country_long"].astype(str)
    t["renewable_share"] = t["renewable_mw"] / t["total_mw"]
    return t


@lru_cache(maxsize=1)
def get_data():
    """Return the prepared DataFrame. Cached, so the CSV is read only once."""
    return prepare(load_data())


@lru_cache(maxsize=1)
def country_table():
    """Per-country table over all plants (renewable share is not affected by filters)."""
    return country_table_from(get_data())


DEFAULT_FILTERS = {
    "fuel_groups": FUEL_GROUPS,
    "countries": [],
    "year_range": [YEAR_MIN, YEAR_MAX],
    "log_capacity_range": [LOG_CAP_MIN, LOG_CAP_MAX],
    "include_imputed": True,
}


def apply_filters(df, filters):
    """Rows of df that pass the input-panel filters (D12: only the input panel filters).

    filters: dict like DEFAULT_FILTERS, or None for no filtering. The year slider
    filters on the reported commissioning year only: plants whose year is missing
    or imputed (a fuel median, D10) are kept only while the slider spans the full
    range, since nothing is known about their real year. include_imputed=False
    drops the plants with an imputed year altogether.
    """
    if not filters:
        return df
    mask = df["fuel_group"].isin(filters.get("fuel_groups") or [])
    countries = filters.get("countries") or []
    if countries:
        mask &= df["country_long"].isin(countries)
    lo, hi = filters.get("year_range") or [YEAR_MIN, YEAR_MAX]
    year = df["commissioning_year_raw"]
    # Slider ends mean "no bound" (some fractional years sit just above 2020).
    in_range = ((year >= lo) | (lo <= YEAR_MIN)) & ((year <= hi) | (hi >= YEAR_MAX))
    if not (lo <= YEAR_MIN and hi >= YEAR_MAX):
        in_range &= year.notna()
    mask &= in_range
    cap_lo, cap_hi = filters.get("log_capacity_range") or [LOG_CAP_MIN, LOG_CAP_MAX]
    mask &= df["capacity_mw"].between(10 ** cap_lo, 10 ** cap_hi)
    if not filters.get("include_imputed", True):
        mask &= ~df["year_imputed"]
    return df[mask]


def filtered_data(filters):
    return apply_filters(get_data(), filters)
