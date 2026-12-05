"""Verify real A/B inputs and bbox totals independently from the CSV."""

import csv
import math
from pathlib import Path

from summary import GrowthData

root = Path(__file__).resolve().parents[1]
data = GrowthData(root / "data/derived/grid.geojson", root / "model/out/predictions.csv")
bbox = "114.10,30.35,114.60,30.75"
with (root / "model/out/predictions.csv").open(encoding="utf-8", newline="") as stream:
    csv_rows = list(csv.DictReader(stream))
for model in ("mean", "distance", "rf"):
    expected = [row for row in csv_rows if row["model"] == model]
    actual = data.summarize(2010, model, bbox)
    assert actual["count"] == len(expected) == 2021
    assert abs(actual["pred_total_km2"] - sum(float(row["pred_km2"]) for row in expected)) < 1e-9
    assert abs(actual["obs_total_km2"] - sum(float(row["obs_km2"]) for row in expected)) < 1e-9
    assert all(abs(row["error_km2"] - (row["pred_km2"] - row["obs_km2"])) < 1e-9 for row in actual["rows"])
    print(model, actual["count"], round(actual["pred_total_km2"], 6), round(actual["obs_total_km2"], 6))
comparison = data.compare_models(2010, bbox)
assert comparison["count"] == 2021 and len(comparison["models"]) == 3
for entry in comparison["models"]:
    rows = [row for row in csv_rows if row["model"] == entry["model"]]
    errors = [float(row["pred_km2"]) - float(row["obs_km2"]) for row in rows]
    assert abs(entry["mae_km2"] - sum(abs(error) for error in errors) / len(errors)) < 1e-12
    assert abs(entry["rmse_km2"] - math.sqrt(sum(error * error for error in errors) / len(errors))) < 1e-12
    assert entry["top10_hits"] == len(set(entry["predicted_top10_grid_ids"]) & set(comparison["observed_top10_grid_ids"]))
assert data.compare_models(2010, "0,0,1,1")["count"] == 0
assert data.summarize(2010, "rf", "0,0,1,1")["count"] == 0
for bad in ("114.6,30.35,114.1,30.75", "nan,0,1,1"):
    try:
        data.summarize(2010, "rf", bad)
    except ValueError:
        pass
    else:
        raise AssertionError(f"invalid bbox accepted: {bad}")
print("OK")
