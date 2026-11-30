# C · 地理信息服务交接

本分支在 `C` 上接入 `feat/data` 和 `feat/model` 的真实成果。`data/derived` 是 DLR WSF Evolution 派生数据；`model/out/predictions.csv` 是 2010 年测试期的三模型预测。`services/examples/` 中的 XML 使用真实网格 ID；`services/fixture/` 才是合成联调用样本，两者不可混为实验结果。

## 服务契约

| 服务 | 地址 | 内容 |
| --- | --- | --- |
| WMS | `http://localhost:8081/geoserver/whu/wms` | `whu:settlement_year`，年份栅格；值 0 透明 |
| WFS | `http://localhost:8081/geoserver/whu/wfs` | `whu:grid`，GeoJSON 包含 `grid_id` |
| WPS 1.0.0 | `http://localhost:5000/wps` | `growth_summary`；POST Execute，`RawDataOutput=result` 为 `application/json` |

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

## 本地数值核验

无需 Docker，可从仓库根目录运行：

```sh
python services/verify.py
python services/make_examples.py
```

`verify.py` 从 B 的原始 CSV 独立复算完整样区的三模型合计，检查 2021 个格、误差符号、空框和非法框。A 的 `manifest.json` 保存数据校验和；B 的 `parameters.json` 保存输入特征校验和与模型版本。A 的 QGIS 人工三格核验仍待 A 完成。

## 性能测量

JMeter 只对本机 WPS 测试。固定 `execute_rf.xml` 的 bbox 和模型，预热后分别以 1、5、10 并发运行，每组 100 次请求，记录样本数、中位耗时、P95 和错误率。不要把模型离线训练时间算作 WPS 在线耗时。不同并发使用独立结果文件，并在报告中写明机器配置和数据版本。

## 当前验证边界

已对真实 CSV 和 GeoJSON 做离线核验，并检查 Python 源码语法。当前工作环境没有 Docker，因此尚未实际启动 GeoServer/PyWPS，WMS/WFS/WPS 协议响应及容器构建需要在装有 Docker 的演示机上完成最后验收。
