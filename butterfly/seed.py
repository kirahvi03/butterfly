"""Explicitly synthetic campus and evidence catalogue; no real student data."""

MODEL_VERSION = "lunch-abm-des-0.1.0"
DATA_VERSION = "synthetic-campus-2026-11-v1"
NODES = [
    {"id": "T1", "name": "知行楼", "kind": "teaching", "x": 120, "y": 120},
    {"id": "T2", "name": "明理楼", "kind": "teaching", "x": 390, "y": 100},
    {"id": "T3", "name": "格物楼", "kind": "teaching", "x": 650, "y": 150},
    {"id": "J1", "name": "西侧路口", "kind": "junction", "x": 150, "y": 300},
    {"id": "J2", "name": "中央步道", "kind": "junction", "x": 400, "y": 290},
    {"id": "J3", "name": "东侧路口", "kind": "junction", "x": 650, "y": 310},
    {"id": "C1", "name": "西苑食堂", "kind": "canteen", "x": 180, "y": 480},
    {"id": "C2", "name": "东苑食堂", "kind": "canteen", "x": 630, "y": 470},
]
# Lengths in metres; x/y are schematic drawing coordinates, not GIS coordinates.
EDGES = [
    {"a": "T1", "b": "J1", "length_m": 220, "accessible": True},
    {"a": "T2", "b": "J2", "length_m": 240, "accessible": True},
    {"a": "T3", "b": "J3", "length_m": 210, "accessible": True},
    {"a": "J1", "b": "J2", "length_m": 280, "accessible": True},
    {"a": "J2", "b": "J3", "length_m": 270, "accessible": True},
    {"a": "J1", "b": "C1", "length_m": 220, "accessible": True},
    {"a": "J3", "b": "C2", "length_m": 200, "accessible": True},
    {"a": "J2", "b": "C1", "length_m": 300, "accessible": False},
    {"a": "J2", "b": "C2", "length_m": 360, "accessible": True},
]
EVIDENCE = [
    {"id": "E1", "title": "Ye et al. (2024) · 校园数字孪生与交互可视分析", "url": "https://doi.org/10.1007/s44243-024-00033-2", "kind": "method", "read_status": "已读全文", "note": "参考课表、建筑编码、时空整合和联动视图；不提供本校行为参数。"},
    {"id": "E2", "title": "Grimm et al. (2020) · ODD protocol", "url": "https://www.jasss.org/23/2/7.html", "kind": "method", "read_status": "已读全文", "note": "按目的、实体、调度、设计概念、初始化、输入和子模型记录模型。"},
    {"id": "E3", "title": "Sargent (2013) · WSC 模型验证教程", "url": "https://informs-sim.org/wsc13papers/includes/files/027.pdf", "kind": "method", "read_status": "已读全文", "note": "区分程序正确性和现实有效性；提前定义误差标准。本条为公开会议教程，并非分享对话中的同年期刊文章。"},
    {"id": "E4", "title": "Participatory System Dynamics Modeling", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8344379/", "kind": "method", "read_status": "已读全文", "note": "借鉴利益相关者共同提出与检验机制的方法，研究场景是医疗服务而非校园。"},
    {"id": "E5", "title": "Campus Cluster · 课表驱动的人流模拟", "url": "https://github.com/dinakh2/campus-sim", "kind": "project", "read_status": "README 与 runner.py", "note": "参考课程行程、道路图、最短路径与状态记录的分层方式；未复制代码、未运行该项目。"},
    {"id": "E6", "title": "Canteen Sim · 多主体食堂仿真", "url": "https://github.com/heyxingxing/canteen-sim", "kind": "project", "read_status": "README、engine.ts 与 MIT 许可", "note": "参考生命周期、窗口选择与等待指标；routing.ts 和 config.ts 下载超时，未审查。本项目采用独立编写的离散事件模型。"},
    {"id": "E7", "title": "FEAST · 食品可达性情景模拟", "url": "https://github.com/FoodAccessSimulator", "kind": "project", "read_status": "仅公开组织介绍", "note": "后端仓库 API 返回 404，不能视为已审查源码；仅参考控制、地图和结果的界面组织。"},
    {"id": "A1", "title": "演示假设 · 虚构校园、课表与行为参数", "url": "", "kind": "assumption", "read_status": "待实测校准", "note": "所有道路长度、群体比例、步速、偏好、下课时刻、服务耗时和时间预算均为演示假设。文献不构成这些数值的证据。"},
]
RELATIONS = [
    {"id": "R1", "source": "下课时间", "target": "食堂到达时刻", "mechanism": "departure + shortest_path_length / speed", "status": "assumed", "evidence_ids": ["E1", "E5", "A1"], "limitation": "没有实际课程关联和楼层/电梯数据；每人仅模拟一次午餐行程。"},
    {"id": "R2", "source": "食堂到达时刻", "target": "等待时间", "mechanism": "FCFS 多服务台队列，start=max(arrival, earliest_server_free)", "status": "implemented", "evidence_ids": ["E6", "A1"], "limitation": "在其他到达与服务条件给定时，到达时刻改变排队。两食堂各一个共享队列；不模拟座位、餐型与中途放弃。implemented 仅表示实现，未通过现实验证。"},
    {"id": "R3", "source": "等待时间", "target": "食堂选择", "mechanism": "min(walk_minutes + queue_weight * visible_workload_minutes + preference_penalty)", "status": "assumed", "evidence_ids": ["E6", "A1"], "limitation": "这里指出发时根据当前服务台负载估计的等待，不是未来实际等待。学生途中不改道；可见性和权重需问卷验证。"},
    {"id": "R4", "source": "步行时间", "target": "时间预算超支", "mechanism": "walk_minutes + wait_minutes + service_minutes > individual_budget_minutes", "status": "assumed", "evidence_ids": ["E2", "A1"], "limitation": "30/45 分钟预算是演示假设，超支不等同于真实迟到或满意度。"},
    {"id": "R5", "source": "食堂选择", "target": "步行时间", "mechanism": "shortest_path_length(origin, chosen_canteen) / walking_speed", "status": "implemented", "evidence_ids": ["E1", "E5", "A1"], "limitation": "道路长度虚构；行动较慢群体禁用台阶捷径，没有楼层、天气和拥堵速度反馈。"},
    {"id": "R6", "source": "窗口数", "target": "等待时间", "mechanism": "parallel FCFS servers per canteen", "status": "implemented", "evidence_ids": ["E6", "A1"], "limitation": "窗口数调整也会经选择行为改变需求，因此总平均等待不保证单调。未计算员工成本。"},
    {"id": "R7", "source": "等待时间", "target": "时间预算超支", "mechanism": "walk_minutes + wait_minutes + service_minutes > individual_budget_minutes", "status": "assumed", "evidence_ids": ["E2", "A1"], "limitation": "只有给定的午餐行程预算，不包含就餐时长和下一节课。"},
    {"id": "R8", "source": "食堂选择", "target": "食堂到达时刻", "mechanism": "departure + travel_minutes_to_chosen_canteen", "status": "implemented", "evidence_ids": ["E5", "E6", "A1"], "limitation": "形成选择与排队之间的事件反馈；证据图只解释机制，不用于按边权乘积预测。"},
]
