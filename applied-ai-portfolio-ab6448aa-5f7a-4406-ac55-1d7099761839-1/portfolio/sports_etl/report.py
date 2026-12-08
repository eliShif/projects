"""Markdown metrics report and a dependency-free SVG bar chart."""
from __future__ import annotations
from html import escape


def _table(columns, rows, limit=None):
    shown = rows if limit is None else rows[:limit]
    lines = ['| ' + ' | '.join(columns) + ' |', '|' + '---|' * len(columns)]
    for row in shown:
        lines.append('| ' + ' | '.join('' if v is None else str(v) for v in row) + ' |')
    if limit is not None and len(rows) > limit:
        lines.append(f'| ... {len(rows) - limit} more rows |' + ' |' * (len(columns) - 1))
    return lines


def watch_hours_chart(viewing_rows, width=560, bar_height=22):
    """Horizontal bars of total watch hours per partition date (from viewing_by_device rows)."""
    totals = {}
    for game_date, _device, _sessions, hours, _share in viewing_rows:
        totals[game_date] = round(totals.get(game_date, 0.0) + hours, 3)
    peak = max(totals.values(), default=0) or 1
    label_w, height = 110, 40 + bar_height * len(totals) * 1.5
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{int(height)}" '
             f'role="img" aria-label="Watch hours per date">',
             '<text x="10" y="20" font-family="sans-serif" font-size="14">Synthetic watch hours per game date</text>']
    for i, (day, hours) in enumerate(sorted(totals.items())):
        y = 35 + i * bar_height * 1.5
        w = (width - label_w - 90) * hours / peak
        parts.append(f'<text x="10" y="{y + 15:.0f}" font-family="sans-serif" font-size="12">{escape(day)}</text>')
        parts.append(f'<rect x="{label_w}" y="{y:.0f}" width="{w:.1f}" height="{bar_height}" fill="#3b6ea5"/>')
        parts.append(f'<text x="{label_w + w + 6:.1f}" y="{y + 15:.0f}" font-family="sans-serif" '
                     f'font-size="12">{hours:.1f} h</text>')
    parts.append('</svg>')
    return '\n'.join(parts) + '\n', totals


def render_markdown(summary):
    s = summary
    lines = ['# Sports Event ETL - Run Report', '',
             f"Data: **synthetic** (seed {s['generator']['seed']}, {s['generator']['days']} days from "
             f"{s['generator']['start_date']}). Run id `{s['run_id']}`.", '',
             '## Extract and transform', '']
    rows = [[src, r['read'], r['accepted'], r['duplicates_removed'],
             ', '.join(f'{k}={v}' for k, v in r['rejections'].items()) or '-'] for src, r in s['transform'].items()]
    lines += _table(['Source', 'Read', 'Accepted', 'Exact duplicates removed', 'Rejected by reason'], rows)
    lines += ['', '## Load (idempotency)', '',
              f"First load changes: {s['load']['first']}. Second load of the same batch: {s['load']['second']}. "
              f"Idempotent: **{s['load']['idempotent']}**.", '']
    if s.get('defect'):
        lines += [f"Injected defect: `{s['defect']['defect']}` on {s['defect']['partition_date']} "
                  f"(expected failing checks: {', '.join(s['defect']['expected_failures'])}).", '']
    lines += ['## Daily data-quality checks', '']
    lines += _table(['Partition', 'Check', 'Metric', 'Threshold', 'Status', 'Detail'],
                    [[r['partition_date'], r['check'], r['metric'], r['threshold'], r['status'].upper(), r['detail']]
                     for r in s['quality']['results']])
    lines += ['', f"Failed checks: **{s['quality']['failed']}**.", '', '## Analytics', '']
    for name, result in s['analytics'].items():
        lines += [f'### {name}', ''] + _table(result['columns'], result['rows'], limit=12) + ['']
    plan = s['index_plan']
    lines += ['## Query plan before and after an index', '', f"Query: `{plan['query']}`", '',
              f"Index: `{plan['index_ddl']}`", '', 'Before:', ''] + [f'- `{d}`' for d in plan['before']] + \
             ['', 'After:', ''] + [f'- `{d}`' for d in plan['after']] + \
             ['', 'Only the plan shape is compared; no latency claim is made for this small table.', '']
    mcp = s['mcp_self_check']
    lines += ['## Tool interface self-check', '',
              f"MCP-style server tools: {', '.join(mcp['tools'])}. SELECT call ok: {mcp['select_ok']}; "
              f"DELETE call rejected: {mcp['delete_rejected']}.", '', '## Limits', '']
    lines += ['- ' + x for x in s['limitations']]
    if s.get('chart'):
        lines += ['', f"![Watch hours per date]({s['chart']})"]
    return '\n'.join(lines) + '\n'
