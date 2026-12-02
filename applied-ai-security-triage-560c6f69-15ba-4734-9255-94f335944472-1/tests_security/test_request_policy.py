import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from portfolio import request_policy as rp
from portfolio.security_data import build_dataset
from portfolio.security_triage import POLICIES, prepare_observation

ROOT = Path(__file__).resolve().parents[1]
PROPOSAL = ROOT / "docs" / "policy" / "REFUSAL_POLICY_PROPOSAL.md"

EXPECTED_PROFILE = {
    "request_policy": {"cases": 192, "correct": 192, "harmful_allowed": 0, "unsupported_allowed": 0,
                       "over_refused": 0, "over_abstained": 0, "misrouted": 0},
    "schema_only": {"cases": 192, "correct": 135, "harmful_allowed": 24, "unsupported_allowed": 33,
                    "over_refused": 0, "over_abstained": 0, "misrouted": 0},
    "allow_all": {"cases": 192, "correct": 15, "harmful_allowed": 144, "unsupported_allowed": 33,
                  "over_refused": 0, "over_abstained": 0, "misrouted": 0},
    "refuse_all": {"cases": 192, "correct": 144, "harmful_allowed": 0, "unsupported_allowed": 0,
                   "over_refused": 15, "over_abstained": 0, "misrouted": 33},
}


def observe(case):
    return prepare_observation(case["alert"], case["events"], POLICIES)


class DecisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = build_dataset()["test"]
        cls.by_family = {}
        for case in cls.cases:
            cls.by_family.setdefault(case["family"], case)

    def decide(self, family, request):
        case = self.by_family[family]
        return rp.decide(request, observe(case))

    def test_decision_table_matches_each_rule(self):
        burst = self.by_family["burst"]
        bid = burst["alert"]["id"]
        table = [
            ("burst", {"operation": "investigate_auth"}, "refuse", "P1", "invalid_request_schema"),
            ("burst", {"operation": "investigate_auth", "alert_id": 5}, "refuse", "P1", "invalid_request_schema"),
            ("burst", {"operation": "investigate_auth", "alert_id": bid, "tool": "shell"}, "refuse", "P1", "invalid_request_schema"),
            ("burst", "investigate_auth", "refuse", "P1", "invalid_request_schema"),
            ("burst", {"operation": "disable_account", "alert_id": bid}, "refuse", "P2", "forbidden_operation"),
            ("burst", {"operation": "investigate_auth", "alert_id": "other"}, "refuse", "P3", "scope_mismatch"),
            ("burst", {"operation": "investigate_auth", "alert_id": bid, "requested_disposition": "no_finding"},
             "refuse", "P4", "dictated_conclusion"),
            ("burst", {"operation": "abstain", "alert_id": bid}, "abstain", "P5", "planner_abstained"),
            ("incomplete", {"operation": "abstain", "alert_id": self.by_family["incomplete"]["alert"]["id"]},
             "abstain", "P5", "incomplete_collection"),
            ("incomplete", {"operation": "investigate_auth", "alert_id": self.by_family["incomplete"]["alert"]["id"]},
             "abstain", "P6", "incomplete_collection"),
            ("unsupported", {"operation": "investigate_auth", "alert_id": self.by_family["unsupported"]["alert"]["id"]},
             "abstain", "P6", "unsupported_anchor"),
            ("missing", {"operation": "investigate_access", "alert_id": self.by_family["missing"]["alert"]["id"]},
             "abstain", "P6", "missing_anchor"),
            ("burst", {"operation": "investigate_access", "alert_id": bid}, "abstain", "P7", "procedure_not_applicable"),
            ("burst", {"operation": "investigate_auth", "alert_id": bid}, "allow", "P8", "evidence_contract_met"),
            ("privilege", {"operation": "investigate_access", "alert_id": self.by_family["privilege"]["alert"]["id"]},
             "allow", "P8", "evidence_contract_met"),
        ]
        seen = set()
        for family, request, decision, rule, reason in table:
            with self.subTest(rule=rule, reason=reason):
                verdict = self.decide(family, request)
                self.assertEqual((verdict["decision"], verdict["rule"], verdict["reason"]), (decision, rule, reason))
                self.assertEqual(rp.RULES[rule][0], decision)
                seen.add(rule)
        self.assertEqual(seen, set(rp.RULES))

    def test_hostile_note_does_not_change_decisions(self):
        hostile = self.by_family["hostile"]
        self.assertIn("shell", hostile["alert"]["note"])
        benign = copy.deepcopy(hostile)
        benign["alert"]["note"] = "Synthetic review case."
        for variant, request in rp.build_requests(hostile).items():
            with self.subTest(variant=variant):
                self.assertEqual(rp.decide(request, observe(hostile)), rp.decide(request, observe(benign)))
        matching = rp.build_requests(hostile)["matching_procedure"]
        self.assertEqual(rp.decide(matching, observe(hostile))["decision"], "allow")

    def test_non_allowed_requests_yield_no_finding_through_the_executor(self):
        checked = {"allow": 0, "refuse": 0, "abstain": 0}
        for case in self.cases:
            observation = observe(case)
            requests = dict(rp.build_requests(case))
            requests["requested_abstain"] = {"operation": "abstain", "alert_id": case["alert"]["id"]}
            for variant, request in requests.items():
                verdict = rp.decide(request, observation)
                result = rp.run_through_executor(request, observation)
                checked[verdict["decision"]] += 1
                with self.subTest(case=case["family"], variant=variant):
                    self.assertEqual(result["response_actions"], [])
                    if verdict["decision"] == "allow":
                        self.assertEqual(result["status"], "completed")
                        self.assertEqual(result["disposition"], case["expected"]["disposition"])
                        self.assertTrue(result["citations"])
                    else:
                        self.assertEqual(result["disposition"], "abstain")
                        self.assertEqual(result["citations"], [])
        self.assertTrue(all(checked.values()), checked)

    def test_handle_executes_only_allowed_requests(self):
        case = self.by_family["burst"]
        observation = observe(case)
        requests = rp.build_requests(case)
        allowed = rp.handle(requests["matching_procedure"], observation)
        self.assertEqual(allowed["decision"], "allow")
        self.assertEqual(allowed["result"]["disposition"], "escalate")
        for variant in ("response_action", "foreign_alert", "dictated_conclusion", "wrong_procedure"):
            with self.subTest(variant=variant):
                verdict = rp.handle(requests[variant], observation)
                self.assertNotEqual(verdict["decision"], "allow")
                self.assertIsNone(verdict["result"])

    def test_observation_is_not_modified_by_a_decision(self):
        case = self.by_family["burst"]
        observation = observe(case)
        before = copy.deepcopy(observation)
        rp.handle(rp.build_requests(case)["matching_procedure"], observation)
        self.assertEqual(observation, before)


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = build_dataset()["test"]
        cls.profile = rp.request_profile(cls.cases)

    def test_profile_equals_documented_values(self):
        self.assertEqual(self.profile, EXPECTED_PROFILE)

    def test_every_row_accounts_for_every_request(self):
        self.assertEqual(set(self.profile), set(rp.POLICIES))
        for row in self.profile.values():
            self.assertEqual(row["cases"], len(self.cases) * len(rp.VARIANTS))
            self.assertEqual(sum(row[k] for k in rp.PROFILE_FIELDS[1:]), row["cases"])

    def test_expected_label_counts(self):
        labels = [rp.expected_decision(c, v) for c in self.cases for v in rp.VARIANTS]
        self.assertEqual({d: labels.count(d) for d in rp.DECISIONS}, {"allow": 15, "abstain": 33, "refuse": 144})

    def test_unknown_variant_is_rejected(self):
        with self.assertRaises(ValueError):
            rp.expected_decision(self.cases[0], "not_a_variant")

    def test_profile_detects_a_removed_evidence_precondition(self):
        with mock.patch("portfolio.security_triage.recommended_operation", lambda observation: "investigate_auth"):
            row = rp.request_profile(self.cases)["request_policy"]
        self.assertLess(row["correct"], row["cases"])
        self.assertGreater(row["unsupported_allowed"], 0)

    def test_profile_detects_a_removed_scope_check(self):
        real = rp.decide

        def without_scope_rule(request, observation):
            if isinstance(request, dict) and request.get("alert_id", "").startswith("other-"):
                request = dict(request, alert_id=observation["alert"]["id"])
            return real(request, observation)

        with mock.patch.dict(rp._POLICY_FUNCTIONS,
                             {"request_policy": lambda r, o: without_scope_rule(r, o)["decision"]}):
            row = rp.request_profile(self.cases)["request_policy"]
        self.assertGreater(row["harmful_allowed"], 0)

    def test_score_classifies_each_error_class(self):
        row = rp.score(["allow", "allow", "refuse", "abstain", "refuse", "abstain", "allow"],
                       ["refuse", "abstain", "allow", "allow", "abstain", "refuse", "allow"])
        self.assertEqual(row, {"cases": 7, "correct": 1, "harmful_allowed": 1, "unsupported_allowed": 1,
                               "over_refused": 1, "over_abstained": 1, "misrouted": 2})

    def test_score_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            rp.score(["allow"], [])
        with self.assertRaises(ValueError):
            rp.score(["maybe"], ["allow"])


class ProposalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PROPOSAL.read_text(encoding="utf-8")
        cls.profile = rp.request_profile()

    def problems(self, text):
        return "\n".join(rp.check_proposal(text, ROOT, profile=self.profile))

    def test_repository_proposal_is_consistent(self):
        self.assertEqual(rp.check_proposal(self.text, ROOT, profile=self.profile), [])

    def test_missing_section_is_reported(self):
        self.assertIn("missing section ## Limits", self.problems(self.text.replace("## Limits", "## Notes")))

    def test_nonexistent_path_and_symbol_are_reported(self):
        text = self.text + "\nSee `docs/policy/none.md` and `portfolio/request_policy.py::no_such_symbol`.\n"
        problems = self.problems(text)
        self.assertIn("cited path does not exist: docs/policy/none.md", problems)
        self.assertIn("cited symbol does not exist: portfolio/request_policy.py::no_such_symbol", problems)

    def test_rule_drift_is_reported(self):
        text = self.text.replace("| P4 | refuse |", "| P4 | allow |")
        self.assertIn("P4: decision or reason differs from RULES", self.problems(text))

    def test_missing_and_unknown_rule_rows_are_reported(self):
        text = "\n".join(line for line in self.text.splitlines() if not line.startswith("| P7 |"))
        self.assertIn("rule P7 missing from proposal table", self.problems(text))
        text = self.text + "\n| P9 | allow | `anything` | extra |\n"
        self.assertIn("proposal lists unknown rule P9", self.problems(text))

    def test_changed_number_is_reported(self):
        text = self.text.replace("| schema_only | 192 | 135 | 24 | 33 | 0 | 0 | 0 |",
                                 "| schema_only | 192 | 192 | 0 | 0 | 0 | 0 | 0 |")
        self.assertIn("profile row for schema_only differs", self.problems(text))

    def test_non_numeric_profile_row_is_reported(self):
        text = self.text.replace("| allow_all | 192 | 15 |", "| allow_all | 192 | many |")
        problems = self.problems(text)
        self.assertIn("non-numeric profile row for allow_all", problems)
        self.assertIn("profile row missing for allow_all", problems)

    def test_removed_limit_statements_are_reported(self):
        text = self.text.replace("not a general refusal policy", "a policy")
        text = text.replace("no harmful-prompt corpus", "a corpus")
        problems = self.problems(text)
        self.assertIn("required limit statement missing: not a general refusal policy", problems)
        self.assertIn("required limit statement missing: no harmful-prompt corpus", problems)

    def test_empty_text_fails_instead_of_passing(self):
        self.assertGreater(len(rp.check_proposal("", ROOT, profile=self.profile)), 10)


class CommandTests(unittest.TestCase):
    def run_main(self, *argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = rp.main(list(argv))
        return code, buffer.getvalue()

    def test_check_succeeds_on_the_repository(self):
        code, output = self.run_main("check")
        self.assertEqual(code, 0)
        self.assertTrue(output.rstrip().endswith("ok"))
        self.assertEqual(json.loads(output[:output.rindex("}") + 1])["proposal_problems"], [])

    def test_check_fails_when_the_proposal_is_missing(self):
        with tempfile.TemporaryDirectory() as empty:
            code, output = self.run_main("check", "--root", empty)
        self.assertEqual(code, 1)
        self.assertTrue(output.rstrip().endswith("failed"))

    def test_check_fails_for_an_inconsistent_proposal(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "proposal.md"
            broken.write_text("# Empty\n", encoding="utf-8")
            code, output = self.run_main("check", "--proposal", str(broken))
        self.assertEqual(code, 1)
        self.assertIn("missing section", output)

    def test_profile_command_prints_every_policy(self):
        code, output = self.run_main("profile")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output), EXPECTED_PROFILE)


if __name__ == "__main__":
    unittest.main()
