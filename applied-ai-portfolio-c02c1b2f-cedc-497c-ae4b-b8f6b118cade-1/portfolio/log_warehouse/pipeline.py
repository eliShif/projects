"""End-to-end run: generate, screen, load twice, check, measure and report."""
from __future__ import annotations
from html import escape
from pathlib import Path
from ..common import provenance, write_json
from ..sports_etl.report import _table
from ..sports_etl.warehouse import connect
from .checks import inject_defect, run_checks
from .etl import create_schema, load, screen
from .mcp_server import LogWarehouseMCPServer
from .metrics import METRICS, compare_index_plans, run_metric
from .sources import generate, read_sources

LIMITATIONS = [
    'Synthetic events from a seeded generator; a few hundred rows on one machine.',
    'Batch runs on demand. There is no scheduler, live monitoring, distributed processing or deployment automation.',
    'The index comparison shows plan shape only; no latency or scale claim is made.',
    'Check thresholds are illustrative values chosen for this generator.',
    'The MCP-style server is a protocol subset that was not exercised with a third-party client; no language model '
    'is run against it.',
]


def daily_chart(rows):
    """SVG bars of loaded events per date, from daily_events_by_source rows."""
    totals = {}
    for day, _source, events, _share, _change in rows:
        totals[day] = totals.get(day, 0) + events
    peak = max(totals.values(), default=0) or 1
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="520" height="{40 + 30 * len(totals)}" role="img" '
             'aria-label="Events per date">',
             '<text x="10" y="20" font-family="sans-serif" font-size="14">Synthetic log events per date</text>']
    for i, (day, events) in enumerate(sorted(totals.items())):
        y, width = 35 + 30 * i, 340 * events / peak
        parts.append(f'<text x="10" y="{y + 15}" font-family="sans-serif" font-size="12">{escape(day)}</text>')
        parts.append(f'<rect x="110" y="{y}" width="{width:.1f}" height="20" fill="#3b6ea5"/>')
        parts.append(f'<text x="{116 + width:.1f}" y="{y + 15}" font-family="sans-serif" font-size="12">{events}</text>')
    return '\n'.join(parts + ['</svg>']) + '\n'


def render(summary):
    s = summary
    lines = ['# Log Event Warehouse - Run Report', '', 'Data: **synthetic**.', '', '## Ingestion', '',
             f"Records read: {s['ingest']['read']}. Unique events: {s['ingest']['accepted']}. "
             f"Duplicates removed: {s['ingest']['duplicates_removed']}.", '']
    lines += _table(['Rejection reason', 'Records'], [list(item) for item in s['ingest']['rejections'].items()])
    lines += ['', f"First load: {s['load']['first']}. Second load: {s['load']['second']}.", '',
              '## Daily data-quality checks', '']
    lines += _table(['Date', 'Check', 'Metric', 'Threshold', 'Status', 'Detail'],
                    [[r['partition_date'], r['check'], r['metric'], r['threshold'], r['status'].upper(), r['detail']]
                     for r in s['checks']])
    for name, result in s['metrics'].items():
        lines += ['', f'## {name}', ''] + _table(result['columns'], result['rows'], limit=20)
    lines += ['', '## Query plan', '', f"Query: `{s['index_plan']['query']}`", '',
              f"Without index: {'; '.join(s['index_plan']['before'])}", '',
              f"With index: {'; '.join(s['index_plan']['after'])}", '', '![Events per date](daily_events.svg)', '',
              '## Limits', ''] + ['- ' + item for item in s['limitations']]
    return '\n'.join(lines) + '\n'


def tool_self_check(db_path, partition_date):
    server = LogWarehouseMCPServer(db_path)
    server.handle({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}})
    server.handle({'jsonrpc': '2.0', 'method': 'notifications/initialized'})

    def call(name, arguments):
        return server.handle({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call',
                              'params': {'name': name, 'arguments': arguments}})

    good = [call('quality_checks', {'partition_date': partition_date}),
            call('metric', {'name': 'daily_events_by_source'}),
            call('search_dictionary', {'query': 'freshness'})]
    return {'calls_ok': all('result' in r and not r['result']['isError'] for r in good),
            'unknown_metric_rejected': 'error' in call('metric', {'name': 'drop_everything'})}


def run(out, seed=2026, days=4, start_date='2026-03-02', as_of=None, defect=None):
    """Return ``(summary, exit_code)``. ``as_of`` is the reference time for the latest partition."""
    out = Path(out)
    manifest = generate(out / 'raw', seed=seed, days=days, start_date=start_date)
    batch = screen(read_sources(out / 'raw'))
    db_path = out / 'log_warehouse.db'
    last = manifest['partitions'][-1]
    conn = connect(db_path)
    try:
        create_schema(conn)
        first = load(conn, batch)
        second = load(conn, batch)
        plan = compare_index_plans(conn, last)
        checked = conn
        if defect:  # corrupt a copy; the warehouse itself stays intact
            checked = connect(out / 'defect_copy.db')
            conn.backup(checked)
            inject_defect(checked, defect, last)
        try:
            checks = [r for day in manifest['partitions']
                      for r in run_checks(checked, day, as_of if day == last else None)]
        finally:
            if checked is not conn:
                checked.close()
        metrics = {name: run_metric(conn, name) for name in METRICS}
    finally:
        conn.close()
    tools = tool_self_check(db_path, last)
    problems = []
    if batch.rejection_counts() != manifest['expected_rejections']:
        problems.append(f'rejections differ from the generator manifest: {batch.rejection_counts()}')
    if (len(batch.events), batch.duplicates_removed) != (manifest['expected_accepted'],
                                                         manifest['expected_duplicates']):
        problems.append('accepted or duplicate counts differ from the generator manifest')
    if first['conflicts']:
        problems.append(f"{first['conflicts']} events conflict with rows already stored")
    if second['inserted'] or second['rejected_recorded']:
        problems.append('second load of the same batch changed the warehouse')
    if not all(tools.values()):
        problems.append(f'tool self-check failed: {tools}')
    failed = [[r['partition_date'], r['check']] for r in checks if r['status'] == 'fail']
    summary = {'data_kind': 'synthetic', 'provenance': provenance(), 'seed': seed, 'partitions': manifest['partitions'],
               'ingest': {'read': batch.read, 'accepted': len(batch.events),
                          'duplicates_removed': batch.duplicates_removed, 'rejections': batch.rejection_counts()},
               'load': {'first': first, 'second': second}, 'defect': defect, 'checks': checks,
               'failed_checks': failed, 'metrics': metrics, 'index_plan': plan, 'tool_self_check': tools,
               'integrity_problems': problems, 'limitations': LIMITATIONS}
    write_json(out / 'summary.json', summary)
    (out / 'daily_events.svg').write_text(daily_chart(metrics['daily_events_by_source']['rows']), encoding='utf-8')
    (out / 'REPORT.md').write_text(render(summary), encoding='utf-8')
    return summary, 1 if failed or problems else 0
