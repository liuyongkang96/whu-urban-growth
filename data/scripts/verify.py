"""Independent verification of persisted artifacts, including brute-force distances."""
import csv
import json
import math

import numpy as np
import rasterio
from pyproj import Transformer

from pipeline import DATA, YEARS, FIELDS, sha256, require, write_json


def main():
    out = DATA / 'derived'
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    geo = json.loads((out / 'grid.geojson').read_text(encoding='utf-8'))
    with (out / 'features.csv').open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == FIELDS, 'CSV contract differs')
        rows = list(reader)
    by_key = {(r['grid_id'], int(r['t'])): r for r in rows}
    require(len(by_key) == len(rows) == 4 * len(geo['features']), 'Key or row count differs')
    ids = {f['properties']['grid_id'] for f in geo['features']}
    require(len(ids) == len(geo['features']) and ids == {r['grid_id'] for r in rows}, 'ID mismatch')
    for output, record in manifest['outputs'].items():
        require(sha256(out / output) == record['sha256'], f'Checksum differs: {output}')
    xy = Transformer.from_crs(4326, 6933, always_xy=True)
    west, south, east, north = manifest['sample_bbox_wgs84']
    for f in geo['features']:
        require(f['geometry']['type'] == 'Polygon', 'Not a Polygon')
        for lon, lat in f['geometry']['coordinates'][0]:
            require(west-1e-10 <= lon <= east+1e-10 and south-1e-10 <= lat <= north+1e-10,
                    'Polygon outside sample')
        col, row = map(int, f['properties']['grid_id'].split('_'))
        for lon, lat in f['geometry']['coordinates'][0]:
            x, y = xy.transform(lon, lat)
            require(min(abs(x-col*1000), abs(x-(col+1)*1000)) < 1e-5, 'ID x differs')
            require(min(abs(y-row*1000), abs(y-(row+1)*1000)) < 1e-5, 'ID y differs')
    with rasterio.open(out / 'year.tif') as src:
        require(src.crs.to_epsg() == 6933 and src.res == (25, 25) and src.nodata == 0,
                'Raster contract differs')
        arr = src.read(1)
        audit_ids = [f['properties']['grid_id'] for f in json.loads(
            (DATA/'checks/three_cells.geojson').read_text(encoding='utf-8'))['features']]
        for t in YEARS:
            rr, cc = np.nonzero((arr >= 1985) & (arr <= t))
            xs = src.transform.c + (cc + 0.5)*25
            ys = src.transform.f - (rr + 0.5)*25
            for grid_id in ids:
                row = by_key[grid_id, t]
                require(all(math.isfinite(float(row[f])) for f in FIELDS[2:]), 'Nonfinite value')
                col, grow = map(int, grid_id.split('_'))
                neighbors = [float(by_key[f'{col+dc}_{grow+dr}', t]['cover'])
                             for dc in (-1, 0, 1) for dr in (-1, 0, 1)
                             if (dc or dr) and (f'{col+dc}_{grow+dr}', t) in by_key]
                require(math.isclose(float(row['neighbor_cover']), sum(neighbors)/len(neighbors)),
                        'Independent neighbor calculation differs')
                if grid_id in audit_ids:
                    cx, cy = (col+0.5)*1000, (grow+0.5)*1000
                    brute = float(np.sqrt(np.min((xs-cx)**2 + (ys-cy)**2)))
                    require(math.isclose(float(row['dist_m']), brute, abs_tol=1e-8), 'Brute distance differs')
    result = {'passed': True, 'mode': 'real', 'grid_count': len(ids), 'feature_rows': len(rows),
              'checks': ['persisted output checksums', 'CSV contract and unique keys',
                         'GeoJSON bounds and ID alignment', 'raster CRS, pixel size and nodata',
                         'independent neighbor calculation for every row',
                         'brute-force nearest pixel center for 3 cells × 4 years'],
              'qgis_manual_check': 'pending_manual_check'}
    write_json(DATA / 'checks/verification.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
