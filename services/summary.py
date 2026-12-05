"""Pure-Python calculation shared by the WPS process and local verification."""

import csv
import json
import math
import statistics
from pathlib import Path

MODELS = {"mean", "distance", "rf"}
SAMPLE_BBOX = (114.10, 30.35, 114.60, 30.75)


def parse_bbox(value):
    try:
        west, south, east, north = map(float, value.split(","))
    except (ValueError, AttributeError) as exc:
        raise ValueError("bbox must be west,south,east,north") from exc
    if not all(map(math.isfinite, (west, south, east, north))):
        raise ValueError("bbox coordinates must be finite")
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("bbox must have increasing WGS84 longitude and latitude")
    return west, south, east, north


class GrowthData:
    def __init__(self, grid_path, predictions_path):
        features = json.loads(Path(grid_path).read_text(encoding="utf-8"))["features"]
        self.centers = {}
        for feature in features:
            grid_id = str(feature["properties"]["grid_id"])
            if grid_id in self.centers:
                raise ValueError(f"duplicate grid_id: {grid_id}")
            # A's polygons are projected square cells transformed to WGS84.
            ring = feature["geometry"]["coordinates"][0]
            vertices = ring[:-1] if ring[0] == ring[-1] else ring
            self.centers[grid_id] = (
                sum(point[0] for point in vertices) / len(vertices),
                sum(point[1] for point in vertices) / len(vertices),
            )
        self.rows = {}
        with Path(predictions_path).open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                key = (row["model"], row["grid_id"])
                if key in self.rows or row["grid_id"] not in self.centers:
                    raise ValueError(f"duplicate or unknown prediction grid: {key}")
                if row["t"] != "2010" or row["model"] not in MODELS:
                    raise ValueError(f"unexpected prediction period or model: {key}")
                self.rows[key] = {
                    "grid_id": row["grid_id"],
                    "pred_km2": float(row["pred_km2"]),
                    "obs_km2": float(row["obs_km2"]),
                    "error_km2": float(row["error_km2"]),
                }
        for model in MODELS:
            if sum(key[0] == model for key in self.rows) != len(self.centers):
                raise ValueError(f"incomplete predictions for {model}")

    def summarize(self, t, model, bbox):
        if str(t) != "2010":
            raise ValueError("t must be 2010")
        if model not in MODELS:
            raise ValueError("model must be mean, distance, or rf")
        west, south, east, north = parse_bbox(bbox)
        rows = [self.rows[(model, grid_id)] for grid_id, (x, y) in self.centers.items()
                if west <= x <= east and south <= y <= north]
        rows.sort(key=lambda row: (-row["pred_km2"], row["grid_id"]))
        return {"t": 2010, "model": model, "count": len(rows),
                "pred_total_km2": sum(row["pred_km2"] for row in rows),
                "obs_total_km2": sum(row["obs_km2"] for row in rows),
                "rows": rows}

    def compare_models(self, t, bbox):
        """Compare all three frozen models on the same selected grid centers."""
        selected = {model: self.summarize(t, model, bbox) for model in ("mean", "distance", "rf")}
        count = selected["mean"]["count"]
        observed = sorted(selected["mean"]["rows"], key=lambda row: (-row["obs_km2"], row["grid_id"]))
        observed_top10 = [row["grid_id"] for row in observed[:10]]
        comparisons = []
        for model, result in selected.items():
            rows = result["rows"]
            predicted_top10 = [row["grid_id"] for row in rows[:10]]
            errors = [row["pred_km2"] - row["obs_km2"] for row in rows]
            comparisons.append({
                "model": model,
                "pred_total_km2": result["pred_total_km2"],
                "obs_total_km2": result["obs_total_km2"],
                "total_error_km2": result["pred_total_km2"] - result["obs_total_km2"],
                "mae_km2": statistics.mean(map(abs, errors)) if errors else 0,
                "rmse_km2": math.sqrt(statistics.mean(error * error for error in errors)) if errors else 0,
                "top10_hits": len(set(predicted_top10) & set(observed_top10)),
                "predicted_top10_grid_ids": predicted_top10,
            })
        return {"t": 2010, "bbox": bbox, "count": count,
                "observed_top10_grid_ids": observed_top10, "models": comparisons}
