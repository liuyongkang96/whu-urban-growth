"""Rebuild PROJECT.md's A artifacts. Run from the repository root."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import random
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pyproj
import rasterio
from pyproj import Transformer
from rasterio.mask import mask
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform_bounds
from scipy.spatial import cKDTree
from shapely.geometry import box, mapping
from shapely import transform

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
URL = "https://download.geoservice.dlr.de/WSF_EVO/files/WSFevolution_v1_114_30/WSFevolution_v1_114_30.tif"
RAW = DATA / "raw/WSFevolution_v1_114_30.tif"
BBOX = (114.10, 30.35, 114.60, 30.75)
YEARS = (1995, 2000, 2005, 2010)
AREA = 0.000625
FIELDS = ["grid_id", "t", "cover", "growth5_km2", "neighbor_cover", "dist_m", "target_km2"]
FORWARD = Transformer.from_crs(4326, 6933, always_xy=True)
BACK = Transformer.from_crs(6933, 4326, always_xy=True)


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def download():
    RAW.parent.mkdir(parents=True, exist_ok=True)
    if RAW.exists():
        print(f"Using existing {RAW.name}; full validation follows.", flush=True)
        return
    partial = RAW.with_suffix(".tif.part")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(URL, timeout=120) as response, partial.open("wb") as out:
                size = 0
                while chunk := response.read(1024 * 1024):
                    out.write(chunk)
                    size += len(chunk)
                expected = response.headers.get("Content-Length")
                require(expected is None or size == int(expected), "Incomplete HTTP download")
            break
        except (OSError, ValueError):
            if attempt == 3:
                raise
            print(f"Download interrupted; retry {attempt + 1}/3", flush=True)
            time.sleep(attempt + 1)
    partial.replace(RAW)


def inspect_source(path):
    histogram = {}
    with rasterio.open(path) as src:
        require(src.count == 1, "Expected one year band")
        require(src.crs == rasterio.crs.CRS.from_epsg(4326), "Expected EPSG:4326")
        require(src.nodata in (None, 0), "Unexpected source nodata")
        w, s, e, n = src.bounds
        require(w <= BBOX[0] and s <= BBOX[1] and e >= BBOX[2] and n >= BBOX[3], "Source misses sample")
        blocks = 0
        for _, window in src.block_windows(1):
            values, counts = np.unique(src.read(1, window=window), return_counts=True)
            for value, count in zip(values, counts):
                year = int(value)
                require(float(value) == year and (year == 0 or 1985 <= year <= 2015), f"Invalid source value {value}")
                histogram[year] = histogram.get(year, 0) + int(count)
            blocks += 1
        require(sum(histogram.values()) == src.width * src.height, "Incomplete block coverage")
        info = {"crs": str(src.crs), "bounds": list(src.bounds), "resolution": list(src.res),
                "shape": [src.height, src.width], "nodata": src.nodata,
                "blocks_read": blocks, "histogram": histogram}
    info.update(sha256=sha256(path), bytes=path.stat().st_size, full_read_passed=True)
    return info


def grid_cells():
    sample = transform(box(*BBOX), FORWARD.transform, interleaved=False)
    left, bottom, right, top = sample.bounds
    cells = []
    for col in range(math.floor(left / 1000), math.ceil(right / 1000)):
        for row in range(math.floor(bottom / 1000), math.ceil(top / 1000)):
            polygon = box(col * 1000, row * 1000, (col + 1) * 1000, (row + 1) * 1000)
            if sample.covers(polygon):
                require(polygon.area == 1_000_000, "Grid area mismatch")
                cells.append({"grid_id": f"{col}_{row}", "col": col, "row": row, "polygon": polygon})
    return sample, sorted(cells, key=lambda c: c["grid_id"])


def cell_array(array, affine, cell):
    col = int(round((cell["col"] * 1000 - affine.c) / 25))
    row = int(round((affine.f - (cell["row"] + 1) * 1000) / 25))
    result = array[row:row + 40, col:col + 40]
    require(result.shape == (40, 40), "Grid not aligned or outside raster")
    return result


def statistics(values, t):
    known = (values >= 1985) & (values <= t)
    return {"cover": int(known.sum()) / 1600,
            "growth5_km2": int(((values > t - 5) & (values <= t)).sum()) * AREA,
            "target_km2": int(((values > t) & (values <= t + 5)).sum()) * AREA}


def nearest_distances(array, affine, centers, t):
    rr, cc = np.nonzero((array >= 1985) & (array <= t))
    require(len(rr) > 0, f"No recognized pixels by {t}; enlarge extent")
    points = np.column_stack((affine.c + (cc + 0.5) * 25, affine.f - (rr + 0.5) * 25))
    return cKDTree(points).query(centers, workers=1)[0]


def feature_rows(array, affine, cells):
    rows = []
    centers = np.array([[c["polygon"].centroid.x, c["polygon"].centroid.y] for c in cells])
    height, width = array.shape
    edge_distance = np.minimum.reduce([centers[:, 0] - affine.c,
        affine.c + width * 25 - centers[:, 0], affine.f - centers[:, 1],
        centers[:, 1] - (affine.f - height * 25)])
    for t in YEARS:
        stats = {c["grid_id"]: statistics(cell_array(array, affine, c), t) for c in cells}
        distance = nearest_distances(array, affine, centers, t)
        # Every omitted pixel center is outside this rectangle. This strict bound
        # proves that a closer center cannot have been cut off by the halo.
        require(np.all(distance < edge_distance), f"Distance halo insufficient in {t}; increase --halo-m")
        for cell, dist in zip(cells, distance):
            neighbors = [stats[f"{cell['col'] + dc}_{cell['row'] + dr}"]["cover"]
                         for dc in (-1, 0, 1) for dr in (-1, 0, 1)
                         if (dc or dr) and f"{cell['col'] + dc}_{cell['row'] + dr}" in stats]
            require(bool(neighbors), "Isolated grid has no neighbors")
            rows.append({"grid_id": cell["grid_id"], "t": t, **stats[cell["grid_id"]],
                         "neighbor_cover": float(np.mean(neighbors)), "dist_m": float(dist)})
    return rows


def validate(rows, cells):
    require(len(rows) == len(cells) * 4, "Incorrect row count")
    require(len({(r['grid_id'], r['t']) for r in rows}) == len(rows), "Duplicate key")
    require({r['grid_id'] for r in rows} == {c['grid_id'] for c in cells}, "ID mismatch")
    for r in rows:
        require(r['t'] in YEARS, "Invalid cutoff")
        require(all(math.isfinite(r[f]) for f in FIELDS[2:]), "Nonfinite feature")
        require(0 <= r['cover'] <= 1 and 0 <= r['neighbor_cover'] <= 1, "Invalid coverage")
        require(0 <= r['growth5_km2'] <= r['cover'] + 1e-12, "Invalid past growth")
        require(0 <= r['target_km2'] <= 1 - r['cover'] + 1e-12, "Invalid target")
        require(r['dist_m'] >= 0, "Invalid distance")


def self_test():
    values = np.zeros((40, 40), dtype='uint16')
    values.flat[:100] = 1985
    values.flat[100:120] = 2005
    values.flat[120:150] = 2010
    values.flat[150:190] = 2015
    expected = {"cover": 0.09375, "growth5_km2": 0.01875, "target_km2": 0.025}
    actual = statistics(values, 2010)
    require(actual == expected, "Hand calculation failed")
    # Endpoints, 0 exclusion and no future leakage into historical inputs.
    endpoints = np.zeros((40, 40), dtype='uint16')
    endpoints.flat[:7] = [1985, 2004, 2005, 2006, 2010, 2011, 2015]
    require(statistics(endpoints, 2010) == {"cover": 5 / 1600,
            "growth5_km2": 2 * AREA, "target_km2": 2 * AREA}, "Year endpoints failed")
    affine = from_origin(0, 3000, 25, 25)
    array = np.full((120, 120), 1985, dtype='uint16')
    cells = [{"grid_id": f"{col}_{row}", "col": col, "row": row,
              "polygon": box(col*1000, row*1000, (col+1)*1000, (row+1)*1000)}
             for col in range(3) for row in range(3)]
    array[40:80, 40:80] = 0
    rows = feature_rows(array, affine, cells)
    validate(rows, cells)
    middle = next(r for r in rows if r['grid_id'] == '1_1' and r['t'] == 2010)
    require(middle['neighbor_cover'] == 1 and middle['cover'] == 0, "Eight neighbors failed")
    corner = next(r for r in rows if r['grid_id'] == '0_0' and r['t'] == 2010)
    require(math.isclose(corner['neighbor_cover'], 2/3), "Edge neighbors failed")
    require(math.isclose(middle['dist_m'], math.hypot(512.5, 12.5)), "Pixel-center distance failed")
    future = array.copy()
    future[40:80, 40:80] = 2015
    changed = feature_rows(future, affine, cells)
    for old, new in zip(rows, changed):
        require(all(old[f] == new[f] for f in ('cover', 'growth5_km2', 'neighbor_cover', 'dist_m')),
                "Future information leaked into inputs")
    record = {"mode": "fixture", "passed": True, "pixels_per_cell": 1600,
              "pixel_area_km2": AREA, "t": 2010, "expected": expected, "actual": actual,
              "checks": ["year endpoints", "zero exclusion", "eight neighbors", "edge neighbors",
                         "pixel center distance", "zero growth retention", "future input invariance"]}
    write_json(DATA / 'checks/fixture.json', record)
    print("Hand calculation and synthetic spatial checks passed.", flush=True)


def audit(out, cells, rows):
    selected = random.Random(42).sample(cells, 3)
    records = []
    with rasterio.open(out / 'year.tif') as src:
        for cell in selected:
            # Independent geometry-based raster selection, not production index slicing.
            clipped, _ = mask(src, [mapping(cell['polygon'])], crop=True, all_touched=False)
            values = clipped[0]
            require(values.size == 1600, "Audit geometry selected incorrect number of pixels")
            for t in YEARS:
                counts = {"known": int(np.count_nonzero((values >= 1985) & (values <= t))),
                          "past5": int(np.count_nonzero((values > t-5) & (values <= t))),
                          "next5": int(np.count_nonzero((values > t) & (values <= t+5)))}
                row = next(r for r in rows if r['grid_id'] == cell['grid_id'] and r['t'] == t)
                require(math.isclose(counts['known']/1600, row['cover']), "Audit cover differs")
                require(math.isclose(counts['past5']*AREA, row['growth5_km2']), "Audit growth differs")
                require(math.isclose(counts['next5']*AREA, row['target_km2']), "Audit target differs")
                records.append({"grid_id": cell['grid_id'], "t": t, **counts,
                                "cover": row['cover'], "growth5_km2": row['growth5_km2'],
                                "target_km2": row['target_km2'], "program_check": "passed",
                                "qgis_known": "", "qgis_past5": "", "qgis_next5": "",
                                "qgis_status": "pending_manual_check"})
    path = DATA / 'checks/three_cells.csv'
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    write_json(DATA / 'checks/three_cells.geojson', {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"grid_id": c['grid_id']},
         "geometry": mapping(transform(c['polygon'], BACK.transform, interleaved=False))} for c in selected]})


def build(halo):
    self_test()
    download()
    source = inspect_source(RAW)
    print(f"Source full read passed: {source['shape']}; SHA-256 {source['sha256']}", flush=True)
    sample, cells = grid_cells()
    out = DATA / 'derived'
    out.mkdir(parents=True, exist_ok=True)
    left, bottom, right, top = sample.bounds
    left, bottom = math.floor((left-halo)/1000)*1000, math.floor((bottom-halo)/1000)*1000
    right, top = math.ceil((right+halo)/1000)*1000, math.ceil((top+halo)/1000)*1000
    affine = from_origin(left, top, 25, 25)
    array = np.zeros((int((top-bottom)/25), int((right-left)/25)), dtype='uint16')
    with rasterio.open(RAW) as src:
        # The distance halo must itself be inside the available source tile.
        footprint = transform_bounds(6933, src.crs, left, bottom, right, top, densify_pts=21)
        require(src.bounds.left <= footprint[0] and src.bounds.bottom <= footprint[1]
                and src.bounds.right >= footprint[2] and src.bounds.top >= footprint[3],
                "Distance halo exceeds source tile; acquire adjacent tiles")
        reproject(rasterio.band(src, 1), array, src_transform=src.transform,
                  src_crs=src.crs, src_nodata=0, dst_transform=affine,
                  dst_crs='EPSG:6933', dst_nodata=0, resampling=Resampling.nearest,
                  num_threads=2)
    rows = feature_rows(array, affine, cells)
    validate(rows, cells)
    with rasterio.open(out / 'year.tif', 'w', driver='GTiff', width=array.shape[1],
                       height=array.shape[0], count=1, dtype='uint16', crs='EPSG:6933',
                       transform=affine, nodata=0, compress='deflate', tiled=True) as dst:
        dst.write(array, 1)
        dst.update_tags(AREA_OR_POINT='Area', source=URL,
                        attribution='DLR, WSF Evolution, CC BY 4.0', mode='real')
    write_json(out / 'grid.geojson', {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"grid_id": c['grid_id']},
         "geometry": mapping(transform(c['polygon'], BACK.transform, interleaved=False))} for c in cells]})
    with (out / 'features.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: (r['grid_id'], r['t'])))
    audit(out, cells, rows)
    versions = {name: importlib.metadata.version(name) for name in
                ('numpy', 'scipy', 'rasterio', 'shapely', 'pyproj')}
    git = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True)
    manifest = {"mode": "real", "created_utc": datetime.now(timezone.utc).isoformat(),
                "source_url": URL, "product_url": "https://download.geoservice.dlr.de/WSF_EVO/",
                "attribution": "DLR, WSF Evolution, CC BY 4.0", "source": source,
                "sample_name": "武汉中心城区样区", "sample_bbox_wgs84": BBOX,
                "coordinate_order": "longitude,latitude", "crs": "EPSG:6933", "nodata": 0,
                "raster_bounds_6933": [left, bottom, right, top], "raster_shape": list(array.shape),
                "pixel_size_m": 25, "pixel_area_km2": AREA, "resampling": "nearest",
                "halo_m": halo, "distance_halo_proof_passed": True,
                "grid_id_rule": "floor(x/1000)_floor(y/1000), x east, y north in EPSG:6933",
                "grid_size_m": 1000, "grid_count": len(cells), "feature_rows": len(rows),
                "cutoff_years": YEARS, "sampling_seed": 42,
                "neighbor_scope": "retained grid cells only, 8-neighborhood, exclude self",
                "distance_scope": "projected raster including halo; nearest center proven inside halo",
                "validation": {"automatic": "passed", "qgis_three_cells": "pending_manual_check"},
                "environment": {"python": platform.python_version(), "platform": platform.platform(),
                    "packages": versions, "gdal": rasterio.__gdal_version__, "proj": pyproj.proj_version_str},
                "git_head_at_run": git.stdout.strip(),
                "code_sha256": sha256(Path(__file__)),
                "command": f"python data/scripts/pipeline.py build --halo-m {halo}",
                "download_command": f'curl.exe --fail --location --retry 3 --output data/raw/{RAW.name} {URL}',
                "outputs": {p.name: {"sha256": sha256(p), "bytes": p.stat().st_size}
                            for p in (out/'year.tif', out/'grid.geojson', out/'features.csv')}}
    write_json(out / 'manifest.json', manifest)
    print(f"Built {len(cells)} grids, {len(rows)} feature rows; three-cell geometry checks passed.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['self-test', 'download', 'build'])
    parser.add_argument('--halo-m', type=int, default=5000)
    args = parser.parse_args()
    require(args.halo_m >= 1000, "Halo must be at least 1000 m")
    if args.command == 'self-test':
        self_test()
    elif args.command == 'download':
        download()
        print(json.dumps(inspect_source(RAW), ensure_ascii=False, indent=2))
    else:
        build(args.halo_m)


if __name__ == '__main__':
    main()
