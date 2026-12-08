import contextlib, io, json, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path
from portfolio.log_warehouse.__main__ import main as cli_main
from portfolio.log_warehouse.checks import CHECK_NAMES, DEFECTS, epoch, inject_defect, run_checks
from portfolio.log_warehouse.etl import Batch, create_schema, load, screen
from portfolio.log_warehouse.mcp_server import DICTIONARY, LogWarehouseMCPServer
from portfolio.log_warehouse.metrics import INDEX_NAME, METRICS, compare_index_plans, run_metric
from portfolio.log_warehouse.sources import generate, read_csv, read_sources
from portfolio.log_warehouse.sources import read_jsonl as read_log_jsonl
from portfolio.sports_etl.mcp_server import WarehouseMCPServer
from portfolio.sports_etl.transform import read_jsonl as read_sports_jsonl
from portfolio.sports_etl.warehouse import connect

ROOT = Path(__file__).resolve().parents[1]
D1, D2 = '2026-03-02', '2026-03-03'


def event(eid, actor, day, kind, hour=1, country='IL'):
    return {'id': eid, 'actor': actor, 'ts': epoch(f'{day}T{hour:02d}:00:00Z'), 'kind': kind, 'country': country,
            'source_ip': '192.0.2.1', 'resource': 'identity'}


def records(*payloads):
    return [(line, payload, json.dumps(payload)) for line, payload in enumerate(payloads, 1)]


APP = [event('e1', 'u1', D1, 'login_success', 1), event('e2', 'u1', D1, 'login_failure', 2),
       event('e5', 'u2', D2, 'login_success', 1), event('e6', 'u2', D2, 'login_success', 2),
       event('e7', 'u3', D2, 'login_failure', 3)]
GATEWAY = [event('e3', 'u2', D1, 'login_failure', 3), event('e4', 'u1', D1, 'secret_read', 4),
           event('e8', 'u3', D2, 'login_success', 4)]
STORED_SQL = ('SELECT f.event_id, a.actor_id, s.source_name, f.date_key, f.ts, f.kind, f.country FROM fact_event f '
              'JOIN dim_actor a ON a.actor_key = f.actor_key JOIN dim_source s ON s.source_key = f.source_key '
              'ORDER BY f.event_id')


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def open(self, name='w.db'):
        conn = connect(self.dir / name)
        self.addCleanup(conn.close)
        create_schema(conn)
        return conn

    def fixture(self, name='w.db'):
        conn = self.open(name)
        load(conn, screen({'app_jsonl': records(*APP), 'gateway_csv': records(*GATEWAY)}))
        return conn

    def generated(self):
        manifest = generate(self.dir / 'raw')
        batch = screen(read_sources(self.dir / 'raw'))
        conn = self.open()
        load(conn, batch)
        return manifest, batch, conn


class ScreeningTests(Workspace):
    def test_each_rejection_reason(self):
        good = APP[0]
        cases = [(None, 'malformed_record'), ([1], 'malformed_record'),
                 ({**good, 'actor': ''}, 'missing_value'),
                 ({k: v for k, v in good.items() if k != 'country'}, 'missing_value'),
                 ({**good, 'kind': 'port_scan'}, 'invalid_event'), ({**good, 'ts': True}, 'invalid_event'),
                 ({**good, 'ts': '5'}, 'invalid_event'), ({**good, 'ts': 5}, 'invalid_event'),
                 ({**good, 'extra': 'x'}, 'invalid_event')]
        for payload, reason in cases:
            with self.subTest(payload=payload):
                batch = screen({'app_jsonl': records(payload)})
                self.assertEqual(batch.events, [])
                self.assertEqual(batch.rejection_counts(), {reason: 1})
        with self.assertRaises(ValueError):
            screen({'unregistered': []})

    def test_duplicates_removed_and_every_conflicting_version_quarantined(self):
        a, b = APP[0], APP[1]
        batch = screen({'app_jsonl': records(b, a, a), 'gateway_csv': records(a, {**b, 'country': 'US'})})
        self.assertEqual([e['id'] for e in batch.events], ['e1'])
        self.assertEqual(batch.duplicates_removed, 2)
        self.assertEqual(batch.rejection_counts(), {'conflicting_duplicate': 2})
        self.assertEqual(batch.origin['e1'], 'app_jsonl')

    def test_csv_reader_header_and_cells(self):
        path = self.dir / 'x.csv'
        path.write_text('id,actor\n1,u\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            list(read_csv(path))
        header = 'id,actor,ts,kind,country,source_ip,resource\n'
        path.write_text(header + 'a,u,1772413200,pod_exec,IL,192.0.2.1,identity\n'
                        'b,u,soon,pod_exec,IL,192.0.2.1,identity\nc,u\n', encoding='utf-8')
        rows = list(read_csv(path))
        self.assertEqual(rows[0][1]['ts'], 1772413200)
        batch = screen({'gateway_csv': rows})
        self.assertEqual(batch.rejection_counts(), {'invalid_event': 1, 'missing_value': 1})

    def test_generated_sources_match_manifest(self):
        manifest = generate(self.dir / 'raw')
        batch = screen(read_sources(self.dir / 'raw'))
        self.assertEqual(batch.rejection_counts(), manifest['expected_rejections'])
        self.assertEqual(len(batch.events), manifest['expected_accepted'])
        self.assertEqual(batch.duplicates_removed, manifest['expected_duplicates'])
        with self.assertRaises(ValueError):
            generate(self.dir / 'raw', days=0)


class LoadTests(Workspace):
    def test_reload_changes_nothing(self):
        _, batch, conn = self.generated()
        before = conn.execute(STORED_SQL).fetchall()
        again = load(conn, batch)
        self.assertEqual((again['inserted'], again['conflicts'], again['rejected_recorded']), (0, 0, 0))
        self.assertEqual(again['unchanged'], len(batch.events))
        self.assertEqual(conn.execute(STORED_SQL).fetchall(), before)

    def test_out_of_order_overlapping_batches_reach_the_same_state(self):
        expected = self.fixture('all.db').execute(STORED_SQL).fetchall()
        conn = self.open('split.db')
        load(conn, screen({'app_jsonl': records(*APP[2:], APP[0])}))
        load(conn, screen({'gateway_csv': records(*reversed(GATEWAY))}))
        stats = load(conn, screen({'app_jsonl': records(*APP[:2])}))
        self.assertEqual((stats['inserted'], stats['unchanged']), (1, 1))
        self.assertEqual(conn.execute(STORED_SQL).fetchall(), expected)

    def test_later_change_to_a_stored_event_is_rejected(self):
        conn = self.fixture()
        changed = screen({'app_jsonl': records({**APP[0], 'country': 'US'})})
        self.assertEqual(load(conn, changed)['conflicts'], 1)
        self.assertEqual(conn.execute("SELECT country FROM fact_event WHERE event_id = 'e1'").fetchone()[0], 'IL')
        self.assertEqual(load(conn, changed)['rejected_recorded'], 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM etl_rejected WHERE reason = 'conflicting_duplicate'")
                         .fetchone()[0], 1)

    def test_constraint_failure_rolls_back_the_whole_batch(self):
        conn = self.fixture()
        new, bad = event('n1', 'u9', D1, 'pod_exec', 5), event('n2', 'u9', D1, 'not_a_kind', 6)
        broken = Batch([new, bad], {'n1': 'app_jsonl', 'n2': 'app_jsonl'}, [], 0, 2)
        with self.assertRaises(sqlite3.IntegrityError):
            load(conn, broken)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM fact_event').fetchone()[0], 8)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM dim_actor WHERE actor_id = 'u9'").fetchone()[0], 0)
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO fact_event VALUES ('z', 999, 1, ?, 1, 'pod_exec', 'IL', 'ip', 'r')", (D1,))


class CheckTests(Workspace):
    def test_clean_partitions_pass(self):
        manifest, _, conn = self.generated()
        for index, day in enumerate(manifest['partitions']):
            results = run_checks(conn, day)
            self.assertEqual([r['check'] for r in results], list(CHECK_NAMES))
            self.assertEqual([r for r in results if r['status'] == 'fail'], [], day)
            volume = next(r for r in results if r['check'] == 'volume_anomaly')
            self.assertEqual(volume['status'], 'skipped' if index == 0 else 'pass')

    def test_each_defect_fails_exactly_its_check(self):
        manifest, _, conn = self.generated()
        last = manifest['partitions'][-1]
        for defect, expected in DEFECTS.items():
            with self.subTest(defect=defect):
                copy = connect(self.dir / f'{defect}.db')
                self.addCleanup(copy.close)
                conn.backup(copy)
                self.assertEqual(inject_defect(copy, defect, last), expected)
                failed = [r['check'] for r in run_checks(copy, last) if r['status'] == 'fail']
                self.assertEqual(failed, [expected])
        with self.assertRaises(ValueError):
            inject_defect(conn, 'meteor', last)

    def test_reference_time_and_invalid_input(self):
        manifest, _, conn = self.generated()
        last = manifest['partitions'][-1]
        late = {r['check']: r['status'] for r in run_checks(conn, last, '2026-03-20T06:00:00Z')}
        self.assertEqual(late['freshness_lag_hours'], 'fail')
        empty = {r['check']: r['status'] for r in run_checks(conn, '2030-01-01')}
        self.assertEqual((empty['volume_anomaly'], empty['freshness_lag_hours']), ('fail', 'fail'))
        for day, as_of in (("2026-03-02' OR 1=1", None), ('2026-13-01', None), (last, 'tomorrow')):
            with self.subTest(day=day, as_of=as_of), self.assertRaises(ValueError):
                run_checks(conn, day, as_of)


class MetricTests(Workspace):
    def test_hand_computed_values(self):
        conn = self.fixture()
        self.assertEqual(run_metric(conn, 'daily_events_by_source')['rows'], [
            [D1, 'app_jsonl', 2, 0.5, None], [D1, 'gateway_csv', 2, 0.5, None],
            [D2, 'app_jsonl', 3, 0.75, 1], [D2, 'gateway_csv', 1, 0.25, -1]])
        self.assertEqual(run_metric(conn, 'daily_login_failure_rate')['rows'], [
            [D1, 0, 2, 3, 0.6667, 0.6667], [D2, 1, 1, 4, 0.25, 0.4583]])
        self.assertEqual(run_metric(conn, 'top_actors_by_day')['rows'], [
            [D1, 1, 'u1', 3], [D1, 2, 'u2', 1], [D2, 1, 'u2', 2], [D2, 2, 'u3', 2]])
        with self.assertRaises(ValueError):
            run_metric(conn, 'fact_event; DROP TABLE fact_event')

    def test_index_changes_query_plan(self):
        conn = self.fixture()
        for _ in range(2):
            plan = compare_index_plans(conn, D1)
            self.assertFalse(any(INDEX_NAME in d for d in plan['before']), plan)
            self.assertTrue(any(INDEX_NAME in d for d in plan['after']), plan)


def call(server, name, arguments):
    return server.handle({'jsonrpc': '2.0', 'id': 7, 'method': 'tools/call',
                          'params': {'name': name, 'arguments': arguments}})


def ready(server):
    server.handle({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}})
    server.handle({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    return server


class ToolServerTests(Workspace):
    def test_closed_tool_list_and_calls(self):
        self.fixture()
        server = ready(LogWarehouseMCPServer(self.dir / 'w.db'))
        listed = server.handle({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})['result']['tools']
        self.assertEqual([t['name'] for t in listed], ['quality_checks', 'metric', 'search_dictionary'])
        metric = call(server, 'metric', {'name': 'top_actors_by_day'})['result']
        self.assertEqual(metric['structuredContent']['rows'][0], [D1, 1, 'u1', 3])
        checks = call(server, 'quality_checks', {'partition_date': D2})['result']
        self.assertEqual(len(checks['structuredContent']['checks']), len(CHECK_NAMES))
        for name, arguments in (('metric', {'name': 'unknown'}), ('sql_query', {'sql': 'SELECT 1'}),
                                ('quality_checks', {'partition_date': 'today'}),
                                ('search_dictionary', {'query': 'x', 'k': 50}), (['metric'], {})):
            with self.subTest(name=name, arguments=arguments):
                self.assertEqual(call(server, name, arguments)['error']['code'], -32602)

    def test_dictionary_retrieval_hit_miss_and_invalid(self):
        server = ready(LogWarehouseMCPServer(self.dir / 'unused.db'))
        hit = call(server, 'search_dictionary', {'query': 'freshness reference time', 'k': 1})['result']
        self.assertEqual(hit['structuredContent']['matches'][0]['id'], 'check:freshness_lag_hours')
        miss = call(server, 'search_dictionary', {'query': 'zebra giraffe'})['result']
        self.assertEqual(miss['structuredContent']['matches'], [])
        self.assertTrue(call(server, 'search_dictionary', {'query': '   '})['result']['isError'])
        for name in tuple(METRICS) + tuple(CHECK_NAMES):
            self.assertTrue(any(key.endswith(':' + name) for key in DICTIONARY), name)

    def test_database_failures_are_tool_errors_in_both_servers(self):
        sqlite3.connect(self.dir / 'empty.db').close()
        log = ready(LogWarehouseMCPServer(self.dir / 'empty.db'))
        self.assertTrue(call(log, 'metric', {'name': 'top_actors_by_day'})['result']['isError'])
        missing = ready(LogWarehouseMCPServer(self.dir / 'absent.db'))
        self.assertTrue(call(missing, 'quality_checks', {'partition_date': D1})['result']['isError'])
        sports = ready(WarehouseMCPServer(self.dir / 'empty.db'))
        self.assertTrue(call(sports, 'quality_report', {'partition_date': D1})['result']['isError'])
        self.assertEqual(call(sports, {'a': 1}, {})['error']['code'], -32602)

    def test_stdio_round_trip(self):
        self.fixture()
        messages = [{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}},
                    {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                    {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call',
                     'params': {'name': 'metric', 'arguments': {'name': 'daily_events_by_source'}}}]
        done = subprocess.run([sys.executable, '-m', 'portfolio.log_warehouse.mcp_server', '--db',
                               str(self.dir / 'w.db')], input=''.join(json.dumps(m) + '\n' for m in messages),
                              capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stderr)
        responses = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual(responses[0]['result']['serverInfo']['name'], 'log-event-warehouse')
        self.assertEqual(len(responses[1]['result']['structuredContent']['rows']), 4)


class UndecodableInputTests(Workspace):
    """Regression: an oversized integer literal raises ValueError, not JSONDecodeError."""

    OVERSIZED = '{"ts": ' + '9' * 5000 + '}'

    def test_readers_record_the_line_and_continue(self):
        path = self.dir / 'x.jsonl'
        path.write_text(self.OVERSIZED + '\n' + json.dumps(APP[0]) + '\n', encoding='utf-8')
        batch = screen({'app_jsonl': list(read_log_jsonl(path))})
        self.assertEqual([e['id'] for e in batch.events], ['e1'])
        self.assertEqual(batch.rejection_counts(), {'malformed_record': 1})
        rows = list(read_sports_jsonl(path))
        self.assertEqual(rows[0][1].reason, 'malformed_record')
        self.assertEqual(rows[1], (2, APP[0]))

    def test_tool_server_answers_parse_error_and_keeps_serving(self):
        ping = json.dumps({'jsonrpc': '2.0', 'id': 2, 'method': 'ping'})
        out = io.StringIO()
        LogWarehouseMCPServer(self.dir / 'unused.db').serve(io.StringIO(self.OVERSIZED + '\n' + ping + '\n'), out)
        first, second = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(first['error']['code'], -32700)
        self.assertEqual(second['result'], {})


class CommandLineTests(Workspace):
    def cli(self, *extra):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return cli_main(['--out', str(self.dir), *extra])

    def summary(self):
        return json.loads((self.dir / 'summary.json').read_text(encoding='utf-8'))

    def test_clean_rerun_defect_and_stale_reference(self):
        self.assertEqual(self.cli(), 0)
        self.assertEqual(self.summary()['load']['first']['inserted'], 319)
        self.assertIn('## Daily data-quality checks', (self.dir / 'REPORT.md').read_text(encoding='utf-8'))
        self.assertTrue((self.dir / 'daily_events.svg').read_text(encoding='utf-8').startswith('<svg'))
        self.assertEqual(self.cli(), 0)
        self.assertEqual(self.summary()['load']['first']['inserted'], 0)
        self.assertEqual(self.cli('--inject-defect', 'orphan_actor'), 1)
        self.assertEqual(self.summary()['failed_checks'], [['2026-03-05', 'referential_integrity']])
        self.assertEqual(self.cli(), 0)  # only the copy was corrupted
        self.assertEqual(self.cli('--as-of', '2026-03-09T06:00:00Z'), 1)
        self.assertEqual(self.summary()['failed_checks'], [['2026-03-05', 'freshness_lag_hours']])

    def test_different_data_in_the_same_warehouse_is_reported(self):
        self.assertEqual(self.cli(), 0)
        self.assertEqual(self.cli('--seed', '7'), 1)
        self.assertTrue(any('conflict' in p for p in self.summary()['integrity_problems']))

    def test_invalid_arguments_exit_with_usage_error(self):
        for extra in (('--days', '0'), ('--as-of', 'soon'), ('--inject-defect', 'meteor')):
            with self.subTest(extra=extra):
                with self.assertRaises(SystemExit) as caught:
                    self.cli(*extra)
                self.assertEqual(caught.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
