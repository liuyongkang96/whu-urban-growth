# 武汉城市扩张热点回测

在武汉样区的 2,021 个 1 km 网格上，用截至 2010 年底的观测给 2011–2015 年新增聚落热点排序。两路筛选共保留 120 格，再用历史数据训练梯度提升模型重排。在这期已反复分析的回测中，实际增长最快的 10 格全部进入 120 格候选，最终排序前十命中 5 格。命中的是实际第 2、3、6、8、9 名。

## 方法

1. 计算本格年度增量、周边同步增长、格内扩张分布和 Landsat 地表特征。初筛同时使用增长信号与其邻域加权版本。任一路排名靠前的网格优先入围，按合并后的优先级取 120 格。
2. 每次训练只使用五年观测窗口已结束的历史样本。例如预测起点为 2010 年底时，训练窗口的最后一年不得晚于 2010 年。梯度提升模型用真实名次的指数变换作为训练目标，使历史热点的差异更明显。
3. 最终给候选格加权打分，模型排名占 80%，初筛优先级占 20%。再与实际新增面积前十按 `grid_id` 核对。

120 格方案在以 1995、2000、2005 为起点的窗口分别命中 1、0、0 格。在更早窗口选出的 1,000 格方案于 2011–2015 年命中 3 格。120 格方案的 5/10 是在已查看过的 2011–2015 年回测中得到的最高结果，尚缺独立时期的验证。

## 复现

在仓库根目录运行。已在 Python 3.12 和列出的依赖版本下核对逐格名次。

```powershell
python -m pip install -r model/hotspot/requirements.txt
python model/hotspot/run_backtest.py
```

脚本读取仓库中的数据并生成以下结果，默认目录为 `model/hotspot/out`。可用 `--output` 指定新的输出目录。脚本会翻转预测起点之后的观测标签，检查预测结果是否保持一致。

| 文件 | 用途 |
|---|---|
| [metrics.csv](out/metrics.csv) | 四期回测的入围数和严格前十命中数 |
| [ranking.csv](out/ranking.csv) | 2,021 格的预测名次、候选名次和实际新增面积，可按 `grid_id` 与地图网格关联 |
| [top10.csv](out/top10.csv) | 2011–2015 年回测的预测前十 |
| [observed_top10_audit.csv](out/observed_top10_audit.csv) | 实际前十对应的预测与候选名次 |
| [pool_comparison.csv](out/pool_comparison.csv) | 不同候选范围、排序方法及更早窗口的完整对照 |

`hotspot_score` 是用于排序的分数。`obs_km2` 是 WSF Evolution 记录的实际新增聚落面积。按面积展示地图可使用原 B 模型的 [预测面积表](../out/predictions.csv)，它与热点模型回答不同的问题。

## 数据来源

- `data/derived` 来自 A 的 `feat/data` 提交 `7ffc86d82f8366b891a7e8ab01cad41dd2046dbc`。原始产品为 DLR WSF Evolution，CC BY 4.0。文件校验和、坐标系与裁切范围见 [输入清单](../../data/derived/manifest.json)。
- `landsat_grid` 保存 1990–2010 年的逐格 Landsat 5 Collection 2 Level-2 统计，每个文件含 `grid_id`、场景编号与观测覆盖率。五个统计量依次是 NDVI、NDBI、MNDWI 均值，裸地指标比例和水面指标比例。原始影像由 USGS 提供，通过 Microsoft Planetary Computer 获取。脚本从随附的特征缓存读取，复现时可离线运行。
