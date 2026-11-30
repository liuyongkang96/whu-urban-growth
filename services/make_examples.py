"""Create reproducible WPS Execute requests using one real grid cell."""

import json
from pathlib import Path

from summary import GrowthData

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "services/examples"
OUT.mkdir(exist_ok=True)
data = GrowthData(ROOT / "data/derived/grid.geojson", ROOT / "model/out/predictions.csv")
grid_id = sorted(data.centers)[0]
x, y = data.centers[grid_id]
near = f"{x-0.005:.8f},{y-0.005:.8f},{x+0.005:.8f},{y+0.005:.8f}"

for model, bbox, name in [(m, near, m) for m in ("mean", "distance", "rf")] + [("rf", "0,0,1,1", "empty")]:
    xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<wps:Execute service="WPS" version="1.0.0"
 xmlns:wps="http://www.opengis.net/wps/1.0.0"
 xmlns:ows="http://www.opengis.net/ows/1.1">
  <ows:Identifier>growth_summary</ows:Identifier>
  <wps:DataInputs>
    <wps:Input><ows:Identifier>t</ows:Identifier><wps:Data><wps:LiteralData>2010</wps:LiteralData></wps:Data></wps:Input>
    <wps:Input><ows:Identifier>model</ows:Identifier><wps:Data><wps:LiteralData>{model}</wps:LiteralData></wps:Data></wps:Input>
    <wps:Input><ows:Identifier>bbox</ows:Identifier><wps:Data><wps:LiteralData>{bbox}</wps:LiteralData></wps:Data></wps:Input>
  </wps:DataInputs>
  <wps:ResponseForm><wps:RawDataOutput mimeType="application/json"><ows:Identifier>result</ows:Identifier></wps:RawDataOutput></wps:ResponseForm>
</wps:Execute>
'''
    (OUT / f"execute_{name}.xml").write_text(xml, encoding="utf-8")
    result = data.summarize(2010, model, bbox)
    (OUT / f"expected_{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
(OUT / "expected_compare.json").write_text(
    json.dumps(data.compare_models(2010, "114.10,30.35,114.60,30.75"), ensure_ascii=False, indent=2),
    encoding="utf-8",
)
print(f"Example cell: {grid_id}; bbox: {near}")
