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


# Inline macros of the ISA manual (src/lib/macros.rb). norm-rules.json carries them unexpanded, so
# expand them the way the manual renders them:
#   insn:foo[] -> FOO      insn:foo[a,b] -> FOO a, b      ext:zoo[] -> `Zoo`
#   csr:foo[] -> `foo`     csr:foo[bar] -> `foo.BAR`      csr::[bar] -> `BAR`     qty:16[KiB] -> 16 KiB
# The *link forms are cross-references. Links cannot nest in the rule's link, so render them as plain forms.
# Rendered text keeps instruction operands, quantities and CSR fields on one line.
NBSP = "\u00a0"
WJ = "\u2060"  # word joiner
_MACRO_RE = re.compile(r"\b(insn|insnlink|ext|extlink|csr|csrlink|qty|xref):([^\[\s]*)\[([^\]]*)\]")
_ENTITY_RE = re.compile(r"(&#?\w+;)")
# Cross-references to ISA manual anchors, which do not exist in the CTP, escaped or not.
_XREF_RE = re.compile(r"(?:&lt;|<){2}([^,&<>]+?)(?:,([^&<>]+?))?(?:&gt;|>){2}")
# WaveDrom register or bytefield diagram source
_DIAGRAM_SOURCE_RE = re.compile(r"\{\s*reg\s*:|\(defattrs\b")


def _expand_macro(m: re.Match[str]) -> str:
    kind, name, arg = m.groups()
    args = [a.strip() for a in arg.split(",")] if arg.strip() else []
    kind = kind.removesuffix("link")
    if kind == "insn":
        # Uppercase the mnemonic but not its HTML entities, e.g. vmv&#60;nr&#62;r.v.
        mnemonic = "".join(t if t.startswith("&") else t.upper() for t in _ENTITY_RE.split(name))
        return f"{mnemonic}{NBSP}{f',{NBSP}'.join(args)}" if args else mnemonic
    if kind == "ext":
        return f"`{name.capitalize()}`"
    if kind == "csr":
        parts = ([] if name in ("", ":") else [name.lower()]) + ([args[0].upper()] if args else [])
        return "`" + f".{WJ}".join(parts) + "`"
    if kind == "qty":
        return f"{name}{NBSP}{args[0]}" if args else name
    return name  # xref


def rule_link(rule: Rule) -> str:
    """The rule's text as one AsciiDoc link to its tag in the ISA manual."""
    # The JSON double-escapes entities, such as &amp;#8205;.
    text = _MACRO_RE.sub(_expand_macro, " ".join(rule.text.replace("&amp;", "&").split()))
    text = _XREF_RE.sub(lambda m: (m.group(2) or m.group(1)).strip(), text)
    # A tag on a figure, such as an encoding diagram, has no text or the figure's WaveDrom or bytefield source.
    if not text or _DIAGRAM_SOURCE_RE.match(text):
        text = "See the ISA manual"
    # Commas would separate link attributes.
    text = text.replace("\\", "\\\\").replace('"', '\\"').replace("]", "\\]").replace(",", "&#44;")
    return f"link:{SPEC_URL}#{quote('norm:' + rule.name, safe='')}[{text}]"


def norm_table(norm: NormFile, rules: dict[str, Rule], source: Path, has_params: bool) -> str:
    suite = norm.suite
    rows = []
    for entry in norm.entries:
        texts = [(n, rule_link(rules[n])) for n in entry.names if n in rules]
        text = texts[0][1] if len(texts) == 1 else " ".join(f"{n}: {t}" for n, t in texts)
        rows.append(adoc.row([", ".join(entry.names), adoc.cell(text), adoc.cell(", ".join(entry.coverpoints))]))
    anchor, title = f"t-{suite}-normative-rules", f"{suite} Normative Rules"
    if rows:
        lines = adoc.table(["Normative Rule", "Rule Text", "Coverpoints"], rows, "1,4,3", title, anchor)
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
    """Write <suite>_norm_rules.adoc for each coverpoints/norm file, and unmapped-norm-rules.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for nf in norm_files:
        has_params = (root / f"coverpoints/param/{nf.suite}.yaml").exists()
        table = norm_table(nf, rules, nf.path.relative_to(root), has_params)
        (out_dir / f"{nf.suite}_norm_rules.adoc").write_text(table, encoding="utf-8")
    (out_dir / "unmapped-norm-rules.txt").write_text(unmapped_report(rules, norm_files), encoding="utf-8")
