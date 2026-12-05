# B 模型与历史回测

2011–2015 年热点排序的复现实验见 [武汉城市扩张热点回测](hotspot/README.md)，含 120 格入围、前十命中 5 格的代码与结果。

在仓库根目录运行。需要 Python、NumPy 和 scikit-learn。本机验证版本为 NumPy 2.5.4、scikit-learn 1.7.0。

```powershell
python model/check_fixture.py
python model/run_backtest.py
```

第一条命令生成明确标为 fixture 的模拟样本，检查测试期标签隔离、并列排序、误差方向和输出字段。模拟交接表位于 `model/out/fixture/original/`，可用于接口联调。

第二条命令读取 A 的 `data/derived/features.csv`，生成正式结果到 `model/out/`。如需使用其他位置，可传 `--input` 和 `--output`。输入字段为 `grid_id,t,cover,growth5_km2,neighbor_cover,dist_m,target_km2`，面积单位为平方千米。

| 文件 | 用途 |
| --- | --- |
| predictions.csv | 给 C、D 使用。只包含 2010 测试期的 mean、distance、rf 三种方法 |
| ablation_predictions.csv | 去掉邻格覆盖率的随机森林预测 |
| metrics.csv | 四个实验各自的样本数、MAE、RMSE 和前十命中数 |
| parameters.json | 年份切分、样本数、距离分箱边界、随机种子、参数与依赖版本 |
| error_extremes.csv | 随机森林误差最小及最大的记录，供制图和案例核对 |

以 1995、2000 年训练，2005 年验证，2010 年测试。消融模型也独立使用 2005 年验证集选参数。误差为预测减产品记录值。用全测试样本做指标，预测并列时按 grid_id 排序。

正式结果使用共享仓库 feat/data 提交 7ffc86d82f8366b891a7e8ab01cad41dd2046dbc 的 A 数据生成，输入校验和见 parameters.json。报告及误差案例见 [正式回测与交接](正式回测与交接.md)。用 Matplotlib 3.10.3 运行核验与制图脚本，默认读取 data/derived；可用 --data-dir 指定 A 数据目录。

```powershell
python 'model/核验并制图.py'
```
