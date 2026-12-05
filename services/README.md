# C · 地理信息服务交接

本分支在 `C` 上接入 `feat/data` 和 `feat/model` 的真实成果。`data/derived` 是 DLR WSF Evolution 派生数据；`model/out/predictions.csv` 是 2010 年测试期的三模型预测。`services/examples/` 中的 XML 使用真实网格 ID；`services/fixture/` 才是合成联调用样本，两者不可混为实验结果。

## 服务契约

| 服务 | 地址 | 内容 |
| --- | --- | --- |
| WMS | `http://localhost:8081/geoserver/whu/wms` | `whu:settlement_year`，年份栅格；值 0 透明 |
| WFS | `http://localhost:8081/geoserver/whu/wfs` | `whu:grid`，GeoJSON 包含 `grid_id` |
| WPS 1.0.0 | `http://localhost:5000/wps` | `growth_summary`；POST Execute，`RawDataOutput=result` 为 `application/json` |

扩展过程 `compare_models` 在同一 bbox 内一次比较 `mean`、`distance`、`rf`。输入为 `t=2010` 和 WGS84 `bbox`，输出包含选中网格数、三模型预测/观测总面积、总误差、MAE、RMSE、Top10 命中数及前十网格 ID。排序并列时按 `grid_id` 升序；空框的误差指标与命中数为 0。它返回观测值，因此前端应在用户点击“揭晓”之后才调用或显示。`services/examples/execute_compare.xml` 是完整请求样例，`expected_compare.json` 是相同输入在真实 CSV 上算出的响应样例。可直接用 `curl -X POST -H "Content-Type: application/xml" --data-binary @services/examples/execute_compare.xml http://localhost:5000/wps` 调用。

WPS 输入：`t=2010`、`model=mean|distance|rf`、`bbox=west,south,east,north`（EPSG:4326，经度在前）。取**格心在框内**的完整网格，边界包含，按预测面积降序、同值按 `grid_id` 升序返回。总面积是所有返回行求和，单位 km²。空框返回零计数、零合计和空数组。错误年份、模型、反向或非有限坐标抛出 WPS 过程异常。

`whu:settlement_year` 包含 2011–2015 年信息。D 的揭晓操作前必须在界面隐藏该图层；这个隐藏是演示流程约束，不是访问权限控制。

## 启动

需要 Docker Engine 和 Compose。仓库根目录运行：

```sh
docker compose up --build -d
docker compose exec wps python services/bootstrap_geoserver.py
```

GeoServer 使用官方 `2.28.6` 镜像，宿主机端口 `8081` 避开已有的 Tomcat `8080`。PyWPS 固定为 `4.8.1`，通过 `waitress` 提供 WSGI 服务，宿主机端口 `5000`。Compose 只绑定本机地址。GeoServer 首次启动后，发布脚本会创建 `whu` 工作区、上传网格 Shapefile 和年份 GeoTIFF、设置分级样式。GeoServer 默认管理员凭据供本机初次配置；正式共享演示前修改密码，并通过 `GEOSERVER_USER`、`GEOSERVER_PASSWORD` 提供给发布脚本。两项 GIS 数据源以只读卷挂载，GeoServer 配置保留在 Compose 卷内。

启动后检查：

```sh
curl "http://localhost:5000/wps?service=WPS&version=1.0.0&request=GetCapabilities"
curl "http://localhost:5000/wps?service=WPS&version=1.0.0&request=DescribeProcess&identifier=growth_summary"
curl -X POST -H "Content-Type: application/xml" --data-binary @services/examples/execute_rf.xml http://localhost:5000/wps
curl "http://localhost:8081/geoserver/whu/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=whu:grid&outputFormat=application/json&count=1"
curl "http://localhost:8081/geoserver/whu/wms?service=WMS&version=1.1.1&request=GetMap&layers=whu:settlement_year&styles=&srs=EPSG:4326&bbox=114.10,30.35,114.60,30.75&width=500&height=400&format=image/png" -o map.png
```

用 `services/examples/execute_mean.xml`、`execute_distance.xml`、`execute_rf.xml` 验证三种模型，用 `execute_empty.xml` 验证空框。对应 `expected_*.json` 来自同一个真实数据快照，可对照返回数值。接口错误时查看 `docker compose logs wps geoserver`。

三个服务都启动后，在宿主机运行 `python services/check_live.py`：它检查 WPS 能力与过程描述、四种 Execute 响应及行合计、WFS 网格 ID 和 WMS PNG 图像。此检查必须对实际服务运行，不能用离线核验代替。

## 本地数值核验

无需 Docker，可从仓库根目录运行：

```sh
python services/verify.py
python services/make_examples.py
```

`verify.py` 从 B 的原始 CSV 独立复算完整样区的三模型合计，检查 2021 个格、误差符号、空框和非法框。A 的 `manifest.json` 保存数据校验和；B 的 `parameters.json` 保存输入特征校验和与模型版本。A 的 QGIS 人工三格核验仍待 A 完成。

## 性能测量

JMeter 只对本机 WPS 测试。`services/wps_load.jmx` 固定 `execute_rf.xml` 的 bbox 和模型，同时断言 HTTP 200 和 JSON 中的 `count` 字段。先运行 `python services/check_live.py`，再在仓库根目录用 JMeter CLI 测量。各组先预热 5 次/线程，然后正式测量恰好 100 次；预热 CSV 不进入统计：

```sh
jmeter -n -t services/wps_load.jmx -Jthreads=1 -Jloops=5 -l results/warm_1.csv
jmeter -n -t services/wps_load.jmx -Jthreads=1 -Jloops=100 -l results/wps_1.csv
jmeter -n -t services/wps_load.jmx -Jthreads=5 -Jloops=5 -l results/warm_5.csv
jmeter -n -t services/wps_load.jmx -Jthreads=5 -Jloops=20 -l results/wps_5.csv
jmeter -n -t services/wps_load.jmx -Jthreads=10 -Jloops=5 -l results/warm_10.csv
jmeter -n -t services/wps_load.jmx -Jthreads=10 -Jloops=10 -l results/wps_10.csv
python services/summarize_load.py results/wps_1.csv results/wps_5.csv results/wps_10.csv
```

运行前创建 `results/` 目录。正式结果文件必须不存在；JMeter 会追加到已有文件。报告需记录 CPU、内存、Docker、JMeter 版本、数据提交号、样本数、中位耗时、P95 和错误率。不要把模型离线训练时间算作 WPS 在线耗时。

## 当前验证边界

已对真实 CSV 和 GeoJSON 做离线核验，并检查 Python 源码语法。当前工作环境没有 Docker，因此尚未实际启动 GeoServer/PyWPS，WMS/WFS/WPS 协议响应及容器构建需要在装有 Docker 的演示机上完成最后验收。
