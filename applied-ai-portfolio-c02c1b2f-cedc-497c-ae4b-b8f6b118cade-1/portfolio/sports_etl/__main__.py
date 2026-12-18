"""CLI: ``python -m portfolio.sports_etl --out /tmp/etl-smoke [--inject-defect row_drop]``.

Exit code 0 when no quality check fails (checks without a baseline are recorded as
'skipped'), the second load changes nothing, transform counts match the generator
manifest and the tool self-check passes; 1 otherwise.
"""
from __future__ import annotations
import argparse, json, sys
from .defects import DEFECTS
from .pipeline import run


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m portfolio.sports_etl',
                                     description='Synthetic multi-source sports ETL into an SQLite star schema.')
    parser.add_argument('--out', required=True, help='output directory (raw sources, warehouse.db, REPORT.md)')
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--days', type=int, default=3, help='number of daily partitions (1-60)')
    parser.add_argument('--start-date', default='2026-01-05')
    parser.add_argument('--inject-defect', choices=sorted(DEFECTS),
                        help='corrupt the last partition after loading to demonstrate a failing check')
    args = parser.parse_args(argv)
    summary, code = run(args.out, seed=args.seed, days=args.days, start_date=args.start_date,
                        inject_defect=args.inject_defect)
    print(json.dumps({'run_id': summary['run_id'], 'accepted': {k: v['accepted'] for k, v in summary['transform'].items()},
                      'idempotent': summary['load']['idempotent'], 'failed_checks': summary['quality']['failed_checks'],
                      'integrity_problems': summary['integrity_problems'], 'report': str(args.out) + '/REPORT.md'}),
          flush=True)
    if code:
        print('Data-quality or integrity failure; see REPORT.md and dq_results.', file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(main())
