"""Country outlines for the map, in Equal Earth coordinates (D15, D32).

The map draws everything on plain x/y axes, so both the plants and the country
outlines are projected here, once, instead of by Plotly:

- project(lon, lat): the Equal Earth projection (Savric, Patterson and Jenny 2019), an
  equal-area projection, so shaded areas stay comparable between countries.
- outlines(): {country code: {"x", "y", "label"}} read from data/country_outlines.json.

The JSON file is made once from Natural Earth's 1:50m countries (public domain,
naturalearthdata.com, ne_50m_admin_0_countries.geojson):

    python -m dashboard.basemap path/to/ne_50m_admin_0_countries.geojson

make_outlines() projects the borders, simplifies them (Douglas-Peucker) to about a third
of a pixel at world scale, and drops islands too small to see.
"""

import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

OUTLINES_PATH = Path(__file__).resolve().parent.parent / "data" / "country_outlines.json"

_A = (1.340264, -0.081106, 0.000893, 0.003796)  # coefficients of the projection
TOLERANCE = 0.003  # projected units; the world is about 5.4 wide
MIN_AREA = 2e-5    # smallest island kept (the largest part of a country is always kept)


def project(lon, lat):
    """Equal Earth x, y (radians on the unit sphere) of longitudes and latitudes in degrees."""
    lam, phi = np.radians(np.asarray(lon, float)), np.radians(np.asarray(lat, float))
    t = np.arcsin(np.sqrt(3) / 2 * np.sin(phi))
    a1, a2, a3, a4 = _A
    x = (2 * np.sqrt(3) * lam * np.cos(t)
         / (3 * (9 * a4 * t**8 + 7 * a3 * t**6 + 3 * a2 * t**2 + a1)))
    y = a4 * t**9 + a3 * t**7 + a2 * t**3 + a1 * t
    return x, y


@lru_cache(maxsize=1)
def outlines():
    return json.loads(OUTLINES_PATH.read_text(encoding="utf-8"))


# -- making the file ----------------------------------------------------------------

def _simplify(points, tolerance):
    """Douglas-Peucker: drop points closer than tolerance to the line they lie on."""
    keep = np.zeros(len(points), bool)
    keep[[0, -1]] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        p, d = points[a + 1:b], points[b] - points[a]
        length = np.hypot(*d)
        rel = p - points[a]
        dist = (np.abs(d[0] * rel[:, 1] - d[1] * rel[:, 0]) / length if length > 0
                else np.hypot(rel[:, 0], rel[:, 1]))
        i = int(dist.argmax())
        if dist[i] > tolerance:
            keep[a + 1 + i] = True
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    return points[keep]


def _area(points):
    x, y = points[:, 0], points[:, 1]
    return abs(np.dot(x[:-1], y[1:]) - np.dot(x[1:], y[:-1])) / 2


def make_outlines(geojson_path):
    """Write data/country_outlines.json from Natural Earth's country polygons."""
    features = json.loads(Path(geojson_path).read_text(encoding="utf-8"))["features"]
    countries = {}
    for feature in features:
        info, geometry = feature["properties"], feature["geometry"]
        if info["ADM0_A3"] == "ATA":  # outside the default view; its few plants are still drawn
            continue
        # The database uses ISO codes, and KOS for Kosovo, which has no ISO code.
        code = info["ISO_A3_EH"] if info["ISO_A3_EH"] != "-99" else info["ADM0_A3"]
        polygons = (geometry["coordinates"] if geometry["type"] == "MultiPolygon"
                    else [geometry["coordinates"]])
        for polygon in polygons:
            ring = np.array(polygon[0], float)[:, :2]  # holes are other countries, drawn on top
            lon, lat = ring.mean(axis=0)
            # Natural Earth counts French Guiana as France; the database lists it separately.
            in_guiana = code == "FRA" and -56 < lon < -50 and 0 < lat < 7
            points = np.column_stack(project(ring[:, 0], ring[:, 1]))
            countries.setdefault("GUF" if in_guiana else code, []).append(points)

    out = {}
    for code, parts in countries.items():
        parts.sort(key=_area, reverse=True)
        kept = [p for i, p in enumerate(parts) if i == 0 or _area(p) > MIN_AREA]
        x, y = [], []
        for part in kept:
            s = _simplify(part, TOLERANCE)
            if len(s) < 4:  # a very small country: keep its full outline
                s = part
            # None ends a polygon, so one trace can hold all parts of a country.
            x += [*np.round(s[:, 0], 4).tolist(), None]
            y += [*np.round(s[:, 1], 4).tolist(), None]
        centre = (kept[0].min(axis=0) + kept[0].max(axis=0)) / 2
        out[code] = {"x": x[:-1], "y": y[:-1], "label": np.round(centre, 4).tolist(),
                     "area": float(_area(kept[0]))}
    # Large countries first, so an enclave (Lesotho) is drawn on top of its neighbour.
    out = dict(sorted(out.items(), key=lambda kv: -kv[1]["area"]))
    OUTLINES_PATH.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    return out


if __name__ == "__main__":
    made = make_outlines(sys.argv[1])
    print(f"{len(made)} countries, {sum(len(c['x']) for c in made.values()):,} points, "
          f"{OUTLINES_PATH.stat().st_size / 1e3:.0f} KB -> {OUTLINES_PATH}")
