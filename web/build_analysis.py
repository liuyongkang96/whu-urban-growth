"""Package A/B's committed Wuhan data for browser-side spatial analysis."""

import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
records = {}
with (root / "data/derived/features.csv").open(encoding="utf-8", newline="") as stream:
    for row in csv.DictReader(stream):
        record = records.setdefault(row["grid_id"], {"history": [], "pred": {}})
        record["history"].append([int(row["t"]), round(float(row["cover"]), 6),
                                  round(float(row["growth5_km2"]), 6)])
with (root / "model/out/predictions.csv").open(encoding="utf-8", newline="") as stream:
    for row in csv.DictReader(stream):
        record = records[row["grid_id"]]
        record["pred"][row["model"]] = round(float(row["pred_km2"]), 6)
        record["obs"] = round(float(row["obs_km2"]), 6)
assert len(records) == 2021
assert all(len(r["history"]) == 4 and len(r["pred"]) == 3 for r in records.values())
for record in records.values():
    record["history"].sort()
output = Path(__file__).parent / "public/wuhan-analysis.json"
output.write_text(json.dumps(records, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"Wrote {len(records)} Wuhan grid histories and model predictions to {output}")
