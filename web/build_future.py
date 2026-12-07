"""Build a 2026–2028 Wuhan growth scenario from DLR WSF Tracker.

Run from repository root with data/requirements.txt plus scikit-learn installed.
The global COG is read by HTTP ranges; only the Wuhan window is cached locally.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject
from rasterio.windows import from_bounds
from scipy.ndimage import distance_transform_edt
from sklearn.ensemble import RandomForestRegressor

ROOT = Path(__file__).resolve().parents[1]
COG = "/vsicurl/https://download.geoservice.dlr.de/WSFTRACKER/files/WSF_Tracker_20160701-20260101.tif"
CACHE = ROOT / "data/raw/wsf_tracker_wuhan_25m.npy"
OUTPUT = ROOT / "web/public/wuhan-future.json"
GRID = ROOT / "data/derived/grid.geojson"
BBOX = (114.10, 30.35, 114.60, 30.75)
PIXEL_M = 25
PIXELS_PER_CELL = 40
PIXEL_KM2 = 0.000625
FEATURES = ("cover", "recent_growth", "neighbor_cover", "distance_to_built_m", "remaining")


def load_grid():
    features = json.loads(GRID.read_text(encoding="utf-8"))["features"]
    ids = [feature["properties"]["grid_id"] for feature in features]
    xy = np.asarray([tuple(map(int, key.split("_"))) for key in ids], dtype=int)
    lookup = {tuple(pair): i for i, pair in enumerate(xy)}
    return ids, xy, lookup


def load_tracker(xy):
    cols, rows = xy[:, 0], xy[:, 1]
    left, right = int(cols.min()), int(cols.max()) + 1
    bottom, top = int(rows.min()), int(rows.max()) + 1
    shape = ((top - bottom) * PIXELS_PER_CELL, (right - left) * PIXELS_PER_CELL)
    transform = from_origin(left * 1000, top * 1000, PIXEL_M, PIXEL_M)
    if CACHE.exists():
        values = np.load(CACHE)
        if values.shape != shape or values.dtype != np.uint8:
            raise ValueError("Cached Tracker crop has the wrong shape or dtype")
        return values, (left, top)
    values = np.zeros(shape, dtype=np.uint8)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3"):
        with rasterio.open(COG) as source:
            if source.crs != rasterio.crs.CRS.from_epsg(4326) or source.count != 1:
                raise ValueError("Unexpected Tracker CRS or band count")
            window = from_bounds(*BBOX, transform=source.transform).round_offsets().round_lengths()
            window = window.intersection(rasterio.windows.Window(0, 0, source.width, source.height))
            crop = source.read(1, window=window)
            reproject(source=crop, destination=values,
                src_transform=source.window_transform(window), src_crs=source.crs,
                dst_transform=transform, dst_crs="EPSG:6933", resampling=Resampling.nearest,
                src_nodata=0, dst_nodata=0)
    if values.max() != 20 or values.min() != 0:
        raise ValueError("Unexpected WSF Tracker time index range")
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    np.save(CACHE, values)
    return values, (left, top)


def epoch_features(values, xy, lookup, origin, cutoff):
    left, top = origin
    cover = np.empty(len(xy), dtype=float)
    recent = np.empty(len(xy), dtype=float)
    for i, (col, row) in enumerate(xy):
        r, c = (top - row - 1) * PIXELS_PER_CELL, (col - left) * PIXELS_PER_CELL
        tile = values[r:r + PIXELS_PER_CELL, c:c + PIXELS_PER_CELL]
        cover[i] = np.count_nonzero((tile > 0) & (tile <= cutoff)) / 1600
        recent[i] = np.count_nonzero((tile > cutoff - 4) & (tile <= cutoff)) / 1600
    neighbors = np.empty(len(xy), dtype=float)
    for i, (col, row) in enumerate(xy):
        found = [cover[j] for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                 if (dx or dy) and (j := lookup.get((col + dx, row + dy))) is not None]
        neighbors[i] = float(np.mean(found)) if found else cover[i]
    distance = distance_transform_edt(~((values > 0) & (values <= cutoff))) * PIXEL_M
    center_r = (top - xy[:, 1] - 1) * PIXELS_PER_CELL + PIXELS_PER_CELL // 2
    center_c = (xy[:, 0] - left) * PIXELS_PER_CELL + PIXELS_PER_CELL // 2
    dist = np.minimum(distance[center_r, center_c], 5000)
    x = np.column_stack((cover, recent, neighbors, dist, 1 - cover))
    return x, cover


def target(values, xy, origin, cutoff):
    left, top = origin
    result = np.empty(len(xy), dtype=float)
    for i, (col, row) in enumerate(xy):
        r, c = (top - row - 1) * PIXELS_PER_CELL, (col - left) * PIXELS_PER_CELL
        tile = values[r:r + PIXELS_PER_CELL, c:c + PIXELS_PER_CELL]
        result[i] = np.count_nonzero((tile > cutoff) & (tile <= cutoff + 4)) / 1600
    return result


def fit(x, y):
    model = RandomForestRegressor(n_estimators=160, min_samples_leaf=12,
                                  max_features=0.8, random_state=42, n_jobs=2)
    model.fit(x, y)
    return model


def predict(model, x, cover):
    return np.minimum(np.maximum(model.predict(x), 0), 1 - cover)


def validate(actual, predicted, baseline):
    top_pred = set(np.argsort(-predicted, kind="stable")[:20])
    top_obs = set(np.argsort(-actual, kind="stable")[:20])
    return {"mae_km2": round(float(np.mean(abs(actual - predicted))), 4),
            "baseline_mae_km2": round(float(np.mean(abs(actual - baseline))), 4),
            "top20_hits": len(top_pred & top_obs), "validation_cells": len(actual),
            "observed_total_km2": round(float(actual.sum()), 2),
            "predicted_total_km2": round(float(predicted.sum()), 2)}


def main():
    ids, xy, lookup = load_grid()
    values, origin = load_tracker(xy)
    epochs = {cutoff: epoch_features(values, xy, lookup, origin, cutoff)
              for cutoff in (4, 8, 12, 16, 20)}
    train_x = np.vstack([epochs[t][0] for t in (4, 8, 12)])
    train_y = np.concatenate([target(values, xy, origin, t) for t in (4, 8, 12)])
    validation_model = fit(train_x, train_y)
    test_x, test_cover = epochs[16]
    test_y = target(values, xy, origin, 16)
    test_pred = predict(validation_model, test_x, test_cover)
    metrics = validate(test_y, test_pred, np.minimum(test_x[:, 1], 1 - test_cover))
    final_x = np.vstack((train_x, test_x))
    final_y = np.concatenate((train_y, test_y))
    model = fit(final_x, final_y)
    current_x, current_cover = epochs[20]
    future = predict(model, current_x, current_cover)
    rows = [{"id": key, "pred_km2": round(float(future[i]), 4),
             "cover_2026": round(float(current_cover[i]), 4),
             "recent_growth_km2": round(float(current_x[i, 1]), 4)}
            for i, key in enumerate(ids)]
    rows.sort(key=lambda row: (-row["pred_km2"], row["id"]))
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
    output = {"name": "武汉中心城区", "cutoff": "2026-01", "horizon": "2026-2028",
              "source": "DLR World Settlement Footprint Tracker 2016-2026",
              "source_url": "https://catalogue.geoservice.dlr.de/web/datasets/wsf_tracker",
              "pixel_m": PIXEL_M, "grid_count": len(ids), "model": "random_forest_2yr",
              "features": FEATURES, "validation": metrics, "rows": rows}
    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"rows": len(rows), "top": rows[0], "validation": metrics}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
