"""Create a WGS84 display copy of the equal-area year raster."""
from pathlib import Path
import rasterio
from rasterio.warp import calculate_default_transform, reproject, Resampling

root = Path(__file__).resolve().parents[1]
source = root / 'data/derived/year.tif'
output = root / 'services/settlement_year_4326.tif'
with rasterio.open(source) as src:
    transform, width, height = calculate_default_transform(src.crs, 'EPSG:4326', src.width, src.height, *src.bounds)
    profile = src.profile.copy()
    profile.update(crs='EPSG:4326', transform=transform, width=width, height=height, nodata=0, compress='deflate')
    with rasterio.open(output, 'w', **profile) as dst:
        reproject(source=rasterio.band(src, 1), destination=rasterio.band(dst, 1), resampling=Resampling.nearest)
print(output.name, width, height)
