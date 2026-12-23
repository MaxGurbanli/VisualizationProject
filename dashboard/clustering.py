"""Clusters of countries with similar fleets (T1.1, T2.1, D34): a preprocessing step.

    python -m dashboard.clustering          writes data/country_clusters.csv
    python -m dashboard.clustering --check  also prints how far the clusters can be trusted

k-means on five attributes of each eligible country (data.country_table): renewable share,
median plant size, mean known commissioning year, median capacity factor and total
capacity. Plant size and total capacity are skewed, so their logarithm is used, and every
attribute is standardised so that none dominates the distance.

k = 4 has the highest silhouette score of k = 2..8, but the score is low (0.26): the
clusters summarise a continuous spread and are not natural classes. The view therefore
shows the spread inside each cluster.

k-means, the silhouette score, the adjusted Rand index and Ward clustering are written out
in NumPy: 72 countries need no library, and fixed seeds make the result reproducible.
"""

import sys
from pathlib import Path

import numpy as np

CLUSTERS_PATH = Path(__file__).resolve().parent.parent / "data" / "country_clusters.csv"
K = 4
RESTARTS = 200
# Named after what sets each cluster apart, in the order of their median renewable share.
CLUSTER_NAMES = ["Renewable-heavy", "Older fleets", "Many small plants", "Large fossil plants"]


def features(countries):
    """Standardised feature matrix, one row per country."""
    x = np.column_stack([
        countries["renewable_share"], np.log10(countries["median_mw"]), countries["mean_year"],
        countries["median_cf"], np.log10(countries["total_mw"]),
    ])
    return (x - x.mean(axis=0)) / x.std(axis=0)


def kmeans(x, k, restarts=RESTARTS, first_seed=0):
    """Labels of the best of several k-means runs (smallest within-cluster distance)."""
    best, best_labels = np.inf, None
    for seed in range(first_seed, first_seed + restarts):
        centres = x[np.random.default_rng(seed).choice(len(x), k, replace=False)]
        for _ in range(100):
            labels = ((x[:, None] - centres[None]) ** 2).sum(axis=-1).argmin(axis=1)
            new = np.array([x[labels == j].mean(axis=0) if (labels == j).any() else centres[j]
                            for j in range(k)])
            if np.allclose(new, centres):
                break
            centres = new
        inertia = ((x - centres[labels]) ** 2).sum()
        if inertia < best:
            best, best_labels = inertia, labels
    return best_labels


def silhouette(x, labels):
    """Mean silhouette score: 1 = compact and well separated, 0 = overlapping clusters."""
    dist = np.sqrt(((x[:, None] - x[None]) ** 2).sum(axis=-1))
    scores = []
    for i, own in enumerate(labels):
        same = labels == own
        if same.sum() == 1:
            scores.append(0.0)
            continue
        a = dist[i][same].sum() / (same.sum() - 1)
        b = min(dist[i][labels == j].mean() for j in np.unique(labels) if j != own)
        scores.append((b - a) / max(a, b))
    return float(np.mean(scores))


def adjusted_rand(a, b):
    """Agreement of two groupings: 1 = identical, about 0 = as expected by chance."""
    def pairs(n):
        return (n * (n - 1) / 2).sum()
    table = np.array([[np.sum((a == i) & (b == j)) for j in np.unique(b)] for i in np.unique(a)])
    both, in_a, in_b = pairs(table), pairs(table.sum(axis=1)), pairs(table.sum(axis=0))
    expected = in_a * in_b / pairs(np.array([len(a)]))
    return (both - expected) / ((in_a + in_b) / 2 - expected)


def ward(x, k):
    """Hierarchical clustering: merge the two clusters that add the least variance."""
    groups = [[i] for i in range(len(x))]
    while len(groups) > k:
        best = (np.inf, 0, 0)
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                n, m = len(groups[i]), len(groups[j])
                d = x[groups[i]].mean(axis=0) - x[groups[j]].mean(axis=0)
                best = min(best, (n * m / (n + m) * (d @ d), i, j))
        groups[best[1]] += groups.pop(best[2])
    labels = np.empty(len(x), int)
    for j, members in enumerate(groups):
        labels[members] = j
    return labels


def cluster_countries(countries):
    """The eligible countries with a cluster number 1..K, by median renewable share."""
    t = countries[countries["eligible"]].copy()
    labels = kmeans(features(t), K)
    order = t.groupby(labels)["renewable_share"].median().sort_values(ascending=False).index
    t["cluster"] = [list(order).index(label) + 1 for label in labels]
    return t


def check(countries, resamples=200):
    """Print the silhouette per k and how stable the clusters are."""
    x = features(countries[countries["eligible"]])
    for k in range(2, 9):
        print(f"k = {k}: silhouette {silhouette(x, kmeans(x, k, 100)):.3f}")
    for k in (3, 4):
        base = kmeans(x, k)
        # Random starts: each run is the best of 10 starts.
        starts = [adjusted_rand(base, kmeans(x, k, 10, 1000 + 10 * s)) for s in range(100)]
        rng, boot = np.random.default_rng(0), []
        for b in range(resamples):
            # Cluster a resample of the countries, then give all countries the nearest centre.
            sample = x[rng.choice(len(x), len(x))]
            labels = kmeans(sample, k, 10, 5000 + 10 * b)
            centres = np.array([sample[labels == j].mean(axis=0) for j in range(k)])
            nearest = ((x[:, None] - centres[None]) ** 2).sum(axis=-1).argmin(axis=1)
            boot.append(adjusted_rand(base, nearest))
        print(f"k = {k}: adjusted Rand index over random starts {np.mean(starts):.2f}, over "
              f"{resamples} resamples {np.mean(boot):.2f}, against Ward {adjusted_rand(base, ward(x, k)):.2f}")


if __name__ == "__main__":
    from .data import country_table_from, get_data
    table = country_table_from(get_data())
    clusters = cluster_countries(table)
    clusters[["country", "country_long", "cluster"]].to_csv(CLUSTERS_PATH, index=False,
                                                            lineterminator="\n")
    print(clusters.groupby("cluster")[["renewable_share", "median_mw", "mean_year", "median_cf"]]
          .median().round(2).assign(n=clusters["cluster"].value_counts()))
    if "--check" in sys.argv:
        check(table)
