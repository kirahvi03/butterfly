PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS model_version (
    id TEXT PRIMARY KEY,
    code_hash TEXT NOT NULL,
    data_version TEXT NOT NULL,
    snapshot_json TEXT NOT NULL CHECK(json_valid(snapshot_json)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS evidence (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('method','project','assumption')),
    url TEXT NOT NULL,
    detail_json TEXT NOT NULL CHECK(json_valid(detail_json))
);
CREATE TABLE IF NOT EXISTS variable (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS causal_relation (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES variable(id),
    target_id TEXT NOT NULL REFERENCES variable(id),
    mechanism TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('assumed','implemented','validated')),
    limitation TEXT NOT NULL,
    CHECK(source_id <> target_id)
);
CREATE TABLE IF NOT EXISTS relation_evidence (
    relation_id TEXT NOT NULL REFERENCES causal_relation(id),
    evidence_id TEXT NOT NULL REFERENCES evidence(id),
    PRIMARY KEY(relation_id, evidence_id)
);
CREATE TABLE IF NOT EXISTS scenario (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 80),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS scenario_version (
    id TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL REFERENCES scenario(id),
    version_number INTEGER NOT NULL CHECK(version_number > 0),
    config_json TEXT NOT NULL CHECK(json_valid(config_json)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    UNIQUE(scenario_id, version_number)
);
CREATE TABLE IF NOT EXISTS simulation_run (
    id TEXT PRIMARY KEY,
    scenario_version_id TEXT NOT NULL REFERENCES scenario_version(id),
    model_version_id TEXT NOT NULL REFERENCES model_version(id),
    result_json TEXT NOT NULL CHECK(json_valid(result_json)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS ix_run_created ON simulation_run(created_at DESC);
CREATE TABLE IF NOT EXISTS metric_result (
    run_id TEXT NOT NULL REFERENCES simulation_run(id),
    metric TEXT NOT NULL,
    baseline REAL NOT NULL,
    scenario REAL NOT NULL,
    delta REAL NOT NULL,
    p05 REAL NOT NULL,
    p95 REAL NOT NULL,
    PRIMARY KEY(run_id, metric)
);
CREATE TABLE IF NOT EXISTS objection (
    id TEXT PRIMARY KEY,
    relation_id TEXT NOT NULL REFERENCES causal_relation(id),
    perspective TEXT NOT NULL CHECK(perspective IN ('student','teacher','staff','accessibility','admin')),
    content TEXT NOT NULL CHECK(length(content) BETWEEN 1 AND 1500),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','reviewed','rejected')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS observation_batch (
    id TEXT PRIMARY KEY,
    row_count INTEGER NOT NULL CHECK(row_count > 0),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS observation (
    id INTEGER PRIMARY KEY,
    batch_id TEXT NOT NULL REFERENCES observation_batch(id),
    observed_at TEXT NOT NULL,
    facility_id TEXT NOT NULL CHECK(facility_id IN ('C1','C2')),
    metric TEXT NOT NULL CHECK(metric IN ('wait_minutes','arrivals_5min')),
    value REAL NOT NULL CHECK(value >= 0),
    unit TEXT NOT NULL CHECK(unit IN ('min','persons')),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 200),
    split TEXT NOT NULL CHECK(split IN ('calibration','validation')),
    UNIQUE(observed_at, facility_id, metric, source),
    CHECK((metric='wait_minutes' AND unit='min') OR (metric='arrivals_5min' AND unit='persons'))
);
CREATE INDEX IF NOT EXISTS ix_observation_split ON observation(split, observed_at, facility_id);
-- Frozen experiments: editing a saved scenario creates another version.
CREATE TRIGGER IF NOT EXISTS freeze_scenario_version BEFORE UPDATE ON scenario_version
BEGIN SELECT RAISE(ABORT, 'scenario versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS freeze_model_version BEFORE UPDATE ON model_version
BEGIN SELECT RAISE(ABORT, 'model versions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS freeze_run BEFORE UPDATE ON simulation_run
BEGIN SELECT RAISE(ABORT, 'simulation runs are immutable'); END;
