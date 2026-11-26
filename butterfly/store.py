from __future__ import annotations

from contextlib import contextmanager
import csv
from datetime import datetime
import hashlib
import io
import json
import math
from pathlib import Path
import sqlite3
import uuid

from .model import Config, experiment
from .seed import DATA_VERSION, EDGES, EVIDENCE, MODEL_VERSION, NODES, RELATIONS

ROOT = Path(__file__).resolve().parent.parent


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        code_sources = {name: (ROOT / "butterfly" / name).read_text(encoding="utf-8") for name in ("model.py", "seed.py")}
        code = b"".join((ROOT / "butterfly" / name).read_bytes() for name in ("model.py", "seed.py"))
        self.code_hash = hashlib.sha256(code).hexdigest()
        self.model_id = MODEL_VERSION + ":" + self.code_hash[:12]
        with self.connection() as db:
            db.executescript((ROOT / "database/schema.sql").read_text(encoding="utf-8"))
            db.execute("INSERT OR IGNORE INTO model_version(id,code_hash,data_version,snapshot_json) VALUES(?,?,?,?)",
                       (self.model_id, self.code_hash, DATA_VERSION,
                        dump({"nodes": NODES, "edges": EDGES, "evidence": EVIDENCE, "relations": RELATIONS, "code_sources": code_sources})))
            for e in EVIDENCE:
                db.execute("INSERT INTO evidence VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,kind=excluded.kind,url=excluded.url,detail_json=excluded.detail_json", (e["id"], e["title"], e["kind"], e["url"], dump(e)))
            for rel in RELATIONS:
                for name in (rel["source"], rel["target"]):
                    db.execute("INSERT OR IGNORE INTO variable VALUES(?,?)", (name, name))
                db.execute("INSERT INTO causal_relation VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET source_id=excluded.source_id,target_id=excluded.target_id,mechanism=excluded.mechanism,status=excluded.status,limitation=excluded.limitation",
                           (rel["id"], rel["source"], rel["target"], rel["mechanism"], rel["status"], rel["limitation"]))
                for eid in rel["evidence_ids"]:
                    db.execute("INSERT OR IGNORE INTO relation_evidence VALUES(?,?)", (rel["id"], eid))

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def catalogue(self):
        with self.connection() as db:
            counts = {r["split"]: r["n"] for r in db.execute("SELECT split,count(*) n FROM observation GROUP BY split")}
            objections = [dict(r) for r in db.execute("SELECT * FROM objection ORDER BY created_at DESC LIMIT 100")]
        return {"nodes": NODES, "edges": EDGES, "evidence": EVIDENCE, "relations": RELATIONS,
                "model_version": MODEL_VERSION, "model_id": self.model_id, "data_version": DATA_VERSION,
                "defaults": Config().__dict__, "observations": counts, "objections": objections,
                "validation_status": "未校准：当前仿真仍使用虚构校园，导入观测不会自动改变模型或证明其有效。"}

    def run(self, payload):
        if not isinstance(payload, dict) or set(payload) - {"name", "config", "scenario_id"}:
            raise ValueError("运行请求仅接受 name、config、scenario_id")
        config = Config.parse(payload.get("config", {}))
        name = payload.get("name", "未命名方案")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError("方案名需要 1–80 个字符")
        scenario_id = payload.get("scenario_id")
        if scenario_id is not None and not isinstance(scenario_id, str):
            raise ValueError("scenario_id 必须为字符串")
        # Validate existing identity before any expensive work.
        if scenario_id:
            with self.connection() as db:
                if not db.execute("SELECT 1 FROM scenario WHERE id=?", (scenario_id,)).fetchone():
                    raise ValueError("方案不存在")
        result = experiment(config)
        run_id, version_id = uuid.uuid4().hex, uuid.uuid4().hex
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if not scenario_id:
                scenario_id = uuid.uuid4().hex
                db.execute("INSERT INTO scenario(id,name) VALUES(?,?)", (scenario_id, name.strip()))
            version = db.execute("SELECT COALESCE(MAX(version_number),0)+1 FROM scenario_version WHERE scenario_id=?", (scenario_id,)).fetchone()[0]
            db.execute("INSERT INTO scenario_version(id,scenario_id,version_number,config_json) VALUES(?,?,?,?)",
                       (version_id, scenario_id, version, dump(result["config"])))
            result.update(id=run_id, scenario_id=scenario_id, version=version,
                          model_id=self.model_id, code_hash=self.code_hash)
            db.execute("INSERT INTO simulation_run(id,scenario_version_id,model_version_id,result_json) VALUES(?,?,?,?)",
                       (run_id, version_id, self.model_id, dump(result)))
            for metric, values in result["summary"].items():
                db.execute("INSERT INTO metric_result VALUES(?,?,?,?,?,?,?)",
                           (run_id, metric, values["baseline"], values["scenario"], values["delta"], values["scenario_p05"], values["scenario_p95"]))
        return result

    def history(self):
        with self.connection() as db:
            rows = db.execute("""SELECT r.id,r.created_at,s.name,s.id scenario_id,v.version_number,
                                v.config_json,r.model_version_id FROM simulation_run r
                                JOIN scenario_version v ON v.id=r.scenario_version_id
                                JOIN scenario s ON s.id=v.scenario_id
                                ORDER BY r.created_at DESC,r.rowid DESC LIMIT 100""")
            return [{**dict(r), "config": json.loads(r["config_json"])} for r in rows]

    def get_run(self, run_id):
        with self.connection() as db:
            row = db.execute("SELECT result_json FROM simulation_run WHERE id=?", (run_id,)).fetchone()
            if not row:
                raise KeyError("实验不存在")
            result = json.loads(row[0])
            snapshot = db.execute("SELECT snapshot_json FROM model_version WHERE id=?", (result["model_id"],)).fetchone()
            result["model_snapshot"] = json.loads(snapshot[0])
            return result

    def add_objection(self, payload):
        if not isinstance(payload, dict) or set(payload) != {"relation_id", "perspective", "content"}:
            raise ValueError("请填写关系编号、视角和质疑内容")
        if payload["relation_id"] not in {r["id"] for r in RELATIONS}:
            raise ValueError("关系不存在")
        if payload["perspective"] not in ("student", "teacher", "staff", "accessibility", "admin"):
            raise ValueError("视角无效")
        content = payload["content"]
        if not isinstance(content, str) or not 1 <= len(content.strip()) <= 1500:
            raise ValueError("质疑内容需要 1–1500 个字符")
        record_id = uuid.uuid4().hex
        with self.connection() as db:
            db.execute("INSERT INTO objection(id,relation_id,perspective,content) VALUES(?,?,?,?)",
                       (record_id, payload["relation_id"], payload["perspective"], content.strip()))
        return {"id": record_id, "status": "pending"}

    def import_observations(self, text):
        if not isinstance(text, str):
            raise ValueError("CSV 必须为文本")
        reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff')))
        columns = {"observed_at", "facility_id", "metric", "value", "unit", "source", "split"}
        if set(reader.fieldnames or []) != columns or len(reader.fieldnames) != len(columns):
            raise ValueError("CSV 表头必须为 observed_at,facility_id,metric,value,unit,source,split")
        rows = []
        for line, row in enumerate(reader, 2):
            try:
                if set(row) != columns or any(v is None for v in row.values()):
                    raise ValueError("列数错误")
                dt = datetime.fromisoformat(row["observed_at"])
                if dt.tzinfo is None:
                    raise ValueError("时间需要时区偏移，例如 +08:00")
                value = float(row["value"])
                if not math.isfinite(value) or value < 0:
                    raise ValueError("数值必须有限且非负")
                if row["facility_id"] not in ("C1", "C2"):
                    raise ValueError("facility_id 只能为 C1 或 C2")
                if (row["metric"], row["unit"]) not in (("wait_minutes", "min"), ("arrivals_5min", "persons")):
                    raise ValueError("指标与单位不匹配")
                if row["metric"] == "arrivals_5min" and value != int(value):
                    raise ValueError("人数需要整数")
                if row["split"] not in ("calibration", "validation"):
                    raise ValueError("split 只能为 calibration 或 validation")
                if not 1 <= len(row["source"].strip()) <= 200:
                    raise ValueError("source 需要 1–200 个字符")
                rows.append((dt.isoformat(), row["facility_id"], row["metric"], value, row["unit"], row["source"].strip(), row["split"]))
            except (ValueError, TypeError) as e:
                raise ValueError(f"CSV 第 {line} 行: {e}") from e
            if len(rows) > 10000:
                raise ValueError("每批最多 10000 条")
        if not rows:
            raise ValueError("CSV 没有数据行；请填写模板中的真实观测")
        # Day-level split blocks a common form of calibration/holdout leakage.
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            day_splits = {r[0]: r[1] for r in db.execute("SELECT substr(observed_at,1,10),split FROM observation GROUP BY 1,2")}
            for row in rows:
                day = row[0][:10]
                if day in day_splits and day_splits[day] != row[-1]:
                    raise ValueError(f"{day} 同一天不能同时属于校准集和验证集")
                day_splits[day] = row[-1]
            batch = uuid.uuid4().hex
            db.execute("INSERT INTO observation_batch(id,row_count) VALUES(?,?)", (batch, len(rows)))
            try:
                db.executemany("INSERT INTO observation(batch_id,observed_at,facility_id,metric,value,unit,source,split) VALUES(?,?,?,?,?,?,?,?)", [(batch, *r) for r in rows])
            except sqlite3.IntegrityError as e:
                raise ValueError("存在重复观测；整批未导入") from e
        return {"batch_id": batch, "row_count": len(rows), "validation_status": "stored_not_calibrated"}
