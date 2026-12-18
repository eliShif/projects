"""Screening, star-schema DDL and idempotent loading of log events.

``telemetry.normalize`` rejects a whole batch on a conflicting duplicate. A warehouse
load has to continue, so ``screen`` wraps it: invalid records and every version of a
conflicting id are recorded with a reason, and only the remainder is normalized.

Loading rules:

* one fact row per event id; re-delivery of the same content changes nothing;
* late and out-of-order events join the partition of their own timestamp;
* a later batch that changes a stored event is rejected and the stored row is kept;
* an event delivered by two sources is attributed to the first delivery (within one
  batch, the first source name in sorted order).
"""
from __future__ import annotations
import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from ..common import sha256_json
from ..telemetry import KINDS, normalize, validate_event
from .sources import FIELDS, SOURCE_FILES

REASONS = ('malformed_record', 'missing_value', 'invalid_event', 'conflicting_duplicate')
MIN_TS = int(datetime(2000, 1, 1, tzinfo=timezone.utc).timestamp())
MAX_TS = int(datetime(2100, 1, 1, tzinfo=timezone.utc).timestamp())
_KIND_LIST = ', '.join(f"'{k}'" for k in KINDS)
_REASON_LIST = ', '.join(f"'{r}'" for r in REASONS)

DDL = f"""
CREATE TABLE IF NOT EXISTS dim_source (
    source_key    INTEGER PRIMARY KEY,
    source_name   TEXT NOT NULL UNIQUE,
    source_format TEXT NOT NULL CHECK (source_format IN ('jsonl', 'csv'))
);
CREATE TABLE IF NOT EXISTS dim_actor (
    actor_key INTEGER PRIMARY KEY,
    actor_id  TEXT NOT NULL UNIQUE CHECK (length(actor_id) BETWEEN 1 AND 200)
);
CREATE TABLE IF NOT EXISTS dim_date (
    date_key TEXT PRIMARY KEY CHECK (date_key GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    year     INTEGER NOT NULL,
    month    INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    day      INTEGER NOT NULL CHECK (day BETWEEN 1 AND 31),
    weekday  INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6)
);
CREATE TABLE IF NOT EXISTS fact_event (
    event_id   TEXT PRIMARY KEY,
    actor_key  INTEGER NOT NULL REFERENCES dim_actor(actor_key),
    source_key INTEGER NOT NULL REFERENCES dim_source(source_key),
    date_key   TEXT NOT NULL REFERENCES dim_date(date_key),
    ts         INTEGER NOT NULL CHECK (ts >= 0),
    kind       TEXT NOT NULL CHECK (kind IN ({_KIND_LIST})),
    country    TEXT NOT NULL,
    source_ip  TEXT NOT NULL,
    resource   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS etl_rejected (
    source_name   TEXT NOT NULL,
    record_sha256 TEXT NOT NULL,
    reason        TEXT NOT NULL CHECK (reason IN ({_REASON_LIST})),
    line          INTEGER NOT NULL,
    event_date    TEXT,
    PRIMARY KEY (source_name, record_sha256, reason)
);
"""


@dataclass
class Batch:
    events: list
    origin: dict
    rejected: list
    duplicates_removed: int
    read: int

    def rejection_counts(self):
        counts = {}
        for item in self.rejected:
            counts[item['reason']] = counts.get(item['reason'], 0) + 1
        return dict(sorted(counts.items()))


def event_date(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).date()


def record_problem(payload):
    """Return a rejection reason, or ``None`` for a loadable event."""
    if not isinstance(payload, dict):
        return 'malformed_record'
    if any(payload.get(name) in (None, '') for name in FIELDS):
        return 'missing_value'
    if isinstance(payload['ts'], bool):  # validate_event accepts bool as an int subclass
        return 'invalid_event'
    try:
        validate_event(payload)
    except ValueError:
        return 'invalid_event'
    return None if MIN_TS <= payload['ts'] < MAX_TS else 'invalid_event'


def _rejection(source, line, digest, reason, payload):
    ts = payload.get('ts') if isinstance(payload, dict) else None
    day = event_date(ts).isoformat() if type(ts) is int and MIN_TS <= ts < MAX_TS else None
    return {'source': source, 'line': line, 'sha256': digest, 'reason': reason, 'event_date': day}


def screen(records_by_source):
    """Validate ``{source: [(line, payload, raw_text)]}`` and de-duplicate with ``normalize``."""
    unknown = sorted(set(records_by_source) - set(SOURCE_FILES))
    if unknown:
        raise ValueError(f'unknown sources: {unknown}')
    valid, rejected, read = [], [], 0
    for source in sorted(records_by_source):
        for line, payload, raw in records_by_source[source]:
            read += 1
            digest = hashlib.sha256(raw.encode('utf-8')).hexdigest()
            reason = record_problem(payload)
            if reason:
                rejected.append(_rejection(source, line, digest, reason, payload))
            else:
                valid.append((source, line, digest, payload))
    versions = {}
    for *_, event in valid:
        seen = versions.setdefault(event['id'], [])
        if event not in seen:
            seen.append(event)
    conflicted = {key for key, found in versions.items() if len(found) > 1}
    clean, origin = [], {}
    for source, line, digest, event in valid:
        if event['id'] in conflicted:
            rejected.append(_rejection(source, line, digest, 'conflicting_duplicate', event))
        else:
            origin.setdefault(event['id'], source)
            clean.append(event)
    events = normalize(clean)
    return Batch(events, origin, rejected, len(clean) - len(events), read)


def create_schema(conn):
    conn.executescript(DDL)
    with conn:
        conn.executemany('INSERT INTO dim_source (source_name, source_format) VALUES (?, ?) '
                         'ON CONFLICT (source_name) DO NOTHING',
                         [(name, kind) for name, (_, kind) in SOURCE_FILES.items()])


def _record_rejection(conn, item):
    return conn.execute('INSERT INTO etl_rejected (source_name, record_sha256, reason, line, event_date) '
                        'VALUES (?, ?, ?, ?, ?) ON CONFLICT (source_name, record_sha256, reason) DO NOTHING',
                        (item['source'], item['sha256'], item['reason'], item['line'], item['event_date'])).rowcount


def load(conn, batch):
    """Load one screened batch in a single transaction."""
    stats = {'inserted': 0, 'unchanged': 0, 'conflicts': 0, 'rejected_recorded': 0}
    with conn:
        for event in batch.events:
            stored = conn.execute(
                'SELECT a.actor_id, f.ts, f.kind, f.country, f.source_ip, f.resource FROM fact_event f '
                'JOIN dim_actor a ON a.actor_key = f.actor_key WHERE f.event_id = ?', (event['id'],)).fetchone()
            day = event_date(event['ts'])
            source = batch.origin[event['id']]
            if stored is not None:
                incoming = tuple(event[k] for k in ('actor', 'ts', 'kind', 'country', 'source_ip', 'resource'))
                if tuple(stored) == incoming:
                    stats['unchanged'] += 1
                else:
                    stats['conflicts'] += 1
                    stats['rejected_recorded'] += _record_rejection(conn, _rejection(
                        source, 0, sha256_json(event), 'conflicting_duplicate', event))
                continue
            conn.execute('INSERT INTO dim_actor (actor_id) VALUES (?) ON CONFLICT (actor_id) DO NOTHING',
                         (event['actor'],))
            conn.execute('INSERT INTO dim_date (date_key, year, month, day, weekday) VALUES (?, ?, ?, ?, ?) '
                         'ON CONFLICT (date_key) DO NOTHING',
                         (day.isoformat(), day.year, day.month, day.day, day.weekday()))
            conn.execute(
                'INSERT INTO fact_event (event_id, actor_key, source_key, date_key, ts, kind, country, source_ip, '
                'resource) VALUES (?, (SELECT actor_key FROM dim_actor WHERE actor_id = ?), '
                '(SELECT source_key FROM dim_source WHERE source_name = ?), ?, ?, ?, ?, ?, ?)',
                (event['id'], event['actor'], source, day.isoformat(), event['ts'], event['kind'], event['country'],
                 event['source_ip'], event['resource']))
            stats['inserted'] += 1
        for item in batch.rejected:
            stats['rejected_recorded'] += _record_rejection(conn, item)
    return stats
