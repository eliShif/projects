"""Extract and transform: per-record schema validation with rejection reasons.

Follows the pattern of ``portfolio.telemetry.validate_event``/``normalize``: a strict
validator raises ``ValueError`` and exact duplicates are dropped. Unlike the telemetry
lab (which rejects a whole batch on a conflicting duplicate), a warehouse load must
keep going, so *every* version of a conflicting key is quarantined with a reason. That
keeps the accepted set independent of arrival order.
"""
from __future__ import annotations
import csv, json, re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

EVENT_POINTS = {'shot_made': (2, 3), 'shot_missed': (0,), 'free_throw_made': (1,), 'free_throw_missed': (0,),
                'rebound': (0,), 'assist': (0,), 'turnover': (0,), 'foul': (0,)}
DEVICES = ('tv', 'mobile', 'web')
REGIONS = ('IL', 'US', 'DE', 'GB')
REASONS = ('malformed_record', 'missing_field', 'unexpected_field', 'invalid_type', 'invalid_value',
           'unknown_reference', 'conflicting_duplicate')
BOX_COLUMNS = ('game_id', 'player_id', 'team_id', 'minutes', 'points', 'rebounds', 'assists')
_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_ID = re.compile(r'^[A-Za-z0-9_\-]{1,64}$')


class RecordError(ValueError):
    def __init__(self, reason, detail):
        if reason not in REASONS:
            raise AssertionError(f'unknown rejection reason {reason}')
        super().__init__(f'{reason}: {detail}')
        self.reason, self.detail = reason, detail


@dataclass(frozen=True)
class Reference:
    teams: dict
    players: dict
    games: dict

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or set(data) != {'teams', 'players', 'games'}:
            raise ValueError('reference must contain exactly teams, players and games')
        teams = {t['team_id']: t for t in data['teams']}
        players = {p['player_id']: p for p in data['players']}
        games = {g['game_id']: g for g in data['games']}
        if any(p['team_id'] not in teams for p in players.values()):
            raise ValueError('reference player points to an unknown team')
        if any(g['home_team_id'] not in teams or g['away_team_id'] not in teams for g in games.values()):
            raise ValueError('reference game points to an unknown team')
        return cls(teams, players, games)


@dataclass
class TransformResult:
    source: str
    read: int = 0
    accepted: list = field(default_factory=list)
    rejected: list = field(default_factory=list)
    duplicates_removed: int = 0

    def rejection_counts(self):
        counts = {}
        for r in self.rejected:
            counts[r['reason']] = counts.get(r['reason'], 0) + 1
        return dict(sorted(counts.items()))


# ---------------------------------------------------------------- extract

def read_jsonl(path):
    """Yield ``(line_number, record)``; undecodable lines yield a ``RecordError``."""
    with open(path, encoding='utf-8') as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                yield number, json.loads(line)
            except (ValueError, RecursionError):  # also oversized integers and deep nesting
                yield number, RecordError('malformed_record', 'line is not valid JSON')


def read_csv(path, columns=BOX_COLUMNS):
    """Yield ``(line_number, row)``. A wrong header is a file-level failure, not a row rejection."""
    with open(path, encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != tuple(columns):
            raise ValueError(f'unexpected CSV header in {Path(path).name}: {reader.fieldnames}')
        for row in reader:
            yield reader.line_num, row


# ---------------------------------------------------------------- field helpers

def _fields(record, required, optional=()):
    if not isinstance(record, dict):
        raise RecordError('malformed_record', 'record is not an object')
    missing = sorted(f for f in required if record.get(f) in (None, ''))
    if missing:
        raise RecordError('missing_field', ','.join(missing))
    extra = sorted(str(k) for k in set(record) - set(required) - set(optional))
    if extra:
        raise RecordError('unexpected_field', ','.join(extra))


def _int(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise RecordError('invalid_type', f'{name} must be an integer')
    return value


def _parse_int(text, name):
    if not isinstance(text, str) or not re.fullmatch(r'-?\d{1,9}', text.strip()):
        raise RecordError('invalid_type', f'{name} must be an integer string')
    return int(text)


def _parse_float(text, name):
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise RecordError('invalid_type', f'{name} must be numeric') from None
    if value != value or value in (float('inf'), float('-inf')):
        raise RecordError('invalid_value', f'{name} must be finite')
    return value


def _id(value, name):
    if not isinstance(value, str):
        raise RecordError('invalid_type', f'{name} must be a string')
    if not _ID.match(value):
        raise RecordError('invalid_value', f'{name} has an invalid format')
    return value


def _date(value, name):
    if not isinstance(value, str):
        raise RecordError('invalid_type', f'{name} must be a string')
    if not _DATE.match(value):
        raise RecordError('invalid_value', f'{name} must be YYYY-MM-DD')
    return value


def _timestamp(value, name):
    if not isinstance(value, str):
        raise RecordError('invalid_type', f'{name} must be a string')
    try:
        datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        raise RecordError('invalid_value', f'{name} must be YYYY-MM-DDTHH:MM:SSZ') from None
    return value


def _game(ref, game_id):
    if game_id not in ref.games:
        raise RecordError('unknown_reference', f'game {game_id}')
    return ref.games[game_id]


def _player_on_team(ref, game, player_id, team_id):
    if team_id not in ref.teams:
        raise RecordError('unknown_reference', f'team {team_id}')
    if player_id not in ref.players:
        raise RecordError('unknown_reference', f'player {player_id}')
    if ref.players[player_id]['team_id'] != team_id:
        raise RecordError('invalid_value', 'player does not belong to team')
    if team_id not in (game['home_team_id'], game['away_team_id']):
        raise RecordError('invalid_value', 'team did not play this game')


# ---------------------------------------------------------------- validators

PLAY_FIELDS = ('event_id', 'game_id', 'game_date', 'period', 'clock_seconds', 'team_id', 'player_id',
               'event_type', 'points', 'ingested_at')
VIEW_REQUIRED = ('session_id', 'game_id', 'event_date', 'device', 'watch_seconds', 'ingested_at')


def validate_play(record, ref):
    _fields(record, PLAY_FIELDS)
    out = {'event_id': _id(record['event_id'], 'event_id'), 'game_id': _id(record['game_id'], 'game_id'),
           'game_date': _date(record['game_date'], 'game_date'), 'period': _int(record['period'], 'period'),
           'clock_seconds': _int(record['clock_seconds'], 'clock_seconds'), 'team_id': _id(record['team_id'], 'team_id'),
           'player_id': _id(record['player_id'], 'player_id'), 'event_type': record['event_type'],
           'points': _int(record['points'], 'points'), 'ingested_at': _timestamp(record['ingested_at'], 'ingested_at')}
    if not isinstance(out['event_type'], str):
        raise RecordError('invalid_type', 'event_type must be a string')
    if out['event_type'] not in EVENT_POINTS:
        raise RecordError('invalid_value', f"unknown event_type {out['event_type']}")
    if out['points'] not in EVENT_POINTS[out['event_type']]:
        raise RecordError('invalid_value', 'points inconsistent with event_type')
    if not 1 <= out['period'] <= 4 or not 0 <= out['clock_seconds'] <= 720:
        raise RecordError('invalid_value', 'period or clock out of range')
    game = _game(ref, out['game_id'])
    _player_on_team(ref, game, out['player_id'], out['team_id'])
    if game['game_date'] != out['game_date']:
        raise RecordError('invalid_value', 'game_date differs from schedule')
    return out


def validate_box(row, ref):
    _fields(row, BOX_COLUMNS)
    out = {'game_id': _id(row['game_id'], 'game_id'), 'player_id': _id(row['player_id'], 'player_id'),
           'team_id': _id(row['team_id'], 'team_id'), 'minutes': _parse_float(row['minutes'], 'minutes'),
           'points': _parse_int(row['points'], 'points'), 'rebounds': _parse_int(row['rebounds'], 'rebounds'),
           'assists': _parse_int(row['assists'], 'assists')}
    if not 0 <= out['minutes'] <= 48:
        raise RecordError('invalid_value', 'minutes out of range')
    if any(not 0 <= out[k] <= 200 for k in ('points', 'rebounds', 'assists')):
        raise RecordError('invalid_value', 'counting stat out of range')
    game = _game(ref, out['game_id'])
    _player_on_team(ref, game, out['player_id'], out['team_id'])
    out['game_date'] = game['game_date']
    return out


def validate_viewing(record, ref):
    _fields(record, VIEW_REQUIRED, optional=('viewer_region',))
    out = {'session_id': _id(record['session_id'], 'session_id'), 'game_id': _id(record['game_id'], 'game_id'),
           'game_date': _date(record['event_date'], 'event_date'), 'viewer_region': record.get('viewer_region'),
           'device': record['device'], 'watch_seconds': _int(record['watch_seconds'], 'watch_seconds'),
           'ingested_at': _timestamp(record['ingested_at'], 'ingested_at')}
    if out['viewer_region'] is not None and out['viewer_region'] not in REGIONS:
        raise RecordError('invalid_value', 'unknown viewer_region')
    if out['device'] not in DEVICES:
        raise RecordError('invalid_value', 'unknown device')
    if not 0 <= out['watch_seconds'] <= 14400:
        raise RecordError('invalid_value', 'watch_seconds out of range')
    game = _game(ref, out['game_id'])
    if game['game_date'] != out['game_date']:
        raise RecordError('invalid_value', 'event_date differs from schedule')
    return out


SOURCES = {
    'play_by_play': (validate_play, lambda r: r['event_id']),
    'player_box': (validate_box, lambda r: (r['game_id'], r['player_id'])),
    'viewing': (validate_viewing, lambda r: r['session_id']),
}


def transform(source, numbered_records, ref):
    """Validate every record, drop exact duplicates and quarantine conflicting keys."""
    if source not in SOURCES:
        raise ValueError(f'unknown source {source}')
    validate, key = SOURCES[source]
    result = TransformResult(source)
    versions = {}
    for line, record in numbered_records:
        result.read += 1
        try:
            if isinstance(record, RecordError):
                raise record
            clean = validate(record, ref)
        except RecordError as error:
            rid = record.get('event_id') or record.get('session_id') or record.get('player_id') if isinstance(record, dict) else None
            result.rejected.append({'source': source, 'line': line, 'record_id': rid if isinstance(rid, str) else None,
                                    'reason': error.reason, 'detail': error.detail})
            continue
        versions.setdefault(key(clean), []).append((line, clean))
    for k, copies in versions.items():
        distinct = []
        for _, clean in copies:
            if clean not in distinct:
                distinct.append(clean)
        if len(distinct) == 1:
            result.accepted.append(distinct[0])
            result.duplicates_removed += len(copies) - 1
        else:
            for line, _ in copies:
                result.rejected.append({'source': source, 'line': line, 'record_id': str(k),
                                        'reason': 'conflicting_duplicate', 'detail': f'{len(distinct)} differing versions'})
    result.accepted.sort(key=key)
    result.rejected.sort(key=lambda r: (r['line'], r['reason']))
    return result


def extract_and_transform(raw_dir):
    """Read the three sources and reference data from ``raw_dir``."""
    raw = Path(raw_dir)
    ref = Reference.from_dict(json.loads((raw / 'reference.json').read_text(encoding='utf-8')))
    results = {'play_by_play': transform('play_by_play', read_jsonl(raw / 'play_by_play.jsonl'), ref),
               'player_box': transform('player_box', read_csv(raw / 'player_box.csv'), ref),
               'viewing': transform('viewing', read_jsonl(raw / 'viewing.jsonl'), ref)}
    return ref, results
