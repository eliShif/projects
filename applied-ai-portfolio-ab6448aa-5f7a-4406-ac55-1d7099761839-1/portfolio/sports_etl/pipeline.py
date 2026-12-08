"""End-to-end run: generate -> extract/transform -> load (twice) -> checks -> analytics -> report."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from ..common import provenance, write_json
from .analytics import compare_index_plans, run_analytics
from .defects import inject
from .generator import generate
from .mcp_server import PROTOCOL_VERSION, WarehouseMCPServer
from .quality import failures, persist_results, run_quality_checks
from .report import render_markdown, watch_hours_chart
from .transform import extract_and_transform
from .warehouse import connect, create_schema, load_all, record_rejections

LIMITATIONS = [
    'All sources are synthetic and generated from a fixed seed; no real league, broadcast or viewer data is used.',
    'Scale is a few thousand rows on one machine. Nothing here measures distributed processing, Spark/Hadoop or '
    'warehouse performance at production volume.',
    'The index comparison shows plan shape only (EXPLAIN QUERY PLAN); no latency improvement is claimed.',
    'Quality thresholds are illustrative defaults chosen for this generator, not tuned on production incidents.',
    'The MCP-style server implements a JSON-RPC 2.0 subset without the official SDK and was not tested with a '
    'third-party MCP client.',
    'The warehouse agent loop is exercised with scripted fixture models; no language-model answer quality is measured.',
]


def _changes(stats):
    return {'inserted': sum(p['inserted'] for p in stats['partitions']),
            'updated': sum(p['updated'] for p in stats['partitions']),
            'deleted': sum(p['deleted'] for p in stats['partitions']),
            'dimension_rows_changed': sum(d['changed'] for d in stats['dimensions'])}


def manifest_mismatches(manifest, results):
    """Compare transform outcomes with the generator's ground truth; return a list of differences."""
    problems = []
    for source, result in results.items():
        injected = manifest['injected'][source]
        expected = {k: v for k, v in injected.items() if k != 'exact_duplicate' and v}
        if result.rejection_counts() != dict(sorted(expected.items())):
            problems.append(f'{source}: rejections {result.rejection_counts()} != expected {expected}')
        if result.duplicates_removed != injected.get('exact_duplicate', 0):
            problems.append(f'{source}: duplicates removed {result.duplicates_removed} != {injected["exact_duplicate"]}')
        if len(result.accepted) != manifest['expected_accepted'][source]:
            problems.append(f'{source}: accepted {len(result.accepted)} != {manifest["expected_accepted"][source]}')
    return problems


def mcp_self_check(db_path):
    server = WarehouseMCPServer(db_path)
    server.handle({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                   'params': {'protocolVersion': PROTOCOL_VERSION, 'capabilities': {},
                              'clientInfo': {'name': 'pipeline-self-check', 'version': '0'}}})
    server.handle({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    listed = server.handle({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
    select = server.handle({'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {
        'name': 'sql_query', 'arguments': {'sql': 'SELECT COUNT(*) AS plays FROM fact_play_events'}}})
    delete = server.handle({'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {
        'name': 'sql_query', 'arguments': {'sql': 'DELETE FROM dim_team'}}})
    ok = not select['result']['isError']
    return {'tools': [t['name'] for t in listed['result']['tools']], 'select_ok': ok,
            'play_rows_via_tool': select['result']['structuredContent']['rows'][0][0] if ok else None,
            'delete_rejected': bool(delete['result']['isError'])}


def run(out, seed=2026, days=3, start_date='2026-01-05', inject_defect=None):
    """Return ``(summary, exit_code)``; exit code 1 on any failed check or integrity problem."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc)
    run_id = 'run-' + started.strftime('%Y%m%dT%H%M%S%fZ')
    loaded_at = started.strftime('%Y-%m-%dT%H:%M:%SZ')
    manifest = generate(out / 'raw', seed=seed, days=days, start_date=start_date)
    ref, results = extract_and_transform(out / 'raw')
    db_path = out / 'warehouse.db'
    conn = connect(db_path)
    try:
        create_schema(conn)
        first = _changes(load_all(conn, ref, results, loaded_at))
        second = _changes(load_all(conn, ref, results, loaded_at))
        record_rejections(conn, run_id, results)
        partitions = manifest['partitions']
        defect, as_of = None, {}
        if inject_defect:
            defect = inject(conn, inject_defect, partitions[-1])
            if defect['as_of']:
                as_of[partitions[-1]] = defect['as_of']
        checks = []
        for day in partitions:
            checks += run_quality_checks(conn, day, as_of.get(day))
        persist_results(conn, run_id, checks)
        analytics = run_analytics(conn)
        plan = compare_index_plans(conn, partitions[-1])
    finally:
        conn.close()
    mcp = mcp_self_check(db_path)
    svg, totals = watch_hours_chart(analytics['viewing_by_device']['rows'])
    (out / 'watch_hours.svg').write_text(svg, encoding='utf-8')
    failed = failures(checks)
    integrity = manifest_mismatches(manifest, results)
    idempotent = not any(second.values())
    if not idempotent:
        integrity.append(f'second load changed the warehouse: {second}')
    summary = {
        'experiment': 'sports-etl-v1', 'data_kind': 'synthetic', 'run_id': run_id, 'provenance': provenance(),
        'generator': {k: manifest[k] for k in ('seed', 'days', 'start_date', 'files', 'injected', 'expected_accepted',
                                               'expected_late', 'null_regions', 'partitions')},
        'transform': {src: {'read': r.read, 'accepted': len(r.accepted), 'duplicates_removed': r.duplicates_removed,
                            'rejections': r.rejection_counts()} for src, r in results.items()},
        'load': {'first': first, 'second': second, 'idempotent': idempotent},
        'defect': defect,
        'quality': {'results': checks, 'failed': len(failed),
                    'failed_checks': sorted({(r['partition_date'], r['check']) for r in failed})},
        'analytics': analytics, 'index_plan': plan, 'watch_hours_by_date': totals,
        'mcp_self_check': mcp, 'integrity_problems': integrity, 'chart': 'watch_hours.svg',
        'limitations': LIMITATIONS,
    }
    write_json(out / 'summary.json', summary)
    (out / 'REPORT.md').write_text(render_markdown(summary), encoding='utf-8')
    exit_code = 1 if failed or integrity or not mcp['select_ok'] or not mcp['delete_rejected'] else 0
    return summary, exit_code
