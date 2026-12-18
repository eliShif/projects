"""CLI: ``python -m portfolio.log_warehouse --out /tmp/log-smoke``.

Exit code 0: no check failed and every integrity condition held. 1: a failed check or
integrity problem. 2: invalid arguments.
"""
from __future__ import annotations
import argparse, json, sys
from .checks import DEFECTS
from .pipeline import run


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m portfolio.log_warehouse',
                                     description='Synthetic JSONL and CSV log events into an SQLite star schema.')
    parser.add_argument('--out', required=True, help='output directory')
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--days', type=int, default=4, help='number of daily partitions (1-60)')
    parser.add_argument('--start-date', default='2026-03-02')
    parser.add_argument('--as-of', help='reference time for the latest partition, YYYY-MM-DDTHH:MM:SSZ')
    parser.add_argument('--inject-defect', choices=sorted(DEFECTS), help='check a deliberately corrupted copy')
    args = parser.parse_args(argv)
    try:
        summary, code = run(args.out, seed=args.seed, days=args.days, start_date=args.start_date, as_of=args.as_of,
                            defect=args.inject_defect)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps({'accepted': summary['ingest']['accepted'], 'inserted': summary['load']['first']['inserted'],
                      'failed_checks': summary['failed_checks'],
                      'integrity_problems': summary['integrity_problems']}), flush=True)
    return code


if __name__ == '__main__':
    sys.exit(main())
