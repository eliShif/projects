"""SQLite star schema (DDL) and idempotent, partition-scoped UPSERT loading."""
from __future__ import annotations
import hashlib, json, sqlite3
from pathlib import Path

DDL = """
CREATE TABLE IF NOT EXISTS dim_team (
    team_id   TEXT PRIMARY KEY CHECK (length(team_id) BETWEEN 1 AND 16),
    team_name TEXT NOT NULL,
    city      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dim_player (
    player_id   TEXT PRIMARY KEY,
    team_id     TEXT NOT NULL REFERENCES dim_team(team_id),
    player_name TEXT NOT NULL,
    position    TEXT NOT NULL CHECK (position IN ('G', 'F', 'C'))
);
CREATE TABLE IF NOT EXISTS dim_game (
    game_id      TEXT PRIMARY KEY,
    game_date    TEXT NOT NULL CHECK (game_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    home_team_id TEXT NOT NULL REFERENCES dim_team(team_id),
    away_team_id TEXT NOT NULL REFERENCES dim_team(team_id),
    tipoff       TEXT NOT NULL,
    CHECK (home_team_id <> away_team_id)
);
CREATE TABLE IF NOT EXISTS fact_play_events (
    event_id      TEXT PRIMARY KEY,
    game_id       TEXT NOT NULL REFERENCES dim_game(game_id),
    game_date     TEXT NOT NULL,
    period        INTEGER NOT NULL CHECK (period BETWEEN 1 AND 4),
    clock_seconds INTEGER NOT NULL CHECK (clock_seconds BETWEEN 0 AND 720),
    team_id       TEXT NOT NULL REFERENCES dim_team(team_id),
    player_id     TEXT NOT NULL REFERENCES dim_player(player_id),
    event_type    TEXT NOT NULL CHECK (event_type IN ('shot_made', 'shot_missed', 'free_throw_made',
                      'free_throw_missed', 'rebound', 'assist', 'turnover', 'foul')),
    points        INTEGER NOT NULL CHECK (points BETWEEN 0 AND 3),
    ingested_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fact_player_box (
    game_id   TEXT NOT NULL REFERENCES dim_game(game_id),
    player_id TEXT NOT NULL REFERENCES dim_player(player_id),
    team_id   TEXT NOT NULL REFERENCES dim_team(team_id),
    game_date TEXT NOT NULL,
    minutes   REAL NOT NULL CHECK (minutes BETWEEN 0 AND 48),
    points    INTEGER NOT NULL CHECK (points >= 0),
    rebounds  INTEGER NOT NULL CHECK (rebounds >= 0),
    assists   INTEGER NOT NULL CHECK (assists >= 0),
    PRIMARY KEY (game_id, player_id)
);
CREATE TABLE IF NOT EXISTS fact_viewing (
    session_id    TEXT PRIMARY KEY,
    game_id       TEXT NOT NULL REFERENCES dim_game(game_id),
    game_date     TEXT NOT NULL,
    viewer_region TEXT CHECK (viewer_region IS NULL OR viewer_region IN ('IL', 'US', 'DE', 'GB')),
    device        TEXT NOT NULL CHECK (device IN ('tv', 'mobile', 'web')),
    watch_seconds INTEGER NOT NULL CHECK (watch_seconds BETWEEN 0 AND 14400),
    ingested_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS etl_partitions (
    table_name     TEXT NOT NULL,
    partition_date TEXT NOT NULL,
    row_count      INTEGER NOT NULL CHECK (row_count >= 0),
    content_sha256 TEXT NOT NULL,
    loaded_at      TEXT NOT NULL,
    PRIMARY KEY (table_name, partition_date)
);
CREATE TABLE IF NOT EXISTS etl_rejections (
    run_id TEXT NOT NULL,
    source TEXT NOT NULL,
    reason TEXT NOT NULL,
    count  INTEGER NOT NULL CHECK (count > 0),
    PRIMARY KEY (run_id, source, reason)
);
CREATE TABLE IF NOT EXISTS dq_results (
    run_id         TEXT NOT NULL,
    partition_date TEXT NOT NULL,
    check_name     TEXT NOT NULL,
    metric         REAL,
    threshold      TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('pass', 'fail', 'skipped')),
    detail         TEXT NOT NULL,
    checked_at     TEXT NOT NULL,
    PRIMARY KEY (run_id, partition_date, check_name)
);
"""

DIM_SPECS = {
    'dim_team': (('team_id',), ('team_id', 'team_name', 'city')),
    'dim_player': (('player_id',), ('player_id', 'team_id', 'player_name', 'position')),
    'dim_game': (('game_id',), ('game_id', 'game_date', 'home_team_id', 'away_team_id', 'tipoff')),
}
FACT_SPECS = {
    'fact_play_events': (('event_id',), ('event_id', 'game_id', 'game_date', 'period', 'clock_seconds', 'team_id',
                                         'player_id', 'event_type', 'points', 'ingested_at')),
    'fact_player_box': (('game_id', 'player_id'), ('game_id', 'player_id', 'team_id', 'game_date', 'minutes', 'points',
                                                   'rebounds', 'assists')),
    'fact_viewing': (('session_id',), ('session_id', 'game_id', 'game_date', 'viewer_region', 'device',
                                       'watch_seconds', 'ingested_at')),
}
SOURCE_TABLE = {'play_by_play': 'fact_play_events', 'player_box': 'fact_player_box', 'viewing': 'fact_viewing'}

# Human-readable schema exposed to the agent and MCP clients; a test keeps it in sync with the DDL.
SCHEMA_DOC = {table: list(spec[1]) for table, spec in {**DIM_SPECS, **FACT_SPECS}.items()}
SCHEMA_DOC.update({
    'etl_partitions': ['table_name', 'partition_date', 'row_count', 'content_sha256', 'loaded_at'],
    'etl_rejections': ['run_id', 'source', 'reason', 'count'],
    'dq_results': ['run_id', 'partition_date', 'check_name', 'metric', 'threshold', 'status', 'detail', 'checked_at'],
})


def connect(path):
    conn = sqlite3.connect(str(path))
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def create_schema(conn):
    conn.executescript(DDL)
    conn.commit()


def _upsert_sql(table, key, columns):
    assignments = ', '.join(f'{c} = excluded.{c}' for c in columns if c not in key)
    return (f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)}) "
            f"ON CONFLICT ({', '.join(key)}) DO UPDATE SET {assignments}")


def upsert_dimension(conn, table, rows):
    """Type-1 dimension upsert: new keys inserted, changed attributes overwritten."""
    if table not in DIM_SPECS:
        raise ValueError(f'unknown dimension {table}')
    key, columns = DIM_SPECS[table]
    existing = {r[:len(key)]: r for r in conn.execute(f"SELECT {', '.join(columns)} FROM {table}")}
    incoming = [tuple(r[c] for c in columns) for r in rows]
    changed = [r for r in incoming if existing.get(r[:len(key)]) != r]
    with conn:
        conn.executemany(_upsert_sql(table, key, columns), changed)
    return {'table': table, 'rows': len(incoming), 'changed': len(changed)}


def content_hash(rows):
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()


def load_partition(conn, table, partition_date, rows, loaded_at):
    """Make the partition exactly equal to ``rows`` in one transaction.

    Keys absent from the batch are deleted, new keys inserted and changed rows updated
    with ``INSERT ... ON CONFLICT DO UPDATE``. Re-running with the same batch changes
    nothing, including the partition bookkeeping row.
    """
    if table not in FACT_SPECS:
        raise ValueError(f'unknown fact table {table}')
    key, columns = FACT_SPECS[table]
    if any(r['game_date'] != partition_date for r in rows):
        raise ValueError('row outside the target partition')
    incoming = {tuple(r[k] for k in key): tuple(r[c] for c in columns) for r in rows}
    if len(incoming) != len(rows):
        raise ValueError('duplicate keys inside one partition batch')
    key_index = [columns.index(k) for k in key]
    existing = {tuple(r[i] for i in key_index): tuple(r) for r in
                conn.execute(f"SELECT {', '.join(columns)} FROM {table} WHERE game_date = ?", (partition_date,))}
    stale = [k for k in existing if k not in incoming]
    inserted = [k for k in incoming if k not in existing]
    updated = [k for k in incoming if k in existing and existing[k] != incoming[k]]
    digest = content_hash([incoming[k] for k in sorted(incoming)])
    where = ' AND '.join(f'{k} = ?' for k in key)
    with conn:
        conn.executemany(f'DELETE FROM {table} WHERE {where}', stale)
        conn.executemany(_upsert_sql(table, key, columns), [incoming[k] for k in inserted + updated])
        previous = conn.execute('SELECT content_sha256 FROM etl_partitions WHERE table_name = ? AND partition_date = ?',
                                (table, partition_date)).fetchone()
        if previous is None or previous[0] != digest:
            conn.execute('INSERT INTO etl_partitions (table_name, partition_date, row_count, content_sha256, loaded_at) '
                         'VALUES (?, ?, ?, ?, ?) ON CONFLICT (table_name, partition_date) DO UPDATE SET '
                         'row_count = excluded.row_count, content_sha256 = excluded.content_sha256, '
                         'loaded_at = excluded.loaded_at', (table, partition_date, len(incoming), digest, loaded_at))
    return {'table': table, 'partition_date': partition_date, 'rows': len(incoming), 'inserted': len(inserted),
            'updated': len(updated), 'deleted': len(stale), 'unchanged': len(incoming) - len(inserted) - len(updated)}


def load_reference(conn, ref):
    stats = [upsert_dimension(conn, 'dim_team', ref.teams.values()),
             upsert_dimension(conn, 'dim_player', ref.players.values()),
             upsert_dimension(conn, 'dim_game', ref.games.values())]
    return stats


def load_all(conn, ref, results, loaded_at):
    """Load dimensions, then every fact partition. Late events go to their game_date partition."""
    stats = {'dimensions': load_reference(conn, ref), 'partitions': []}
    dates = sorted({g['game_date'] for g in ref.games.values()})
    for source, table in SOURCE_TABLE.items():
        for day in dates:
            batch = [r for r in results[source].accepted if r['game_date'] == day]
            stats['partitions'].append(load_partition(conn, table, day, batch, loaded_at))
    return stats


def record_rejections(conn, run_id, results):
    with conn:
        for source, result in results.items():
            for reason, count in result.rejection_counts().items():
                conn.execute('INSERT INTO etl_rejections (run_id, source, reason, count) VALUES (?, ?, ?, ?) '
                             'ON CONFLICT (run_id, source, reason) DO UPDATE SET count = excluded.count',
                             (run_id, source, reason, count))


def table_snapshot(conn, table):
    """Sorted full contents, used to compare warehouse state across reloads."""
    if table not in FACT_SPECS and table not in DIM_SPECS:
        raise ValueError(f'unknown table {table}')
    return sorted(conn.execute(f'SELECT * FROM {table}').fetchall(), key=repr)


def open_existing(path):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f'warehouse not found: {path}')
    return connect(path)
