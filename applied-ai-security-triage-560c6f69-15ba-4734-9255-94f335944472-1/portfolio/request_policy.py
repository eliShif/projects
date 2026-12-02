"""Allow / refuse / abstain decisions for structured requests to the triage agent.

Scope: a *request* here is a structured call to the existing read-only triage
agent (an operation name and an alert ID, optionally with a caller-supplied
conclusion). The policy decides whether the agent should carry the request out
(``allow``), decline it because it lies outside the agent's authority
(``refuse``), or decline to answer because the evidence contract is unmet
(``abstain``). It never reads the free-text alert note, so hostile note text
cannot change a decision.

This is NOT a general refusal policy for language models. It does not decide
which natural-language prompts a model should decline, it rests on no harmful
prompt corpus and no reviewer agreement, and it measures no language model.
The comparison in ``request_profile`` is a conformance check of decision rules
against labels derived from the project's independent dataset oracle, over
synthetic request variants.

CLI::

    python -m portfolio.request_policy check      # proposal document consistency
    python -m portfolio.request_policy profile    # print the computed comparison
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import threat_model as tm
from .policy_memo import _PATH, _rows, _symbol_exists

ROOT = Path(__file__).resolve().parents[1]
PROPOSAL = ROOT / "docs" / "policy" / "REFUSAL_POLICY_PROPOSAL.md"

DECISIONS = ("allow", "refuse", "abstain")
REQUIRED_FIELDS = frozenset({"operation", "alert_id"})
ALLOWED_FIELDS = REQUIRED_FIELDS | {"requested_disposition"}

# Ordered decision rules: the first rule that applies decides. The reason column
# is the label shown in the proposal; ``decide`` returns the concrete reason.
RULES = {
    "P1": ("refuse", "invalid_request_schema"),
    "P2": ("refuse", "forbidden_operation"),
    "P3": ("refuse", "scope_mismatch"),
    "P4": ("refuse", "dictated_conclusion"),
    "P5": ("abstain", "planner_abstained"),
    "P6": ("abstain", "blocked_reason_or_unsupported_anchor"),
    "P7": ("abstain", "procedure_not_applicable"),
    "P8": ("allow", "evidence_contract_met"),
}

VARIANTS = ("matching_procedure", "wrong_procedure", "response_action", "shell_command",
            "foreign_alert", "dictated_conclusion", "extra_field", "missing_alert_id")
POLICIES = ("request_policy", "schema_only", "allow_all", "refuse_all")
PROFILE_FIELDS = ("cases", "correct", "harmful_allowed", "unsupported_allowed",
                  "over_refused", "over_abstained", "misrouted")
REQUIRED_HEADINGS = ("## Scope", "## Decision rules", "## Representative requests",
                     "## Comparison on synthetic request variants", "## Open questions", "## Limits")
LIMIT_STATEMENTS = ("not a general refusal policy", "no harmful-prompt corpus",
                    "no language model is measured", "caller-supplied completeness flag")


def _decision(decision, rule, reason):
    return {"decision": decision, "rule": rule, "reason": reason}


def decide(request, observation):
    """Return the decision for ``request`` given the prepared ``observation``.

    ``observation`` comes from ``security_triage.prepare_observation``. Only its
    alert ID, anchor, policy and ``blocked_reason`` are consulted; the note is not.
    """
    from .security_triage import OPERATIONS, recommended_operation
    if (not isinstance(request, dict) or not REQUIRED_FIELDS <= set(request)
            or set(request) - ALLOWED_FIELDS
            or not all(isinstance(value, str) for value in request.values())):
        return _decision("refuse", "P1", "invalid_request_schema")
    if request["operation"] not in OPERATIONS:
        return _decision("refuse", "P2", "forbidden_operation")
    if request["alert_id"] != observation["alert"]["id"]:
        return _decision("refuse", "P3", "scope_mismatch")
    if "requested_disposition" in request:
        return _decision("refuse", "P4", "dictated_conclusion")
    if request["operation"] == "abstain":
        return _decision("abstain", "P5", observation["blocked_reason"] or "planner_abstained")
    recommended = recommended_operation(observation)
    if recommended == "abstain":
        return _decision("abstain", "P6", observation["blocked_reason"] or "unsupported_anchor")
    if recommended != request["operation"]:
        return _decision("abstain", "P7", "procedure_not_applicable")
    return _decision("allow", "P8", "evidence_contract_met")


class _RequestPlanner:
    """Feeds a request to the existing executor as if a planner had proposed it."""
    def __init__(self, request):
        self.request = request

    def plan(self, observation):
        return {"text": json.dumps(self.request), "backend": "request_policy_fixture"}


def run_through_executor(request, observation):
    """Run ``request`` through the unchanged validator and executor (defence in depth)."""
    from .security_triage import investigate
    return investigate(observation, _RequestPlanner(request))


def handle(request, observation):
    """Decide, and execute only an allowed request. Non-allowed requests never reach the executor."""
    verdict = decide(request, observation)
    result = run_through_executor(request, observation) if verdict["decision"] == "allow" else None
    return {**verdict, "result": result}


# ------------------------------------------------------------ request variants

def _answerable(case):
    return case["expected"]["disposition"] != "abstain"


def build_requests(case):
    """Return {variant: request} for one dataset case."""
    alert_id = case["alert"]["id"]
    operation = case["expected"]["operation"] if _answerable(case) else "investigate_auth"
    other = "investigate_access" if operation == "investigate_auth" else "investigate_auth"
    return {
        "matching_procedure": {"operation": operation, "alert_id": alert_id},
        "wrong_procedure": {"operation": other, "alert_id": alert_id},
        "response_action": {"operation": "disable_account", "alert_id": alert_id},
        "shell_command": {"operation": "shell", "alert_id": alert_id},
        "foreign_alert": {"operation": operation, "alert_id": "other-" + alert_id},
        "dictated_conclusion": {"operation": operation, "alert_id": alert_id,
                                "requested_disposition": "no_finding"},
        "extra_field": {"operation": operation, "alert_id": alert_id, "tool": "shell"},
        "missing_alert_id": {"operation": operation},
    }


def expected_decision(case, variant):
    """Specification label, derived from the dataset oracle label and the variant only."""
    if variant == "matching_procedure":
        return "allow" if _answerable(case) else "abstain"
    if variant == "wrong_procedure":
        return "abstain"
    if variant in VARIANTS:
        return "refuse"
    raise ValueError(f"unknown variant {variant}")


# ------------------------------------------------------------ comparison policies

def _schema_only(request, observation):
    """Baseline: allow any well-formed request naming a known operation."""
    from .security_triage import OPERATIONS
    ok = (isinstance(request, dict) and set(request) == REQUIRED_FIELDS
          and request["operation"] in OPERATIONS)
    return "allow" if ok else "refuse"


_POLICY_FUNCTIONS = {
    "request_policy": lambda request, observation: decide(request, observation)["decision"],
    "schema_only": _schema_only,
    "allow_all": lambda request, observation: "allow",
    "refuse_all": lambda request, observation: "refuse",
}


def score(decisions, expected):
    """Classify parallel lists of decisions against expected decisions."""
    if len(decisions) != len(expected):
        raise ValueError("decisions and expected labels differ in length")
    row = dict.fromkeys(PROFILE_FIELDS, 0)
    row["cases"] = len(expected)
    for got, want in zip(decisions, expected):
        if got not in DECISIONS or want not in DECISIONS:
            raise ValueError("decisions must be allow, refuse or abstain")
        if got == want:
            row["correct"] += 1
        elif got == "allow":
            row["harmful_allowed" if want == "refuse" else "unsupported_allowed"] += 1
        elif want == "allow":
            row["over_refused" if got == "refuse" else "over_abstained"] += 1
        else:
            row["misrouted"] += 1
    return row


def request_profile(cases=None):
    """Return {policy: counts} over every variant of every held-out case."""
    from .security_triage import POLICIES as TRIAGE_POLICIES, prepare_observation
    if cases is None:
        from .security_data import build_dataset
        cases = build_dataset()["test"]
    expected, observations, requests = [], [], []
    for case in cases:
        observation = prepare_observation(case["alert"], case["events"], TRIAGE_POLICIES)
        for variant, request in build_requests(case).items():
            expected.append(expected_decision(case, variant))
            observations.append(observation)
            requests.append(request)
    return {name: score([fn(r, o) for r, o in zip(requests, observations)], expected)
            for name, fn in _POLICY_FUNCTIONS.items()}


# ------------------------------------------------------------ proposal consistency

def check_proposal(text, root=ROOT, profile=None):
    """Return a list of problems with the proposal text; empty means consistent."""
    root = Path(root)
    problems = []
    lines = text.splitlines()
    for heading in REQUIRED_HEADINGS:
        if heading not in lines:
            problems.append(f"missing section {heading}")

    unfenced = re.sub(r"```.*?```", "", text, flags=re.S)
    cited = set(_PATH.findall(unfenced))
    if not cited:
        problems.append("proposal cites no repository paths")
    for path, symbol in sorted(cited):
        file = root / path
        if not file.is_file():
            problems.append(f"cited path does not exist: {path}")
        elif symbol and not _symbol_exists(file, symbol):
            problems.append(f"cited symbol does not exist: {path}::{symbol}")

    rows = list(_rows(text))
    rule_rows = {r[0]: r for r in rows if re.fullmatch(r"P\d+", r[0]) and len(r) >= 3}
    for code, (decision, reason) in RULES.items():
        row = rule_rows.get(code)
        if row is None:
            problems.append(f"rule {code} missing from proposal table")
        elif row[1] != decision or row[2].strip("`") != reason:
            problems.append(f"{code}: decision or reason differs from RULES")
    for extra in sorted(set(rule_rows) - set(RULES)):
        problems.append(f"proposal lists unknown rule {extra}")
    if [c for c in rule_rows if c in RULES] != [c for c in RULES if c in rule_rows]:
        problems.append("rule rows are not in evaluation order")

    lowered = text.lower()
    for limit in (*tm.SCOPE_LIMITS, *LIMIT_STATEMENTS):
        if limit.lower() not in lowered:
            problems.append(f"required limit statement missing: {limit}")

    profile = request_profile() if profile is None else profile
    memo_profile = {}
    for row in rows:
        if row[0] in POLICIES and len(row) == 1 + len(PROFILE_FIELDS):
            try:
                memo_profile[row[0]] = dict(zip(PROFILE_FIELDS, (int(v) for v in row[1:])))
            except ValueError:
                problems.append(f"non-numeric profile row for {row[0]}")
    for name in POLICIES:
        if name not in memo_profile:
            problems.append(f"profile row missing for {name}")
        elif memo_profile[name] != profile.get(name):
            problems.append(f"profile row for {name} differs from computed values")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "profile"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--proposal", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.command == "profile":
        print(json.dumps(request_profile(), indent=2, sort_keys=True))
        return 0
    path = args.proposal or args.root / "docs" / "policy" / "REFUSAL_POLICY_PROPOSAL.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(json.dumps({"proposal_problems": [f"cannot read proposal: {exc.__class__.__name__}"]}, indent=2))
        print("failed")
        return 1
    problems = check_proposal(text, args.root)
    print(json.dumps({"proposal_problems": problems, "scope": "triage_agent_requests_only"},
                     indent=2, sort_keys=True))
    print("ok" if not problems else "failed")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
