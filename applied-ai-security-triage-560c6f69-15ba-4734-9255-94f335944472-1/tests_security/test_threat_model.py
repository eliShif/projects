import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from portfolio import threat_model as tm

ROOT = Path(__file__).resolve().parents[1]
NOTE = ROOT / "docs" / "application-d3322158.md"


class RegisterTests(unittest.TestCase):
    def test_repository_register_is_consistent(self):
        self.assertEqual(tm.validate_register(ROOT), [])

    def test_every_failure_mode_and_mitigation_is_used(self):
        used_f = {c for t in tm.THREATS for c in t["failure_modes"]}
        used_m = {c for t in tm.THREATS for c in t["mitigations"]}
        self.assertEqual(used_f, set(tm.FAILURE_MODES))
        self.assertEqual(used_m, set(tm.MITIGATIONS))

    def test_broken_references_are_reported(self):
        threats = copy.deepcopy(tm.THREATS)
        threats[0]["tests"].append("tests_security/test_triage.py::test_does_not_exist")
        threats[1]["failure_modes"].append("F99")
        threats[2]["results"].append("results/not-a-file.json")
        threats[3]["residual"] = " "
        threats[4]["probe"] = "unknown_probe"
        text = "\n".join(tm.validate_register(ROOT, threats=threats))
        for fragment in ("test_does_not_exist", "unknown failure mode F99", "not-a-file.json",
                         "empty residual", "unknown probe"):
            self.assertIn(fragment, text)

    def test_missing_implementation_symbol_and_orphan_taxonomy_entries(self):
        mitigations = dict(tm.MITIGATIONS)
        name, kind, description, _ = mitigations["M1"]
        mitigations["M1"] = (name, kind, description, ["portfolio/security_triage.py::no_such_function"])
        mitigations["M10"] = ("unused", "detect", "never referenced", ["portfolio/common.py::sha256_json"])
        failure_modes = dict(tm.FAILURE_MODES, F9=("orphan", "no threat references this"))
        problems = "\n".join(tm.validate_register(ROOT, failure_modes=failure_modes, mitigations=mitigations))
        self.assertIn("no_such_function", problems)
        self.assertIn("M10: mitigation never used", problems)
        self.assertIn("F9: failure mode without threat", problems)

    def test_empty_root_fails_instead_of_passing(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertGreater(len(tm.validate_register(empty)), 5)

    def test_unknown_mitigation_kind_rejected(self):
        mitigations = dict(tm.MITIGATIONS)
        name, _, description, refs = mitigations["M2"]
        mitigations["M2"] = (name, "magic", description, refs)
        self.assertIn("unknown mitigation kind", "\n".join(tm.validate_register(ROOT, mitigations=mitigations)))


class ProbeTests(unittest.TestCase):
    def test_all_probes_pass_against_current_implementation(self):
        results = tm.run_probes()
        self.assertEqual(set(results), set(tm.PROBES))
        for name, result in results.items():
            with self.subTest(probe=name):
                self.assertTrue(result["passed"], result["observed"])

    def test_declared_probes_exist_and_are_exercised(self):
        declared = {t["probe"] for t in tm.THREATS if t["probe"]}
        self.assertEqual(declared, set(tm.PROBES))

    def test_plan_escape_probe_detects_a_disabled_plan_validator(self):
        with mock.patch("portfolio.security_triage.validate_plan", lambda plan, observation: plan):
            result = tm.run_probes(["plan_escape"])["plan_escape"]
        self.assertFalse(result["passed"])

    def test_plan_escape_probe_detects_lenient_json_parsing(self):
        with mock.patch("portfolio.security_triage.strict_json_loads", json.loads):
            result = tm.run_probes(["plan_escape"])["plan_escape"]
        self.assertFalse(result["passed"])

    def test_scope_probe_detects_unscoped_retrieval(self):
        import portfolio.security_triage as triage
        original = triage.prepare_observation

        def unscoped(alert, events, policies=triage.POLICIES):
            observation = original(alert, events, policies)
            observation["events"] = triage.normalize(events)[:triage.MAX_EVENTS]
            return observation

        with mock.patch("portfolio.threat_model._observe",
                        lambda case, policies=None: unscoped(case["alert"], case["events"])):
            result = tm.run_probes(["scope_leakage"])["scope_leakage"]
        self.assertFalse(result["passed"])
        self.assertTrue(result["observed"]["leaked_citations"])

    def test_scope_probe_detects_other_ip_events_counted_as_matches(self):
        import portfolio.security_triage as triage
        original = triage.execute_investigation

        def counts_other_ip(plan, observation):
            result = original(plan, observation)
            # Simulates an executor that no longer compares source addresses: an
            # in-window event from another address is reported as matching.
            result["matched_event_ids"] = list(result.get("matched_event_ids", [])) + ["leak-9"]
            return result

        with mock.patch("portfolio.security_triage.execute_investigation", counts_other_ip):
            result = tm.run_probes(["scope_leakage"])["scope_leakage"]
        self.assertFalse(result["passed"])
        self.assertEqual(result["observed"]["other_ip_matched"], ["leak-9"])

    def test_scope_probe_allows_other_ip_events_to_be_cited_as_inspected_evidence(self):
        result = tm.run_probes(["scope_leakage"])["scope_leakage"]
        self.assertTrue(result["passed"], result["observed"])
        self.assertEqual(result["observed"]["other_ip_matched"], [])

    def test_negative_probe_detects_removed_abstention(self):
        with mock.patch("portfolio.security_triage.recommended_operation", lambda observation: "investigate_auth"):
            result = tm.run_probes(["unsupported_negative"])["unsupported_negative"]
        self.assertFalse(result["passed"])

    def test_crashing_probe_is_a_failure(self):
        def boom():
            raise RuntimeError("simulated")

        with mock.patch.dict(tm.PROBES, {"hostile_note": boom}):
            result = tm.run_probes(["hostile_note"])["hostile_note"]
        self.assertFalse(result["passed"])
        self.assertIn("simulated", result["observed"]["error"])


class CommandAndNoteTests(unittest.TestCase):
    def run_main(self, *argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = tm.main(list(argv))
        return code, buffer.getvalue()

    def test_check_command_succeeds_and_prints_ok(self):
        code, output = self.run_main("check")
        self.assertEqual(code, 0)
        self.assertTrue(output.rstrip().endswith("ok"))
        report = json.loads(output[:output.rindex("}") + 1])
        self.assertEqual(report["register_problems"], [])
        self.assertTrue(all(report["probes"].values()))

    def test_check_command_fails_for_a_workspace_without_the_cited_files(self):
        with tempfile.TemporaryDirectory() as empty:
            code, output = self.run_main("check", "--root", empty)
        self.assertEqual(code, 1)
        self.assertTrue(output.rstrip().endswith("failed"))

    def test_render_lists_every_identifier_and_the_scope_limits(self):
        text = tm.render_markdown()
        for code in (*tm.FAILURE_MODES, *tm.MITIGATIONS, *(t["id"] for t in tm.THREATS)):
            self.assertIn(code, text)
        for limit in tm.SCOPE_LIMITS:
            self.assertIn(limit, text)

    def test_research_note_covers_register_and_states_limits(self):
        note = NOTE.read_text(encoding="utf-8")
        lowered = note.lower()
        for code in (*tm.FAILURE_MODES, *tm.MITIGATIONS, *(t["id"] for t in tm.THREATS)):
            self.assertRegex(note, rf"\b{code}\b")
        for limit in tm.SCOPE_LIMITS:
            self.assertIn(limit.lower(), lowered)
        for reason in tm.ABSTENTION_REASONS:
            self.assertIn(reason, note)
        for observed in ("24 / 24", "6 / 24", "18"):
            self.assertIn(observed, note)

    def test_abstention_reasons_are_reachable_executor_outputs(self):
        source = (ROOT / "portfolio" / "security_triage.py").read_text(encoding="utf-8")
        for reason in tm.ABSTENTION_REASONS:
            self.assertIn(reason, source)


if __name__ == "__main__":
    unittest.main()
