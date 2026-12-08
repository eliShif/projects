"""Seeded synthetic log sources in two formats, and their readers.

The events use the exact field set of ``portfolio.telemetry.validate_event``, so the
originating source is not a field: it is derived from the input file. Timestamps are
dedicated UTC epoch seconds on calendar dates, which gives the date dimension and the
daily volume/freshness checks real partitions to work on.

Readers yield ``(line_number, payload, raw_text)``; ``payload`` is ``None`` when a line
cannot be decoded.
"""
from __future__ import annotations
import csv, json, re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from random import Random
from ..telemetry import KINDS

FIELDS = ('id', 'actor', 'ts', 'kind', 'country', 'source_ip', 'resource')
SOURCE_FILES = {'app_jsonl': ('app_events.jsonl', 'jsonl'), 'gateway_csv': ('gateway_events.csv', 'csv')}
PER_SOURCE = 40
ACTORS = tuple(f'user-{i:02d}' for i in range(1, 13))
KIND_WEIGHTS = (70, 18, 4, 4, 4)  # aligned with telemetry.KINDS


def generate(out_dir, seed=2026, days=4, start_date='2026-03-02'):
    """Write both source files and return a manifest of the injected defects."""
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 60:
        raise ValueError('days must be an integer in [1, 60]')
    first = date.fromisoformat(start_date)
    rng = Random(seed)
    rows = {name: [] for name in SOURCE_FILES}
    partitions = []
    for offset in range(days):
        day = first + timedelta(days=offset)
        partitions.append(day.isoformat())
        midnight = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
        seconds = rng.sample(range(86400), len(SOURCE_FILES) * PER_SOURCE)  # unique within a day
        daily = {}
        for position, source in enumerate(SOURCE_FILES):
            chunk = seconds[position * PER_SOURCE:(position + 1) * PER_SOURCE]
            daily[source] = [{'id': f'{source}-{day:%Y%m%d}-{i:03d}', 'actor': rng.choice(ACTORS), 'ts': midnight + s,
                              'kind': rng.choices(KINDS, weights=KIND_WEIGHTS)[0],
                              'country': rng.choice(('IL', 'US', 'DE')),
                              'source_ip': f'192.0.2.{rng.randint(1, 200)}',
                              'resource': rng.choice(('identity', 'k8s/dev', 'k8s/prod'))}
                             for i, s in enumerate(chunk)]
        for source, events in daily.items():
            rows[source].extend(events)
            rows[source].append(dict(events[0]))  # exact re-delivery
            rows[source].append({**events[1], 'id': events[1]['id'] + '-M', 'actor': ''})  # missing value
        app, gateway = daily['app_jsonl'], daily['gateway_csv']
        rows['gateway_csv'].append(dict(app[2]))  # same event delivered by both sources
        rows['app_jsonl'].append({**app[3], 'id': app[3]['id'] + '-X', 'kind': 'port_scan'})  # unknown kind
        if offset == 0:
            rows['gateway_csv'].append({**gateway[4], 'country': 'FR'})  # conflicting version of one id

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for source, (name, kind) in SOURCE_FILES.items():
        rng.shuffle(rows[source])  # delivery order differs from event order
        if kind == 'jsonl':
            lines = [json.dumps(r, sort_keys=True) for r in rows[source]] + ['{"id": "truncated"']
            (out / name).write_text('\n'.join(lines) + '\n', encoding='utf-8')
        else:
            with open(out / name, 'w', encoding='utf-8', newline='') as handle:
                writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows[source])
    return {'seed': seed, 'days': days, 'start_date': start_date, 'partitions': partitions,
            'expected_accepted': days * len(SOURCE_FILES) * PER_SOURCE - 1,
            'expected_duplicates': 3 * days,
            'expected_rejections': {'conflicting_duplicate': 2, 'invalid_event': days, 'malformed_record': 1,
                                    'missing_value': 2 * days}}


def read_jsonl(path):
    with open(path, encoding='utf-8') as handle:
        for number, line in enumerate(handle, 1):
            text = line.strip()
            if not text:
                continue
            try:
                payload = json.loads(text)
            except (ValueError, RecursionError):  # also oversized integers and deep nesting
                payload = None
            yield number, payload, text


def read_csv(path):
    """A wrong header fails the whole file; wrong cells are left for per-record validation."""
    with open(path, encoding='utf-8', newline='') as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None or sorted(header) != sorted(FIELDS):
            raise ValueError(f'unexpected CSV header in {Path(path).name}: {header}')
        for cells in reader:
            if not cells:
                continue
            payload = dict(zip(header, cells))
            if len(cells) > len(header):
                payload['_extra_cells'] = cells[len(header):]
            if re.fullmatch(r'[0-9]{1,12}', payload.get('ts') or ''):
                payload['ts'] = int(payload['ts'])
            yield reader.line_num, payload, json.dumps(cells)


def read_sources(raw_dir):
    readers = {'jsonl': read_jsonl, 'csv': read_csv}
    return {source: list(readers[kind](Path(raw_dir) / name)) for source, (name, kind) in SOURCE_FILES.items()}
