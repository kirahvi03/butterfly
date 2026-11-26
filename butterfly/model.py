"""Independent agent choices coupled to a chronological multi-server queue.

All time is in minutes after 11:00. Random streams are keyed per student so
baseline/intervention use the same exogenous draws (common random numbers).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import heapq
import math
import random
import statistics
import sys

from .seed import DATA_VERSION, EDGES, MODEL_VERSION, NODES


@dataclass(frozen=True)
class Config:
    population: int = 600
    shift_minutes: int = 20
    affected_percent: int = 50
    west_windows: int = 4
    east_windows: int = 4
    service_seconds: float = 45
    walking_speed: float = 1.25
    queue_weight: float = 1.0
    repetitions: int = 8
    seed: int = 42

    @classmethod
    def parse(cls, data: dict) -> Config:
        if not isinstance(data, dict):
            raise ValueError("参数必须为 JSON 对象")
        bounds = {"population": (0, 2000, int), "shift_minutes": (-30, 45, int),
                  "affected_percent": (0, 100, int), "west_windows": (1, 12, int),
                  "east_windows": (1, 12, int), "service_seconds": (15, 120, float),
                  "walking_speed": (0.5, 2, float), "queue_weight": (0, 3, float),
                  "repetitions": (3, 30, int), "seed": (0, 2**31 - 1, int)}
        unknown = set(data) - bounds.keys()
        if unknown:
            raise ValueError("未知参数: " + ", ".join(sorted(unknown)))
        result = {}
        for key, value in data.items():
            low, high, typ = bounds[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{key} 必须为有限数字")
            if not low <= value <= high or (typ is int and value != int(value)):
                raise ValueError(f"{key} 必须在 {low} 至 {high} 之间" + ("，且为整数" if typ is int else ""))
            result[key] = typ(value)
        return cls(**result)


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = math.floor(pos)
    return ordered[lo] + (ordered[math.ceil(pos)] - ordered[lo]) * (pos - lo)


def routes(accessible: bool) -> dict:
    graph = {n["id"]: [] for n in NODES}
    for edge in EDGES:
        if accessible and not edge["accessible"]:
            continue
        graph[edge["a"]].append((edge["b"], edge["length_m"]))
        graph[edge["b"]].append((edge["a"], edge["length_m"]))
    result = {}
    for src in ("T1", "T2", "T3"):
        todo = [(0, src, [src])]
        seen = set()
        while todo:
            distance, node, path = heapq.heappop(todo)
            if node in seen:
                continue
            seen.add(node)
            result[src, node] = (distance, path)
            for nxt, length in graph[node]:
                if nxt not in seen:
                    heapq.heappush(todo, (distance + length, nxt, path + [nxt]))
    return result


ROUTES = {False: routes(False), True: routes(True)}
LENGTHS = {frozenset((e["a"], e["b"])): e["length_m"] for e in EDGES}
GROUPS = {"regular": "一般学生", "tight": "时间紧张学生", "mobility": "行动较慢 / 无障碍路线学生"}


def simulate(config: Config, seed: int) -> dict:
    servers = {"C1": [(0.0, i) for i in range(config.west_windows)],
               "C2": [(0.0, i) for i in range(config.east_windows)]}
    events, students, trips, records = [], {}, [], []
    for i in range(config.population):
        rng = random.Random(f"{seed}:student:{i}")
        group_draw = rng.random()
        group = "mobility" if group_draw < .1 else "tight" if group_draw < .3 else "regular"
        src = ("T1", "T2", "T3")[rng.randrange(3)]
        affected = rng.random() * 100 < config.affected_percent
        departure = 30 + rng.randrange(3) * 20 + rng.uniform(0, 4)
        departure += config.shift_minutes if affected else 0
        speed = config.walking_speed * rng.uniform(.85, 1.15) * (.62 if group == "mobility" else 1)
        students[i] = {"id": i, "group": group, "src": src, "departure": departure,
                       "speed": speed, "service": rng.triangular(.6, 1.5, .9) * config.service_seconds / 60,
                       "preferences": [rng.uniform(0, 4), rng.uniform(0, 4)],
                       "budget": 30 if group == "tight" else 45}
        heapq.heappush(events, (departure, 1, i, "depart", ""))

    while events:
        now, _, i, kind, dest = heapq.heappop(events)
        agent = students[i]
        if kind == "depart":
            options = []
            for index, canteen in enumerate(("C1", "C2")):
                length, path = ROUTES[agent["group"] == "mobility"][agent["src"], canteen]
                walking = length / agent["speed"] / 60
                # Only workload known at departure; no future arrivals are visible.
                visible_wait = max(0, servers[canteen][0][0] - now)
                score = walking + config.queue_weight * visible_wait + agent["preferences"][index]
                options.append((score, canteen, walking, path, length))
            _, dest, walking, path, length = min(options)
            agent.update(dest=dest, walking=walking, path=path, length_m=length)
            heapq.heappush(events, (now + walking, 0, i, "arrive", dest))
            edge_start = now
            for a, b in zip(path, path[1:]):
                edge_end = edge_start + LENGTHS[frozenset((a, b))] / agent["speed"] / 60
                trips.append({"a": a, "b": b, "start": edge_start, "end": edge_end, "id": i})
                edge_start = edge_end
        else:
            free, server = heapq.heappop(servers[dest])
            start = max(now, free)
            finish = start + agent["service"]
            heapq.heappush(servers[dest], (finish, server))
            records.append({**agent, "arrival": now, "start": start, "finish": finish,
                            "wait": start - now, "server": server,
                            "over_budget": finish - agent["departure"] > agent["budget"]})

    def avg(rows, key):
        return statistics.mean(r[key] for r in rows) if rows else 0.0

    # A run drains every queue. Values past 14:00 are reported, never discarded.
    horizon = max(180, math.ceil(max((r["finish"] for r in records), default=0) / 5) * 5)
    timeline = []
    for t in range(0, horizon + 1, 5):
        row = {"minute": t,
               "arrivals": sum(t <= r["arrival"] < t + 5 for r in records),
               "in_transit": sum(r["departure"] <= t < r["arrival"] for r in records),
               "completed": sum(r["finish"] <= t for r in records)}
        for dest in ("C1", "C2"):
            row[dest + "_queue"] = sum(r["dest"] == dest and r["arrival"] <= t < r["start"] for r in records)
        row["queue"] = row["C1_queue"] + row["C2_queue"]
        timeline.append(row)
    transit_events = sorted([(r["departure"], 1) for r in records] + [(r["arrival"], -1) for r in records])
    current = peak = 0
    for _, change in transit_events:
        current += change
        peak = max(current, peak)
    waits = [r["wait"] for r in records]
    groups = []
    for group, label in GROUPS.items():
        rows = [r for r in records if r["group"] == group]
        groups.append({"id": group, "label": label, "count": len(rows),
                       "mean_wait": avg(rows, "wait"), "mean_walk": avg(rows, "walking"),
                       "over_budget_percent": 100 * avg(rows, "over_budget")})
    canteens = []
    for dest in ("C1", "C2"):
        rows = [r for r in records if r["dest"] == dest]
        canteens.append({"id": dest, "count": len(rows), "mean_wait": avg(rows, "wait"),
                         "p95_wait": percentile([r["wait"] for r in rows], .95)})
    return {
        "metrics": {"mean_wait": avg(records, "wait"), "p95_wait": percentile(waits, .95),
                    "mean_walk": avg(records, "walking"), "peak_in_transit": peak,
                    "over_budget_percent": 100 * avg(records, "over_budget"),
                    "served": len(records), "after_14_count": sum(r["finish"] > 180 for r in records)},
        "groups": groups, "canteens": canteens, "timeline": timeline,
        "sample_trips": [trip for trip in trips if trip["id"] < 100],
        "edge_flows": [{**edge, "traversals": sum(frozenset((trip["a"], trip["b"])) == frozenset((edge["a"], edge["b"])) for trip in trips)} for edge in EDGES],
    }


def experiment(config: Config) -> dict:
    baseline_config = replace(config, shift_minutes=0, west_windows=4, east_windows=4)
    pairs = [(simulate(baseline_config, config.seed + i), simulate(config, config.seed + i)) for i in range(config.repetitions)]
    summary = {}
    for key in pairs[0][0]["metrics"]:
        base = [b["metrics"][key] for b, _ in pairs]
        alternative = [a["metrics"][key] for _, a in pairs]
        differences = [a - b for a, b in zip(alternative, base)]
        summary[key] = {"baseline": statistics.mean(base), "scenario": statistics.mean(alternative),
                        "delta": statistics.mean(differences),
                        "scenario_p05": percentile(alternative, .05), "scenario_p95": percentile(alternative, .95),
                        "delta_p05": percentile(differences, .05), "delta_p95": percentile(differences, .95)}
    group_summary = []
    for index, (_, label) in enumerate(GROUPS.items()):
        group_summary.append({"label": label, **{side: {key: statistics.mean(p[side_index]["groups"][index][key] for p in pairs)
                              for key in ("count", "mean_wait", "mean_walk", "over_budget_percent")}
                              for side_index, side in enumerate(("baseline", "scenario"))}})
    return {"config": asdict(config), "baseline_config": asdict(baseline_config),
            "model_version": MODEL_VERSION, "data_version": DATA_VERSION,
            "summary": summary, "groups": group_summary,
            "baseline": pairs[0][0], "scenario": pairs[0][1],
            "replicates": [{"seed": config.seed + i, "baseline": b["metrics"], "scenario": a["metrics"]} for i, (b, a) in enumerate(pairs)],
            "uncertainty": "P05–P95 为随机重复实验的经验分位区间，不是现实预测区间，也不是均值置信区间。曲线与地图对应首个种子，指标卡为全部重复的均值。",
            "runtime": {"python": sys.version.split()[0], "rng": "random.Random / per-student string seed / Mersenne Twister"},
            "validation_status": "synthetic_unvalidated"}
