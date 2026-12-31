# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: Apache-2.0

"""Normative rules: the ISA manual's norm-rules.json and the coverpoints/norm mappings."""

import importlib.util
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from ruamel.yaml import YAML

from ctpgen import adoc

# The ISA manual publishes the unprivileged and privileged volumes as one document.
SPEC_URL = "https://riscv.github.io/riscv-isa-manual/snapshot/spec/index.html"


@dataclass(frozen=True)
class Rule:
    name: str
    chapter: str
    text: str


@dataclass(frozen=True)
class NormEntry:
    names: list[str]
    coverpoints: list[str]


@dataclass(frozen=True)
class NormFile:
    """coverpoints/norm/<suite>.yaml: the rules a suite tests and the coverpoints that test them."""

    path: Path
    entries: list[NormEntry]
    # Where the suite's rule tags are pending, if they are not yet in the ISA manual.
    untagged_upstream: str | None

    @property
    def suite(self) -> str:
        return self.path.stem

    @property
    def names(self) -> set[str]:
        return {n for e in self.entries for n in e.names}


def load_rules(path: Path) -> dict[str, Rule]:
    """Rule name -> rule, in document order."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return {r["name"]: Rule(r["name"], r["chapter_name"], r["text"]) for r in data["normative_rules"]}


def strings(value: object, where: str) -> list[str]:
    """Raise ValueError if value is not a list of strings."""
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{where}: expected a list of strings, not {value!r}")
    return value


def load_yaml(path: Path, key: str) -> dict:
    """Load a YAML mapping. Raise ValueError if it does not have key."""
    data = YAML().load(path)
    if not isinstance(data, dict) or key not in data:
        raise ValueError(f"{path}: no '{key}'")
    return data


def load_norm_file(path: Path) -> NormFile:
    data = load_yaml(path, "normative_rule_definitions")
    entries = []
    for item in data["normative_rule_definitions"] or []:
        names = strings(item.get("names", [item.get("name")]), f"{path}: names")
        entries.append(NormEntry(names, strings(item.get("coverpoint"), f"{path}: {names[0]}: coverpoint")))
    return NormFile(path, entries, data.get("untagged_upstream") or None)


def load_norm_files(norm_dir: Path, rules: dict[str, Rule]) -> list[NormFile]:
    """Load the coverpoints/norm files. Raise ValueError for rule names that are not in norm-rules.json.

    A file with 'untagged_upstream' may name rules that are not yet in norm-rules.json.
    """
    files = [load_norm_file(path) for path in sorted(norm_dir.glob("*.yaml"))]
    errors = []
    for nf in files:
        unknown = sorted(nf.names - rules.keys())
        if nf.untagged_upstream is None and unknown:
            errors.append(f"{nf.path}: {len(unknown)} rules not in norm-rules.json: {', '.join(unknown)}")
        elif nf.untagged_upstream is not None and not unknown:
            errors.append(f"{nf.path}: every rule is now in norm-rules.json; remove 'untagged_upstream'")
    if errors:
        raise ValueError("\n".join(errors))
    return files


def expand_braces(text: str) -> list[str]:
    """Expand each {a, b} group into one string per alternative: x_{a, b}_y -> x_a_y, x_b_y."""
    m = re.search(r"\{([^{}]*)\}", text)
    if not m:
        return [text]
    return [
        s for alt in m.group(1).split(",") for s in expand_braces(text[: m.start()] + alt.strip() + text[m.end() :])
    ]


_REF_RE = re.compile(r"(?<![\w*])([\w*]+_cg)/(\w+)")


def coverpoint_refs(mapping: str) -> list[tuple[str, str]]:
    """(covergroup, coverpoint) pairs named in one coverpoint mapping of a norm YAML entry.

    A mapping is a reference such as {A_cg, B_cg}/cp_{x, y}/bin, or prose such as "Tested by A_cg/cp_x when ...".
    """
    return list(dict.fromkeys((m[1], m[2]) for text in expand_braces(mapping) for m in _REF_RE.finditer(text)))


# Rule text is AsciiDoc that can contain tables, so the rule tables use another cell separator.
_SEPARATOR = "¦"
_COLS = "2,6,3"

# The tool that writes the normative rules PDF of the ISA manual, in the docs-resources submodule
_CREATE_NORMATIVE_RULES = "docs/docs-resources/normative-rules/create_normative_rules.py"

Splitter = Callable[[str, str], list[str]]


def load_splitter(root: Path) -> Splitter:
    """split_tall_tables() of docs-resources, which splits rule text that is taller than a page of the PDF."""
    spec = importlib.util.spec_from_file_location("create_normative_rules", root / _CREATE_NORMATIVE_RULES)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(root / _CREATE_NORMATIVE_RULES)
    module: Any = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Its line lengths are for a text column that is 4/5 of the table width. The CTP text column is narrower.
    weights = [int(w) for w in _COLS.split(",")]
    chars = round(module.TABLE_LINE_CHARS * weights[1] / sum(weights) / (4 / 5))
    module.TABLE_LINE_CHARS = module.TEXT_LINE_CHARS = chars
    return module.split_tall_tables


def _rule_text(names: list[str], rules: dict[str, Rule], split: Splitter) -> tuple[str, list[tuple[str, str]]]:
    """The rules of a norm YAML entry, for an AsciiDoc table cell. Cross references in them link to the ISA manual.

    Asciidoctor PDF cannot split a table cell across pages. As in the normative rules PDF of the ISA manual,
    the PDF shows a rule with a table taller than a page in several rows. Also return the PDF rows, as
    (name of the continued rule, or "" for the first row; cell text).
    """
    head = [f":external-xrefs-url: {SPEC_URL}", ""]
    whole = list(head)
    pdf: list[tuple[str, list[str]]] = [("", list(head))]
    for name in (n for n in names if n in rules):
        label = [f"*{name}:*", ""] if len(names) > 1 else []
        # A tag on a figure without a diagram has no text.
        text = rules[name].text or "See the ISA manual."
        whole += [*label, text, ""]
        first, *rest = split(name, text)
        pdf[-1][1].extend([*label, first, ""])
        pdf += [(name, [*head, part, ""]) for part in rest]
    return "\n".join(whole), [(n, "\n".join(t)) for n, t in pdf]


def _rule_name(name: str, rules: dict[str, Rule]) -> str:
    """The rule's name, linked to its tag in the ISA manual if the manual has it."""
    return f"link:{SPEC_URL}#{quote('norm:' + name, safe='')}[{name}]" if name in rules else name


def _row(name: str, text: str, coverpoints: str) -> str:
    return f"{_SEPARATOR}{name}\na{_SEPARATOR}{text}\n{_SEPARATOR}{coverpoints}"


def norm_table(norm: NormFile, rules: dict[str, Rule], source: Path, has_params: bool, split: Splitter) -> str:
    suite = norm.suite
    rows = []
    for entry in norm.entries:
        names = adoc.cell(", ".join(_rule_name(n, rules) for n in entry.names), _SEPARATOR)
        coverpoints = adoc.cell(", ".join(entry.coverpoints), _SEPARATOR)
        text, pdf_rows = _rule_text(entry.names, rules, split)
        row = _row(names, text, coverpoints)
        if len(pdf_rows) > 1:
            pdf = [_row(f"{n} (continued)", t, "") if n else _row(names, t, coverpoints) for n, t in pdf_rows]
            row = "\n\n".join(["ifdef::backend-pdf[]", *pdf, "endif::[]", "ifndef::backend-pdf[]", row, "endif::[]"])
        rows.append(row)
    anchor, title = f"t-{suite}-normative-rules", f"{suite} Normative Rules"
    if rows:
        # The table delimiter must be longer than the delimiters of the tables in the rule text.
        longest = max((len(ln) for r in rows for ln in r.splitlines() if ln.strip("|!=") == ""), default=0)
        delimiter = "|" + "=" * max(3, longest)
        header = ["Normative Rule", "Rule Text", "Coverpoints"]
        # docs/common/docinfo.html lets the names and coverpoints of "norm-rules" tables wrap in HTML.
        lines = adoc.table(header, rows, _COLS, title, anchor, _SEPARATOR, delimiter, "norm-rules")
    else:
        lines = [f"[[{anchor}]]", f".{title}", "No normative rules found for this section.", ""]
    # The tables are included from src/norm, and the parameter tables are in src/param.
    lines.append(f"include::../param/{suite}_parameters.adoc[]" if has_params else "*UDB Parameters:* None.")
    return "\n".join([*adoc.header(source), *lines]) + "\n"


def unmapped_report(rules: dict[str, Rule], norm_files: list[NormFile]) -> str:
    """The rules that no coverpoints/norm file maps, by chapter."""
    mapped = set().union(*(n.names for n in norm_files))
    by_chapter: dict[str, list[str]] = {}
    for rule in rules.values():
        if rule.name not in mapped:
            by_chapter.setdefault(rule.chapter, []).append(rule.name)
    lines = ["Normative rules that no coverpoints/norm YAML file maps, by chapter", ""]
    for chapter, names in sorted(by_chapter.items()):
        lines += [f"{chapter}:", *(f"  {n}" for n in names), ""]
    return "\n".join(lines)


def write_tables(root: Path, rules: dict[str, Rule], norm_files: list[NormFile], out_dir: Path) -> None:
    """Write <suite>_norm_rules.adoc for each coverpoints/norm file and unmapped-norm-rules.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    split = load_splitter(root)
    for nf in norm_files:
        has_params = (root / f"coverpoints/param/{nf.suite}.yaml").exists()
        table = norm_table(nf, rules, nf.path.relative_to(root), has_params, split)
        (out_dir / f"{nf.suite}_norm_rules.adoc").write_text(table, encoding="utf-8")
    (out_dir / "unmapped-norm-rules.txt").write_text(unmapped_report(rules, norm_files), encoding="utf-8")
