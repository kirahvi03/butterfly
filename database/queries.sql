-- Current knowledge graph: follow mechanisms, retain the path and avoid cycles.
WITH RECURSIVE impact(node, depth, path) AS (
    SELECT '下课时间', 0, '|下课时间|'
    UNION ALL
    SELECT r.target_id, i.depth + 1, i.path || r.target_id || '|'
    FROM impact i JOIN causal_relation r ON r.source_id = i.node
    WHERE i.depth < 8 AND instr(i.path, '|' || r.target_id || '|') = 0
)
SELECT node, depth, path FROM impact ORDER BY depth, node;

-- No relation is presented without its methodology and assumptions.
SELECT r.id, r.source_id, r.target_id, r.status,
       group_concat(e.id || ': ' || e.title, '; ') AS evidence,
       (SELECT count(*) FROM objection o WHERE o.relation_id=r.id) AS objections
FROM causal_relation r
JOIN relation_evidence re ON re.relation_id=r.id
JOIN evidence e ON e.id=re.evidence_id
GROUP BY r.id;

-- Paired outcome comparison for all historical scenario versions.
SELECT s.name, v.version_number, r.created_at, m.metric,
       m.baseline, m.scenario, m.delta, m.p05, m.p95
FROM metric_result m
JOIN simulation_run r ON r.id=m.run_id
JOIN scenario_version v ON v.id=r.scenario_version_id
JOIN scenario s ON s.id=v.scenario_id
WHERE m.metric='mean_wait'
ORDER BY r.created_at DESC;

-- Observational coverage must be tracked before calibration begins.
SELECT split, facility_id, metric, count(*) AS samples,
       count(DISTINCT substr(observed_at,1,10)) AS days
FROM observation GROUP BY split, facility_id, metric;
