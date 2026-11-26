# 论文阅读与项目核查

核查日期：2026-11-26。起点为用户提供的[分享对话](https://chatgpt.com/share/6b080bb7-e234-83e9-89c1-be204f5aa7b6)。第一阶段问题收敛为“课程时间调整如何经人流与食堂队列改变不同群体的时间成本”。

## 本轮重点阅读

| 来源与阅读范围 | 对 BUTTERFLY 的具体启发 | 不能由它推出的结论 |
| --- | --- | --- |
| Ye et al., 2024, [Developing campus digital twin using interactive visual analytics approach](https://doi.org/10.1007/s44243-024-00033-2)，下载并阅读全文，重点第 3–6 节 | 以建筑标识连接课表与空间数据；地图、时间轴和统计联动。对应本项目路网、实验时刻和队列视图。 | 该文不提供本校食堂选择、步速或窗口服务参数；不能据其宣称校园午餐模型经过验证。 |
| Grimm et al., 2020, [The ODD Protocol… A Second Update](https://www.jasss.org/23/2/7.html)，阅读正文，重点七要素、目的与模式、代码联系和子模型耦合 | 以可复现的实际流程写模型说明，列清参数依据和子模型之间交换的变量。对应 `model-odd.md`。 | 采用 ODD 只改善描述和检查，不等于获得现实有效性。 |
| Sargent, 2013, [An Introduction to Verification and Validation of Simulation Models](https://informs-sim.org/wsc13papers/includes/files/027.pdf)，下载并阅读全文 | 程序核验、数据有效性、概念模型有效性和运行有效性分开；先界定用途与误差标准。 | 本条是 WSC 会议教程。分享对话中的 [Journal of Simulation 期刊文章](https://doi.org/10.1057/jos.2012.20)未取得全文，不能将两者当作同一篇。 |
| [Participatory System Dynamics Modeling: Increasing Stakeholder Engagement and Precision to Improve Implementation Planning in Systems](https://pmc.ncbi.nlm.nih.gov/articles/PMC8344379/)，读取正文，重点 Stakeholder Engagement、Methods 与校准和情景测试 | 不同角色共同提出可检验机制，再用数据与模拟讨论；本版先做“质疑留痕”，下一版安排共建与审核。 | 原文是医疗服务实施研究；结论不能直接迁移成校园量化参数。记录质疑也不等于已经完成参与式建模。 |

## 仅核对摘要或待补读

- Wu et al., 2026, [Human Mobility Reimagined: Digital Twin Intelligence for Adaptive Campus Course Timetabling](https://doi.org/10.1111/tgis.70373)：核对出版信息、摘要和补充材料说明，尚未阅读全文。摘要涉及多准则、移动成本和课表候选推荐；作为下一阶段课表可行性研究线索。本版没有实现该文推荐优化算法。
- [Improving Campus Dining Operations Using Capacity and Queue Management: A Simulation-Based Case Study](https://doi.org/10.1016/j.jhtm.2020.02.008)：核对摘要与发表信息，出版社正文获取受限。本轮没有复现其数据、方案或改善百分比。
- [Barlas, 1996](https://doi.org/10.1002/(SICI)1099-1727(199623)12:3%3C183::AID-SDR103%3E3.0.CO;2-4)与 Sterman《Business Dynamics》留作后续系统动力学专题；未作为本版已读全文来源。

## 类似项目实际核查

### Campus Cluster

[仓库](https://github.com/dinakh2/campus-sim)；阅读 README 与 `sim/runner.py`，没有完整审计或运行该工程。

源码将人口与行程加载、道路图、最短路径缓存、主体推进和轨迹输出分开；使用步行/骑行道路属性及路径权重。本版借鉴这些职责划分，独立实现小型可检查路网。未使用其斯坦福数据，也未把该原型当作经实测认证的预测模型。仓库首页未展示明确许可证，本版未复制其代码。

### Canteen Sim

[仓库](https://github.com/heyxingxing/canteen-sim)；阅读 README、`src/simulation/engine.ts` 和 MIT 许可证。`routing.ts` 与 `config.ts` 请求超时，未审查；没有运行原项目。

`engine.ts` 分离主体状态、窗口队列和统计，包含人群过密时按概率离开以及移动点餐优先等规则。这些细节说明：可运行规则仍需本地数据支持，不能照搬成真实校园规律。本版独立采用到达顺序的共享多服务台队列，暂不实现离队、点餐优先和座位寻找。

### FEAST

[组织介绍](https://github.com/FoodAccessSimulator)描述 FastAPI、Mesa、PostgreSQL/PostGIS 与 React/Leaflet 架构。公开后端地址 API 返回 404：只能确认介绍，不能声称已取得或审查其后端源码。本版参考其情景控制、空间展示、指标对比的组织方式。

### 框架取舍

[Mesa](https://github.com/mesa/mesa)、[NetLogo](https://www.netlogo.org/)是后续多主体框架的候选。本版没有接入它们。当前问题可用短小的事件模型清楚表达，先降低复现成本；未来出现更复杂的日程、空间和行为交互时，再用经测试的适配层替换。

## 本轮实现决策

以下是本项目的工程选择，不是论文已经证明的校园事实。

1. 先做午餐子系统。将教学、路径选择与排队串联，不扩展到尚无数据的整个校园。
2. 用事件和个体选择产生客流，不用“延后课程使等待固定减少某百分比”的预设结果。
3. 基线与政策方案对每个虚拟学生使用相同的外生随机数，减少对比中的抽样噪声。
4. 将来源、假设、机制、质疑与模型快照入库。关系图用于解释和查询；数值模型在受版本控制的 Python 中实现，不执行任意数据库公式。
5. 保留按日分开的校准与留出观测，当前只入库；没有数据时保持“未校准”状态。
6. 先采用 SQLite 关系图和递归查询，避免双数据库一致性负担。真实校园与多人协作阶段再迁移 PostgreSQL/PostGIS。

本版没有复制第三方项目源码或数据，没有声称复现其论文数值结果。参考来源与本项目原创实现保持清楚的界限。
