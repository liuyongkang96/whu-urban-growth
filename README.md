# 武汉城市扩张回测与可视化系统

## 热点预测工作台

在 Windows 上安装 Node.js 22.12+、Python 3.10–3.12，然后进入 `web` 目录运行 `start.cmd`。首次启动会安装依赖并构建页面。打开 http://127.0.0.1:5186/ 。修改前端后，在 `web` 下运行 `npm run build` 并刷新页面。

武汉首页使用 2,021 格的历史预测结果。点击“观测对照”可对照两张同步地图；支持按格心框选、切换排名范围、选择网格、导出当前名单，以及接入 WMS 或本地 GeoJSON 图层。打开“数据接入”并选择仓库内的 `examples/huangshi.zip`，可用黄石的 224 格重新训练并验证 2009–2013 年的结果。详细字段与请求示例见页面内的“配置与接口文档”。

区域接口为 `POST /api/forecast`，接收 application/zip。区域适配器 `model/hotspot/region.py` 复用同目录的双路初筛与梯度提升排序实现。前端源码位于 `web/src`。可选的 GeoServer 与 PyWPS 服务使用仓库根目录的 compose.yaml；见 services/README.md。武汉与黄石的聚居地底图来自 DLR WSF Evolution（CC BY 4.0）。


武汉大学地理信息服务技术课程项目。用截至 2010 年的聚居地分布估计武汉中心城区样区随后五年的新增面积，再用 2015 年的遥感记录检验预测和热点排名。

## 小组开工

开发分工、数据来源、接口契约、Codex 开工任务和验收节点见 [项目实施定稿](PROJECT.md)。当前仓库提供项目计划，系统与实验结果将在开发后补充。

| 模块 | 分支 |
| --- | --- |
| A · 数据与网格 | `feat/data` |
| B · 模型与回测 | `feat/model` |
| C · 地理信息服务 | `feat/services` |
| D · 地图界面与集成 | `feat/web` |

从最新的 `main` 创建各自分支，完成一项可验证的交付后，通过 Pull Request 合并。

