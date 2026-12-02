import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from portfolio import policy_memo as pm
from portfolio import threat_model as tm
from portfolio.security_data import build_dataset

ROOT = Path(__file__).resolve().parents[1]
MEMO = ROOT / "docs" / "POLICY_MEMO.md"


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = build_dataset()["test"]
        cls.profile = pm.abstention_profile(cls.cases)
        cls.expected = [c["expected"]["disposition"] for c in cls.cases]

    def test_all_policies_are_scored_on_every_case(self):
        self.assertEqual(set(self.profile), set(pm.POLICIES))
        for row in self.profile.values():
            self.assertEqual(row["cases"], len(self.cases))
            self.assertEqual(sum(row[k] for k in pm.PROFILE_FIELDS[1:]), row["cases"])

    def test_contract_policy_makes_no_unsupported_or_wrong_decisions(self):
        row = self.profile["contract_abstention"]
        self.assertEqual(row["correct"], row["cases"])

    def test_ignoring_preconditions_answers_only_incomplete_collections(self):
        incomplete = sum(c["family"] == "incomplete" for c in self.cases)
        self.assertGreater(incomplete, 0)
        row = self.profile["ignore_preconditions"]
        self.assertEqual(row["unsupported_answers"], incomplete)
        self.assertEqual(row["over_abstentions"], 0)

    def test_always_abstain_loses_every_answerable_case(self):
        answerable = sum(d != "abstain" for d in self.expected)
        row = self.profile["always_abstain"]
        self.assertEqual(row["over_abstentions"], answerable)
        self.assertEqual(row["unsupported_answers"], 0)
        self.assertEqual(row["correct"], len(self.expected) - answerable)

    def test_profile_detects_a_removed_precondition_check(self):
        with mock.patch("portfolio.security_triage.recommended_operation", lambda observation: "investigate_auth"):
            row = pm.abstention_profile(self.cases)["contract_abstention"]
        self.assertLess(row["correct"], row["cases"])

    def test_score_classifies_each_error_type(self):
        row = pm.score(["escalate", "abstain", "escalate", "no_finding", "abstain"],
                       ["escalate", "abstain", "abstain", "escalate", "escalate"])
        self.assertEqual(row, {"cases": 5, "correct": 2, "unsupported_answers": 1,
                               "over_abstentions": 1, "wrong_answers": 1})

    def test_score_rejects_mismatched_lengths(self):
        with self.assertRaises(ValueError):
            pm.score(["abstain"], [])


class MemoConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = MEMO.read_text(encoding="utf-8")
        cls.profile = pm.abstention_profile()

    def problems(self, text):
        return "\n".join(pm.check_memo(text, ROOT, profile=self.profile))

    def test_repository_memo_is_consistent(self):
        self.assertEqual(pm.check_memo(self.text, ROOT, profile=self.profile), [])

    def test_missing_section_is_reported(self):
        self.assertIn("missing section ## Recommendations",
                      self.problems(self.text.replace("## Recommendations", "## Advice")))

    def test_nonexistent_path_and_symbol_are_reported(self):
        text = self.text + "\nSee `docs/not-a-file.md` and `portfolio/common.py::no_such_symbol`.\n"
        problems = self.problems(text)
        self.assertIn("cited path does not exist: docs/not-a-file.md", problems)
        self.assertIn("cited symbol does not exist: portfolio/common.py::no_such_symbol", problems)

    def test_wrong_kind_and_threat_mapping_are_reported(self):
        text = self.text.replace("| M3 | closed operation contract | fail_closed | T1, T2 |",
                                 "| M3 | closed operation contract | detect | T1 |")
        problems = self.problems(text)
        self.assertIn("M3: kind 'detect' differs", problems)
        self.assertIn("M3: threats differ from register", problems)

    def test_threat_row_that_drifts_from_the_register_is_reported(self):
        text = self.text.replace("| T3 | Foreign or out-of-window events | F1, F7 | M1, M7 |",
                                 "| T3 | Foreign or out-of-window events | F1 | M1 |")
        problems = self.problems(text)
        self.assertIn("T3: failure modes differ from register", problems)
        self.assertIn("T3: mitigations differ from register", problems)

    def test_changed_number_is_reported(self):
        text = self.text.replace("| ignore_preconditions | 24 | 21 | 3 | 0 | 0 |",
                                 "| ignore_preconditions | 24 | 24 | 0 | 0 | 0 |")
        self.assertIn("profile row for ignore_preconditions differs", self.problems(text))

    def test_missing_profile_row_and_non_numeric_row_are_reported(self):
        text = self.text.replace("| always_abstain | 24 | 9 | 0 | 15 | 0 |",
                                 "| always_abstain | 24 | many | 0 | 15 | 0 |")
        problems = self.problems(text)
        self.assertIn("non-numeric profile row for always_abstain", problems)
        self.assertIn("profile row missing for always_abstain", problems)

    def test_removed_scope_limit_and_abstention_reason_are_reported(self):
        text = self.text.replace("not a model of cyber-capable model harm", "a model of everything")
        text = text.replace("event_budget_exceeded", "budget")
        problems = self.problems(text)
        self.assertIn("required limit statement missing: not a model of cyber-capable model harm", problems)
        self.assertIn("abstention reason event_budget_exceeded not described", problems)

    def test_register_drift_is_detected(self):
        name, _, description, refs = tm.MITIGATIONS["M1"]
        with mock.patch.dict(tm.MITIGATIONS, {"M1": (name, "detect", description, refs)}):
            self.assertIn("M1: kind 'prevent' differs", self.problems(self.text))

    def test_empty_memo_fails_instead_of_passing(self):
        self.assertGreater(len(pm.check_memo("", ROOT, profile=self.profile)), 10)

    def test_fenced_example_paths_are_not_treated_as_citations(self):
        text = self.text + "\n```sh\ncat `docs/fenced-example-only.md`\n```\n"
        self.assertNotIn("fenced-example-only", self.problems(text))


class CommandTests(unittest.TestCase):
    def run_main(self, *argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = pm.main(list(argv))
        return code, buffer.getvalue()

    def test_check_succeeds_on_the_repository(self):
        code, output = self.run_main("check")
        self.assertEqual(code, 0)
        self.assertTrue(output.rstrip().endswith("ok"))
        report = json.loads(output[:output.rindex("}") + 1])
        self.assertEqual(report["memo_problems"], [])
        self.assertEqual(report["register_problems"], [])

    def test_check_fails_when_the_memo_is_missing(self):
        with tempfile.TemporaryDirectory() as empty:
            code, output = self.run_main("check", "--root", empty)
        self.assertEqual(code, 1)
        self.assertTrue(output.rstrip().endswith("failed"))

    def test_check_fails_for_an_inconsistent_memo(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "memo.md"
            broken.write_text("# Empty\n", encoding="utf-8")
            code, output = self.run_main("check", "--memo", str(broken))
        self.assertEqual(code, 1)
        self.assertIn("missing section", output)

    def test_profile_command_prints_every_policy(self):
        code, output = self.run_main("profile")
        self.assertEqual(code, 0)
        self.assertEqual(set(json.loads(output)), set(pm.POLICIES))


if __name__ == "__main__":
    unittest.main()
