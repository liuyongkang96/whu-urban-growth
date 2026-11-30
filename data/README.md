# A · 数据工程交接

当前数据模式：**真实 DLR 数据**。已生成 2,021 个 1 km² 网格和 8,084 行特征。自动检查通过，QGIS 三格人工核验待完成。所有路径均相对仓库根目录。

## 复现

本次实际环境：Windows、Python 3.14.3；依赖锁定见 `requirements.txt`，GDAL/PROJ 等运行版本见 `derived/manifest.json`。

在 PowerShell 中依次执行，任一步报错时先处理错误：

```powershell
python -m venv data/.venv
data/.venv/Scripts/python -m pip install -r data/requirements.txt
data/.venv/Scripts/python data/scripts/pipeline.py self-test
data/.venv/Scripts/python data/scripts/pipeline.py build
data/.venv/Scripts/python data/scripts/verify.py
```

`build` 先执行手算验证，缺少原始文件时自动下载，之后完整读取原始栅格、记录哈希、重投影、生成格网和特征，最后抽三格检查。文件存在时不重复下载，但仍执行完整检查；重新运行会覆盖派生文件和程序抽查记录，不覆盖独立 QGIS 核验结果。网络中断自动重试三次。

也可手动下载（先建立 `data/raw` 目录），然后执行 `build`：

```powershell
curl.exe --fail --location --retry 3 --retry-all-errors --output data/raw/WSFevolution_v1_114_30.tif.part https://download.geoservice.dlr.de/WSF_EVO/files/WSFevolution_v1_114_30/WSFevolution_v1_114_30.tif
# 仅在上一步成功后执行：
Move-Item -LiteralPath data/raw/WSFevolution_v1_114_30.tif.part -Destination data/raw/WSFevolution_v1_114_30.tif
```

源文件 7,767,519 字节，本次 SHA-256：

```text
49f7521f4614314666a4c728b3f2dd228a12514ced4b36d6f49a66b4ab4ec0b0
```

这是本次实际下载文件的指纹，不是 DLR 提供的独立签名。源发生变化时应先与全组核对，再更新输入版本。本次原始瓦片已保存在 `data/raw/`，该目录不进入 Git，可供组内单独共享。保留该文件即可离线重建。

## 处理口径

- 固定样区：WGS84 西 114.10、南 30.35、东 114.60、北 30.75，经度在前。
- EPSG:6933 等面积投影；1,000 米格网对齐投影原点，仅保留完全落在样区内的格子。ID 为 `floor(x/1000)_floor(y/1000)`，行号向北增加，不是影像中向下增加的数组行号。
- 计算像元 25 米，最近邻重采样，每格 40×40 像元。每像元 0.000625 km²。
- 原始文件未声明 nodata 元数据，但值 0 按产品口径作为无数据；派生 `year.tif` 显式声明 nodata=0。1985 表示基期已识别；1986–2015 是首次识别年份。
- `year.tif` 包含样区外围约 5 km 缓冲并向整千米对齐，用于距离计算；统计范围始终由 `grid.geojson` 决定。距离计算检查每个格心的最近像元距离小于到缓冲边界的距离，保证裁切外不可能存在更近像元。缓冲区须完全由源瓦片覆盖，否则报错。
- 邻域仅使用保留网格中的八邻格，不含自身，边缘按实际邻格数量取均值。零识别和零增长格均保留。
- `target_km2` 使用未来标签；四项模型输入仅使用截至 t 年的信息。程序包含未来年份变化不影响输入的验证。

## B、C 接口

`derived/grid.geojson`：EPSG:4326，每格一个 Polygon，属性只有字符串 `grid_id`。共 2,021 格。

`derived/features.csv`：UTF-8，8,084 行，唯一键 `(grid_id,t)`，按字符串 ID、年份排序。

| 字段 | 定义 | 单位 |
| --- | --- | --- |
| grid_id | 投影格网整数列号_行号 | 字符串 |
| t | 1995、2000、2005、2010 | 年 |
| cover | 1985≤年份≤t 的像元数 / 1600 | 已识别面积占整格比例 |
| growth5_km2 | t−5<年份≤t 的像元数 × 0.000625 | km² |
| neighbor_cover | 已有八邻格 cover 均值 | 比例 |
| dist_m | 格心到截至 t 年最近识别像元中心的投影距离 | 米 |
| target_km2 | t<年份≤t+5 的像元数 × 0.000625 | km² |

B 可直接使用 CSV；训练字段仅 `cover,growth5_km2,neighbor_cover,dist_m`，切分为 1995/2000 训练、2005 验证、2010 测试。`grid_id` 应按字符串处理，禁止用未来标签筛选网格。

C 可直接发布 `year.tif` 和 `grid.geojson`，按 ID 与 B 的预测关联。原点、方向和编码已按 PROJECT.md 固定。揭晓前须隐藏包含未来年份的完整年份图层。

`derived/manifest.json` 记录输入/输出校验和、源地址、范围、像元大小、网格数、版本、脚本指纹和处理命令。B/C 本人尚未确认字段和 ID；本交接实现既定契约，接收人须亲自运行检查后确认。

## 验收与边界

`checks/fixture.json` 是合成数据验证记录，与 `derived/` 的真数据分开。

`checks/three_cells.csv` 是随机种子 42 抽出的三格、四个截止年的独立几何裁切计数。`scripts/verify.py` 另外检查落盘文件哈希、接口、坐标和网格 ID、全部邻域均值，以及三格四年的暴力最近像元距离。结果见 `checks/verification.json`。

QGIS 操作见 [核验说明](checks/README.md)。当前机器未安装 QGIS，未生成或伪造 QGIS 结果及截图；这项人工验收仍待 A 本人完成。报告草稿见 `report_A.md`，三页可编辑 PPT 为 `A_数据与方法.pptx`，含演讲备注及真实 2010 年网格图；讲稿另见 `slides_A.md`。PPT 已生成并检查结构，当前机器未渲染预览，合稿前需在 PowerPoint 中确认排版。

PPT 是可选交付，不影响数据流水线。需要重新生成时运行：

```powershell
data/.venv/Scripts/python -m pip install -r data/requirements-slides.txt
data/.venv/Scripts/python data/scripts/make_slides.py
```

本项目回测同一遥感历史产品中的增长模式，不代表复原当年的可用信息，也不支持规划政策因果推断。原产品名义分辨率约 30 米，25 米只是统一计算网格。0 不计入已识别面积，占比分母始终是完整的 1 km²。

数据 © DLR，WSF Evolution，[产品与 CC BY 4.0 许可](https://download.geoservice.dlr.de/WSF_EVO/)。
