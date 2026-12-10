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
from ctpgen.norm import NormFile, Rule, coverpoint_refs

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


def rule_map(norm_files: list[NormFile], owner: dict[str, str], plans: set[str]) -> dict[str, dict[str, list[str]]]:
    """plan -> coverpoint -> rule names, inverted from the coverpoints/norm files.

    A rule belongs to the plan of the suite whose coverage file declares the covergroup it names.
    A covergroup that no coverage file declares belongs to the suite its name starts with.
    A rule that names a declared covergroup <suite>_<group>_cg belongs to the plan <suite>_<group> and to
    the plan with the longest name that prefixes the covergroup (Sv_H for Sv_H_vsstage_cg), instead of
    <suite>'s own plan.
    """
    out: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for norm in norm_files:
        for entry in norm.entries:
            for mapping in entry.coverpoints:
                for group, coverpoint in coverpoint_refs(mapping):
                    suite = owner.get(group, group.split("_")[0])
                    targets = {suite}
                    if group in owner and group != f"{suite}_cg":
                        longest = max((p for p in plans if group.startswith(f"{p}_")), key=len, default=suite)
                        targets = {group.removesuffix("_cg"), longest}
                    for plan in targets:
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


def _warn(suite: str, items: set[str], what: str) -> None:
    if items:
        print(f"warning: {suite}: {len(items)} {what}: {', '.join(sorted(items))}", file=sys.stderr)


def plan_tables(
    plan: dict[str, Any], rules: dict[str, list[str]], known_rules: set[str], cov: set[str] | None, source: Path
) -> str:
    """A privileged test plan as its prose, setup table and coverpoint table.

    The Normative Rule column lists the rules mapped to each row's coverpoints and the row's own rules.
    Raise ValueError for rules that are not in known_rules. Warn about listed coverpoints that cov does not
    declare and mapped rules that no row lists.
    """
    suite = plan["suite"]
    title = plan.get("title", f"{suite} Coverpoints")
    entries = plan["coverpoints"]
    rows = [e for e in entries if "heading" not in e]
    unplaced = {r for names in rules.values() for r in names}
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
        unknown: set[str] = set()
        cells: list[list[str]] = []
        body = []
        for e in entries:
            if "heading" in e:
                body.append(f"{len(fields) + 1}+|{_cell(e['heading'])}")
                continue
            name = e.get("name", "")
            # A row may list several coverpoints, one per line; other lines are notes. A name may stand for
            # a family of coverpoints, e.g. cp_hedeleg for cp_hedeleg_*.
            listed = [ln.strip() for ln in name.splitlines() if re.fullmatch(r"\w+", ln.strip())]
            cps = [
                c
                for cp in listed
                for c in ([cp] if cp in declared else [cp, *sorted(d for d in declared if d.startswith(f"{cp}_"))])
            ]
            if cov is not None:
                undeclared |= {cp for cp in cps if cp not in cov and not any(c.startswith(f"{cp}_") for c in cov)}
            names = list(dict.fromkeys([r for cp in cps for r in rules.get(cp, [])] + e.get("rules", [])))
            unknown |= set(names) - known_rules
            unplaced -= set(names)
            row = {**e, "rules": "\n".join(names)}
            cells.append([_cell(name), *(_cell(row.get(k, "")) for k in fields)])
            body.append(adoc.row(cells[-1]))
        header_cells = ["Coverpoint", *(FIELDS[k] for k in fields)]
        widths = _widths([list(c) for c in zip(header_cells, *cells)])
        lines += adoc.table(header_cells, body, widths, title, f"t-{suite}-coverpoints")
        _warn(suite, undeclared, "coverpoints not declared in its coverage")
        if unknown:
            raise ValueError(f"{source}: {len(unknown)} rules not in norm-rules.json: {', '.join(sorted(unknown))}")
    _warn(suite, unplaced, f"rules mapped to {suite} coverpoints that no row lists")
    return "\n".join(lines)


def plan_of(group: str, plans: set[str]) -> str | None:
    """The plan with the longest name p for which the covergroup is p_<group>_cg."""
    return max((p for p in plans if group.startswith(f"{p}_")), key=len, default=None)


def plan_coverpoints(suite: str, coverpoints: dict[str, set[str]], plans: set[str]) -> set[str] | None:
    """The coverpoints declared in the suite's coverage file.

    For a plan named after one covergroup <suite>_<group>_cg of a merged suite, the coverpoints of that
    covergroup and of the group's other covergroups <suite>_<group>_<x>_cg that no plan with a longer name
    claims. None if neither exists.
    """
    if suite in coverpoints:
        return coverpoints[suite]
    if f"{suite}_cg" not in coverpoints:
        return None
    return set().union(
        *(cps for group, cps in coverpoints.items() if group.endswith("_cg") and plan_of(group, plans) == suite)
    )


def write_tables(root: Path, rules: dict[str, Rule], norm_files: list[NormFile], out_dir: Path) -> None:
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
    plan_rules = rule_map(norm_files, owner, plan_names)
    known = rules.keys() | {n for nf in norm_files if nf.untagged_upstream for n in nf.names}
    for path, plan in plans.items():
        suite = plan["suite"]
        cov = plan_coverpoints(suite, coverpoints, plan_names)
        text = plan_tables(plan, plan_rules.get(suite, {}), known, cov, path.relative_to(root))
        (out_dir / f"priv/{suite}.adoc").write_text(text, encoding="utf-8")
