"""Seeded generator of synthetic sports log sources with deliberately injected defects.

Three event sources are written, plus reference (dimension) data:

* ``play_by_play.jsonl`` - one JSON object per play event
* ``player_box.csv``     - per player/game box score totals
* ``viewing.jsonl``      - one JSON object per viewing session
* ``reference.json``     - teams, players and the game schedule

Teams, players and games are fictional. The manifest records exactly which defects
were injected so tests can compare rejection counts against ground truth.
"""
from __future__ import annotations
import csv, hashlib, io, json
from datetime import date, datetime, timedelta
from pathlib import Path
from random import Random

TEAMS = (
    ('HRN', 'Harbor Herons', 'Harborview'),
    ('RDG', 'Ridge Rams', 'Ridgefield'),
    ('PIN', 'Pine Pilots', 'Pinecrest'),
    ('DUN', 'Dune Drifters', 'Dunmore'),
    ('MES', 'Mesa Comets', 'Mesaton'),
    ('CNY', 'Canyon Owls', 'Canyon Falls'),
)
POSITIONS = 'GGFFCGFC'
EVENT_WEIGHTS = (('shot_made', 22), ('shot_missed', 24), ('free_throw_made', 8), ('free_throw_missed', 3),
                 ('rebound', 20), ('assist', 12), ('turnover', 6), ('foul', 5))
DEVICE_WEIGHTS = (('tv', 5), ('mobile', 3), ('web', 2))
REGIONS = ('IL', 'US', 'DE', 'GB')
BOX_COLUMNS = ('game_id', 'player_id', 'team_id', 'minutes', 'points', 'rebounds', 'assists')
TS_FORMAT = '%Y-%m-%dT%H:%M:%SZ'


def _ts(value: datetime) -> str:
    return value.strftime(TS_FORMAT)


def build_reference(start_date='2026-01-05', days=3):
    """Fictional league: 6 teams x 8 players, 3 games per day (round-robin rotation)."""
    if not isinstance(days, int) or not 1 <= days <= 60:
        raise ValueError('days must be an integer in [1, 60]')
    first = date.fromisoformat(start_date)
    teams = [{'team_id': t, 'team_name': n, 'city': c} for t, n, c in TEAMS]
    players = [{'player_id': f'{t}-P{i + 1}', 'team_id': t, 'player_name': f'Synthetic {t} #{i + 1}',
                'position': POSITIONS[i]} for t, _, _ in TEAMS for i in range(8)]
    ids = [t for t, _, _ in TEAMS]
    games = []
    for d in range(days):
        day = first + timedelta(days=d)
        rest = ids[1:]
        shift = d % len(rest)
        rotated = [ids[0]] + rest[shift:] + rest[:shift]
        for k in range(3):
            a, b = rotated[k], rotated[5 - k]
            home, away = (a, b) if d % 2 == 0 else (b, a)
            games.append({'game_id': f'G{day:%Y%m%d}-{k + 1}', 'game_date': day.isoformat(),
                          'home_team_id': home, 'away_team_id': away,
                          'tipoff': _ts(datetime(day.year, day.month, day.day, 18 + k, 0, 0))})
    return {'teams': teams, 'players': players, 'games': games}


def _weighted(rng, pairs):
    return rng.choices([p[0] for p in pairs], weights=[p[1] for p in pairs])[0]


def generate(out_dir, seed=2026, days=3, start_date='2026-01-05'):
    """Write the four source files into ``out_dir`` and return a ground-truth manifest."""
    rng = Random(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ref = build_reference(start_date, days)
    roster = {}
    for p in ref['players']:
        roster.setdefault(p['team_id'], []).append(p['player_id'])
    injected = {'play_by_play': dict.fromkeys(('exact_duplicate', 'conflicting_duplicate', 'missing_field', 'invalid_type',
                                               'invalid_value', 'unknown_reference', 'malformed_record'), 0),
                'player_box': dict.fromkeys(('exact_duplicate', 'invalid_type', 'unknown_reference'), 0),
                'viewing': dict.fromkeys(('exact_duplicate', 'missing_field', 'invalid_value', 'unknown_reference',
                                          'malformed_record'), 0)}
    play_lines, box_rows, view_lines = [], [], []
    true_plays, true_views, conflicted = [], [], set()
    null_regions = 0
    dates = sorted({g['game_date'] for g in ref['games']})
    for day_index, day in enumerate(dates):
        next_day = date.fromisoformat(day) + timedelta(days=1)
        day_plays, day_box, day_views = [], [], []
        for game in (g for g in ref['games'] if g['game_date'] == day):
            tip = datetime.strptime(game['tipoff'], TS_FORMAT)
            seq = 0
            game_plays = []
            for period in range(1, 5):
                n = rng.randint(18, 26)
                # Distinct clocks per (game, period) keep the natural key unique.
                for clock in sorted(rng.sample(range(721), n), reverse=True):
                    seq += 1
                    team = rng.choice((game['home_team_id'], game['away_team_id']))
                    kind = _weighted(rng, EVENT_WEIGHTS)
                    points = rng.choice((2, 2, 3)) if kind == 'shot_made' else 1 if kind == 'free_throw_made' else 0
                    ingested = tip + timedelta(minutes=15 * (period - 1) + (720 - clock) // 60, seconds=rng.randint(1, 59))
                    if seq % 31 == 0:  # late arrival: delivered the next morning
                        ingested = datetime(next_day.year, next_day.month, next_day.day, 9, 0, 0) + timedelta(minutes=seq % 60)
                    game_plays.append({'event_id': f"{game['game_id']}-E{seq:04d}", 'game_id': game['game_id'],
                                       'game_date': day, 'period': period, 'clock_seconds': clock, 'team_id': team,
                                       'player_id': rng.choice(roster[team]), 'event_type': kind, 'points': points,
                                       'ingested_at': _ts(ingested)})
            day_plays.extend(game_plays)
            for team in (game['home_team_id'], game['away_team_id']):
                for player in roster[team]:
                    mine = [p for p in game_plays if p['player_id'] == player]
                    day_box.append({'game_id': game['game_id'], 'player_id': player, 'team_id': team,
                                    'minutes': f'{rng.uniform(4, 40):.1f}',
                                    'points': str(sum(p['points'] for p in mine)),
                                    'rebounds': str(sum(p['event_type'] == 'rebound' for p in mine)),
                                    'assists': str(sum(p['event_type'] == 'assist' for p in mine))})
            for s in range(1, rng.randint(40, 60) + 1):
                watch = rng.randint(60, 9000)
                start = tip + timedelta(seconds=rng.randint(0, 1800))
                ingested = start + timedelta(seconds=watch)
                if s % 37 == 0:
                    ingested = datetime(next_day.year, next_day.month, next_day.day, 10, 0, 0) + timedelta(minutes=s)
                region = None if s % 20 == 0 else rng.choice(REGIONS)
                null_regions += region is None
                day_views.append({'session_id': f"{game['game_id']}-S{s:04d}", 'game_id': game['game_id'],
                                  'event_date': day, 'viewer_region': region, 'device': _weighted(rng, DEVICE_WEIGHTS),
                                  'watch_seconds': watch, 'ingested_at': _ts(ingested)})
        true_plays.extend(day_plays)
        true_views.extend(day_views)

        # ---- injected play-by-play defects ----
        records = [dict(p) for p in day_plays]
        non_fouls = [p for p in day_plays if p['event_type'] != 'foul']
        fouls = [p for p in day_plays if p['event_type'] == 'foul']
        for p in rng.sample(non_fouls, 3):
            records.append(dict(p)); injected['play_by_play']['exact_duplicate'] += 1
        if fouls:
            victim = rng.choice(fouls)
            records.append({**victim, 'clock_seconds': (victim['clock_seconds'] + 1) % 721})
            conflicted.add(victim['event_id'])
            injected['play_by_play']['conflicting_duplicate'] += 2  # every version is quarantined
        for i, field in enumerate(('player_id', 'ingested_at')):
            broken = {**rng.choice(day_plays)}
            broken['event_id'] += f'-M{i}'
            del broken[field]
            records.append(broken); injected['play_by_play']['missing_field'] += 1
        base = rng.choice(day_plays)
        records.append({**base, 'event_id': base['event_id'] + '-V', 'event_type': 'trick_shot'})
        injected['play_by_play']['invalid_value'] += 1
        base = rng.choice(day_plays)
        records.append({**base, 'event_id': base['event_id'] + '-T', 'points': str(base['points'])})
        injected['play_by_play']['invalid_type'] += 1
        base = rng.choice(day_plays)
        records.append({**base, 'event_id': base['event_id'] + '-R', 'player_id': 'ZZZ-P9'})
        injected['play_by_play']['unknown_reference'] += 1
        rng.shuffle(records)
        play_lines.extend(json.dumps(r, sort_keys=True) for r in records)
        if day_index == 0:
            play_lines.append('{"event_id": "truncated-line"')
            injected['play_by_play']['malformed_record'] += 1

        # ---- injected box-score defects ----
        rows = [dict(r) for r in day_box]
        rows.append(dict(rng.choice(day_box))); injected['player_box']['exact_duplicate'] += 1
        some = rng.choice(day_box)
        rows.append({**some, 'player_id': 'ZZZ-P9'}); injected['player_box']['unknown_reference'] += 1
        rows.append({**some, 'player_id': 'ZZZ-Q1', 'minutes': 'n/a'}); injected['player_box']['invalid_type'] += 1
        rng.shuffle(rows)
        box_rows.extend(rows)

        # ---- injected viewing defects ----
        records = [dict(v) for v in day_views]
        for v in rng.sample(day_views, 2):
            records.append(dict(v)); injected['viewing']['exact_duplicate'] += 1
        base = rng.choice(day_views)
        broken = {**base, 'session_id': base['session_id'] + '-M'}
        del broken['device']
        records.append(broken); injected['viewing']['missing_field'] += 1
        base = rng.choice(day_views)
        records.append({**base, 'session_id': base['session_id'] + '-V', 'watch_seconds': -5})
        injected['viewing']['invalid_value'] += 1
        base = rng.choice(day_views)
        records.append({**base, 'session_id': base['session_id'] + '-R', 'game_id': 'G19990101-9'})
        injected['viewing']['unknown_reference'] += 1
        rng.shuffle(records)
        view_lines.extend(json.dumps(r, sort_keys=True) for r in records)
        if day_index == 0:
            view_lines.append('not json at all')
            injected['viewing']['malformed_record'] += 1

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=BOX_COLUMNS, lineterminator='\n')
    writer.writeheader()
    writer.writerows(box_rows)
    contents = {'play_by_play.jsonl': '\n'.join(play_lines) + '\n', 'player_box.csv': buffer.getvalue(),
                'viewing.jsonl': '\n'.join(view_lines) + '\n',
                'reference.json': json.dumps(ref, indent=2, sort_keys=True) + '\n'}
    for name, text in contents.items():
        (out / name).write_text(text, encoding='utf-8')
    accepted_plays = [p for p in true_plays if p['event_id'] not in conflicted]
    late = lambda rows, key: sum(r['ingested_at'][:10] > r[key] for r in rows)
    return {'seed': seed, 'days': days, 'start_date': start_date, 'data_kind': 'synthetic',
            'files': {n: hashlib.sha256(t.encode('utf-8')).hexdigest() for n, t in contents.items()},
            'injected': injected,
            'expected_accepted': {'play_by_play': len(accepted_plays),
                                  'player_box': len(ref['games']) * 16, 'viewing': len(true_views)},
            'expected_late': {'play_by_play': late(accepted_plays, 'game_date'), 'viewing': late(true_views, 'event_date')},
            'null_regions': null_regions, 'partitions': dates}
