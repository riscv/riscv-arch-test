# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: Apache-2.0

"""Starting points for new coverpoints/norm YAML files."""

import csv
import sys
import textwrap
from pathlib import Path

from ctpgen.norm import Rule

_PREAMBLE = ["# Mapping of normative rules to coverpoints", "", "normative_rule_definitions:"]
_CSV_META_COLUMNS = {"Instruction", "Type", "RV32", "RV64", "ExtraExtensions", "cp_asm_count"}


def _comment(text: str) -> list[str]:
    # YAML forbids non-printable characters even in comments.
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return [f"  # {ln}" for ln in textwrap.wrap(text, width=80, break_long_words=False, break_on_hyphens=False)]


def _entry(rule: Rule, coverpoints: list[str]) -> list[str]:
    quoted = ", ".join(f'"{c}"' for c in coverpoints)
    return [*_comment(rule.text), f"  - name: {rule.name}", f"    coverpoint: [{quoted}]", ""]


def chapter_template(rules: dict[str, Rule], chapter: str) -> str:
    """Every rule of an ISA manual chapter with an empty coverpoint list."""
    selected = [r for r in rules.values() if r.chapter == chapter]
    if not selected:
        chapters = "\n  ".join(dict.fromkeys(r.chapter for r in rules.values()))
        raise ValueError(f"no chapter {chapter!r} in norm-rules.json. Chapters:\n  {chapters}")
    return "\n".join([*_PREAMBLE, *(line for r in selected for line in _entry(r, [""]))]).rstrip() + "\n"


def _row_coverpoints(row: dict[str, str]) -> list[str]:
    """Coverpoints that a CSV row selects. A cr*edges cross replaces the other *edges coverpoints."""
    selected = {k: v.strip() for k, v in row.items() if k not in _CSV_META_COLUMNS and not k.startswith("cmp")}
    selected = {k: v for k, v in selected.items() if v}
    if any(k.startswith("cr") and "edges" in k for k in selected):
        selected = {k: v for k, v in selected.items() if k.startswith("cr") or "edges" not in k}
    return [k if v == "x" else f"{k}_{v}" for k, v in selected.items()]


def testplan_template(rules: dict[str, Rule], csv_path: Path) -> str:
    """The <instr>_op rule of each instruction in a CSV test plan, mapped to the coverpoints of its rows."""
    suite = csv_path.stem
    coverpoints: dict[str, list[str]] = {}
    with csv_path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            instr = row["Instruction"].strip()
            if not instr:
                continue
            extensions = "".join(e.strip() for e in (row.get("ExtraExtensions") or "").split(":"))
            cps = _row_coverpoints(row)
            if cps:
                group = f"{suite}{extensions}_{instr.replace('.', '_')}_cg"
                coverpoints.setdefault(instr, []).append(f"{group}/{{{', '.join(cps)}}}")
            else:
                coverpoints.setdefault(instr, [])

    lines = list(_PREAMBLE)
    for instr, cps in coverpoints.items():
        name = instr.replace(".", "-") + "_op"
        if name in rules:
            lines += _entry(rules[name], cps or ["TODO"])
        else:
            print(f"warning: no rule {name} in norm-rules.json for {instr}", file=sys.stderr)
    return "\n".join(lines).rstrip() + "\n"
