import argparse
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import TwoSlopeNorm
import numpy as np

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description="Verify the published inputs and draw the error map.")
parser.add_argument("--data-dir", type=Path, default=root / "data/derived")
parser.add_argument("--output", type=Path, default=root / "model/out")
options = parser.parse_args()
source, out = options.data_dir, options.output
manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
for name, record in manifest["outputs"].items():
    assert hashlib.sha256((source / name).read_bytes()).hexdigest() == record["sha256"], name

def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))

predictions = read(out / "predictions.csv")
assert len(predictions) == 6063
assert {row["model"] for row in predictions} == {"mean", "distance", "rf"}
assert {row["t"] for row in predictions} == {"2010"}
features = json.loads((source / "grid.geojson").read_text(encoding="utf-8"))["features"]
polygons = {str(f["properties"]["grid_id"]): f["geometry"]["coordinates"][0] for f in features}
source_values = {r["grid_id"]: r for r in read(source / "features.csv") if r["t"] == "2010"}
assert len(polygons) == len(source_values) == 2021
for metric in read(out / "metrics.csv"):
    name = metric["model"]
    rows = [r for r in predictions if r["model"] == name]
    if name == "rf_no_neighbor":
        rows = read(out / "ablation_predictions.csv")
    assert len(rows) == len({r["grid_id"] for r in rows}) == len(polygons)
    assert {r["grid_id"] for r in rows} == set(polygons)
    pred = np.array([float(r["pred_km2"]) for r in rows])
    obs = np.array([float(r["obs_km2"]) for r in rows])
    assert np.allclose(obs, [float(source_values[r["grid_id"]]["target_km2"]) for r in rows])
    errors = pred - obs
    assert np.allclose(errors, [float(r["error_km2"]) for r in rows])
    assert np.isclose(np.abs(errors).mean(), float(metric["mae_km2"]))
    assert np.isclose(np.sqrt((errors ** 2).mean()), float(metric["rmse_km2"]))
    ids = [r["grid_id"] for r in rows]
    def top(values):
        return {key for _, key in sorted(zip(-values, ids))[:10]}
    assert len(top(pred) & top(obs)) == int(metric["top10_hits"])
    if name == "rf":
        rf_error = dict(zip(ids, errors))

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
fig, ax = plt.subplots(figsize=(8, 7), layout="constrained")
limit = max(abs(v) for v in rf_error.values())
grid = PolyCollection(list(polygons.values()), edgecolors="none", cmap="RdBu_r",
                      norm=TwoSlopeNorm(vmin=-limit, vcenter=0, vmax=limit))
grid.set_array(np.array([rf_error[key] for key in polygons]))
ax.add_collection(grid)
for case in read(out / "error_extremes.csv"):
    key = case["grid_id"]
    center = np.asarray(polygons[key][:-1]).mean(axis=0)
    ax.plot(*center, marker="o", mfc="none", mec="black", ms=8)
    ax.annotate(key, center, xytext=(7, 8), textcoords="offset points", fontsize=9)
ax.autoscale_view()
ax.set_aspect(1 / np.cos(np.deg2rad(30.55)))
ax.set(xlabel="经度（°E）", ylabel="纬度（°N）", title="武汉中心城区样区随机森林回测误差（2011–2015年）")
fig.colorbar(grid, ax=ax, shrink=.77, label="预测减产品记录值（km²）")
fig.text(.13, .01, "数据：DLR WSF Evolution（CC BY 4.0）", fontsize=9)
fig.savefig(out / "随机森林误差图.png", dpi=180)
print("Hashes, geometry IDs, observations, and all reported metrics independently verified.")
