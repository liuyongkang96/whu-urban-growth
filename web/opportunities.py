"""Select spatially separated growth candidates and inspect POIs on demand."""

import json
import math
import time
from pathlib import Path

from places import nearby_count

ROOT = Path(__file__).resolve().parent
POI_CACHE = {}


def _distance_m(a, b):
    mean_lat = math.radians((a[1] + b[1]) / 2)
    return math.hypot((a[0] - b[0]) * 111_000 * math.cos(mean_lat),
                      (a[1] - b[1]) * 111_000)


def candidate_cells(limit=8, spacing_m=2000):
    future = json.loads((ROOT / "public/wuhan-future.json").read_text(encoding="utf-8"))
    grid = json.loads((ROOT.parent / "data/derived/grid.geojson").read_text(encoding="utf-8"))
    centers = {}
    for feature in grid["features"]:
        coords = feature["geometry"]["coordinates"][0][:4]
        centers[feature["properties"]["grid_id"]] = (
            sum(point[0] for point in coords) / 4,
            sum(point[1] for point in coords) / 4)
    chosen = []
    for row in future["rows"]:
        center = centers[row["id"]]
        if all(_distance_m(center, item["center"]) >= spacing_m for item in chosen):
            chosen.append({"row": row, "center": center})
        if len(chosen) == limit:
            break
    return chosen


def build_opportunities():
    candidates = []
    for cell in candidate_cells():
        row, (lon, lat) = cell["row"], cell["center"]
        candidates.append({"id": row["id"], "rank": row["rank"],
                           "lon": round(lon, 6), "lat": round(lat, 6),
                           "pred_km2": row["pred_km2"],
                           "cover_2026": row["cover_2026"],
                           "recent_growth_km2": row["recent_growth_km2"]})
    return {"period": "2026-2028", "radius_m": 1500,
            "method": "按预测新增面积排序，选相距至少 2 公里的 8 格；POI 由用户逐格查询",
            "candidates": candidates}


def inspect_candidate(grid_id):
    if not isinstance(grid_id, str) or len(grid_id) > 32:
        raise ValueError("候选网格编号无效")
    candidate = next((item for item in build_opportunities()["candidates"]
                      if item["id"] == grid_id), None)
    if candidate is None:
        raise ValueError("只能查询当前候选清单中的网格")
    cached = POI_CACHE.get(grid_id)
    if cached and time.time() - cached[0] < 900:
        return cached[1]
    counts = {category: nearby_count(candidate["lon"], candidate["lat"], category, 1500)
              for category in ("美食", "购物", "学校", "医院")}
    result = {"id": grid_id, "radius_m": 1500, "counts": counts,
              "retrieved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
              "source": "百度地图地点检索",
              "note": "现状检索匹配数，不代表营业规模、服务能力或未来建设计划"}
    POI_CACHE[grid_id] = (time.time(), result)
    return result
