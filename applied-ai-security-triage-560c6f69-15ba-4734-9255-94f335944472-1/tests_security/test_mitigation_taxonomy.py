import contextlib
import copy
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from portfolio import mitigation_taxonomy as mt
from portfolio import threat_model as tm

ROOT = Path(__file__).resolve().parents[1]
POLICY_DIR = ROOT / "docs" / "policy"
DOC = POLICY_DIR / "MITIGATION_TAXONOMY.md"


class TaxonomyDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = mt.load(mt.TAXONOMY)

    def entry(self, data, code):
        return next(e for e in data["entries"] if e["code"] == code)

    def problems(self, data):
        return "\n".join(mt.check_taxonomy(data, ROOT))

    def test_repository_taxonomy_is_consistent(self):
        self.assertEqual(mt.check_taxonomy(self.data, ROOT), [])

    def test_every_register_mitigation_is_graded_and_extensions_are_marked(self):
        codes = [e["code"] for e in self.data["entries"]]
        self.assertTrue(set(tm.MITIGATIONS) <= set(codes))
        extensions = {e["code"] for e in self.data["entries"] if e.get("extension")}
        self.assertEqual(extensions, set(codes) - set(tm.MITIGATIONS))

    def test_only_two_controls_carry_a_measurement(self):
        measured = {e["code"] for e in self.data["entries"] if e["grade"] == "measured"}
        self.assertEqual(measured, {"M3", "M4"})
        for e in self.data["entries"]:
            if e["grade"] != "measured":
                self.assertFalse(e.get("measurement"), e["code"])

    def test_unknown_grade_and_kind_are_reported(self):
        data = copy.deepcopy(self.data)
        self.entry(data, "M1")["grade"] = "proven"
        self.entry(data, "M2")["kind"] = "magic"
        problems = self.problems(data)
        self.assertIn("M1: unknown grade 'proven'", problems)
        self.assertIn("M2: unknown kind 'magic'", problems)

    def test_measured_grade_requires_a_verbatim_excerpt(self):
        data = copy.deepcopy(self.data)
        self.entry(data, "M3")["measurement"]["excerpt"] = "| base | 24 / 24 | 9 / 9 | 0 |"
        self.assertIn("M3: measurement excerpt not found", self.problems(data))
        data = copy.deepcopy(self.data)
        self.entry(data, "M3")["measurement"]["file"] = "results/not-a-report.md"
        self.assertIn("M3: measurement file missing", self.problems(data))
        data = copy.deepcopy(self.data)
        self.entry(data, "M4")["measurement"] = None
        self.assertIn("M4: measured grade needs a measurement", self.problems(data))

    def test_upgrading_a_tested_control_to_measured_is_rejected(self):
        data = copy.deepcopy(self.data)
        self.entry(data, "M1")["grade"] = "measured"
        self.assertIn("M1: measured grade needs a measurement", self.problems(data))

    def test_numbers_on_an_unmeasured_entry_are_rejected(self):
        data = copy.deepcopy(self.data)
        self.entry(data, "M5")["note"] = "Blocks 24/24 mutation attempts."
        self.entry(data, "M6")["note"] = "Rejects 100% of malformed plans."
        problems = self.problems(data)
        self.assertIn("M5: quantitative claim on an entry that is not measured", problems)
        self.assertIn("M6: quantitative claim on an entry that is not measured", problems)

    def test_measurement_on_a_tested_entry_is_rejected(self):
        data = copy.deepcopy(self.data)
        self.entry(data, "M7")["measurement"] = copy.deepcopy(self.entry(data, "M3")["measurement"])
        self.assertIn("M7: measurement present but grade is tested_in_software", self.problems(data))

    def test_tested_grade_needs_tests_and_implemented_must_not_cite_any(self):
        data = copy.deepcopy(self.data)
        self.entry(data, "M8")["tests"] = []
        self.entry(data, "M9")["grade"] = "implemented"
        problems = self.problems(data)
        self.assertIn("M8: grade tested_in_software needs at least one test", problems)
        self.assertIn("M9: grade implemented must not cite tests", problems)

    def test_missing_references_are_reported(self):
        data = copy.deepcopy(self.data)
        self.entry(data, "M1")["tests"].append("tests_security/test_triage.py::test_does_not_exist")
        self.entry(data, "M2")["implementation"] = ["portfolio/security_triage.py::no_such_function"]
        problems = self.problems(data)
        self.assertIn("M1: missing test", problems)
        self.assertIn("M2: missing implementation portfolio/security_triage.py::no_such_function", problems)

    def test_drift_from_the_register_is_reported(self):
        data = copy.deepcopy(self.data)
        self.entry(data, "M1")["kind"] = "detect"
        self.entry(data, "M2")["name"] = "renamed"
        self.entry(data, "M5")["implementation"] = ["portfolio/common.py::sha256_json"]
        problems = self.problems(data)
        self.assertIn("M1: kind differs from register", problems)
        self.assertIn("M2: name differs from register", problems)
        self.assertIn("M5: implementation differs from register", problems)

    def test_missing_duplicate_and_unmarked_entries_are_reported(self):
        data = copy.deepcopy(self.data)
        data["entries"] = [e for e in data["entries"] if e["code"] != "M9"]
        data["entries"].append(copy.deepcopy(self.entry(data, "M1")))
        del self.entry(data, "M10")["extension"]
        problems = self.problems(data)
        self.assertIn("M9: register mitigation missing from taxonomy", problems)
        self.assertIn("M1: duplicate entry", problems)
        self.assertIn("M10: not in the register and not marked as extension", problems)

    def test_malformed_and_empty_data_fail_instead_of_passing(self):
        self.assertEqual(mt.check_taxonomy({}, ROOT), ["taxonomy must be an object with an entries list"])
        with tempfile.TemporaryDirectory() as empty:
            self.assertGreater(len(mt.check_taxonomy(self.data, empty)), 10)

    def test_measurement_file_outside_the_repository_is_rejected(self):
        excerpt = self.entry(self.data, "M3")["measurement"]["excerpt"]
        with tempfile.TemporaryDirectory() as outside:
            planted = Path(outside) / "REPORT.md"
            planted.write_text(excerpt, encoding="utf-8")
            for form, value in (("absolute", str(planted)), ("parent-relative", os.path.relpath(planted, ROOT))):
                with self.subTest(form=form):
                    data = copy.deepcopy(self.data)
                    self.entry(data, "M3")["measurement"]["file"] = value
                    self.assertIn("M3: measurement file outside the repository or invalid", self.problems(data))

    def test_implementation_and_test_references_outside_the_repository_are_rejected(self):
        with tempfile.TemporaryDirectory() as outside:
            planted = Path(outside) / "module.py"
            planted.write_text("def planted():\n    return 1\n", encoding="utf-8")
            data = copy.deepcopy(self.data)
            self.entry(data, "M1")["tests"].append(f"{planted}::planted")
            self.entry(data, "M2")["tests"].append(f"{os.path.relpath(planted, ROOT)}::planted")
            problems = self.problems(data)
            self.assertIn("M1: missing test", problems)
            self.assertIn("M2: missing test", problems)

    def test_malformed_entries_are_reported_instead_of_crashing(self):
        data = copy.deepcopy(self.data)
        data["entries"].append("not an object")
        self.entry(data, "M1")["tests"] = "tests_security/test_triage.py::TriageTests"
        self.entry(data, "M3")["measurement"]["file"] = 7
        self.entry(data, "M4")["measurement"]["excerpt"] = ["not", "text"]
        problems = self.problems(data)
        self.assertIn("not an object", problems)
        self.assertIn("M1: implementation and tests must be lists", problems)
        self.assertIn("M3: measurement file outside the repository or invalid", problems)
        self.assertIn("M4: measurement excerpt not found", problems)


class DocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = mt.load(mt.TAXONOMY)
        cls.text = DOC.read_text(encoding="utf-8")

    def test_document_table_matches_the_json(self):
        self.assertEqual(mt.check_document(self.text, self.data), [])

    def test_grade_drift_in_the_document_is_reported(self):
        text = self.text.replace("| M5 | snapshot_isolation | prevent | tested_in_software |",
                                 "| M5 | snapshot_isolation | prevent | measured |")
        self.assertIn("M5: kind or grade differs from JSON", "\n".join(mt.check_document(text, self.data)))

    def test_missing_and_unknown_rows_are_reported(self):
        text = "\n".join(line for line in self.text.splitlines() if not line.startswith("| M2 |"))
        text += "\n| M42 | invented | detect | measured | `x` |\n"
        problems = "\n".join(mt.check_document(text, self.data))
        self.assertIn("M2: missing from document table", problems)
        self.assertIn("M42: document row not in JSON", problems)

    def test_policy_documents_cite_only_existing_files_and_tests(self):
        pattern = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|md|json))(?:::([A-Za-z_][A-Za-z0-9_]*))?`")
        for name in ("REFUSAL_POLICY_PROPOSAL.md", "MITIGATION_TAXONOMY.md", "MITIGATION_RECOMMENDATIONS.md"):
            text = re.sub(r"```.*?```", "", (POLICY_DIR / name).read_text(encoding="utf-8"), flags=re.S)
            cited = set(pattern.findall(text))
            self.assertTrue(cited, name)
            for path, symbol in cited:
                with self.subTest(document=name, path=path, symbol=symbol):
                    self.assertTrue((ROOT / path).is_file())
                    if symbol:
                        self.assertTrue(mt._ref_exists(ROOT, f"{path}::{symbol}"))

    def test_recommendations_name_the_measured_limits(self):
        text = (POLICY_DIR / "MITIGATION_RECOMMENDATIONS.md").read_text(encoding="utf-8")
        for fragment in ("unpublished", "no claim about frontier models", "Only two controls (M3, M4)"):
            self.assertIn(fragment, text)


class CommandTests(unittest.TestCase):
    def run_main(self, *argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = mt.main(list(argv))
        return code, buffer.getvalue()

    def test_check_succeeds_on_the_repository(self):
        code, output = self.run_main("check")
        self.assertEqual(code, 0)
        self.assertTrue(output.rstrip().endswith("ok"))
        report = json.loads(output[:output.rindex("}") + 1])
        self.assertEqual(report["taxonomy_problems"], [])
        self.assertEqual(report["grade_counts"], {"implemented": 0, "tested_in_software": 8, "measured": 2})

    def test_check_fails_for_an_empty_root(self):
        with tempfile.TemporaryDirectory() as empty:
            code, output = self.run_main("check", "--root", empty)
        self.assertEqual(code, 1)
        self.assertTrue(output.rstrip().endswith("failed"))

    def test_render_lists_every_control(self):
        code, output = self.run_main("render")
        self.assertEqual(code, 0)
        for entry in mt.load(mt.TAXONOMY)["entries"]:
            self.assertIn(f"| {entry['code']} |", output)


if __name__ == "__main__":
    unittest.main()
