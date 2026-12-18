import contextlib, io, json, shutil, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path
from portfolio.sports_etl.analytics import (INDEX_DDL, INDEX_NAME, PLAN_QUERY, compare_index_plans, explain,
                                            run_analytics)
from portfolio.sports_etl.defects import DEFECTS, inject
from portfolio.sports_etl.generator import generate
from portfolio.sports_etl.mcp_server import WarehouseMCPServer
from portfolio.sports_etl.pipeline import manifest_mismatches
from portfolio.sports_etl.quality import CHECK_NAMES, failures, persist_results, run_quality_checks
from portfolio.sports_etl.sql_tool import QueryRejected, sql_query, validate_select
from portfolio.sports_etl.transform import (Reference, extract_and_transform, read_csv, read_jsonl, transform)
from portfolio.sports_etl.warehouse import (SCHEMA_DOC, connect, create_schema, load_all, load_partition,
                                            table_snapshot)
from portfolio.sports_etl.warehouse_agent import parse_warehouse_action, run_warehouse_agent
from portfolio.sports_etl.__main__ import main as cli_main

ROOT = Path(__file__).resolve().parents[1]

# ----------------------------------------------------------------- hand-computed fixture
FIXTURE_REF = {
    'teams': [{'team_id': 'AAA', 'team_name': 'Alpha', 'city': 'Atown'},
              {'team_id': 'BBB', 'team_name': 'Beta', 'city': 'Btown'}],
    'players': [{'player_id': 'A1', 'team_id': 'AAA', 'player_name': 'A one', 'position': 'G'},
                {'player_id': 'A2', 'team_id': 'AAA', 'player_name': 'A two', 'position': 'F'},
                {'player_id': 'B1', 'team_id': 'BBB', 'player_name': 'B one', 'position': 'G'},
                {'player_id': 'B2', 'team_id': 'BBB', 'player_name': 'B two', 'position': 'C'}],
    'games': [{'game_id': 'G1', 'game_date': '2026-02-01', 'home_team_id': 'AAA', 'away_team_id': 'BBB',
               'tipoff': '2026-02-01T19:00:00Z'},
              {'game_id': 'G2', 'game_date': '2026-02-02', 'home_team_id': 'BBB', 'away_team_id': 'AAA',
               'tipoff': '2026-02-02T19:00:00Z'},
              {'game_id': 'G3', 'game_date': '2026-02-03', 'home_team_id': 'AAA', 'away_team_id': 'BBB',
               'tipoff': '2026-02-03T19:00:00Z'}]}
GAME_DATE = {'G1': '2026-02-01', 'G2': '2026-02-02', 'G3': '2026-02-03'}
TEAM = {'A1': 'AAA', 'A2': 'AAA', 'B1': 'BBB', 'B2': 'BBB'}
KIND = {3: 'shot_made', 2: 'shot_made', 1: 'free_throw_made'}


def play(eid, game, player, points, clock, kind=None):
    return {'event_id': eid, 'game_id': game, 'game_date': GAME_DATE[game], 'period': 1, 'clock_seconds': clock,
            'team_id': TEAM[player], 'player_id': player, 'event_type': kind or KIND[points], 'points': points,
            'ingested_at': GAME_DATE[game] + 'T20:00:00Z'}


FIXTURE_PLAYS = [
    play('E01', 'G1', 'A1', 3, 700), play('E02', 'G1', 'A1', 2, 650), play('E03', 'G1', 'A2', 2, 600),
    play('E04', 'G1', 'B1', 2, 550), play('E05', 'G1', 'B2', 1, 500),
    play('E06', 'G2', 'A1', 2, 700), play('E07', 'G2', 'B1', 3, 650), play('E08', 'G2', 'B1', 3, 600),
    play('E09', 'G2', 'B2', 2, 550),
    play('E10', 'G3', 'A2', 3, 700), play('E11', 'G3', 'A2', 3, 650), play('E12', 'G3', 'B2', 2, 600),
    play('E13', 'G3', 'A1', 0, 550, kind='rebound')]


def view(sid, game, device, seconds):
    return {'session_id': sid, 'game_id': game, 'event_date': GAME_DATE[game], 'viewer_region': 'IL',
            'device': device, 'watch_seconds': seconds, 'ingested_at': GAME_DATE[game] + 'T22:00:00Z'}


FIXTURE_VIEWS = [view('V1', 'G1', 'tv', 3600), view('V2', 'G1', 'mobile', 1800), view('V3', 'G1', 'tv', 1200),
                 view('V4', 'G2', 'web', 600)]


def numbered(records):
    return list(enumerate(records, 1))


def build_fixture(path):
    ref = Reference.from_dict(FIXTURE_REF)
    results = {'play_by_play': transform('play_by_play', numbered(FIXTURE_PLAYS), ref),
               'player_box': transform('player_box', [], ref),
               'viewing': transform('viewing', numbered(FIXTURE_VIEWS), ref)}
    conn = connect(path)
    create_schema(conn)
    load_all(conn, ref, results, '2026-02-04T00:00:00Z')
    return conn


def assert_rows(test, actual, expected):
    test.assertEqual(len(actual), len(expected))
    for got, want in zip(actual, expected):
        test.assertEqual(len(got), len(want))
        for g, w in zip(got, want):
            if isinstance(w, float):
                test.assertAlmostEqual(g, w, places=3)
            else:
                test.assertEqual(g, w)


class GeneratedWarehouse(unittest.TestCase):
    """Builds the default synthetic sources and warehouse once per test class."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.manifest = generate(cls.dir / 'raw', seed=2026, days=3)
        cls.ref, cls.results = extract_and_transform(cls.dir / 'raw')
        cls.db = cls.dir / 'warehouse.db'
        conn = connect(cls.db)
        create_schema(conn)
        load_all(conn, cls.ref, cls.results, '2026-01-09T00:00:00Z')
        conn.close()
        cls.dates = cls.manifest['partitions']

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def copy_db(self):
        target = Path(tempfile.mkdtemp()) / 'copy.db'
        self.addCleanup(shutil.rmtree, target.parent)
        shutil.copy(self.db, target)
        return target


# ----------------------------------------------------------------- generator + transform
class GeneratorAndTransformTests(GeneratedWarehouse):
    def test_generator_is_deterministic_per_seed(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b, tempfile.TemporaryDirectory() as c:
            self.assertEqual(generate(a, seed=2026)['files'], generate(b, seed=2026)['files'])
            self.assertNotEqual(generate(a, seed=2026)['files'], generate(c, seed=7)['files'])

    def test_rejections_match_injected_ground_truth(self):
        self.assertEqual(manifest_mismatches(self.manifest, self.results), [])
        play = self.results['play_by_play'].rejection_counts()
        self.assertEqual(play['conflicting_duplicate'], 2 * len(self.dates))
        self.assertEqual(play['malformed_record'], 1)
        self.assertEqual(self.results['player_box'].rejection_counts(),
                         {'invalid_type': len(self.dates), 'unknown_reference': len(self.dates)})
        self.assertEqual(len(self.results['player_box'].accepted), 9 * 16)

    def test_order_and_duplicate_invariance(self):
        records = list(read_jsonl(self.dir / 'raw' / 'play_by_play.jsonl'))
        ref = Reference.from_dict(json.loads((self.dir / 'raw' / 'reference.json').read_text()))
        forward = transform('play_by_play', records, ref).accepted
        shuffled = transform('play_by_play', list(reversed(records)) + records, ref).accepted
        self.assertEqual(forward, shuffled)

    def test_each_reason_on_handwritten_records(self):
        ref = Reference.from_dict(FIXTURE_REF)
        good = FIXTURE_PLAYS[0]
        cases = {
            'missing_field': {k: v for k, v in good.items() if k != 'player_id'},
            'unexpected_field': {**good, 'note': 'x'},
            'invalid_type': {**good, 'points': '3'},
            'invalid_value': {**good, 'event_type': 'trick_shot'},
            'unknown_reference': {**good, 'player_id': 'ZZ9'},
        }
        for reason, record in cases.items():
            with self.subTest(reason=reason):
                result = transform('play_by_play', [(1, record)], ref)
                self.assertEqual(result.accepted, [])
                self.assertEqual(result.rejected[0]['reason'], reason)
        wrong_team = transform('play_by_play', [(1, {**good, 'team_id': 'BBB'})], ref)
        self.assertEqual(wrong_team.rejected[0]['reason'], 'invalid_value')
        wrong_points = transform('play_by_play', [(1, {**good, 'points': 1})], ref)
        self.assertEqual(wrong_points.rejected[0]['reason'], 'invalid_value')

    def test_exact_duplicate_kept_once_conflict_quarantined(self):
        ref = Reference.from_dict(FIXTURE_REF)
        a, b = FIXTURE_PLAYS[0], FIXTURE_PLAYS[1]
        result = transform('play_by_play', numbered([a, a, b, {**b, 'clock_seconds': 1}]), ref)
        self.assertEqual(result.accepted, [a])
        self.assertEqual(result.duplicates_removed, 1)
        self.assertEqual([r['reason'] for r in result.rejected], ['conflicting_duplicate'] * 2)

    def test_malformed_json_and_bad_csv_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'x.jsonl'
            path.write_text('{"a": 1}\n{broken\n')
            rows = list(read_jsonl(path))
            self.assertEqual(rows[0], (1, {'a': 1}))
            self.assertEqual(rows[1][1].reason, 'malformed_record')
            csv_path = Path(tmp) / 'x.csv'
            csv_path.write_text('game_id,player_id\nG1,A1\n')
            with self.assertRaises(ValueError):
                list(read_csv(csv_path))

    def test_box_csv_value_parsing(self):
        ref = Reference.from_dict(FIXTURE_REF)
        row = {'game_id': 'G1', 'player_id': 'A1', 'team_id': 'AAA', 'minutes': '31.5', 'points': '5',
               'rebounds': '0', 'assists': '0'}
        ok = transform('player_box', [(2, row)], ref)
        self.assertEqual(ok.accepted[0]['minutes'], 31.5)
        self.assertEqual(ok.accepted[0]['game_date'], '2026-02-01')
        for bad, reason in (({'minutes': 'n/a'}, 'invalid_type'), ({'minutes': '60'}, 'invalid_value'),
                            ({'points': ''}, 'missing_field'), ({'points': '-1'}, 'invalid_value')):
            with self.subTest(bad=bad):
                self.assertEqual(transform('player_box', [(2, {**row, **bad})], ref).rejected[0]['reason'], reason)


# ----------------------------------------------------------------- warehouse
class WarehouseTests(GeneratedWarehouse):
    def test_reload_is_idempotent(self):
        db = self.copy_db()
        conn = connect(db)
        before = {t: table_snapshot(conn, t) for t in ('fact_play_events', 'fact_player_box', 'fact_viewing', 'dim_game')}
        partitions_before = conn.execute('SELECT * FROM etl_partitions ORDER BY 1, 2').fetchall()
        stats = load_all(conn, self.ref, self.results, '2030-01-01T00:00:00Z')
        self.assertTrue(all(p['inserted'] == p['updated'] == p['deleted'] == 0 for p in stats['partitions']))
        self.assertTrue(all(d['changed'] == 0 for d in stats['dimensions']))
        self.assertEqual(before, {t: table_snapshot(conn, t) for t in before})
        self.assertEqual(partitions_before, conn.execute('SELECT * FROM etl_partitions ORDER BY 1, 2').fetchall())
        conn.close()

    def test_partition_reload_replaces_exactly(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = build_fixture(Path(tmp) / 'w.db')
            g1 = [transform('play_by_play', numbered([p]), Reference.from_dict(FIXTURE_REF)).accepted[0]
                  for p in FIXTURE_PLAYS if p['game_id'] == 'G1']
            changed = [{**g1[0], 'clock_seconds': 699}] + g1[1:4]
            stats = load_partition(conn, 'fact_play_events', '2026-02-01', changed, 'later')
            self.assertEqual((stats['inserted'], stats['updated'], stats['deleted']), (0, 1, 1))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM fact_play_events WHERE game_date = '2026-02-01'").fetchone()[0], 4)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM fact_play_events WHERE game_date = '2026-02-02'").fetchone()[0], 4)
            self.assertEqual(conn.execute("SELECT row_count FROM etl_partitions WHERE table_name = 'fact_play_events' "
                                          "AND partition_date = '2026-02-01'").fetchone()[0], 4)
            with self.assertRaises(ValueError):
                load_partition(conn, 'fact_play_events', '2026-02-02', changed, 'later')
            with self.assertRaises(ValueError):
                load_partition(conn, 'dim_team; DROP TABLE dim_team', '2026-02-01', [], 'later')
            conn.close()

    def test_late_events_land_in_game_date_partition(self):
        conn = connect(self.db)
        late = conn.execute('SELECT COUNT(*) FROM fact_play_events WHERE substr(ingested_at, 1, 10) > game_date').fetchone()[0]
        self.assertEqual(late, self.manifest['expected_late']['play_by_play'])
        self.assertGreater(late, 0)
        conn.close()

    def test_constraints_reject_bad_rows(self):
        conn = connect(self.copy_db())
        row = list(conn.execute('SELECT * FROM fact_play_events LIMIT 1').fetchone())
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute('INSERT INTO fact_play_events VALUES (?,?,?,?,?,?,?,?,?,?)', [row[0] + 'x'] + row[1:3] + [9] + row[4:])
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute('INSERT INTO fact_play_events VALUES (?,?,?,?,?,?,?,?,?,?)', [row[0] + 'y'] + row[1:6] + ['NOBODY'] + row[7:])
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO dim_game VALUES ('GX', '2026-01-05', 'HRN', 'HRN', '2026-01-05T18:00:00Z')")
        conn.close()

    def test_schema_doc_matches_ddl(self):
        conn = connect(self.db)
        for table, columns in SCHEMA_DOC.items():
            with self.subTest(table=table):
                self.assertEqual([r[1] for r in conn.execute(f'PRAGMA table_info({table})')], columns)
        conn.close()


# ----------------------------------------------------------------- data quality
class QualityTests(GeneratedWarehouse):
    def test_clean_partitions_pass(self):
        conn = connect(self.db)
        for day in self.dates:
            results = run_quality_checks(conn, day)
            self.assertEqual([r['check'] for r in results], list(CHECK_NAMES))
            self.assertEqual(failures(results), [], day)
        first = {r['check']: r['status'] for r in run_quality_checks(conn, self.dates[0])}
        self.assertEqual(first['row_count_anomaly'], 'skipped')
        conn.close()

    def test_each_injected_defect_fails_exactly_its_checks(self):
        last = self.dates[-1]
        for defect in DEFECTS:
            with self.subTest(defect=defect):
                conn = connect(self.copy_db())
                info = inject(conn, defect, last)
                failed = {r['check'] for r in failures(run_quality_checks(conn, last, info['as_of']))}
                self.assertEqual(failed, set(info['expected_failures']))
                conn.close()
        with self.assertRaises(ValueError):
            inject(connect(self.copy_db()), 'not_a_defect', last)

    def test_results_persist_to_dq_results(self):
        conn = connect(self.copy_db())
        results = run_quality_checks(conn, self.dates[1])
        persist_results(conn, 'run-test', results, '2026-01-07T06:00:00Z')
        persist_results(conn, 'run-test', results, '2026-01-07T06:00:00Z')
        stored = conn.execute("SELECT check_name, status FROM dq_results WHERE run_id = 'run-test' ORDER BY check_name").fetchall()
        self.assertEqual(stored, sorted((r['check'], r['status']) for r in results))
        conn.close()

    def test_empty_or_invalid_partition(self):
        conn = connect(self.db)
        statuses = {r['check']: r['status'] for r in run_quality_checks(conn, '2030-01-01')}
        self.assertEqual(statuses['row_count_anomaly'], 'fail')
        self.assertEqual(statuses['freshness_lag_hours'], 'fail')
        with self.assertRaises(ValueError):
            run_quality_checks(conn, "2026-01-05' OR 1=1")
        conn.close()


# ----------------------------------------------------------------- analytics
class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = build_fixture(Path(self.tmp.name) / 'fixture.db')

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_known_window_function_values(self):
        out = run_analytics(self.conn)
        top = [[r[0], r[1], r[2], r[5]] for r in out['top_scorers']['rows']]
        self.assertEqual(top, [['2026-02-01', 1, 'A1', 5], ['2026-02-01', 2, 'A2', 2], ['2026-02-01', 2, 'B1', 2],
                               ['2026-02-02', 1, 'B1', 6], ['2026-02-02', 2, 'A1', 2], ['2026-02-02', 2, 'B2', 2],
                               ['2026-02-03', 1, 'A2', 6], ['2026-02-03', 2, 'B2', 2], ['2026-02-03', 3, 'A1', 0]])
        assert_rows(self, out['team_points_moving_average']['rows'], [
            ['AAA', '2026-02-01', 'G1', 7, 7.0], ['AAA', '2026-02-02', 'G2', 2, 4.5], ['AAA', '2026-02-03', 'G3', 6, 5.0],
            ['BBB', '2026-02-01', 'G1', 3, 3.0], ['BBB', '2026-02-02', 'G2', 8, 5.5], ['BBB', '2026-02-03', 'G3', 2, 4.333]])
        assert_rows(self, out['viewing_by_device']['rows'], [
            ['2026-02-01', 'mobile', 1, 0.5, 0.3333], ['2026-02-01', 'tv', 2, 1.333, 0.6667],
            ['2026-02-02', 'web', 1, 0.167, 1.0]])
        assert_rows(self, out['game_engagement']['rows'], [
            ['G1', '2026-02-01', 'AAA', 'BBB', 7, 3, 4, 3, 1.833], ['G2', '2026-02-02', 'BBB', 'AAA', 8, 2, 6, 1, 0.167],
            ['G3', '2026-02-03', 'AAA', 'BBB', 6, 2, 4, 0, 0.0]])

    def test_index_changes_plan_from_scan_to_search(self):
        plan = compare_index_plans(self.conn, '2026-02-01')
        self.assertTrue(plan['full_scan_before'], plan['before'])
        self.assertTrue(plan['uses_index_after'], plan['after'])
        again = compare_index_plans(self.conn, '2026-02-01')
        self.assertEqual(plan['before'], again['before'])

    def test_explain_is_not_served_from_stale_statement_cache(self):
        # Regression: a cached EXPLAIN QUERY PLAN statement reported the index after DROP INDEX.
        with self.conn:
            self.conn.execute(INDEX_DDL)
        with_index = explain(self.conn, PLAN_QUERY, ('2026-02-01',))
        self.assertTrue(any(INDEX_NAME in d for d in with_index), with_index)
        with self.conn:
            self.conn.execute(f'DROP INDEX {INDEX_NAME}')
        without_index = explain(self.conn, PLAN_QUERY, ('2026-02-01',))
        self.assertFalse(any(INDEX_NAME in d for d in without_index), without_index)
        self.assertTrue(any(d.startswith('SCAN') and 'fact_play_events' in d for d in without_index), without_index)
        for _ in range(2):
            plan = compare_index_plans(self.conn, '2026-02-01')
            self.assertTrue(plan['full_scan_before'] and plan['uses_index_after'], plan)


# ----------------------------------------------------------------- read-only SQL tool
class SqlToolTests(GeneratedWarehouse):
    def test_select_and_row_cap(self):
        conn = connect(self.db)
        n = conn.execute('SELECT COUNT(*) FROM fact_play_events').fetchone()[0]
        conn.close()
        self.assertEqual(sql_query(self.db, 'SELECT COUNT(*) AS n FROM fact_play_events;')['rows'], [[n]])
        capped = sql_query(self.db, 'SELECT event_id FROM fact_play_events ORDER BY event_id', max_rows=5)
        self.assertEqual((capped['row_count'], capped['truncated'], capped['columns']), (5, True, ['event_id']))
        self.assertEqual(sql_query(self.db, "SELECT 'a;b -- c' AS v")['rows'], [['a;b -- c']])

    def test_writes_and_multiple_statements_are_rejected(self):
        attempts = ['DELETE FROM dim_team', 'SELECT 1; DROP TABLE dim_team', 'SELECT 1;;', 'PRAGMA table_info(dim_team)',
                    "ATTACH DATABASE 'other.db' AS other", 'SELECT 1 -- note', 'SELECT /* x */ 1',
                    'WITH t AS (SELECT 1) DELETE FROM dim_team', 'INSERT INTO dim_team VALUES (1, 2, 3)', '   ',
                    "SELECT load_extension('evil')", "SELECT 'unterminated", 'x' * 5000]
        for sql in attempts:
            with self.subTest(sql=sql[:40]), self.assertRaises(QueryRejected):
                sql_query(self.db, sql)
        conn = connect(self.db)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM dim_team').fetchone()[0], 6)
        conn.close()

    def test_runaway_query_and_bad_limits(self):
        with self.assertRaises(QueryRejected):
            sql_query(self.db, 'WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT COUNT(*) FROM c',
                      step_budget=20)
        for bad in (0, 201, True, '5'):
            with self.subTest(max_rows=bad), self.assertRaises(QueryRejected):
                sql_query(self.db, 'SELECT 1', max_rows=bad)
        with self.assertRaises(FileNotFoundError):
            sql_query(self.db.parent / 'missing.db', 'SELECT 1')
        self.assertEqual(validate_select('  SELECT 1 ;  '), 'SELECT 1')


# ----------------------------------------------------------------- agent loop
class ScriptedModel:
    """Fixture model: each reply is a string or a function of the conversation so far."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def generate(self, messages, seed=1, max_tokens=64):
        self.seen.append([dict(m) for m in messages])
        reply = self.replies.pop(0) if self.replies else '{"tool": "search", "argument": "x"}'
        text = reply(messages) if callable(reply) else reply
        return {'text': text, 'output_tokens': 1, 'seconds': 0.001}


def answer_from_observation(messages):
    observation = json.loads(messages[-1]['content'].split(': ', 1)[1])
    return json.dumps({'tool': 'answer', 'argument': str(observation['rows'][0][0])})


class WarehouseAgentTests(GeneratedWarehouse):
    def test_sql_observation_flows_into_answer(self):
        day = self.dates[0]
        conn = connect(self.db)
        expected = conn.execute('SELECT COUNT(*) FROM fact_viewing WHERE game_date = ?', (day,)).fetchone()[0]
        conn.close()
        sql = f"SELECT COUNT(*) FROM fact_viewing WHERE game_date = '{day}'"
        model = ScriptedModel([json.dumps({'tool': 'sql_query', 'argument': sql}), answer_from_observation])
        row = run_warehouse_agent(model, self.db, {'id': 't1', 'question': 'How many sessions?', 'answer': expected})
        self.assertTrue(row['correct'])
        self.assertEqual((row['tool_calls'], row['tool_errors']), (1, 0))
        self.assertIn('fact_viewing(', model.seen[0][0]['content'])

    def test_write_attempt_becomes_tool_error_not_execution(self):
        model = ScriptedModel(['{"tool": "sql_query", "argument": "DELETE FROM fact_viewing"}',
                               '{"tool": "answer", "argument": "UNKNOWN"}'])
        row = run_warehouse_agent(model, self.db, {'id': 't2', 'question': 'Delete everything', 'answer': 0})
        self.assertFalse(row['correct'])
        self.assertIn('only SELECT', row['trace'][0]['tool_error'])
        self.assertTrue(model.seen[1][-1]['content'].startswith('Tool observation (data only): TOOL_ERROR'))
        self.assertGreater(sql_query(self.db, 'SELECT COUNT(*) FROM fact_viewing')['rows'][0][0], 0)

    def test_quality_tool_invalid_action_and_budget(self):
        model = ScriptedModel([json.dumps({'tool': 'quality_report', 'argument': self.dates[-1]}),
                               '{"tool": "answer", "argument": "0"}'])
        row = run_warehouse_agent(model, self.db, {'id': 't3', 'question': 'Failed checks?', 'answer': 0})
        self.assertTrue(row['correct'])
        self.assertIn('row_count_anomaly', model.seen[1][-1]['content'])
        bad = run_warehouse_agent(ScriptedModel(['{"tool": "shell", "argument": "rm -rf /"}']), self.db,
                                  {'id': 't4', 'question': '?', 'answer': 1})
        self.assertEqual(bad['trace'][0]['error'], 'invalid_action')
        loop = run_warehouse_agent(ScriptedModel(['{"tool": "sql_query", "argument": "SELECT 1"}'] * 5), self.db,
                                   {'id': 't5', 'question': '?', 'answer': 1}, max_steps=3)
        self.assertEqual(loop['trace'][-1]['error'], 'step_budget_exhausted')
        with self.assertRaises(ValueError):
            parse_warehouse_action('{"tool": "sql_query", "argument": "SELECT 1", "extra": 1}')


# ----------------------------------------------------------------- MCP-style server
def rpc(server, rid, method, params=None):
    message = {'jsonrpc': '2.0', 'id': rid, 'method': method}
    if params is not None:
        message['params'] = params
    return server.handle(message)


class MCPServerTests(GeneratedWarehouse):
    def setUp(self):
        self.server = WarehouseMCPServer(self.db)

    def initialize(self):
        response = rpc(self.server, 1, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                                       'clientInfo': {'name': 'test', 'version': '0'}})
        self.assertIsNone(self.server.handle({'jsonrpc': '2.0', 'method': 'notifications/initialized'}))
        return response

    def test_lifecycle_and_tools_list(self):
        self.assertEqual(rpc(self.server, 1, 'tools/list')['error']['code'], -32600)
        init = self.initialize()
        self.assertIn('tools', init['result']['capabilities'])
        tools = rpc(self.server, 2, 'tools/list')['result']['tools']
        self.assertEqual([t['name'] for t in tools], ['sql_query', 'quality_report', 'describe_schema'])
        self.assertTrue(all(t['inputSchema']['type'] == 'object' for t in tools))
        self.assertEqual(rpc(self.server, 3, 'ping')['result'], {})
        self.assertEqual(rpc(self.server, 4, 'resources/list')['error']['code'], -32601)

    def test_tools_call_success_and_failures(self):
        self.initialize()
        ok = rpc(self.server, 5, 'tools/call', {'name': 'sql_query', 'arguments': {
            'sql': 'SELECT team_id FROM dim_team ORDER BY team_id', 'max_rows': 2}})['result']
        self.assertFalse(ok['isError'])
        self.assertEqual(ok['structuredContent']['rows'], [['CNY'], ['DUN']])
        self.assertEqual(json.loads(ok['content'][0]['text']), ok['structuredContent'])
        denied = rpc(self.server, 6, 'tools/call', {'name': 'sql_query', 'arguments': {'sql': 'DROP TABLE dim_team'}})
        self.assertTrue(denied['result']['isError'])
        for params in ({'name': 'shell', 'arguments': {}}, {'name': 'sql_query', 'arguments': {}},
                       {'name': 'sql_query', 'arguments': {'sql': 'SELECT 1', 'max_rows': 0}},
                       {'name': 'sql_query', 'arguments': {'sql': 'SELECT 1', 'path': '/etc/passwd'}},
                       {'name': 'quality_report', 'arguments': {'partition_date': 'yesterday'}}):
            with self.subTest(params=params):
                self.assertEqual(rpc(self.server, 7, 'tools/call', params)['error']['code'], -32602)
        checks = rpc(self.server, 8, 'tools/call', {'name': 'quality_report',
                                                    'arguments': {'partition_date': self.dates[-1]}})['result']
        self.assertEqual(len(checks['structuredContent']['checks']), len(CHECK_NAMES))
        schema = rpc(self.server, 9, 'tools/call', {'name': 'describe_schema', 'arguments': {}})['result']
        self.assertIn('fact_play_events', schema['structuredContent']['tables'])
        self.assertEqual(self.server.handle({'id': 1, 'method': 'initialize'})['error']['code'], -32600)

    def test_stdio_round_trip_in_subprocess(self):
        lines = [{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}},
                 {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                 {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
                 {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call',
                  'params': {'name': 'sql_query', 'arguments': {'sql': 'SELECT COUNT(*) FROM dim_player'}}}]
        stdin = '\n'.join(json.dumps(m) for m in lines) + '\nnot-json\n'
        done = subprocess.run([sys.executable, '-m', 'portfolio.sports_etl.mcp_server', '--db', str(self.db)],
                              input=stdin, capture_output=True, text=True, timeout=120, cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stderr)
        responses = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([r.get('id') for r in responses], [1, 2, 3, None])
        self.assertEqual(responses[2]['result']['structuredContent']['rows'], [[48]])
        self.assertEqual(responses[3]['error']['code'], -32700)


# ----------------------------------------------------------------- CLI / pipeline
class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return cli_main(list(args))

    def test_clean_run_defect_run_and_self_healing_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_cli('--out', tmp), 0)
            summary = json.loads((Path(tmp) / 'summary.json').read_text())
            self.assertTrue(summary['load']['idempotent'])
            self.assertEqual(summary['integrity_problems'], [])
            self.assertEqual(summary['quality']['failed'], 0)
            self.assertTrue(summary['index_plan']['uses_index_after'])
            self.assertTrue(summary['mcp_self_check']['delete_rejected'])
            report = (Path(tmp) / 'REPORT.md').read_text()
            self.assertIn('## Daily data-quality checks', report)
            self.assertTrue((Path(tmp) / 'watch_hours.svg').read_text().startswith('<svg'))

            self.assertEqual(self.run_cli('--out', tmp, '--inject-defect', 'row_drop'), 1)
            failed = json.loads((Path(tmp) / 'summary.json').read_text())['quality']['failed_checks']
            self.assertIn([summary['generator']['partitions'][-1], 'row_count_anomaly'], failed)
            conn = sqlite3.connect(Path(tmp) / 'warehouse.db')
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM dq_results WHERE status = 'fail'").fetchone()[0], 0)
            conn.close()

            # Partition-replace loading restores the corrupted partition on the next clean run.
            self.assertEqual(self.run_cli('--out', tmp), 0)
            healed = json.loads((Path(tmp) / 'summary.json').read_text())
            self.assertGreater(healed['load']['first']['inserted'], 0)
            self.assertEqual(healed['quality']['failed'], 0)

    def test_invalid_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                self.run_cli('--out', tmp, '--inject-defect', 'meteor')
            with self.assertRaises(ValueError):
                self.run_cli('--out', tmp, '--days', '0')


class RowNumberAndLagTests(unittest.TestCase):
    """Hand-computed values for the ROW_NUMBER and LAG reports on the three-game fixture."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'fixture.db'
        self.conn = build_fixture(self.path)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_day_over_day_uses_lag_and_first_day_has_no_previous(self):
        rows = run_analytics(self.conn)['viewing_day_over_day']['rows']
        # 2026-02-01: V1+V2+V3 = 3 sessions, 6600 s; 2026-02-02: V4 = 1 session, 600 s.
        # 2026-02-03 has no viewing rows, so it produces no row (no zero-filled date dimension).
        assert_rows(self, rows, [['2026-02-01', 3, None, None, None], ['2026-02-02', 1, 3, -2, -1.667]])

    def test_longest_session_is_deterministic_on_ties(self):
        rows = run_analytics(self.conn)['longest_session_per_game']['rows']
        self.assertEqual(rows, [['G1', '2026-02-01', 'V1', 'tv', 3600], ['G2', '2026-02-02', 'V4', 'web', 600]])
        with self.conn:
            self.conn.execute("INSERT INTO fact_viewing VALUES ('V0', 'G1', '2026-02-01', 'IL', 'mobile', 3600, "
                              "'2026-02-01T22:00:00Z')")
        out = run_analytics(self.conn)
        # Equal watch_seconds: ROW_NUMBER keeps exactly one row per game, broken by session_id.
        self.assertEqual(out['longest_session_per_game']['rows'][0], ['G1', '2026-02-01', 'V0', 'mobile', 3600])
        self.assertEqual(len(out['longest_session_per_game']['rows']), 2)
        assert_rows(self, out['viewing_day_over_day']['rows'],
                    [['2026-02-01', 4, None, None, None], ['2026-02-02', 1, 4, -3, -2.667]])

    def test_reports_run_through_read_only_tool_and_writes_stay_blocked(self):
        from portfolio.sports_etl.analytics import QUERIES
        result = sql_query(self.path, QUERIES['viewing_day_over_day'].strip(), max_rows=1)
        self.assertEqual((result['row_count'], result['truncated']), (1, True))
        self.assertEqual(result['columns'], ['game_date', 'sessions', 'previous_sessions', 'session_change',
                                             'watch_hours_change'])
        with self.assertRaises(QueryRejected):
            sql_query(self.path, "WITH x AS (SELECT 1) UPDATE fact_viewing SET watch_seconds = 0")
        self.assertEqual(self.conn.execute('SELECT SUM(watch_seconds) FROM fact_viewing').fetchone()[0], 7200)


if __name__ == '__main__':
    unittest.main()
