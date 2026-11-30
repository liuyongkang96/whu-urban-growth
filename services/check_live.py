"""Check live WMS, WFS and WPS against the committed A/B data."""

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from summary import GrowthData

ROOT = Path(__file__).resolve().parents[1]
WPS = "http://localhost:5000/wps"
GEO = "http://localhost:8081/geoserver/whu"
DATA = GrowthData(ROOT / "data/derived/grid.geojson", ROOT / "model/out/predictions.csv")


def get(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.headers, response.read()


def execute(name):
    body = (ROOT / f"services/examples/execute_{name}.xml").read_bytes()
    request = urllib.request.Request(WPS, body, headers={"Content-Type": "application/xml"})
    with urllib.request.urlopen(request, timeout=30) as response:
        assert "application/json" in response.headers.get("Content-Type", ""), name
        return json.load(response)


def main():
    _, capabilities = get(WPS + "?service=WPS&version=1.0.0&request=GetCapabilities")
    assert b"growth_summary" in capabilities and b"compare_models" in capabilities
    _, description = get(WPS + "?service=WPS&version=1.0.0&request=DescribeProcess&identifier=growth_summary")
    assert b"growth_summary" in description
    for name in ("mean", "distance", "rf", "empty"):
        actual = execute(name)
        expected = json.loads((ROOT / f"services/examples/expected_{name}.json").read_text(encoding="utf-8"))
        assert actual == expected, f"WPS {name}: response differs from committed sample"
        assert actual["count"] == len(actual["rows"])
        assert abs(actual["pred_total_km2"] - sum(row["pred_km2"] for row in actual["rows"])) < 1e-9
        assert abs(actual["obs_total_km2"] - sum(row["obs_km2"] for row in actual["rows"])) < 1e-9
        print("WPS", name, actual["count"], "OK")
    comparison = execute("compare")
    expected_comparison = DATA.compare_models(2010, "114.10,30.35,114.60,30.75")
    assert comparison == expected_comparison, "WPS compare_models differs from local calculation"
    print("WPS compare_models", comparison["count"], "OK")
    wfs_query = urllib.parse.urlencode({"service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeNames": "whu:grid", "outputFormat": "application/json", "count": "1"})
    _, body = get(GEO + "/wfs?" + wfs_query)
    features = json.loads(body)["features"]
    assert len(features) == 1 and features[0]["properties"]["grid_id"] in DATA.centers
    print("WFS grid OK")
    wms_query = urllib.parse.urlencode({"service": "WMS", "version": "1.1.1", "request": "GetMap",
        "layers": "whu:settlement_year", "styles": "", "srs": "EPSG:4326",
        "bbox": "114.10,30.35,114.60,30.75", "width": "500", "height": "400", "format": "image/png"})
    headers, body = get(GEO + "/wms?" + wms_query)
    assert "image/png" in headers.get("Content-Type", "") and body.startswith(b"\x89PNG\r\n\x1a\n")
    print("WMS map OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Live service check failed: {exc}", file=sys.stderr)
        sys.exit(1)
