"""Daily SQL data-quality checks for one date partition, and deliberate defects.

The checks issue only SELECT statements. Freshness is measured against an explicit
reference time (``as_of``), per registered source, so one silent source is visible even
when the other keeps delivering.
"""
from __future__ import annotations
import re, statistics
from datetime import date, datetime, timezone
from ..sports_etl.quality import _result, default_as_of

DUPLICATE_SQL = """
SELECT COUNT(*) FROM (
    SELECT 1 FROM fact_event WHERE date_key = :d
    GROUP BY actor_key, ts, kind, source_ip, resource
    HAVING COUNT(*) > 1)
"""
ORPHAN_SQL = """
SELECT COUNT(*) FROM fact_event f
LEFT JOIN dim_actor a ON a.actor_key = f.actor_key
LEFT JOIN dim_source s ON s.source_key = f.source_key
LEFT JOIN dim_date d ON d.date_key = f.date_key
WHERE f.date_key = :d AND (a.actor_key IS NULL OR s.source_key IS NULL OR d.date_key IS NULL)
"""
MISSING_SQL = """
SELECT (SELECT COUNT(*) FROM etl_rejected WHERE event_date = :d AND reason = 'missing_value'),
       (SELECT COUNT(*) FROM fact_event WHERE date_key = :d)
"""
VOLUME_SQL = """
WITH daily AS (
    SELECT date_key, COUNT(*) AS n FROM fact_event WHERE date_key <= :d GROUP BY date_key)
SELECT date_key, n FROM daily ORDER BY date_key DESC LIMIT 8
"""
FRESHNESS_SQL = """
SELECT s.source_name, MAX(f.ts) FROM dim_source s
LEFT JOIN fact_event f ON f.source_key = s.source_key AND f.date_key = :d AND f.ts <= :as_of
GROUP BY s.source_key, s.source_name
ORDER BY s.source_name
"""

THRESHOLDS = {'duplicate_natural_key': 0, 'referential_integrity': 0, 'missing_value_rate': 0.10,
              'volume_anomaly': (0.5, 1.5), 'freshness_lag_hours': 12.0}
CHECK_NAMES = tuple(THRESHOLDS)


def epoch(as_of):
    return int(datetime.strptime(as_of, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp())


def run_checks(conn, partition_date, as_of=None):
    if not isinstance(partition_date, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', partition_date):
        raise ValueError('partition_date must be YYYY-MM-DD')
    date.fromisoformat(partition_date)
    as_of = as_of or default_as_of(partition_date)
    reference = epoch(as_of)
    params = {'d': partition_date, 'as_of': reference}
    out = []

    duplicates = conn.execute(DUPLICATE_SQL, params).fetchone()[0]
    out.append(_result('duplicate_natural_key', partition_date, duplicates, '== 0', duplicates == 0,
                       f'{duplicates} natural keys appear under more than one event id'))

    orphans = conn.execute(ORPHAN_SQL, params).fetchone()[0]
    out.append(_result('referential_integrity', partition_date, orphans, '== 0', orphans == 0,
                       f'{orphans} fact rows reference a missing dimension row'))

    missing, loaded = conn.execute(MISSING_SQL, params).fetchone()
    limit = THRESHOLDS['missing_value_rate']
    rate = missing / (missing + loaded) if missing + loaded else None
    out.append(_result('missing_value_rate', partition_date, rate, f'<= {limit}', rate is not None and rate <= limit,
                       f'{missing} records rejected for a missing value, {loaded} loaded'))

    counts = conn.execute(VOLUME_SQL, params).fetchall()
    current = counts[0][1] if counts and counts[0][0] == partition_date else 0
    history = [n for day, n in counts if day != partition_date][:7]
    low, high = THRESHOLDS['volume_anomaly']
    bounds = f'[{low}, {high}] x trailing median'
    if current == 0:
        out.append(_result('volume_anomaly', partition_date, 0, bounds, False, 'partition has no events'))
    elif not history:
        out.append(_result('volume_anomaly', partition_date, None, bounds, True,
                           f'{current} events; no earlier partition to compare', skipped=True))
    else:
        baseline = statistics.median(history)
        ratio = current / baseline
        out.append(_result('volume_anomaly', partition_date, ratio, bounds, low <= ratio <= high,
                           f'{current} events vs median {baseline}'))

    newest = conn.execute(FRESHNESS_SQL, params).fetchall()
    silent = [name for name, ts in newest if ts is None]
    limit = THRESHOLDS['freshness_lag_hours']
    lag = None if silent or not newest else max((reference - ts) / 3600 for _, ts in newest)
    detail = f'no events visible at {as_of} from: {", ".join(silent)}' if silent else f'stalest source, as_of {as_of}'
    out.append(_result('freshness_lag_hours', partition_date, lag, f'<= {limit}', lag is not None and lag <= limit,
                       detail))
    return out


# ------------------------------------------------------------- deliberate defects

DEFECTS = {'duplicate_event': 'duplicate_natural_key', 'orphan_actor': 'referential_integrity',
           'missing_values': 'missing_value_rate', 'volume_drop': 'volume_anomaly',
           'silent_source': 'freshness_lag_hours'}


def inject_defect(conn, defect, partition_date):
    """Corrupt one partition; return the name of the check that is expected to fail."""
    if defect not in DEFECTS:
        raise ValueError(f'unknown defect {defect}; choose from {sorted(DEFECTS)}')
    row = conn.execute('SELECT event_id, actor_key, source_key, date_key, ts, kind, country, source_ip, resource '
                       'FROM fact_event WHERE date_key = ? ORDER BY event_id LIMIT 1', (partition_date,)).fetchone()
    if row is None:
        raise ValueError('partition has no events to corrupt')
    insert = 'INSERT INTO fact_event VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)'
    if defect == 'duplicate_event':
        with conn:
            conn.execute(insert, (row[0] + '-redelivered',) + tuple(row[1:]))
    elif defect == 'orphan_actor':
        conn.commit()
        conn.execute('PRAGMA foreign_keys = OFF')
        try:
            with conn:
                conn.execute(insert, (row[0] + '-orphan', 999999) + tuple(row[2:]))
        finally:
            conn.execute('PRAGMA foreign_keys = ON')
    elif defect == 'missing_values':
        with conn:
            conn.executemany("INSERT INTO etl_rejected VALUES ('gateway_csv', ?, 'missing_value', 0, ?)",
                             [(f'injected-{i}', partition_date) for i in range(12)])
    elif defect == 'volume_drop':
        ids = [r[0] for r in conn.execute('SELECT event_id FROM fact_event WHERE date_key = ? ORDER BY ts, event_id',
                                          (partition_date,))]
        with conn:  # the newest 30% stay, so freshness is unaffected
            conn.executemany('DELETE FROM fact_event WHERE event_id = ?', [(i,) for i in ids[:len(ids) * 7 // 10]])
    else:  # silent_source: compress one source's events into the first quarter of the day
        with conn:
            conn.execute("UPDATE fact_event SET ts = :start + (ts - :start) / 4 WHERE date_key = :d AND source_key = "
                         "(SELECT source_key FROM dim_source WHERE source_name = 'gateway_csv')",
                         {'start': epoch(partition_date + 'T00:00:00Z'), 'd': partition_date})
    return DEFECTS[defect]
