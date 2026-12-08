"""Daily data-quality checks, each expressed as an SQL query over one date partition.

Every check returns ``{'check', 'partition_date', 'metric', 'threshold', 'status', 'detail'}``.
``status`` is ``pass``, ``fail`` or ``skipped`` (only when a baseline does not exist yet).
Only SELECT statements are issued, so the checks also run on a read-only connection.
"""
from __future__ import annotations
import re, statistics
from datetime import date, datetime, timedelta, timezone

NULL_RATE_SQL = """
SELECT COUNT(*) AS total, COALESCE(SUM(viewer_region IS NULL), 0) AS nulls
FROM fact_viewing WHERE game_date = :d
"""
DUPLICATE_KEY_SQL = """
SELECT COUNT(*) FROM (
    SELECT 1 FROM fact_play_events WHERE game_date = :d
    GROUP BY game_id, period, clock_seconds, player_id, event_type
    HAVING COUNT(*) > 1)
"""
REFERENTIAL_SQL = """
SELECT
  (SELECT COUNT(*) FROM fact_play_events f LEFT JOIN dim_player p ON p.player_id = f.player_id
     WHERE f.game_date = :d AND p.player_id IS NULL)
+ (SELECT COUNT(*) FROM fact_play_events f LEFT JOIN dim_game g ON g.game_id = f.game_id
     WHERE f.game_date = :d AND g.game_id IS NULL)
+ (SELECT COUNT(*) FROM fact_player_box b LEFT JOIN dim_player p ON p.player_id = b.player_id
     WHERE b.game_date = :d AND p.player_id IS NULL)
+ (SELECT COUNT(*) FROM fact_viewing v LEFT JOIN dim_game g ON g.game_id = v.game_id
     WHERE v.game_date = :d AND g.game_id IS NULL)
"""
FRESHNESS_SQL = """
WITH visible AS (
    SELECT ingested_at FROM fact_play_events WHERE game_date = :d AND ingested_at <= :as_of
    UNION ALL
    SELECT ingested_at FROM fact_viewing WHERE game_date = :d AND ingested_at <= :as_of)
SELECT (julianday(:as_of) - julianday(MAX(ingested_at))) * 24.0 FROM visible
"""
ROW_COUNT_SQL = """
SELECT game_date, COUNT(*) AS n FROM fact_play_events
WHERE game_date <= :d GROUP BY game_date ORDER BY game_date DESC LIMIT 8
"""
RECONCILIATION_SQL = """
WITH play AS (
    SELECT game_id, player_id, SUM(points) AS points,
           SUM(event_type = 'rebound') AS rebounds, SUM(event_type = 'assist') AS assists
    FROM fact_play_events WHERE game_date = :d GROUP BY game_id, player_id),
box AS (
    SELECT game_id, player_id, points, rebounds, assists FROM fact_player_box WHERE game_date = :d)
SELECT
  (SELECT COUNT(*) FROM box LEFT JOIN play ON play.game_id = box.game_id AND play.player_id = box.player_id
     WHERE COALESCE(play.points, 0) <> box.points OR COALESCE(play.rebounds, 0) <> box.rebounds
        OR COALESCE(play.assists, 0) <> box.assists)
+ (SELECT COUNT(*) FROM play LEFT JOIN box ON box.game_id = play.game_id AND box.player_id = play.player_id
     WHERE box.player_id IS NULL)
"""
LATE_RATE_SQL = """
WITH arrivals AS (
    SELECT game_date, ingested_at FROM fact_play_events WHERE game_date = :d
    UNION ALL
    SELECT game_date, ingested_at FROM fact_viewing WHERE game_date = :d)
SELECT COUNT(*), COALESCE(SUM(substr(ingested_at, 1, 10) > game_date), 0) FROM arrivals
"""

THRESHOLDS = {'null_rate_viewer_region': 0.10, 'duplicate_play_natural_key': 0, 'referential_integrity': 0,
              'freshness_lag_hours': 12.0, 'row_count_anomaly': (0.5, 1.5), 'box_score_reconciliation': 0,
              'late_arrival_rate': 0.10}
CHECK_NAMES = tuple(THRESHOLDS)
_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def default_as_of(partition_date):
    """The daily check runs at 06:00 UTC on the day after the partition."""
    day = date.fromisoformat(partition_date) + timedelta(days=1)
    return f'{day.isoformat()}T06:00:00Z'


def _result(name, day, metric, threshold, ok, detail, skipped=False):
    return {'check': name, 'partition_date': day, 'metric': None if metric is None else round(float(metric), 6),
            'threshold': threshold, 'status': 'skipped' if skipped else ('pass' if ok else 'fail'), 'detail': detail}


def run_quality_checks(conn, partition_date, as_of=None):
    if not isinstance(partition_date, str) or not _DATE.match(partition_date):
        raise ValueError('partition_date must be YYYY-MM-DD')
    date.fromisoformat(partition_date)
    as_of = as_of or default_as_of(partition_date)
    datetime.strptime(as_of, '%Y-%m-%dT%H:%M:%SZ')
    p = {'d': partition_date}
    out = []

    total, nulls = conn.execute(NULL_RATE_SQL, p).fetchone()
    limit = THRESHOLDS['null_rate_viewer_region']
    rate = nulls / total if total else None
    out.append(_result('null_rate_viewer_region', partition_date, rate, f'<= {limit}', rate is not None and rate <= limit,
                       f'{nulls} of {total} viewing rows have no region' if total else 'no viewing rows'))

    dupes = conn.execute(DUPLICATE_KEY_SQL, p).fetchone()[0]
    out.append(_result('duplicate_play_natural_key', partition_date, dupes, '== 0', dupes == 0,
                       f'{dupes} natural keys appear more than once'))

    orphans = conn.execute(REFERENTIAL_SQL, p).fetchone()[0]
    out.append(_result('referential_integrity', partition_date, orphans, '== 0', orphans == 0,
                       f'{orphans} fact rows reference a missing dimension row'))

    lag = conn.execute(FRESHNESS_SQL, {**p, 'as_of': as_of}).fetchone()[0]
    limit = THRESHOLDS['freshness_lag_hours']
    out.append(_result('freshness_lag_hours', partition_date, lag, f'<= {limit}', lag is not None and lag <= limit,
                       f'as_of {as_of}' if lag is not None else f'no rows visible at {as_of}'))

    counts = conn.execute(ROW_COUNT_SQL, p).fetchall()
    current = counts[0][1] if counts and counts[0][0] == partition_date else 0
    history = [n for d, n in counts if d != partition_date][:7]
    low, high = THRESHOLDS['row_count_anomaly']
    if current == 0:
        out.append(_result('row_count_anomaly', partition_date, 0, f'[{low}, {high}] x trailing median', False,
                           'partition has no play events'))
    elif not history:
        out.append(_result('row_count_anomaly', partition_date, None, f'[{low}, {high}] x trailing median', True,
                           f'{current} rows; no earlier partitions to compare', skipped=True))
    else:
        baseline = statistics.median(history)
        ratio = current / baseline
        out.append(_result('row_count_anomaly', partition_date, ratio, f'[{low}, {high}] x trailing median',
                           low <= ratio <= high, f'{current} rows vs median {baseline} of {len(history)} partitions'))

    mismatches = conn.execute(RECONCILIATION_SQL, p).fetchone()[0]
    out.append(_result('box_score_reconciliation', partition_date, mismatches, '== 0', mismatches == 0,
                       f'{mismatches} player-games differ between box scores and play-by-play'))

    total, late = conn.execute(LATE_RATE_SQL, p).fetchone()
    limit = THRESHOLDS['late_arrival_rate']
    rate = late / total if total else None
    out.append(_result('late_arrival_rate', partition_date, rate, f'<= {limit}', rate is not None and rate <= limit,
                       f'{late} of {total} rows arrived after the game date' if total else 'no rows'))
    return out


def persist_results(conn, run_id, results, checked_at=None):
    checked_at = checked_at or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    with conn:
        conn.executemany(
            'INSERT INTO dq_results (run_id, partition_date, check_name, metric, threshold, status, detail, checked_at) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (run_id, partition_date, check_name) DO UPDATE SET '
            'metric = excluded.metric, threshold = excluded.threshold, status = excluded.status, '
            'detail = excluded.detail, checked_at = excluded.checked_at',
            [(run_id, r['partition_date'], r['check'], r['metric'], r['threshold'], r['status'], r['detail'], checked_at)
             for r in results])


def failures(results):
    return [r for r in results if r['status'] == 'fail']
