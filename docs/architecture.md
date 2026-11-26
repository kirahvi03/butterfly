# 架构与数据库设计

## 当前运行架构

```mermaid
flowchart LR
  UI[本地 Web 控制台] --> HTTP[HTTP 适配层]
  HTTP --> SIM[个体行为与离散事件引擎]
  HTTP --> STORE[事务与版本存储]
  SIM --> RESULT[配对重复实验结果]
  RESULT --> STORE
  STORE --> DB[(SQLite)]
  DB --> UI
  CSV[匿名聚合观测 CSV] --> CHECK[格式与按日划分校验]
  CHECK --> STORE
```

核心引擎只依赖标准库，不依赖 HTTP、浏览器或数据库；`Config` 是输入边界，`experiment` 生成可序列化结果。HTTP 层可以后续替换为 FastAPI，存储层可以迁移 PostgreSQL，保持模型调用不变。

当前是**本地开发原型**。单进程仅允许一个计算任务；没有生产任务队列、用户认证或多人协作权限。服务绑定 127.0.0.1，并校验 Host、Origin、JSON 类型与大小；静态文件限制在 `web/` 下。

## E-R 结构

```mermaid
erDiagram
  SCENARIO ||--|{ SCENARIO_VERSION : has
  SCENARIO_VERSION ||--o{ SIMULATION_RUN : executes
  MODEL_VERSION ||--o{ SIMULATION_RUN : identifies
  SIMULATION_RUN ||--|{ METRIC_RESULT : contains
  VARIABLE ||--o{ CAUSAL_RELATION : source
  VARIABLE ||--o{ CAUSAL_RELATION : target
  CAUSAL_RELATION ||--|{ RELATION_EVIDENCE : supported_by
  EVIDENCE ||--o{ RELATION_EVIDENCE : cites
  CAUSAL_RELATION ||--o{ OBJECTION : challenged_by
  OBSERVATION_BATCH ||--|{ OBSERVATION : contains
```

共 12 张表。数值指标单独存储，支持 SQL 比较，不必解析整份 JSON。复杂的路径、时间线和每轮结果保存在完整运行 JSON 中。模型注册表保留核心源码、路网、来源和机制快照；当前知识图谱表作为最新目录更新，旧运行依然读取其冻结快照。

## 完整性与事务

- 每个连接启用外键；证据与机制使用关联表实现多对多关系。
- 方案版本号在方案内唯一；`BEGIN IMMEDIATE` 在分配版本号与插入运行时防止并发竞争。
- 方案版本、模型注册版本与运行记录有禁止更新的触发器，参数变化追加版本。当前没有用户删除接口；这不是数据库管理员不可篡改的审计系统。
- 单次保存将方案版本、运行和全部指标放在同一事务；失败整体回滚。
- CSV 在全部格式与取值通过后入库；重复观测触发整批回滚。同一天的本地日期只能属于校准或验证一组。
- 数值必须有限且非负；指标与单位有组合约束；人数必须为整数；时间必须携带时区。项目固定采用某个校园时，仍需统一其时区及营业日边界，不能混用跨时区记录。
- 运行时间、观测分组与设施字段有索引；`queries.sql` 包括带路径去环的递归查询。

关系注册表中 `implemented` 仅表示模型存在相应计算。`validated` 为预留状态，当前没有关系被标成已实测验证，也没有接口可以随意将它改为该状态。

## API

| 方法与路径 | 行为 |
| --- | --- |
| `GET /api/catalogue` | 当前路网、机制、证据、质疑、默认值与观测数量 |
| `POST /api/runs` | `{name, config, scenario_id?}`；计算配对实验并原子保存 |
| `GET /api/runs` | 最近 100 次运行的方案、参数与版本目录 |
| `GET /api/runs/{id}` | 完整历史结果及其模型快照 |
| `POST /api/sensitivity` | `{run_id, parameter}`；仅限当前模型，返回三个单因素变体 |
| `POST /api/objections` | `{relation_id, perspective, content}`；保存待审意见 |
| `POST /api/observations` | `{csv}`；原子导入观测文本 |

参数白名单、范围和整数约束见 `Config.parse`。不存在的实验返回 404；格式或参数错误返回 400；计算繁忙返回 409。

## 关系查询与数值引擎的边界

关系图可以追问“哪些机制将下课与预算超支连接起来”“一条关系有哪些方法、假设和质疑”。循环通过 SQL 路径去环，深度上限为 8。

关系文本**不直接执行**；模型没有把“影响方向 × 强度”沿路径相乘。实际结果来自已实现的行为和队列机制。若未来支持用户共建数值规则，需要独立的类型化模型 DSL、版本审核和验证过程，不能使用 `eval` 执行任意公式。

## PostgreSQL / PostGIS 下一步

迁移是下一阶段任务，本版没有伪装成已连接 PostgreSQL。

1. 为校园、建筑、道路、设施、聚合课程班级建立规范化实体；保留来源和适用时段。
2. 将时刻迁移为 `timestamptz`、结构快照迁移为 `jsonb`；以迁移工具管理模式演变。
3. 真实几何使用 PostGIS；最短路仍在明确的可通行图上计算，不把直线距离当作通勤路线。
4. 使用数据库事务与唯一约束保留版本语义，迁移程序验证计数和快照一致性。
5. 增加用户、角色、模型审核、作业状态和审计事件；最后再接生产服务与任务队列。

只有出现明确的图遍历与规模需求、且有同步策略时才引入 Neo4j；当前关系图无需双写数据库。
