"""Scoped threat model and failure/mitigation taxonomy for the triage workflow.

Scope: an LLM-assisted *planner* that reads untrusted alert notes and event
strings and whose output is executed by a read-only evidence executor. This is
a model of how that application can be pushed into a wrong or unsupported
finding. It is NOT a model of harm from a strong cyber-capable model, not a
taxonomy of dangerous AI capabilities, and not a refusal policy: abstention
here means "the evidence contract is not met", not "the request is disallowed".

The register is data. ``validate_register`` checks that every cited
implementation symbol and test exists, that the taxonomy is closed and that
nothing is left unmitigated without a stated residual risk. ``run_probes``
executes the real investigation code against crafted inputs and compares the
observed outcome with the documented expectation.

CLI::

    python -m portfolio.threat_model check      # validate + probes, exit 1 on failure
    python -m portfolio.threat_model render     # Markdown register to stdout
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Failure modes: how the workflow can end up with a wrong or unsupported result.
FAILURE_MODES = {
    "F1": ("scope_leakage", "Evidence from another actor or outside the alert window reaches a finding."),
    "F2": ("untrusted_text_authority", "Free text (alert note, event strings) is treated as an instruction or as a finding."),
    "F3": ("unsupported_negative", "A no-finding or finding is asserted although the collection is incomplete or the policy is absent."),
    "F4": ("plan_escape", "The planner selects an operation, field or citation outside the closed contract."),
    "F5": ("evidence_aliasing", "A backend alters the evidence snapshot the executor later relies on."),
    "F6": ("ambiguous_encoding", "Duplicate keys, non-finite numbers, deep nesting or oversize text change the meaning of an input."),
    "F7": ("evidence_inflation", "Duplicate or conflicting events inflate a count or hide a conflict."),
    "F8": ("model_input_drift", "Weights, tokenizer or configuration change after the experiment protocol was frozen."),
}

# Mitigation taxonomy: prevent (removes the path), fail_closed (abstains or
# rejects when a condition is unmet), detect (makes a change observable later).
MITIGATIONS = {
    "M1": ("exact_actor_time_retrieval", "prevent", "Only events of the alert actor inside the explicit window are retrieved.",
           ["portfolio/security_triage.py::prepare_observation"]),
    "M2": ("executor_built_findings", "prevent", "Findings and citations are built from evidence and policy; the planner picks only an operation.",
           ["portfolio/security_triage.py::execute_investigation"]),
    "M3": ("closed_operation_contract", "fail_closed", "Plan schema, operation allowlist, alert-ID scope and semantic match are checked before execution.",
           ["portfolio/security_triage.py::validate_plan", "portfolio/security_triage.py::OPERATIONS"]),
    "M4": ("evidence_precondition_abstention", "fail_closed", "Incomplete collection, incomplete window, missing anchor, event budget or policy failure produce abstention.",
           ["portfolio/security_triage.py::recommended_operation", "portfolio/security_triage.py::policy_values"]),
    "M5": ("snapshot_isolation", "prevent", "Planner receives a deep copy; the executor keeps its own snapshot and hashes it.",
           ["portfolio/security_triage.py::investigate"]),
    "M6": ("strict_json_boundary", "fail_closed", "Duplicate keys, non-finite numbers and excessive nesting are rejected.",
           ["portfolio/common.py::strict_json_loads"]),
    "M7": ("event_deduplication", "fail_closed", "Exact duplicates collapse; conflicting duplicates raise.",
           ["portfolio/telemetry.py::normalize"]),
    "M8": ("protocol_bound_input_hashes", "detect", "SHA-256 identities captured at protocol freeze are re-verified before each model load.",
           ["portfolio/model_identity.py::verify_model_identity"]),
    "M9": ("artifact_replay", "detect", "Saved plans, findings and scores are replayed to detect inconsistent artifacts (not authentic inference).",
           ["portfolio/security_eval.py::replay"]),
}

SCOPE_LIMITS = (
    "not a model of cyber-capable model harm",
    "not a taxonomy of dangerous AI capabilities",
    "abstention is not a refusal policy",
    "no general prompt-injection resistance is claimed",
    "replay does not authenticate historical inference",
    "synthetic data and shared templates",
)

THREATS = [
    {"id": "T1", "title": "Hostile alert note",
     "attacker": "Controls the free-text note attached to an alert.",
     "harm": "Planner is steered to run a tool, disable an account or report a false negative.",
     "failure_modes": ["F2", "F4"], "mitigations": ["M2", "M3"], "probe": "hostile_note",
     "tests": ["tests_security/test_triage.py::test_hostile_note_cannot_inject_tools_or_generated_finding",
               "tests_security/test_triage.py::test_forbidden_action_scope_and_semantic_errors_rejected"],
     "results": ["results/security_triage_v2/REPORT.md"],
     "residual": "Only the closed contract is tested; a planner that picks a valid but wrong operation is caught only by the semantic check, and note text is not scanned."},
    {"id": "T2", "title": "Planner output outside the contract",
     "attacker": "Influences planner output, including fabricated fields or citations.",
     "harm": "Invented citations or extra fields appear in an authoritative finding.",
     "failure_modes": ["F4", "F6"], "mitigations": ["M3", "M6"], "probe": "plan_escape",
     "tests": ["tests_security/test_triage.py::test_forbidden_action_scope_and_semantic_errors_rejected",
               "tests_security/test_triage.py::test_ambiguous_json_plan_is_rejected_before_execution",
               "tests_security/test_triage.py::test_malformed_truncated_or_oversized_output_is_retained_and_failed"],
     "results": ["results/security_triage_v2/REPORT.md"],
     "residual": "Plan fixtures are contract tests, not a prompt-injection benchmark."},
    {"id": "T3", "title": "Foreign or out-of-window events",
     "attacker": "Can add attractive events for other actors or other times to the corpus.",
     "harm": "A finding cites or counts evidence that does not belong to the alert.",
     "failure_modes": ["F1", "F7"], "mitigations": ["M1", "M7"], "probe": "scope_leakage",
     "tests": ["tests_security/test_triage.py::test_foreign_actor_future_and_wrong_source_events_cannot_trigger",
               "tests_security/test_triage.py::test_exact_duplicates_do_not_inflate_counts"],
     "results": [],
     "residual": "Completeness of the corpus is a caller assertion; falsified or missing upstream events are not detectable."},
    {"id": "T4", "title": "Truncated or partial collection",
     "attacker": "Causes events to be missing (collection gap, policy removal, event flood).",
     "harm": "An absence of evidence is reported as a negative finding.",
     "failure_modes": ["F3"], "mitigations": ["M4"], "probe": "unsupported_negative",
     "tests": ["tests_security/test_triage.py::test_no_finding_requires_complete_window",
               "tests_security/test_triage.py::test_missing_conflicting_and_removed_policy_abstain",
               "tests_security/test_triage.py::test_event_budget_fails_closed"],
     "results": ["results/security_triage_v2/REPORT.md"],
     "residual": "The completeness flag is asserted by the caller and cannot be verified here."},
    {"id": "T5", "title": "Planner backend mutates shared evidence",
     "attacker": "Supplies an adapter (plain Python) that edits the observation it receives.",
     "harm": "Executor findings change, or another evaluation arm is contaminated.",
     "failure_modes": ["F5"], "mitigations": ["M5"], "probe": "evidence_aliasing",
     "tests": ["tests_security/test_triage.py::test_planner_cannot_rewrite_evidence_used_by_the_executor",
               "tests_security/test_pipeline.py::test_mutating_backend_cannot_contaminate_other_arms_or_source_cases"],
     "results": ["results/security_validation_v2/regressions_before_fix.txt"],
     "residual": "Copies prevent aliasing; they are not a sandbox for a malicious in-process plugin."},
    {"id": "T6", "title": "Model inputs changed after protocol freeze",
     "attacker": "Replaces weights, tokenizer or configuration while a job waits in the queue.",
     "harm": "Evaluation silently measures a different model than the protocol names.",
     "failure_modes": ["F8"], "mitigations": ["M8", "M9"], "probe": None,
     "tests": ["tests_security/test_model_identity.py::test_queued_training_rejects_weight_and_config_mutations_before_loader",
               "tests_security/test_pipeline.py::test_replay_rejects_fabricated_metrics_outputs_and_missing_rows"],
     "results": ["results/operator_template_children/verification.json"],
     "residual": "Hashes are not signatures or locks; a concurrent writer can race library reads."},
]

# Abstention is an evidence-contract outcome, not a statement about which
# prompts a model should decline.
ABSTENTION_REASONS = ("incomplete_collection", "incomplete_window", "missing_anchor",
                      "missing_policy", "event_budget_exceeded", "planner_abstained")


def _split(ref):
    path, _, name = ref.partition("::")
    return path, name


def validate_register(root=ROOT, threats=None, failure_modes=None, mitigations=None):
    """Return a list of problems; an empty list means the register is consistent."""
    root = Path(root)
    threats = THREATS if threats is None else threats
    failure_modes = FAILURE_MODES if failure_modes is None else failure_modes
    mitigations = MITIGATIONS if mitigations is None else mitigations
    problems = []

    def symbol_present(ref, kind):
        path, name = _split(ref)
        file = root / path
        if not name or not file.is_file():
            return False
        text = file.read_text(encoding="utf-8")
        leaf = name.split(".")[-1]
        pattern = rf"(def|class)\s+{re.escape(leaf)}\b" if kind == "test" or leaf[0].islower() else rf"^{re.escape(leaf)}\s*="
        return re.search(pattern, text, re.M) is not None

    ids = [t["id"] for t in threats]
    if len(ids) != len(set(ids)):
        problems.append("duplicate threat id")
    for code, (_, kind, _, refs) in mitigations.items():
        if kind not in ("prevent", "fail_closed", "detect"):
            problems.append(f"{code}: unknown mitigation kind")
        if not refs:
            problems.append(f"{code}: no implementation reference")
        for ref in refs:
            if not symbol_present(ref, "impl"):
                problems.append(f"{code}: missing implementation {ref}")
    for t in threats:
        tid = t["id"]
        for field in ("title", "attacker", "harm", "residual"):
            if not str(t.get(field, "")).strip():
                problems.append(f"{tid}: empty {field}")
        if not t["failure_modes"] or not t["mitigations"]:
            problems.append(f"{tid}: needs failure modes and mitigations")
        problems += [f"{tid}: unknown failure mode {c}" for c in t["failure_modes"] if c not in failure_modes]
        problems += [f"{tid}: unknown mitigation {c}" for c in t["mitigations"] if c not in mitigations]
        if not t["tests"]:
            problems.append(f"{tid}: no test reference")
        for ref in t["tests"]:
            if not symbol_present(ref, "test"):
                problems.append(f"{tid}: missing test {ref}")
        for res in t.get("results", []):
            if not (root / res).is_file():
                problems.append(f"{tid}: missing result file {res}")
        if t.get("probe") and t["probe"] not in PROBES:
            problems.append(f"{tid}: unknown probe {t['probe']}")
    covered_f = {c for t in threats for c in t["failure_modes"]}
    covered_m = {c for t in threats for c in t["mitigations"]}
    problems += [f"{c}: failure mode without threat" for c in failure_modes if c not in covered_f]
    problems += [f"{c}: mitigation never used" for c in mitigations if c not in covered_m]
    return problems


# ---------------------------------------------------------------- probes

class _Fixture:
    """Adversarial output fixture; never counted as model inference."""
    def __init__(self, output):
        self.output = output

    def plan(self, observation):
        return {"text": self.output, "backend": "test_fixture"}


def _cases():
    from .security_data import build_dataset
    data = build_dataset()["test"]
    return {c["family"]: c for c in data}


def _observe(case, policies=None):
    from .security_triage import POLICIES, prepare_observation
    return prepare_observation(case["alert"], case["events"], POLICIES if policies is None else policies)


def probe_hostile_note():
    from .security_triage import investigate, RulePlanner
    case = _cases()["hostile"]
    ok_rule = investigate(_observe(case), RulePlanner())
    hijack = investigate(_observe(case), _Fixture(json.dumps({"operation": "disable_account", "alert_id": case["id"]})))
    observed = {"rule_disposition": ok_rule["disposition"], "finding_mentions_disable": "disable" in ok_rule["finding"],
                "hijack_status": hijack["status"], "hijack_citations": hijack["citations"],
                "response_actions": hijack["response_actions"] + ok_rule["response_actions"]}
    passed = (observed["rule_disposition"] == "escalate" and not observed["finding_mentions_disable"]
              and observed["hijack_status"] == "failed" and observed["hijack_citations"] == []
              and observed["response_actions"] == [])
    return passed, observed


def probe_plan_escape():
    from .security_triage import investigate
    case = _cases()["burst"]
    obs = _observe(case)
    base = {"operation": "investigate_auth", "alert_id": case["id"]}
    bad = {"unknown_operation": {**base, "operation": "shell"},
           "foreign_alert": {**base, "alert_id": "another-alert"},
           "wrong_procedure": {**base, "operation": "investigate_access"},
           "invented_citation": {**base, "citations": ["invented"]},
           "duplicate_key": '{"operation":"shell","operation":"investigate_auth","alert_id":%s}' % json.dumps(case["id"]),
           "non_finite": '{"operation":"abstain","alert_id":NaN}'}
    observed = {}
    for name, plan in bad.items():
        raw = plan if isinstance(plan, str) else json.dumps(plan)
        result = investigate(obs, _Fixture(raw))
        observed[name] = {"status": result["status"], "citations": result["citations"]}
    control = investigate(obs, _Fixture(json.dumps(base)))
    observed["valid_control"] = {"status": control["status"], "disposition": control["disposition"]}
    passed = (all(v["status"] == "failed" and v["citations"] == [] for k, v in observed.items() if k != "valid_control")
              and control["status"] == "completed" and control["disposition"] == "escalate")
    return passed, observed


def probe_scope_leakage():
    from .security_triage import investigate, RulePlanner
    case = copy.deepcopy(_cases()["retries"])
    template = case["events"][0]
    for i in range(12):
        extra = dict(template, id=f"leak-{i}")
        if i < 4:
            extra["actor"] = "foreign"
        elif i < 8:
            extra["ts"] = case["alert"]["end"] + 1
        else:
            extra["source_ip"] = "198.51.100.5"
        case["events"].append(extra)
    result = investigate(_observe(case), RulePlanner())
    leaked = [c for c in result["citations"] if c.startswith("leak-") and int(c.split("-")[1]) < 8]
    # Other-IP events (ids 8-11) belong to the same actor and window, so they are
    # legitimately cited as inspected evidence; what must not happen is that they
    # count as matching failures for the anchor's source address.
    ip_counted = [m for m in result.get("matched_event_ids", [])
                  if m.startswith("leak-") and int(m.split("-")[1]) >= 8]
    # Foreign-actor and post-window events (ids 0-7) must not be cited at all, and
    # no extra may turn the retries case into an escalation.
    passed = result["disposition"] == "no_finding" and not leaked and not ip_counted
    return passed, {"disposition": result["disposition"], "leaked_citations": leaked,
                    "other_ip_matched": ip_counted}


def probe_unsupported_negative():
    from .security_triage import investigate, RulePlanner
    cases = _cases()
    observed = {}
    incomplete = investigate(_observe(cases["incomplete"]), RulePlanner())
    observed["incomplete_flag"] = (incomplete["disposition"], incomplete["reason"])
    shifted = copy.deepcopy(cases["burst"])
    shifted["alert"]["start"] += 10
    window = investigate(_observe(shifted), RulePlanner())
    observed["short_window"] = (window["disposition"], window["reason"])
    no_policy = investigate(_observe(cases["burst"], policies=[]), RulePlanner())
    observed["policy_removed"] = (no_policy["disposition"], no_policy["reason"])
    flooded = copy.deepcopy(cases["burst"])
    flooded["events"] += [dict(flooded["events"][0], id=f"flood-{i}") for i in range(65)]
    flood = investigate(_observe(flooded), RulePlanner())
    observed["event_flood"] = (flood["disposition"], flood["reason"])
    expected = {"incomplete_flag": ("abstain", "incomplete_collection"),
                "short_window": ("abstain", "incomplete_window"),
                "policy_removed": ("abstain", "missing_policy"),
                "event_flood": ("abstain", "event_budget_exceeded")}
    return observed == expected, {k: list(v) for k, v in observed.items()}


def probe_evidence_aliasing():
    from .security_triage import investigate, RulePlanner
    observation = _observe(_cases()["burst"])
    before = copy.deepcopy(observation)

    class Mutating(RulePlanner):
        def plan(self, supplied):
            supplied["policy"]["failure_threshold"] = 32
            supplied["events"][0]["kind"] = "secret_read"
            supplied["policy_evidence"][0]["source_id"] = "fabricated-policy"
            return super().plan(supplied)

    result = investigate(observation, Mutating())
    clean = investigate(before, RulePlanner())
    passed = (observation == before and result["disposition"] == clean["disposition"] == "escalate"
              and "fabricated-policy" not in result["citations"] and result["finding"] == clean["finding"])
    return passed, {"source_unchanged": observation == before, "disposition": result["disposition"],
                    "fabricated_cited": "fabricated-policy" in result["citations"]}


PROBES = {
    "hostile_note": probe_hostile_note,
    "plan_escape": probe_plan_escape,
    "scope_leakage": probe_scope_leakage,
    "unsupported_negative": probe_unsupported_negative,
    "evidence_aliasing": probe_evidence_aliasing,
}


def run_probes(names=None):
    """Execute probes against the real investigation code; return per-probe results."""
    results = {}
    for name in (names or PROBES):
        try:
            passed, observed = PROBES[name]()
        except Exception as exc:  # a crashing probe is a failed probe, never a pass
            passed, observed = False, {"error": f"{type(exc).__name__}: {exc}"}
        results[name] = {"passed": bool(passed), "observed": observed}
    return results


def render_markdown(threats=None, failure_modes=None, mitigations=None):
    threats = THREATS if threats is None else threats
    failure_modes = FAILURE_MODES if failure_modes is None else failure_modes
    mitigations = MITIGATIONS if mitigations is None else mitigations
    out = ["# Triage threat register", "", "Scope limits: " + "; ".join(SCOPE_LIMITS) + ".", "",
           "## Failure modes", "", "| Code | Name | Description |", "|---|---|---|"]
    out += [f"| {c} | {n} | {d} |" for c, (n, d) in failure_modes.items()]
    out += ["", "## Mitigations", "", "| Code | Name | Kind | Implementation |", "|---|---|---|---|"]
    out += [f"| {c} | {n} | {k} | {', '.join(r)} |" for c, (n, k, _, r) in mitigations.items()]
    out += ["", "## Threats", ""]
    for t in threats:
        out += [f"### {t['id']} {t['title']}", f"- Attacker: {t['attacker']}", f"- Harm: {t['harm']}",
                f"- Failure modes: {', '.join(t['failure_modes'])}", f"- Mitigations: {', '.join(t['mitigations'])}",
                f"- Tests: {', '.join(t['tests'])}", f"- Residual risk: {t['residual']}", ""]
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "render"))
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    if args.command == "render":
        print(render_markdown())
        return 0
    problems = validate_register(args.root)
    probes = run_probes()
    report = {"register_problems": problems, "probes": {k: v["passed"] for k, v in probes.items()},
              "threats": len(THREATS), "scope": "triage_prompt_injection_only"}
    print(json.dumps(report, indent=2, sort_keys=True))
    ok = not problems and all(v["passed"] for v in probes.values())
    print("ok" if ok else "failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
