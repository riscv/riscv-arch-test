# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: Apache-2.0

"""Coverpoint tables from the CSV test plans and the privileged YAML test plans."""

import csv
import itertools
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

from ctpgen import adoc
from ctpgen.norm import NormFile, coverpoint_refs

# Instruction columns per table
INSTRUCTIONS_PER_TABLE = 12


def csv_tables(path: Path, source: Path) -> str:
    """A CSV test plan as tables with one instruction per column.

    The CSV header names the rows and each CSV row becomes a column. A blank CSV row ends a table.
    Rows that are blank in a table and the Type row are left out.
    """
    with path.open(newline="", encoding="utf-8") as f:
        names, *columns = list(csv.reader(f))
    columns = [c + [""] * (len(names) - len(c)) for c in columns]
    groups = [list(g) for blank, g in itertools.groupby(columns, lambda c: not any(s.strip() for s in c)) if not blank]
    suite = path.stem
    lines = [*adoc.header(source), f"[[t-{suite}-coverpoints]]", f".{suite} Instruction Coverpoints"]
    for group in groups:
        for start in range(0, len(group), INSTRUCTIONS_PER_TABLE):
            chunk = group[start : start + INSTRUCTIONS_PER_TABLE]
            # Coverpoint names are longer than instruction names, so their column is wider.
            lines += ["[options=header]", "[%autofit]", f'[cols="3{",2" * len(chunk)}"]', ",==="]
            lines += [
                ",".join([name, *(c[i] for c in chunk)])
                for i, name in enumerate(names)
                if name.strip().lower() != "type" and any(c[i].strip() for c in chunk)
            ]
            lines += [",===", ""]
    return "\n".join(lines) + "\n"


# Privileged plan row fields, in column order
FIELDS = {
    "goal": "Goal",
    "description": "Feature Description",
    "expectation": "Expectation",
    "bins": "Bins",
    "id": "ID",
    "rules": "Normative Rule",
    "check": "Pass/Fail Criteria",
    "status": "Status",
    "coverage": "Coverage",
    "notes": "Notes",
}

_COVERGROUP_RE = re.compile(r"^\s*covergroup\s+(\w+)\b(.*?)^\s*endgroup\b", re.MULTILINE | re.DOTALL)
_COVERPOINT_RE = re.compile(r"^\s*(\w+)\s*:\s*(?:coverpoint|cross)\b", re.MULTILINE)
_INCLUDE_RE = re.compile(r'^\s*`include\s+"([^"]+)"', re.MULTILINE)


def load_coverage(coverage_dir: Path) -> tuple[dict[str, str], dict[str, set[str]]]:
    """From coverpoints/priv/<suite>_coverage.svh: covergroup -> suite, and suite or covergroup -> coverpoints.
    A covergroup's coverpoints include those of the files it includes, relative to coverpoints/. A suite's
    covergroups include those of the files in coverpoints/priv that it includes outside a covergroup, such as
    <suite>_coverage_handwritten.svh."""
    owner: dict[str, str] = {}
    coverpoints: dict[str, set[str]] = defaultdict(set)
    for path in sorted(coverage_dir.glob("*_coverage.svh")):
        suite = path.name.removesuffix("_coverage.svh")
        text = path.read_text(encoding="utf-8")
        outside = _COVERGROUP_RE.sub("", text)
        text += "".join(
            (coverage_dir / inc).read_text(encoding="utf-8")
            for inc in _INCLUDE_RE.findall(outside)
            if (coverage_dir / inc).is_file()
        )
        for group, body in _COVERGROUP_RE.findall(text):
            owner[group] = suite
            texts = [
                body,
                *((coverage_dir.parent / inc).read_text(encoding="utf-8") for inc in _INCLUDE_RE.findall(body)),
            ]
            coverpoints[group] = {name for text in texts for name in _COVERPOINT_RE.findall(text)}
            coverpoints[suite] |= coverpoints[group]
    return owner, dict(coverpoints)


def group_plans(group: str, owner: dict[str, str], plans: set[str], shared: dict[str, set[str]]) -> set[str]:
    """The plans that describe a covergroup.

    A covergroup belongs to the plan of the suite whose coverage file declares it. A covergroup that no
    coverage file declares belongs to the suite its name starts with. A declared covergroup
    <suite>_<group>_cg belongs to the plan <suite>_<group> and to the plan with the longest name that
    prefixes the covergroup (Sv_H for Sv_H_vsstage_cg), instead of <suite>'s own plan. It also belongs to
    every plan that lists it in its covergroups.
    """
    suite = owner.get(group, group.split("_")[0])
    targets = {suite}
    if group in owner and group != f"{suite}_cg":
        longest = max((p for p in plans if group.startswith(f"{p}_")), key=len, default=suite)
        targets = {group.removesuffix("_cg"), longest}
    return targets | {p for p, groups in shared.items() if group in groups}


def rule_map(
    norm_files: list[NormFile], owner: dict[str, str], plans: set[str], shared: dict[str, set[str]]
) -> dict[str, dict[str, list[str]]]:
    """plan -> coverpoint -> rule names, inverted from the coverpoints/norm files.

    A rule belongs to every plan that describes the covergroup it names (group_plans).
    """
    out: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for norm in norm_files:
        for entry in norm.entries:
            for mapping in entry.coverpoints:
                for group, coverpoint in coverpoint_refs(mapping):
                    for plan in group_plans(group, owner, plans, shared):
                        rules = out[plan][coverpoint]
                        rules += [n for n in entry.names if n not in rules]
    return out


def _widths(columns: list[list[str]]) -> str:
    """Relative column widths that grow with the square root of the longest cell."""
    widths = [max(1, min(8, round(min(max(map(len, c)), 3000) ** 0.5 / 5))) for c in columns]
    widths[0] = max(widths[0], 2)
    return ",".join(map(str, widths))


def _cell(text: object) -> str:
    # Plan text is not AsciiDoc, so << is a shift, not a cross-reference.
    return adoc.cell(str(text).replace("<<", "&#60;&#60;"))


# Plans being rewritten, whose problems are reported as warnings instead of errors until then.
WARN_ONLY = {"Ssstrict_S", "Ssstrict_U", "SsstrictV"}


def _problem(suite: str, items: set[str], what: str) -> list[str]:
    return [f"{suite}: {len(items)} {what}: {', '.join(sorted(items))}"] if items else []


def _row_coverpoints(entry: dict[str, Any], declared: set[str]) -> list[str]:
    """The coverpoints a plan row lists.

    A row may list several coverpoints, one per line; other lines are notes. A name may stand for a family of
    coverpoints, e.g. cp_hedeleg for cp_hedeleg_*.
    """
    listed = [ln.strip() for ln in entry.get("name", "").splitlines() if re.fullmatch(r"\w+", ln.strip())]
    return [
        c
        for cp in listed
        for c in ([cp] if cp in declared else [cp, *sorted(d for d in declared if d.startswith(f"{cp}_"))])
    ]


def _not_tested(entry: dict[str, Any]) -> bool:
    """A row for a coverpoint that is planned but not written yet."""
    return str(entry.get("status", "")).startswith("Not tested")


def plan_tables(
    plan: dict[str, Any],
    rules: dict[str, list[str]],
    cov: set[str] | None,
    source: Path,
    listed_elsewhere: set[str],
) -> tuple[str, list[str]]:
    """A privileged test plan as its prose, setup table and coverpoint table, and its problems.

    The Normative Rule column lists the rules that coverpoints/norm maps to each row's coverpoints.
    The problems are listed coverpoints that cov does not declare, except in rows that are not tested yet,
    and mapped rules that no row lists, here or for a coverpoint in listed_elsewhere.
    """
    suite = plan["suite"]
    title = plan.get("title", f"{suite} Coverpoints")
    entries = plan["coverpoints"]
    rows = [e for e in entries if "heading" not in e]
    unplaced = {r for cp, names in rules.items() if cp not in listed_elsewhere for r in names}
    problems: list[str] = []
    lines = adoc.header(source)

    if not rows:
        # The anchor goes on the prose.
        lines.append(f"[[t-{suite}-coverpoints]]")
        if "description" not in plan and "notes" not in plan:
            lines += [f"No {title.lower()} have been defined yet.", ""]
    if "description" in plan:
        lines += [plan["description"].strip(), ""]
    if "setup" in plan:
        columns = plan["setup"]["columns"]
        steps = [adoc.row([_cell(s.get(c, "")) for c in ["step", *columns]]) for s in plan["setup"]["steps"]]
        lines += adoc.table(["Step", *columns], steps, ",".join(["2"] + ["3"] * len(columns)), f"{suite} Test Setup")
    if "notes" in plan:
        lines += [plan["notes"].strip(), ""]

    if rows:
        fields = [k for k in FIELDS if any(e.get(k) for e in rows) or (k == "rules" and rules)]
        declared = (cov or set()) | rules.keys()
        undeclared: set[str] = set()
        cells: list[list[str]] = []
        body = []
        for e in entries:
            if "heading" in e:
                body.append(f"{len(fields) + 1}+|{_cell(e['heading'])}")
                continue
            name = e.get("name", "")
            cps = _row_coverpoints(e, declared)
            if cov is not None and not _not_tested(e):
                undeclared |= {cp for cp in cps if cp not in cov and not any(c.startswith(f"{cp}_") for c in cov)}
            names = list(dict.fromkeys(r for cp in cps for r in rules.get(cp, [])))
            unplaced -= set(names)
            row = {**e, "rules": "\n".join(names)}
            cells.append([_cell(name), *(_cell(row.get(k, "")) for k in fields)])
            body.append(adoc.row(cells[-1]))
        header_cells = ["Coverpoint", *(FIELDS[k] for k in fields)]
        widths = _widths([list(c) for c in zip(header_cells, *cells)])
        lines += adoc.table(header_cells, body, widths, title, f"t-{suite}-coverpoints")
        problems += _problem(suite, undeclared, "coverpoints not declared in its coverage")
    problems += _problem(suite, unplaced, f"rules mapped to {suite} coverpoints that no row lists")
    return "\n".join(lines), problems


def plan_of(group: str, plans: set[str]) -> str | None:
    """The plan with the longest name p for which the covergroup is p_<group>_cg."""
    return max((p for p in plans if group.startswith(f"{p}_")), key=len, default=None)


def plan_coverpoints(
    suite: str, coverpoints: dict[str, set[str]], plans: set[str], shared: set[str]
) -> set[str] | None:
    """The coverpoints declared in the suite's coverage file, and in the shared covergroups the plan lists.

    For a plan named after one covergroup <suite>_<group>_cg of a merged suite, the coverpoints of that
    covergroup and of the group's other covergroups <suite>_<group>_<x>_cg that no plan with a longer name
    claims. None if none of these exists.
    """
    extra = [coverpoints[g] for g in shared if g in coverpoints]
    if suite in coverpoints:
        return coverpoints[suite].union(*extra)
    if f"{suite}_cg" not in coverpoints:
        return set().union(*extra) if extra else None
    return set().union(
        *extra,
        *(cps for group, cps in coverpoints.items() if group.endswith("_cg") and plan_of(group, plans) == suite),
    )


def write_tables(root: Path, norm_files: list[NormFile], out_dir: Path) -> None:
    """Write <suite>.adoc for each CSV test plan and privileged YAML test plan.

    A privileged suite with a YAML plan gets its tables from the YAML. Its CSV only drives covergroup generation.
    """
    (out_dir / "priv").mkdir(parents=True, exist_ok=True)
    priv_dir = root / "testplans/priv"
    csvs = [
        *(root / "testplans").glob("*.csv"),
        *(p for p in priv_dir.glob("*.csv") if not p.with_suffix(".yaml").exists()),
    ]
    for path in csvs:
        out = out_dir / path.relative_to(root / "testplans").with_suffix(".adoc")
        out.write_text(csv_tables(path, path.relative_to(root)), encoding="utf-8")

    yaml = YAML()
    plans = {path: yaml.load(path) for path in sorted(priv_dir.glob("*.yaml"))}
    owner, coverpoints = load_coverage(root / "coverpoints/priv")
    plan_names = {p["suite"] for p in plans.values()}
    shared = {p["suite"]: set(p.get("covergroups", [])) for p in plans.values()}
    plan_rules = rule_map(norm_files, owner, plan_names, shared)
    covs = {s: plan_coverpoints(s, coverpoints, plan_names, shared[s]) for s in plan_names}
    # A coverpoint of a shared covergroup may be listed by the plan that shares it instead.
    listed = {
        p["suite"]: {
            cp
            for e in p["coverpoints"]
            if "heading" not in e
            for cp in _row_coverpoints(e, (covs[p["suite"]] or set()) | plan_rules.get(p["suite"], {}).keys())
        }
        for p in plans.values()
    }
    own = {s: {g for g in owner if s in group_plans(g, owner, plan_names, {})} for s in plan_names}
    errors = []
    for path, plan in plans.items():
        suite = plan["suite"]
        sharing = {s for s in plan_names if shared[s] & own[suite] or shared[suite] & own[s]} - {suite}
        elsewhere = {cp for s in sharing for cp in listed[s]}
        text, problems = plan_tables(plan, plan_rules.get(suite, {}), covs[suite], path.relative_to(root), elsewhere)
        (out_dir / f"priv/{suite}.adoc").write_text(text, encoding="utf-8")
        for problem in problems:
            if suite in WARN_ONLY:
                print(f"warning: {problem}", file=sys.stderr)
            else:
                errors.append(f"{path.relative_to(root)}: {problem}")
    if errors:
        raise ValueError("\n".join(errors))
