"""Analytical SQL (CTEs, joins, window functions) and an index/EXPLAIN QUERY PLAN comparison."""
from __future__ import annotations

TOP_SCORERS_SQL = """
WITH player_game AS (
    SELECT f.game_date, f.game_id, f.player_id, SUM(f.points) AS points
    FROM fact_play_events f
    GROUP BY f.game_date, f.game_id, f.player_id),
ranked AS (
    SELECT pg.game_date, pg.player_id, p.player_name, t.team_name, pg.points,
           RANK() OVER (PARTITION BY pg.game_date ORDER BY pg.points DESC) AS day_rank
    FROM player_game pg
    JOIN dim_player p ON p.player_id = pg.player_id
    JOIN dim_team t ON t.team_id = p.team_id)
SELECT game_date, day_rank, player_id, player_name, team_name, points
FROM ranked
WHERE day_rank <= 3
ORDER BY game_date, day_rank, player_id
"""

TEAM_MOVING_AVERAGE_SQL = """
WITH team_games AS (
    SELECT game_id, game_date, home_team_id AS team_id FROM dim_game
    UNION ALL
    SELECT game_id, game_date, away_team_id FROM dim_game),
team_points AS (
    SELECT tg.team_id, tg.game_date, tg.game_id, COALESCE(SUM(f.points), 0) AS points
    FROM team_games tg
    LEFT JOIN fact_play_events f ON f.game_id = tg.game_id AND f.team_id = tg.team_id
    GROUP BY tg.team_id, tg.game_date, tg.game_id)
SELECT team_id, game_date, game_id, points,
       ROUND(AVG(points) OVER (PARTITION BY team_id ORDER BY game_date, game_id
                               ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 3) AS moving_avg_3
FROM team_points
ORDER BY team_id, game_date, game_id
"""

VIEWING_BY_DEVICE_SQL = """
WITH device_day AS (
    SELECT game_date, device, COUNT(*) AS sessions, SUM(watch_seconds) AS watch_seconds
    FROM fact_viewing
    GROUP BY game_date, device)
SELECT game_date, device, sessions,
       ROUND(watch_seconds / 3600.0, 3) AS watch_hours,
       ROUND(1.0 * sessions / SUM(sessions) OVER (PARTITION BY game_date), 4) AS session_share
FROM device_day
ORDER BY game_date, device
"""

GAME_ENGAGEMENT_SQL = """
WITH team_pts AS (
    SELECT game_id, team_id, SUM(points) AS points FROM fact_play_events GROUP BY game_id, team_id),
game_viewing AS (
    SELECT game_id, COUNT(*) AS sessions, SUM(watch_seconds) AS watch_seconds FROM fact_viewing GROUP BY game_id)
SELECT g.game_id, g.game_date, g.home_team_id, g.away_team_id,
       COALESCE(hp.points, 0) AS home_points, COALESCE(ap.points, 0) AS away_points,
       ABS(COALESCE(hp.points, 0) - COALESCE(ap.points, 0)) AS margin,
       COALESCE(v.sessions, 0) AS sessions,
       ROUND(COALESCE(v.watch_seconds, 0) / 3600.0, 3) AS watch_hours
FROM dim_game g
LEFT JOIN team_pts hp ON hp.game_id = g.game_id AND hp.team_id = g.home_team_id
LEFT JOIN team_pts ap ON ap.game_id = g.game_id AND ap.team_id = g.away_team_id
LEFT JOIN game_viewing v ON v.game_id = g.game_id
ORDER BY g.game_date, g.game_id
"""

VIEWING_DAY_OVER_DAY_SQL = """
WITH daily AS (
    SELECT game_date, COUNT(*) AS sessions, SUM(watch_seconds) AS watch_seconds
    FROM fact_viewing
    GROUP BY game_date)
SELECT game_date, sessions,
       LAG(sessions) OVER (ORDER BY game_date) AS previous_sessions,
       sessions - LAG(sessions) OVER (ORDER BY game_date) AS session_change,
       ROUND((watch_seconds - LAG(watch_seconds) OVER (ORDER BY game_date)) / 3600.0, 3) AS watch_hours_change
FROM daily
ORDER BY game_date
"""

LONGEST_SESSION_PER_GAME_SQL = """
WITH ranked AS (
    SELECT v.game_id, v.session_id, v.device, v.watch_seconds,
           ROW_NUMBER() OVER (PARTITION BY v.game_id ORDER BY v.watch_seconds DESC, v.session_id) AS row_num
    FROM fact_viewing v)
SELECT r.game_id, g.game_date, r.session_id, r.device, r.watch_seconds
FROM ranked r
JOIN dim_game g ON g.game_id = r.game_id
WHERE r.row_num = 1
ORDER BY g.game_date, r.game_id
"""

QUERIES = {'top_scorers': TOP_SCORERS_SQL, 'team_points_moving_average': TEAM_MOVING_AVERAGE_SQL,
           'viewing_by_device': VIEWING_BY_DEVICE_SQL, 'game_engagement': GAME_ENGAGEMENT_SQL,
           'viewing_day_over_day': VIEWING_DAY_OVER_DAY_SQL,
           'longest_session_per_game': LONGEST_SESSION_PER_GAME_SQL}

PLAN_QUERY = ('SELECT player_id, SUM(points) AS points FROM fact_play_events '
              'WHERE game_date = ? GROUP BY player_id')
INDEX_NAME = 'idx_play_date_player'
INDEX_DDL = f'CREATE INDEX IF NOT EXISTS {INDEX_NAME} ON fact_play_events (game_date, player_id, points)'


def run_query(conn, sql, params=()):
    cursor = conn.execute(sql, params)
    return {'columns': [d[0] for d in cursor.description], 'rows': [list(r) for r in cursor.fetchall()]}


def run_analytics(conn):
    return {name: run_query(conn, sql) for name, sql in QUERIES.items()}


def explain(conn, sql, params=()):
    """Return the ``detail`` column of EXPLAIN QUERY PLAN rows.

    Python's sqlite3 module caches prepared statements by SQL text, and an EXPLAIN QUERY
    PLAN program does not re-check the schema cookie when it is stepped. After a DROP INDEX
    on the same connection the cached statement would therefore report a stale plan. The
    current ``PRAGMA schema_version`` is embedded in the statement text so that every schema
    change produces a new cache key and a freshly prepared plan.
    """
    version = conn.execute('PRAGMA schema_version').fetchone()[0]
    statement = f'EXPLAIN QUERY PLAN /* schema_version={int(version)} */ ' + sql
    return [row[3] for row in conn.execute(statement, params).fetchall()]


def compare_index_plans(conn, partition_date):
    """Plan for a partition-filtered aggregate without, then with, a covering index.

    The index is dropped first so the comparison is reproducible on reruns. Only the
    plan shape is compared; on this small synthetic table no timing claim is made.
    """
    with conn:
        conn.execute(f'DROP INDEX IF EXISTS {INDEX_NAME}')
    before = explain(conn, PLAN_QUERY, (partition_date,))
    with conn:
        conn.execute(INDEX_DDL)
    after = explain(conn, PLAN_QUERY, (partition_date,))
    return {'query': PLAN_QUERY, 'partition_date': partition_date, 'index_ddl': INDEX_DDL,
            'before': before, 'after': after,
            'full_scan_before': any(d.startswith('SCAN') and 'fact_play_events' in d for d in before),
            'uses_index_after': any(INDEX_NAME in d for d in after)}
