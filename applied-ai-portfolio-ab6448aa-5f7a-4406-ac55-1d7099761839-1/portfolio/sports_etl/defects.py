"""Deliberate post-load corruption used to show that declared quality checks fail.

Each defect returns the set of checks that are expected to fail for the target partition,
so tests compare the observed failures with an explicit expectation instead of only
asserting that "something failed". The defects target six of the seven checks in
``quality.CHECK_NAMES``; no defect here targets ``late_arrival_rate``.
"""
from __future__ import annotations
from datetime import date, timedelta

DEFECTS = {
    'null_region': {'null_rate_viewer_region'},
    'duplicate_play': {'duplicate_play_natural_key'},
    'orphan_player': {'referential_integrity', 'box_score_reconciliation'},
    'row_drop': {'row_count_anomaly', 'box_score_reconciliation'},
    'box_mismatch': {'box_score_reconciliation'},
    'stale': {'freshness_lag_hours'},
}


def inject(conn, defect, partition_date):
    """Apply ``defect`` to ``partition_date``; return ``{'defect', 'expected_failures', 'as_of'}``."""
    if defect not in DEFECTS:
        raise ValueError(f'unknown defect {defect}; choose from {sorted(DEFECTS)}')
    as_of = None
    if defect == 'null_region':
        ids = [r[0] for r in conn.execute('SELECT session_id FROM fact_viewing WHERE game_date = ? ORDER BY session_id',
                                          (partition_date,))]
        with conn:
            conn.executemany('UPDATE fact_viewing SET viewer_region = NULL WHERE session_id = ?',
                             [(i,) for i in ids[:max(1, len(ids) * 3 // 10)]])
    elif defect == 'duplicate_play':
        # Same natural key, new event_id: a re-delivery that bypassed id-based de-duplication.
        row = conn.execute("SELECT * FROM fact_play_events WHERE game_date = ? AND event_type IN ('foul', 'turnover', "
                           "'shot_missed', 'free_throw_missed') ORDER BY event_id LIMIT 1", (partition_date,)).fetchone()
        if row is None:
            raise ValueError('partition has no zero-point play to duplicate')
        with conn:
            conn.execute('INSERT INTO fact_play_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', (row[0] + '-redelivered',) + row[1:])
    elif defect == 'orphan_player':
        row = conn.execute("SELECT * FROM fact_play_events WHERE game_date = ? AND event_type = 'foul' ORDER BY event_id "
                           "LIMIT 1", (partition_date,)).fetchone()
        if row is None:
            raise ValueError('partition has no foul event to copy')
        conn.commit()
        conn.execute('PRAGMA foreign_keys = OFF')
        try:
            with conn:
                conn.execute('INSERT INTO fact_play_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                             (row[0] + '-orphan',) + row[1:6] + ('GHOST-P1',) + row[7:])
        finally:
            conn.execute('PRAGMA foreign_keys = ON')
    elif defect == 'row_drop':
        ids = [r[0] for r in conn.execute('SELECT event_id FROM fact_play_events WHERE game_date = ? ORDER BY event_id',
                                          (partition_date,))]
        with conn:
            conn.executemany('DELETE FROM fact_play_events WHERE event_id = ?', [(i,) for i in ids[:len(ids) * 6 // 10]])
    elif defect == 'box_mismatch':
        with conn:
            conn.execute('UPDATE fact_player_box SET points = points + 5 WHERE rowid = (SELECT rowid FROM fact_player_box '
                         'WHERE game_date = ? ORDER BY game_id, player_id LIMIT 1)', (partition_date,))
    elif defect == 'stale':
        # No data change: the check runs three days late, so the newest visible row is old.
        as_of = f'{(date.fromisoformat(partition_date) + timedelta(days=4)).isoformat()}T06:00:00Z'
    return {'defect': defect, 'partition_date': partition_date, 'expected_failures': sorted(DEFECTS[defect]), 'as_of': as_of}
