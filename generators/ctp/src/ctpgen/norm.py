# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: Apache-2.0

"""Normative rules: the ISA manual's norm-rules.json and the coverpoints/norm mappings."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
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
# The PDF cannot split a table cell across pages, so it shows rule text that is taller than this
# number of lines or table rows, such as big tables, in an appendix. A table row is about two lines tall.
_MAX_TEXT_HEIGHT = 40
_DIAGRAM_HEIGHT = 10
_COLS_RE = re.compile(r'cols="([^"]*)"')


def _height(text: str) -> int:
    """About how many lines the rule text shows."""
    height, cols, cells, lines = 0, 1, 0, 0
    block: str | None = None
    diagram = False
    previous = ""
    for line in text.splitlines():
        if block is None and re.fullmatch(r"[|!]={3,}|-{4,}|\.{4,}", line):
            block, cells, lines = line, 0, 0
            diagram = bool(re.match(r"\[(wavedrom|bytefield)", previous))
        elif block is not None and line == block:
            if block[0] in "|!":
                # A table has one or more rows on each line, or one or more lines in each cell.
                height += 2 * (max(cells, lines) // cols)
            else:
                height += _DIAGRAM_HEIGHT if diagram else lines
            block = None
        elif block is not None:
            cells += len(re.findall(r"(?<!\\)[|!]", line))
            lines += 1 if line.strip() else 0
        elif m := _COLS_RE.search(line):
            cols = sum(int(c.split("*")[0]) if "*" in c else 1 for c in m[1].split(","))
        elif line.strip():
            height += 1
        previous = line
    return height


def _long_id(name: str) -> str:
    return f"ctp-long-{name}"


def _rule_text(names: list[str], rules: dict[str, Rule], long: dict[str, None]) -> str:
    """The rules of a norm YAML entry, for an AsciiDoc table cell. Cross references in them link to the ISA manual.

    The PDF cannot split a table cell across pages, so in the PDF the cell links to the text of a long rule
    in the Long Normative Rules appendix. Add the names of the long rules to long.
    """
    lines = [f":external-xrefs-url: {SPEC_URL}", ""]
    for name in (n for n in names if n in rules):
        lines += [f"*{name}:*", ""] if len(names) > 1 else []
        # A tag on a figure without a diagram has no text.
        text = rules[name].text or "See the ISA manual."
        if _height(text) > _MAX_TEXT_HEIGHT:
            long[name] = None
            # Unset the attribute for the link, so that it stays in the CTP.
            lines += [
                "ifdef::backend-pdf[]",
                ":external-xrefs-url!:",
                "",
                f"See <<{_long_id(name)},{name}>> in <<{_LONG_RULES_ID}>>.",
                "",
                f":external-xrefs-url: {SPEC_URL}",
                "",
                "endif::[]",
                "ifndef::backend-pdf[]",
                text,
                "endif::[]",
                "",
            ]
        else:
            lines += [text, ""]
    return "\n".join(lines)


_LONG_RULES_ID = "ctp-long-rules"


def long_rules_appendix(long: dict[str, None], rules: dict[str, Rule]) -> str:
    """In the PDF, an appendix with the text of the rules that are too long for a table cell."""
    lines = ["ifdef::backend-pdf[]", "[appendix]", f"[[{_LONG_RULES_ID}]]", "== Long Normative Rules", ""]
    lines += ["These normative rules are too long for a table cell in the PDF. The tables link to them here.", ""]
    lines += [f":external-xrefs-url: {SPEC_URL}", ""]
    for name in sorted(long):
        lines += [f"[[{_long_id(name)}]]", f"=== {name}", "", f"{_rule_name(name, rules)} in the ISA manual:", ""]
        lines += [rules[name].text, ""]
    return "\n".join([*lines, "endif::[]"]) + "\n"


def _rule_name(name: str, rules: dict[str, Rule]) -> str:
    """The rule's name, linked to its tag in the ISA manual if the manual has it."""
    return f"link:{SPEC_URL}#{quote('norm:' + name, safe='')}[{name}]" if name in rules else name


def norm_table(norm: NormFile, rules: dict[str, Rule], source: Path, has_params: bool, long: dict[str, None]) -> str:
    suite = norm.suite
    rows = []
    for entry in norm.entries:
        names = adoc.cell(", ".join(_rule_name(n, rules) for n in entry.names), _SEPARATOR)
        coverpoints = adoc.cell(", ".join(entry.coverpoints), _SEPARATOR)
        text = _rule_text(entry.names, rules, long)
        rows.append(f"{_SEPARATOR}{names}\na{_SEPARATOR}{text}\n{_SEPARATOR}{coverpoints}")
    anchor, title = f"t-{suite}-normative-rules", f"{suite} Normative Rules"
    if rows:
        # The table delimiter must be longer than the delimiters of the tables in the rule text.
        longest = max((len(ln) for r in rows for ln in r.splitlines() if ln.strip("|!=") == ""), default=0)
        delimiter = "|" + "=" * max(3, longest)
        header = ["Normative Rule", "Rule Text", "Coverpoints"]
        # docs/common/docinfo.html lets the names and coverpoints of "norm-rules" tables wrap in HTML.
        lines = adoc.table(header, rows, "2,6,3", title, anchor, _SEPARATOR, delimiter, "norm-rules")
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
    """Write <suite>_norm_rules.adoc for each coverpoints/norm file, long_norm_rules.adoc and unmapped-norm-rules.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    long: dict[str, None] = {}
    for nf in norm_files:
        has_params = (root / f"coverpoints/param/{nf.suite}.yaml").exists()
        table = norm_table(nf, rules, nf.path.relative_to(root), has_params, long)
        (out_dir / f"{nf.suite}_norm_rules.adoc").write_text(table, encoding="utf-8")
    (out_dir / "long_norm_rules.adoc").write_text(long_rules_appendix(long, rules), encoding="utf-8")
    (out_dir / "unmapped-norm-rules.txt").write_text(unmapped_report(rules, norm_files), encoding="utf-8")
