"""Build a standalone geographic preview from committed grid and predictions."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parents[1] / "outputs" / "C地理服务地图预览.html"
features = json.loads((ROOT / "data/derived/grid.geojson").read_text(encoding="utf-8"))["features"]
with (ROOT / "model/out/predictions.csv").open(encoding="utf-8-sig", newline="") as stream:
    predictions = list(csv.DictReader(stream))
by_grid = {}
for row in predictions:
    entry = by_grid.setdefault(row["grid_id"], {"obs": round(float(row["obs_km2"]), 6)})
    entry[row["model"]] = round(float(row["pred_km2"]), 6)
cells = []
for feature in features:
    grid_id = str(feature["properties"]["grid_id"])
    ring = feature["geometry"]["coordinates"][0]
    cells.append({"id": grid_id, "p": [[round(x, 6), round(y, 6)] for x, y in ring], **by_grid[grid_id]})
payload = json.dumps(cells, ensure_ascii=False, separators=(",", ":"))
template = (Path(__file__).with_name("map_preview_template.html")).read_text(encoding="utf-8")
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(template.replace("__CELLS__", payload), encoding="utf-8")
print(f"Saved {len(cells)} real grid cells to {OUT}")
