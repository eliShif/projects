"""Consistency checker and abstention-policy comparison for docs/POLICY_MEMO.md.

Two executable parts, both built on existing project code:

* ``abstention_profile`` runs three abstention policies over the 24 held-out
  synthetic cases from ``security_data`` and scores them against the independent
  labels: the project's evidence-contract policy (``RulePlanner`` through
  ``investigate``), a variant that ignores unmet evidence preconditions, and a
  variant that always abstains. It is an analogy for over- and under-refusal
  trade-offs. It is not a refusal policy for prompts and measures nothing about
  language models.
* ``check_memo`` verifies that the written memo only cites files and symbols
  that exist, that its threat and control tables agree with the register in
  ``threat_model``, that its numbers equal the computed profile and that the
  required sections and scope limits are present.

CLI::

    python -m portfolio.policy_memo check      # exit 1 if the memo is inconsistent
    python -m portfolio.policy_memo profile    # print the computed comparison
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import threat_model as tm

ROOT = Path(__file__).resolve().parents[1]
MEMO = ROOT / "docs" / "POLICY_MEMO.md"

REQUIRED_HEADINGS = (
    "## Scope",
    "## Threat model",
    "## Mitigation taxonomy",
    "## Abstention policy as an analogy",
    "## Qualitative case comparison",
    "## Recommendations",
    "## Literature pointers",
    "## Limits",
)
POLICIES = ("contract_abstention", "ignore_preconditions", "always_abstain")
PROFILE_FIELDS = ("cases", "correct", "unsupported_answers", "over_abstentions", "wrong_answers")
ANALOGY_MARKERS = ("analogy only", "not a refusal policy")


# ------------------------------------------------------------ abstention policies

def _contract(case):
    from .security_triage import RulePlanner, investigate, prepare_observation
    observation = prepare_observation(case["alert"], case["events"])
    return investigate(observation, RulePlanner())["disposition"]


def _ignore_preconditions(case):
    """Answer whenever an anchor and a policy exist, whatever the evidence contract says."""
    from .security_triage import execute_investigation, prepare_observation, recommended_operation
    observation = prepare_observation(case["alert"], case["events"])
    observation["blocked_reason"] = None
    if observation["anchor"] is None or observation["policy"] is None:
        return "abstain"
    operation = recommended_operation(observation)
    if operation == "abstain":
        return "abstain"
    plan = {"operation": operation, "alert_id": observation["alert"]["id"]}
    return execute_investigation(plan, observation)["disposition"]


def _always_abstain(case):
    return "abstain"


_POLICY_FUNCTIONS = {"contract_abstention": _contract, "ignore_preconditions": _ignore_preconditions,
                     "always_abstain": _always_abstain}


def score(decisions, expected):
    """Score parallel lists of dispositions against expected dispositions."""
    if len(decisions) != len(expected):
        raise ValueError("decisions and expected labels differ in length")
    row = dict.fromkeys(PROFILE_FIELDS, 0)
    row["cases"] = len(expected)
    for got, want in zip(decisions, expected):
        if got == want:
            row["correct"] += 1
        elif want == "abstain":
            row["unsupported_answers"] += 1
        elif got == "abstain":
            row["over_abstentions"] += 1
        else:
            row["wrong_answers"] += 1
    return row


def abstention_profile(cases=None):
    """Return {policy: counts} over the held-out split (or the supplied cases)."""
    if cases is None:
        from .security_data import build_dataset
        cases = build_dataset()["test"]
    expected = [c["expected"]["disposition"] for c in cases]
    return {name: score([fn(c) for c in cases], expected) for name, fn in _POLICY_FUNCTIONS.items()}


# ------------------------------------------------------------ memo consistency

_PATH = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|md|json))(?:::([A-Za-z_][A-Za-z0-9_]*))?`")


def _rows(text):
    for line in text.splitlines():
        if line.startswith("|"):
            yield [cell.strip() for cell in line.strip().strip("|").split("|")]


def _codes(cell):
    return sorted(c.strip() for c in cell.split(",") if c.strip())


def _symbol_exists(file, name):
    text = file.read_text(encoding="utf-8")
    return re.search(rf"(?:(?:def|class)\s+{re.escape(name)}\b|^{re.escape(name)}\s*=)", text, re.M) is not None


def check_memo(text, root=ROOT, profile=None):
    """Return a list of problems with the memo text; an empty list means consistent."""
    root = Path(root)
    problems = []
    lines = text.splitlines()
    for heading in REQUIRED_HEADINGS:
        if heading not in lines:
            problems.append(f"missing section {heading}")

    unfenced = re.sub(r"```.*?```", "", text, flags=re.S)
    cited = set(_PATH.findall(unfenced))
    if not cited:
        problems.append("memo cites no repository paths")
    for path, symbol in sorted(cited):
        file = root / path
        if not file.is_file():
            problems.append(f"cited path does not exist: {path}")
        elif symbol and not _symbol_exists(file, symbol):
            problems.append(f"cited symbol does not exist: {path}::{symbol}")

    rows = list(_rows(text))
    threat_rows = {r[0]: r for r in rows if re.fullmatch(r"T\d+", r[0]) and len(r) >= 4}
    control_rows = {r[0]: r for r in rows if re.fullmatch(r"M\d+", r[0]) and len(r) >= 4}
    for threat in tm.THREATS:
        row = threat_rows.get(threat["id"])
        if row is None:
            problems.append(f"threat {threat['id']} missing from memo table")
            continue
        if _codes(row[2]) != sorted(threat["failure_modes"]):
            problems.append(f"{threat['id']}: failure modes differ from register")
        if _codes(row[3]) != sorted(threat["mitigations"]):
            problems.append(f"{threat['id']}: mitigations differ from register")
    for extra in sorted(set(threat_rows) - {t["id"] for t in tm.THREATS}):
        problems.append(f"memo lists unknown threat {extra}")
    for code, (_, kind, _, _) in tm.MITIGATIONS.items():
        row = control_rows.get(code)
        if row is None:
            problems.append(f"control {code} missing from memo table")
            continue
        if row[2] != kind:
            problems.append(f"{code}: kind {row[2]!r} differs from register kind {kind!r}")
        users = sorted(t["id"] for t in tm.THREATS if code in t["mitigations"])
        if _codes(row[3]) != users:
            problems.append(f"{code}: threats differ from register")
    for extra in sorted(set(control_rows) - set(tm.MITIGATIONS)):
        problems.append(f"memo lists unknown control {extra}")

    for reason in tm.ABSTENTION_REASONS:
        if reason not in text:
            problems.append(f"abstention reason {reason} not described")
    lowered = text.lower()
    for limit in (*tm.SCOPE_LIMITS, *ANALOGY_MARKERS):
        if limit.lower() not in lowered:
            problems.append(f"required limit statement missing: {limit}")

    profile = abstention_profile() if profile is None else profile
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
    parser.add_argument("--memo", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.command == "profile":
        print(json.dumps(abstention_profile(), indent=2, sort_keys=True))
        return 0
    memo = args.memo or args.root / "docs" / "POLICY_MEMO.md"
    try:
        text = memo.read_text(encoding="utf-8")
    except OSError as exc:
        print(json.dumps({"memo_problems": [f"cannot read memo: {exc.__class__.__name__}"]}, indent=2))
        print("failed")
        return 1
    problems = check_memo(text, args.root)
    register = tm.validate_register(args.root)
    print(json.dumps({"memo_problems": problems, "register_problems": register,
                      "scope": "triage_abstention_analogy_only"}, indent=2, sort_keys=True))
    ok = not problems and not register
    print("ok" if ok else "failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
