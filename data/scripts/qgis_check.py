"""Run in QGIS Python console with an explicit __file__ (see data/checks/README.md).

Uses QGIS's own GDAL raster provider, not Rasterio. Writes a separate record;
an operator must inspect the three highlighted cells before signing off.
"""
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from qgis.core import QgsRasterLayer, QgsRectangle, QgsVectorLayer, QgsProject, Qgis


def run(root):
    root = Path(root)
    raster = QgsRasterLayer(str(root / 'data/derived/year.tif'), 'WSF year (real)')
    grids = QgsVectorLayer(str(root / 'data/checks/three_cells.geojson'), 'A: three audit cells', 'ogr')
    if not raster.isValid() or not grids.isValid():
        raise RuntimeError('Cannot open A artifacts')
    QgsProject.instance().addMapLayer(raster)
    QgsProject.instance().addMapLayer(grids)
    with (root / 'data/checks/three_cells.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    provider = raster.dataProvider()
    for row in rows:
        col, grow = map(int, row['grid_id'].split('_'))
        block = provider.block(1, QgsRectangle(col*1000, grow*1000, (col+1)*1000, (grow+1)*1000), 40, 40)
        if not block.isValid():
            raise RuntimeError('QGIS raster block invalid')
        values = [block.value(r, c) for r in range(40) for c in range(40)]
        t = int(row['t'])
        counts = [sum(1985 <= v <= t for v in values), sum(t-5 < v <= t for v in values),
                  sum(t < v <= t+5 for v in values)]
        expected = [int(row[f]) for f in ('known', 'past5', 'next5')]
        if counts != expected:
            raise RuntimeError(f"QGIS mismatch: {row['grid_id']}, {t}: {counts} != {expected}")
        for field, count in zip(('qgis_known', 'qgis_past5', 'qgis_next5'), counts):
            row[field] = count
        row['qgis_status'] = 'qgis_provider_counts_passed_operator_review_pending'
    output = root / 'data/checks/qgis_counts.csv'
    with output.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    metadata = {'qgis_version': Qgis.QGIS_VERSION, 'utc': datetime.now(timezone.utc).isoformat(),
                'raster': str(raster.source()), 'provider_counts': 'passed', 'operator_review': 'pending'}
    (root/'data/checks/qgis_run.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print('QGIS provider counts passed. Inspect the three cells and save screenshots before signing off.')


# Pass __file__ explicitly in the globals dictionary when running from the console.
run(Path(__file__).resolve().parents[2])
