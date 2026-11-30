"""Train and evaluate the Wuhan settlement-growth models."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import sklearn
from sklearn.ensemble import RandomForestRegressor

ROOT = Path(__file__).resolve().parents[1]
YEARS = (1995, 2000, 2005, 2010)
FEATURES = ("cover", "growth5_km2", "neighbor_cover", "dist_m")
TARGET = "target_km2"
SEED = 42
TREES = 200


def read_samples(path):
    groups = {year: [] for year in YEARS}
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"grid_id", "t", TARGET, *FEATURES}
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Missing columns: {', '.join(sorted(missing))}")
        for row in reader:
            try:
                grid_id = row["grid_id"].strip()
                year = int(row["t"])
                values = [float(row[key]) for key in (*FEATURES, TARGET)]
                if not grid_id or (grid_id, year) in seen or year not in groups:
                    raise ValueError("empty ID, duplicate grid/year or unexpected year")
                cover, growth, neighbor, distance, target = values
                if not np.isfinite(values).all() or not (
                    0 <= cover <= 1 and 0 <= growth <= cover + 1e-9
                    and 0 <= neighbor <= 1 and distance >= 0
                    and 0 <= target <= 1 - cover + 1e-9
                ):
                    raise ValueError("feature or target outside its valid range")
            except (TypeError, ValueError, AttributeError) as exc:
                raise ValueError(f"Line {reader.line_num}: {exc}") from exc
            groups[year].append((grid_id, values))
            seen.add((grid_id, year))
    for year, rows in groups.items():
        if not rows:
            raise ValueError(f"No samples for year {year}")
    return groups


def distance_baseline(train_dist, target, test_dist):
    edges = np.unique(np.quantile(train_dist, np.linspace(0, 1, 6)))
    cuts = edges[1:-1]
    train_bins = np.searchsorted(cuts, train_dist, side="right")
    test_bins = np.searchsorted(cuts, test_dist, side="right")
    occupied = np.unique(train_bins)
    means = [target[train_bins == index].mean() for index in occupied]
    # Tiny samples can leave interpolated bins empty. Use the nearest occupied bin.
    nearest = np.abs(test_bins[:, None] - occupied).argmin(axis=1)
    return np.asarray(means)[nearest], edges.tolist()


def clipped(prediction, features):
    return np.clip(prediction, 0, 1 - features[:, 0])


def forest(train, validation, test, columns):
    candidates = []
    for leaf in (5, 20):
        model = RandomForestRegressor(
            n_estimators=TREES, min_samples_leaf=leaf, random_state=SEED
        )
        model.fit(train[:, columns], train[:, -1])
        pred = clipped(model.predict(validation[:, columns]), validation)
        mae = float(np.abs(pred - validation[:, -1]).mean())
        candidates.append((mae, -leaf, model))
    _, _, best = min(candidates, key=lambda candidate: candidate[:2])
    record = {
        "features": [FEATURES[index] for index in columns],
        "min_samples_leaf": best.min_samples_leaf,
        "validation_mae_km2": {-leaf: mae for mae, leaf, _ in candidates},
    }
    return best.predict(test[:, columns]), record


def top_ids(ids, values):
    return [grid_id for _, grid_id in sorted(zip(-values, ids))[:10]]


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


def run(source, output):
    groups = read_samples(source)
    train = np.array([values for year in YEARS[:2] for _, values in groups[year]])
    validation = np.array([values for _, values in groups[2005]])
    test_rows = sorted(groups[2010])
    ids = [grid_id for grid_id, _ in test_rows]
    test = np.array([values for _, values in test_rows])
    target = test[:, -1]
    distance, edges = distance_baseline(train[:, 3], train[:, -1], test[:, 3])
    rf, rf_settings = forest(train, validation, test, (0, 1, 2, 3))
    ablation, ablation_settings = forest(train, validation, test, (0, 1, 3))
    predictions = {
        "mean": np.full(len(ids), train[:, -1].mean()),
        "distance": distance,
        "rf": rf,
        "rf_no_neighbor": ablation,
    }

    actual_top = set(top_ids(ids, target))
    metrics, main_rows, ablation_rows = [], [], []
    for name, prediction in predictions.items():
        prediction = clipped(prediction, test)
        error = prediction - target
        metrics.append((name, len(ids), np.abs(error).mean(),
                        np.sqrt(np.square(error).mean()),
                        len(actual_top.intersection(top_ids(ids, prediction)))))
        rows = ablation_rows if name == "rf_no_neighbor" else main_rows
        rows.extend(zip(ids, [2010] * len(ids), [name] * len(ids),
                        prediction, target, error))

    rf_rows = [row for row in main_rows if row[2] == "rf"]
    cases = [min(rf_rows, key=lambda row: (row[5], row[0])),
             min(rf_rows, key=lambda row: (-row[5], row[0]))]
    output.mkdir(parents=True, exist_ok=True)
    fields = ("grid_id", "t", "model", "pred_km2", "obs_km2", "error_km2")
    write_csv(output / "predictions.csv", fields, main_rows)
    write_csv(output / "ablation_predictions.csv", fields, ablation_rows)
    write_csv(output / "metrics.csv",
              ("model", "n", "mae_km2", "rmse_km2", "top10_hits"), metrics)
    write_csv(output / "error_extremes.csv", fields, dict.fromkeys(cases))
    settings = {
        "input": source.name,
        "input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "sklearn": sklearn.__version__,
        "numpy": np.__version__,
        "samples_by_year": {year: len(rows) for year, rows in groups.items()},
        "train_years": [1995, 2000],
        "validation_year": 2005,
        "test_year": 2010,
        "distance_quantile_edges_m": edges,
        "seed": SEED,
        "n_estimators": TREES,
        "rf": rf_settings,
        "rf_no_neighbor": ablation_settings,
    }
    (output / "parameters.json").write_text(
        json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/derived/features.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "model/out")
    options = parser.parse_args()
    try:
        run(options.input, options.output)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(f"Results written to {options.output.resolve()}")


if __name__ == "__main__":
    main()
