"""Evidence-graded mitigation taxonomy for the triage workflow.

``docs/policy/mitigation_taxonomy.json`` maps each mitigation of the register in
``portfolio/threat_model.py`` (plus documented extension controls) to its
implementation symbols, its tests and an evidence grade:

* ``implemented``        code exists; no software test is cited.
* ``tested_in_software`` code exists and cited unit tests exist in the repository.
* ``measured``           tested, and a retained result file contains a quantitative
                         observation about the control (the quoted excerpt must
                         appear verbatim in that file).

A grade is a statement about what evidence exists in this repository, not about
how well a control would work against unseen attacks. The checker rejects
references that do not resolve, a grade that its evidence does not support, and
quantitative claims on entries that are not graded ``measured``.

CLI::

    python -m portfolio.mitigation_taxonomy check     # exit 1 on any problem
    python -m portfolio.mitigation_taxonomy render    # Markdown table to stdout
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import threat_model as tm
from .policy_memo import _rows, _symbol_exists

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = ROOT / "docs" / "policy" / "mitigation_taxonomy.json"
TAXONOMY_DOC = ROOT / "docs" / "policy" / "MITIGATION_TAXONOMY.md"

GRADES = ("implemented", "tested_in_software", "measured")
KINDS = ("prevent", "fail_closed", "detect")
QUANTITATIVE = re.compile(r"\d+\s*/\s*\d+|\d+(?:\.\d+)?\s*%")


def _confined(root, relative):
    """Resolve ``relative`` under ``root``; None if it is not a string or escapes root.

    Absolute paths, ``..`` segments and symlinks that leave the repository are all
    rejected, so a taxonomy entry cannot be satisfied by a file outside the tree."""
    if not isinstance(relative, str) or not relative.strip():
        return None
    base = Path(root).resolve()
    target = (base / relative).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        return None
    return target


def _ref_exists(root, ref):
    if not isinstance(ref, str):
        return False
    path, _, name = ref.partition("::")
    file = _confined(root, path)
    return bool(name) and file is not None and file.is_file() and _symbol_exists(file, name.split(".")[-1])


def load(path=TAXONOMY):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check_taxonomy(data, root=ROOT):
    """Return a list of problems; an empty list means the taxonomy is consistent."""
    root = Path(root)
    problems = []
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        return ["taxonomy must be an object with an entries list"]
    if data.get("grades") != list(GRADES):
        problems.append("grades declaration differs from the checker")
    seen = set()
    for index, entry in enumerate(data["entries"]):
        if not isinstance(entry, dict):
            problems.append(f"entry {index}: not an object")
            continue
        code = entry.get("code", "?")
        if code in seen:
            problems.append(f"{code}: duplicate entry")
        seen.add(code)
        for field in ("name", "kind", "grade", "note"):
            if not str(entry.get(field, "")).strip():
                problems.append(f"{code}: empty {field}")
        if entry.get("kind") not in KINDS:
            problems.append(f"{code}: unknown kind {entry.get('kind')!r}")
        if entry.get("grade") not in GRADES:
            problems.append(f"{code}: unknown grade {entry.get('grade')!r}")
        implementation, tests = entry.get("implementation") or [], entry.get("tests") or []
        if not isinstance(implementation, list) or not isinstance(tests, list):
            problems.append(f"{code}: implementation and tests must be lists")
            implementation = implementation if isinstance(implementation, list) else []
            tests = tests if isinstance(tests, list) else []
        if not implementation:
            problems.append(f"{code}: no implementation reference")
        problems += [f"{code}: missing implementation {r}" for r in implementation if not _ref_exists(root, r)]
        problems += [f"{code}: missing test {r}" for r in tests if not _ref_exists(root, r)]
        grade, measurement = entry.get("grade"), entry.get("measurement")
        if grade in ("tested_in_software", "measured") and not tests:
            problems.append(f"{code}: grade {grade} needs at least one test")
        if grade == "implemented" and tests:
            problems.append(f"{code}: grade implemented must not cite tests")
        if grade == "measured":
            if not isinstance(measurement, dict) or not {"file", "excerpt"} <= set(measurement):
                problems.append(f"{code}: measured grade needs a measurement with file and excerpt")
            else:
                result = _confined(root, measurement["file"])
                if result is None:
                    problems.append(f"{code}: measurement file outside the repository or invalid")
                elif not result.is_file():
                    problems.append(f"{code}: measurement file missing {measurement['file']}")
                elif not isinstance(measurement["excerpt"], str) or \
                        measurement["excerpt"] not in result.read_text(encoding="utf-8"):
                    problems.append(f"{code}: measurement excerpt not found in {measurement['file']}")
        else:
            if measurement:
                problems.append(f"{code}: measurement present but grade is {grade}")
            if QUANTITATIVE.search(str(entry.get("note", ""))):
                problems.append(f"{code}: quantitative claim on an entry that is not measured")
        extension = bool(entry.get("extension"))
        registered = tm.MITIGATIONS.get(code)
        if registered is None:
            if not extension:
                problems.append(f"{code}: not in the register and not marked as extension")
        else:
            if extension:
                problems.append(f"{code}: register entry marked as extension")
            name, kind, _, refs = registered
            if entry.get("name") != name:
                problems.append(f"{code}: name differs from register")
            if entry.get("kind") != kind:
                problems.append(f"{code}: kind differs from register")
            if sorted(map(str, implementation)) != sorted(refs):
                problems.append(f"{code}: implementation differs from register")
    problems += [f"{code}: register mitigation missing from taxonomy" for code in tm.MITIGATIONS if code not in seen]
    return problems


def render_markdown(data):
    out = ["| Code | Control | Kind | Grade | Implementation |", "|---|---|---|---|---|"]
    for e in data["entries"]:
        out.append(f"| {e['code']} | {e['name']} | {e['kind']} | {e['grade']} | "
                   f"{', '.join('`' + r + '`' for r in e['implementation'])} |")
    return "\n".join(out)


def check_document(text, data):
    """The Markdown table must carry the same code, kind and grade as the JSON."""
    problems = []
    rows = {r[0]: r for r in _rows(text) if re.fullmatch(r"M\d+", r[0]) and len(r) >= 5}
    for e in data["entries"]:
        row = rows.get(e["code"])
        if row is None:
            problems.append(f"{e['code']}: missing from document table")
        elif (row[2], row[3]) != (e["kind"], e["grade"]):
            problems.append(f"{e['code']}: kind or grade differs from JSON")
    problems += [f"{c}: document row not in JSON" for c in sorted(set(rows) - {e["code"] for e in data["entries"]})]
    for grade in GRADES:
        if grade not in text:
            problems.append(f"grade {grade} not explained in document")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "render"))
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    taxonomy = args.root / "docs" / "policy" / "mitigation_taxonomy.json"
    document = args.root / "docs" / "policy" / "MITIGATION_TAXONOMY.md"
    try:
        data = load(taxonomy)
    except (OSError, ValueError) as exc:
        print(json.dumps({"taxonomy_problems": [f"cannot load taxonomy: {exc.__class__.__name__}"]}, indent=2))
        print("failed")
        return 1
    if args.command == "render":
        print(render_markdown(data))
        return 0
    problems = check_taxonomy(data, args.root)
    try:
        problems += check_document(document.read_text(encoding="utf-8"), data)
    except OSError:
        problems.append("cannot read MITIGATION_TAXONOMY.md")
    counts = {g: sum(e.get("grade") == g for e in data.get("entries", [])) for g in GRADES}
    print(json.dumps({"taxonomy_problems": problems, "grade_counts": counts}, indent=2, sort_keys=True))
    print("ok" if not problems else "failed")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
