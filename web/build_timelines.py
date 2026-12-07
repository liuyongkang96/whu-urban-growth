"""Build two independent annual observation timelines on the Wuhan grid."""

import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

from build_future import load_grid, load_tracker, PIXELS_PER_CELL

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web/public/wuhan-timelines.json"


def cover_at_year(tile, year):
    return round(float(np.count_nonzero((tile > 0) & (tile <= year)) / tile.size), 4)


def main():
    ids, xy, _ = load_grid()
    tracker, (left, top) = load_tracker(xy)
    annual = {}
    with rasterio.open(ROOT / "data/derived/year.tif") as source:
        for key, (col, row) in zip(ids, xy):
            window = Window(int((col * 1000 - source.transform.c) / 25),
                            int((source.transform.f - (row + 1) * 1000) / 25),
                            PIXELS_PER_CELL, PIXELS_PER_CELL)
            old = source.read(1, window=window)
            r, c = (top - row - 1) * PIXELS_PER_CELL, (col - left) * PIXELS_PER_CELL
            new = tracker[r:r + PIXELS_PER_CELL, c:c + PIXELS_PER_CELL]
            if old.shape != (40, 40) or new.shape != (40, 40):
                raise ValueError(f"Incomplete grid cell {key}")
            annual[key] = {
                "evolution": [cover_at_year(old, year) for year in range(2010, 2016)],
                "tracker": [round(float(np.count_nonzero((new > 0) & (new <= index)) / 1600), 4)
                            for index in (1, *range(2, 21, 2))],
            }
    OUT.write_text(json.dumps({"evolution_years": list(range(2010, 2016)),
                               "tracker_years": list(range(2016, 2027)),
                               "tracker_2026_cutoff": "2026-01",
                               "rows": annual}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {len(annual)} Wuhan cells to {OUT}")


if __name__ == "__main__":
    main()
