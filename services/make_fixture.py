"""Generate a clearly synthetic three-cell sample with A's actual grid IDs."""

import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
out = root / "services/fixture"
out.mkdir(exist_ok=True)
geo = json.loads((root / "data/derived/grid.geojson").read_text(encoding="utf-8"))
features = geo["features"][:3]
(out / "grid.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
with (out / "predictions.csv").open("w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["grid_id", "t", "model", "pred_km2", "obs_km2", "error_km2"])
    for model, values in {
        "mean": [0.10, 0.10, 0.10],
        "distance": [0.05, 0.15, 0.20],
        "rf": [0.12, 0.08, 0.25],
    }.items():
        for feature, prediction, observation in zip(features, values, [0.10, 0.05, 0.20]):
            writer.writerow([feature["properties"]["grid_id"], 2010, model, prediction, observation, prediction - observation])
(out / "README.md").write_text("# Fixture only\n\nSynthetic predictions on three real A grid geometries. Never report as measured results.\n", encoding="utf-8")
print([feature["properties"]["grid_id"] for feature in features])
