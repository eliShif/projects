"""Named metric queries (joins, CTEs, window functions) and a query-plan comparison."""
from __future__ import annotations
from ..sports_etl.analytics import explain, run_query

METRICS = {
    'daily_events_by_source': """
WITH daily AS (
    SELECT f.date_key, s.source_name, COUNT(*) AS events
    FROM fact_event f JOIN dim_source s ON s.source_key = f.source_key
    GROUP BY f.date_key, s.source_name)
SELECT date_key, source_name, events,
       ROUND(1.0 * events / SUM(events) OVER (PARTITION BY date_key), 4) AS share,
       events - LAG(events) OVER (PARTITION BY source_name ORDER BY date_key) AS change
FROM daily
ORDER BY date_key, source_name
""",
    'daily_login_failure_rate': """
WITH daily AS (
    SELECT d.date_key, d.weekday,
           SUM(f.kind = 'login_failure') AS failures,
           SUM(f.kind IN ('login_failure', 'login_success')) AS attempts
    FROM fact_event f JOIN dim_date d ON d.date_key = f.date_key
    GROUP BY d.date_key, d.weekday)
SELECT date_key, weekday, failures, attempts,
       ROUND(1.0 * failures / NULLIF(attempts, 0), 4) AS failure_rate,
       ROUND(AVG(1.0 * failures / NULLIF(attempts, 0))
             OVER (ORDER BY date_key ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 4) AS moving_avg_3
FROM daily
ORDER BY date_key
""",
    'top_actors_by_day': """
WITH per_actor AS (
    SELECT f.date_key, a.actor_id, COUNT(*) AS events
    FROM fact_event f JOIN dim_actor a ON a.actor_key = f.actor_key
    GROUP BY f.date_key, a.actor_id),
ranked AS (
    SELECT date_key, actor_id, events,
           ROW_NUMBER() OVER (PARTITION BY date_key ORDER BY events DESC, actor_id) AS day_position
    FROM per_actor)
SELECT date_key, day_position, actor_id, events
FROM ranked
WHERE day_position <= 3
ORDER BY date_key, day_position
""",
}

PLAN_QUERY = 'SELECT kind, COUNT(*) AS events FROM fact_event WHERE date_key = ? GROUP BY kind'
INDEX_NAME = 'idx_fact_event_date_kind'


def run_metric(conn, name):
    if name not in METRICS:
        raise ValueError(f'unknown metric {name}')
    return run_query(conn, METRICS[name])


def compare_index_plans(conn, partition_date):
    """EXPLAIN QUERY PLAN without, then with, a covering index. Plan shape only, no timing."""
    with conn:
        conn.execute(f'DROP INDEX IF EXISTS {INDEX_NAME}')
    before = explain(conn, PLAN_QUERY, (partition_date,))
    with conn:
        conn.execute(f'CREATE INDEX {INDEX_NAME} ON fact_event (date_key, kind)')
    after = explain(conn, PLAN_QUERY, (partition_date,))
    return {'query': PLAN_QUERY, 'before': before, 'after': after}
