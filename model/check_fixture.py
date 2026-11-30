"""Generate synthetic data and verify the model and service handoff contract."""
import csv
import json
from pathlib import Path

import numpy as np

from run_backtest import FEATURES, TARGET, YEARS, distance_baseline, run, top_ids, write_csv

folder = Path(__file__).resolve().parent / "out" / "fixture"
folder.mkdir(parents=True, exist_ok=True)
source = folder / "features.csv"
rows = [
    (f"fixture_{index:02d}", year, 0.2 + index * 0.01, 0.05,
     index * 0.035, 600 - index * 30, 0.04 + index * 0.01)
    for year in YEARS
    for index in range(20)
]
fields = ("grid_id", "t", *FEATURES, TARGET)
write_csv(source, fields, rows)
run(source, folder / "original")
changed = [(*row[:-1], 0.01) if row[1] == 2010 else row for row in rows]
write_csv(folder / "changed_test_labels.csv", fields, changed)
run(folder / "changed_test_labels.csv", folder / "changed")

def read_table(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))

original = read_table(folder / "original" / "predictions.csv")
updated = read_table(folder / "changed" / "predictions.csv")
assert len(original) == 60
assert {row["model"] for row in original} == {"mean", "distance", "rf"}
assert all(row["t"] == "2010" and row["grid_id"].startswith("fixture_")
           for row in original)
assert [row["pred_km2"] for row in original] == [row["pred_km2"] for row in updated]
assert any(a["obs_km2"] != b["obs_km2"] for a, b in zip(original, updated))
assert all(np.isclose(float(row["error_km2"]),
                      float(row["pred_km2"]) - float(row["obs_km2"])) for row in original)
assert any(float(row["error_km2"]) < 0 for row in original)
assert any(float(row["error_km2"]) > 0 for row in original)
metrics = read_table(folder / "original" / "metrics.csv")
assert {row["model"] for row in metrics} == {"mean", "distance", "rf", "rf_no_neighbor"}
params = json.loads((folder / "original" / "parameters.json").read_text(encoding="utf-8"))
assert params["samples_by_year"] == {str(year): 20 for year in YEARS}
assert top_ids(["b", "a", "c"], np.array([1., 1., 2.])) == ["c", "a", "b"]
result, _ = distance_baseline(np.array([5., 5.]), np.array([0.1, 0.3]), np.array([0., 10.]))
assert np.allclose(result, [0.2, 0.2])
print(f"Fixture checks passed. Synthetic handoff files: {folder / 'original'}")
