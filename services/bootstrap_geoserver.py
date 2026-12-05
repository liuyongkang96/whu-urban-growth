"""Publish A's grid and year raster to the local GeoServer instance.

Run inside the WPS container after GeoServer has started.
"""

import io
import json
import os
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import shapefile

ROOT = Path(__file__).resolve().parents[1]
BASE = os.getenv("GEOSERVER_URL", "http://geoserver:8080/geoserver").rstrip("/")
USER = os.getenv("GEOSERVER_USER", "admin")
PASSWORD = os.getenv("GEOSERVER_PASSWORD", "geoserver")


def call(method, path, body=None, content_type="application/json", allow_existing=False):
    import base64

    url = BASE + "/rest" + path
    auth = base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
    req = urllib.request.Request(url, body, method=method, headers={
        "Authorization": "Basic " + auth, "Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        if allow_existing and exc.code == 409:
            return b""
        raise RuntimeError(f"GeoServer {method} {path}: HTTP {exc.code}: {exc.read()[:500]!r}") from exc


def grid_zip():
    features = json.loads((ROOT / "data/derived/grid.geojson").read_text(encoding="utf-8"))["features"]
    shp = io.BytesIO(); shx = io.BytesIO(); dbf = io.BytesIO()
    writer = shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON)
    writer.field("grid_id", "C", size=32)
    for feature in features:
        rings = feature["geometry"]["coordinates"]
        writer.poly([list(reversed(ring)) for ring in rings])
        writer.record(str(feature["properties"]["grid_id"]))
    writer.close()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, stream in (("grid.shp", shp), ("grid.shx", shx), ("grid.dbf", dbf)):
            archive.writestr(name, stream.getvalue())
        archive.writestr("grid.prj", 'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]]')
    return buf.getvalue()


def main():
    for attempt in range(30):
        try:
            call("GET", "/about/version.json")
            break
        except Exception:
            if attempt == 29:
                raise
            time.sleep(3)
    workspaces = json.loads(call("GET", "/workspaces.json"))["workspaces"]
    if not any(row["name"] == "whu" for row in (workspaces or {}).get("workspace", [])):
        call("POST", "/workspaces", json.dumps({"workspace": {"name": "whu"}}).encode(), allow_existing=True)
    call("PUT", "/workspaces/whu/datastores/grid/file.shp?configure=all", grid_zip(), "application/zip")
    display_raster = ROOT / "services/settlement_year_4326.tif"
    raster = (display_raster if display_raster.exists() else ROOT / "data/derived/year.tif").read_bytes()
    call("PUT", "/workspaces/whu/coveragestores/settlement_year/file.geotiff?configure=all", raster, "image/tiff")
    sld = (ROOT / "services/settlement_year.sld").read_bytes()
    styles = json.loads(call("GET", "/workspaces/whu/styles.json"))["styles"]
    if any(row["name"] == "settlement_year" for row in (styles or {}).get("style", [])):
        call("PUT", "/workspaces/whu/styles/settlement_year", sld, "application/vnd.ogc.sld+xml")
    else:
        call("POST", "/workspaces/whu/styles?name=settlement_year", sld, "application/vnd.ogc.sld+xml")
    call("PUT", "/layers/whu:settlement_year", json.dumps({
        "layer": {"defaultStyle": {"name": "settlement_year", "workspace": "whu"}}
    }).encode())
    print("Published whu:grid (WFS) and whu:settlement_year (WMS)")


if __name__ == "__main__":
    main()
