##################################
# generate.py
#
# David_Harris@hmc.edu 15 August 2025
# SPDX-License-Identifier: Apache-2.0
#
# Generate functional covergroups for RISC-V instructions
##################################

import csv
import importlib.resources
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path

from rich import print as rprint
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)


def _progress(description: str) -> Progress:
    """Construct the standard project progress display."""
    return Progress(
        SpinnerColumn(),
        TextColumn(f"[cyan]{description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TaskProgressColumn(),
        TextColumn("elapsed:"),
        TimeElapsedColumn(),
        transient=True,
    )


# Hybrid Handwritten/Generated covergroups that need to be included
HYBRID_HANDWRITTEN_COVERGROUPS = ("Exceptions",)

# Priv tests that are driven by csvs (only for Vector Priv)
PRIV_TESTPLAN_PREFIXES = ("Exceptions", "Ssstrict")


def _write_if_changed(path: Path, content: str) -> None:
    """Write content only if it differs from the existing file, to avoid unnecessary rebuilds."""
    if path.exists() and path.read_text() == content:
        return
    path.write_text(content)


##################################
# Reading testplans and templates
##################################

Testplan = dict[tuple[str, str], list[str]]


def _parse_testplan_groups(csv_path: Path) -> dict[tuple[str, ...], Testplan]:
    """Parse a testplan CSV into (instruction, type) -> coverpoints, grouped by ExtraExtensions entry.

    The () group holds the rows that need only the suite's own extensions.
    """
    groups: dict[tuple[str, ...], Testplan] = defaultdict(dict)
    with csv_path.open() as csvfile:
        for row in csv.DictReader(csvfile):
            if "Instruction" not in row:
                raise ValueError(
                    f"Error reading testplan {csv_path.name}. "
                    "Did you remember to shrink the .csv files after expanding?"
                )
            instr = row["Instruction"]
            instr_type = row.get("Type", "")
            extra_extensions = tuple(ext.strip() for ext in row.pop("ExtraExtensions", "").split(":") if ext.strip())

            cps: list[str] = []
            del row["Instruction"]
            for key, value in row.items():
                if not isinstance(value, str) or value == "":
                    continue
                if key == "Type":
                    # TODO: Expand the list of aliased types to avoid duplicate sample function templates
                    sample_type = value.removesuffix("_RD_NX0")
                    cps.append(f"sample_{sample_type}")
                else:
                    # For special entries, append the value as a suffix
                    # e.g. cp_rd_edges with value "lui" becomes cp_rd_edges_lui
                    if value != "x":
                        key = f"{key}_{value}"
                    cps.append(key)

            groups[extra_extensions][(instr, instr_type)] = cps
    return groups


def read_testplans(testplan_dir: Path) -> tuple[dict[str, Testplan], dict[str, dict[tuple[str, ...], Testplan]]]:
    """Read all CSV testplan files.

    Returns (testplans, extra_testplans). testplans maps each extension name to the rows that need only
    that extension; extra_testplans maps an extension name to its rows with a ExtraExtensions entry,
    keyed by that entry. Each CSV file produces one testplan entry keyed by the file's stem (e.g. "I", "Zba").
    Some extensions are expanded:
      - "I" is duplicated as "E"
    """
    testplans: dict[str, Testplan] = {}
    extra_testplans: dict[str, dict[tuple[str, ...], Testplan]] = {}

    for csv_path in testplan_dir.rglob("*.csv"):
        arch = csv_path.stem
        if arch == "instruction_formats":
            continue

        groups = _parse_testplan_groups(csv_path)
        tp = groups.pop((), {})
        testplans[arch] = tp
        if groups:
            extra_testplans[arch] = groups

        # Duplicate I testplan for E
        if arch == "I":
            testplans["E"] = tp

    return testplans, extra_testplans


def _filter_testplans(
    test_plans: dict[str, dict[tuple[str, str], list[str]]],
    extensions: str,
    exclude: str,
) -> dict[str, dict[tuple[str, str], list[str]]]:
    """Filter testplans by comma-separated include/exclude extension lists.

    Matches against post-expansion keys (e.g. Vx8, not Vx). An include entry that names a test group
    (Sm_mcsr_walk, I-add) selects the suite named before its first _ or -. Exclude entries remove whole suites only.
    """
    include_set: set[str] | None = None
    if extensions != "all":
        include_set = {re.split(r"[_-]", ext.strip(), maxsplit=1)[0] for ext in extensions.split(",") if ext.strip()}
    exclude_set: set[str] = set()
    if exclude:
        exclude_set = {ext.strip() for ext in exclude.split(",") if ext.strip()}

    return {
        arch: tp
        for arch, tp in test_plans.items()
        if (include_set is None or arch in include_set) and arch not in exclude_set
    }


def read_covergroup_templates(package: str = "covergroupgen.templates") -> dict[str, str]:
    """Recursively read all .sv covergroup templates from the given package and its sub-packages."""
    templates: dict[str, str] = {}
    for item in importlib.resources.files(package).iterdir():
        if item.is_file() and item.name.endswith(".sv"):
            content = item.read_text()
            if content.startswith("// SPDX-License-Identifier:"):
                content = content.partition("\n")[2]
            templates[item.name.removesuffix(".sv")] = content
        elif item.is_dir() and not item.name.startswith("__"):
            templates.update(read_covergroup_templates(f"{package}.{item.name}"))
    return templates


##################################
# Template helpers
##################################


def customize_template(templates: dict[str, str], name: str, arch: str = "", instr: str = "", effew: str = "") -> str:
    """Look up a template by name and substitute placeholders.

    Placeholders replaced: @INSTRNODOT@, @INSTR@, @ARCHPREFIXUPPER@, @ARCHPREFIX@,
    @ARCHUPPER@, @ARCHCASE@, @ARCH@, and (if effew is set) @TWOEFFEW@, @EFFEW@, @EFFVSEW@.
    ARCHPREFIX is the arch with any trailing digits stripped (e.g. "Vx16" -> "Vx").
    """
    if name not in templates:
        available = list(templates.keys())
        similar = get_close_matches(name, available, n=5, cutoff=0.4)
        msg = f"No template found for '{name}'. "
        if similar:
            msg += f"Similar templates: {', '.join(similar)}. "
        templates_dir = importlib.resources.files("covergroupgen.templates")
        msg += f"To add support, create a new .sv template in '{templates_dir}'."
        raise ValueError(msg)

    arch_prefix = re.sub(r"\d+$", "", arch)
    result = (
        templates[name]
        .replace("@INSTRNODOT@", instr.replace(".", "_"))
        .replace("@INSTR@", instr)
        .replace("@ARCHPREFIXUPPER@", arch_prefix.upper())
        .replace("@ARCHPREFIX@", arch_prefix)
        .replace("@ARCHUPPER@", arch.upper())
        .replace("@ARCHCASE@", arch)
        .replace("@ARCH@", arch.lower())
    )
    if effew:
        result = (
            result.replace("@TWOEFFEW@", str(2 * int(effew)))
            .replace("@EFFEW@", str(int(effew)))
            .replace("@EFFVSEW@", str(int(math.log2(int(effew))) - 3))
        )
    return result


# (bin name, vtype.vlmul encoding, LMUL)
_LMUL_BINS = (
    ("eighth", 5, 1 / 8),
    ("fourth", 6, 1 / 4),
    ("half", 7, 1 / 2),
    ("one", 0, 1),
    ("two", 1, 2),
    ("four", 2, 4),
    ("eight", 3, 8),
)


def _parse_vl_lmul(cp: str, sew: int) -> tuple[float, int]:
    """Return the largest LMUL and the EGS that cr_vl_lmul[_<suffix>] tests its instruction with at an SEW.

    e<EEW>[_emul<N>max]: unit-stride or strided data of EEW, so EMUL = EEW / SEW * LMUL <= N (default 8).
    ei<EEW>_lmul<N>max: indexed segments, so data EMUL = LMUL <= N and index EMUL = EEW / SEW * LMUL <= 8.
    lmul<N>max: LMUL <= N. egs<N>: element groups of N elements.
    make_vl_lmul in testgen must generate tests for the same LMULs.
    """
    m = re.fullmatch(r"cr_vl_lmul(?:_e(i?)(\d+))?(?:_[el]mul(\d)max)?(?:_egs(\d))?", cp)
    if m is None:
        raise ValueError(f"Unknown cr_vl_lmul suffix in '{cp}'")
    indexed, eew, cap, egs = m[1], m[2], int(m[3] or 8), int(m[4] or 1)
    if eew is None:
        return cap, egs
    if indexed:
        return min(cap, 8 * sew / int(eew)), egs
    return min(8, cap * sew / int(eew)), egs


def _ifdef(macro: str, lines: list[str]) -> list[str]:
    """Wrap lines in `ifdef macro, or return them unchanged if macro is empty."""
    if not macro:
        return lines
    return [f"        `ifdef {macro}", *(f"    {line}" for line in lines), "        `endif"]


def _zvl(vlen: float, sew: int) -> str:
    """Return the ZVL<N>B_SUPPORTED macro that guarantees VLEN >= vlen.

    Returns "" when every hart with this SEW has that VLEN (VLEN >= ELEN >= SEW and VLEN >= 32).
    """
    n = 2 ** math.ceil(math.log2(vlen))
    return "" if n <= max(32, sew) else f"ZVL{n}B_SUPPORTED"


def _vl_lmul_bins(max_lmul: float, sew: int, egs: int) -> str:
    """Return the {vlmul, vl_check} bins of cr_vl_lmul for every LMUL up to max_lmul at an SEW.

    VLMAX = VLEN * LMUL / SEW must be at least EGS, 2 * EGS and 3 * EGS for vl = EGS, vl = VLMAX and a value in
    between to be reachable and distinct, so each bin is guarded on that VLEN.
    """
    lines: list[str] = []
    for name, vlmul, lmul in _LMUL_BINS:
        if not sew / 64 <= lmul <= max_lmul:
            continue
        bins: list[str] = []
        for kind, groups in (("one", 1), ("vlmax", 2), ("legal", 3)):
            line = f"        bins {name}_{kind} = {{{{3'b{vlmul:03b}, 3'(vl_{kind})}}}};"
            bins += _ifdef(_zvl(groups * egs * sew / lmul, sew), [line])
        # Fractional LMUL >= SEW / ELEN, so a smaller one needs ELEN = 64
        lines += _ifdef("UDB_ELEN_64" if lmul < min(1, sew / 32) else "", bins)
    return "\n".join(lines)


def _egw_ignore_bins(egw: int, sew: int) -> str:
    """Return the ignore_bins for the registers that can't hold an element group of EGW bits at the smallest VLENs.

    LMUL * VLEN >= EGW and a register group starts at a multiple of LMUL, so register v<N> needs
    VLEN >= EGW / (largest power of 2 that divides N).
    """
    lines: list[str] = []
    for align in (1, 2, 4):
        if macro := _zvl(egw / align, sew):
            ignored = [f"            ignore_bins v{reg} = {{v{reg}}};" for reg in range(align, 32, 2 * align)]
            lines += [f"        `ifndef {macro}", *ignored, "        `endif"]
    return "\n".join(lines)


# Smallest VLMAX at which mask_edges_check tells each of these values from the others
_MASK_EDGE_MIN_VLMAX = {"vlmaxm1ones": 2, "vlmaxd2p1ones": 8, "random": 2}


def _mask_edge_bins(sew: int, lmul: float) -> str:
    """Return the cp_masking_edges bins that depend on VLEN, for an instruction tested at LMUL = lmul."""
    lines: list[str] = []
    for name, vlmax in _MASK_EDGE_MIN_VLMAX.items():
        lines += _ifdef(_zvl(vlmax * sew / lmul, sew), [f"        bins {name} = {{mask_{name}}};"])
    return "\n".join(lines)


def _render_vector_coverpoint(
    templates: dict[str, str], cp: str, arch: str, instr: str, sew: int, vl_lmul_cp: str | None
) -> str:
    """Render a vector coverpoint, filling in the bins that depend on VLEN.

    vl_lmul_cp is the instruction's cr_vl_lmul coverpoint, whose name gives its largest legal LMUL.
    """
    if cp.startswith("cr_vl_lmul"):
        max_lmul, egs = _parse_vl_lmul(cp, sew)
        rendered = customize_template(templates, "cr_vl_lmul", arch, instr, effew=str(sew))
        rendered = rendered.replace("@SUFFIX@", cp.removeprefix("cr_vl_lmul")).replace("@EGS@", str(egs))
        return rendered.replace("@VL_LMUL_BINS@", _vl_lmul_bins(max_lmul, sew, egs))
    if (m := re.fullmatch(r"(\w+_egs)(\d)", cp)) and m[1] in templates:
        rendered = customize_template(templates, m[1], arch, instr).replace("@EGS@", m[2])
        return rendered.replace("@EGW_IGNORE_BINS@", _egw_ignore_bins(int(m[2]) * sew, sew))
    rendered = customize_template(templates, cp, arch, instr)
    if cp == "cp_masking_edges":
        assert vl_lmul_cp is not None, f"{instr}: cp_masking_edges needs a cr_vl_lmul column for the largest LMUL"
        max_lmul, _ = _parse_vl_lmul(vl_lmul_cp, sew)
        rendered = rendered.replace("@MASK_EDGE_BINS@", _mask_edge_bins(sew, max_lmul))
    return rendered


def _is_priv(arch: str) -> bool:
    """Priv testplans whose covergroups need vector helpers but no SEW expansion."""
    return arch.startswith(PRIV_TESTPLAN_PREFIXES)


def _matches_xlen(cps: list[str], has_rv32: bool, has_rv64: bool) -> bool:
    """Check if an instruction's coverpoints match the requested XLEN filter.

    An instruction matches when its RV32/RV64 markers agree with the filter.
    Instructions without an RV32 or RV64 marker match any XLEN.
    """
    return ("RV32" in cps) == has_rv32 and ("RV64" in cps) == has_rv64


def _any_xlen_exclusion(
    rv_marker: str, instr_keys: list[tuple[str, str]], tp: dict[tuple[str, str], list[str]]
) -> bool:
    """Check if any instruction lacks the given RV marker (meaning it's XLEN-specific)."""
    return any(rv_marker not in tp[key] for key in instr_keys if key in tp)


def _ffLS_feasible(instr: str, sew: int) -> bool:
    """Check if cp_custom_ffLS (which requires LMUL=2) is feasible for this instruction at the given SEW.

    Returns False when EMUL * nf > 8 with LMUL=2, meaning the configuration is impossible.
    """
    # Extract EEW from instruction name (e.g., vle32ff.v → 32, vlseg3e64ff.v → 64)
    eew_m = re.search(r"e(\d+)ff", instr)
    if not eew_m:
        return True
    eew = int(eew_m.group(1))
    # Extract nf (number of fields) from segmented instructions
    nf_m = re.search(r"seg(\d+)", instr)
    nf = int(nf_m.group(1)) if nf_m else 1
    lmul = 2
    emul = eew * lmul // sew
    return emul * nf <= 8


##################################
# Content generation
##################################


def _resolve_coverpoint(cp: str, instr: str, sew: int | None, templates: dict[str, str]) -> str | None:
    """Resolve a raw testplan coverpoint to its final template name, or None to skip it.

    Applies, in order: metadata-column skips, the SsstrictV skip table, the
    cp_custom_ffLS feasibility gate, and the SEW-conditional suffix rules
    (_sew_ge{N}, the SEW-dependent suffix, _eew_eq_sew, _sew_lte_{N}).
    """
    # Skip metadata columns (sample_*, RV32/RV64, VECTOR, cp_ibm).
    if cp.startswith(("sample_", "VECTOR", "cp_ibm")) or cp in {"RV32", "RV64"}:
        return None

    if sew is None:
        return cp

    tested_sews, cleaned_cp = _extract_sews(cp)
    if sew not in tested_sews:
        return None

    # Strip the SEW suffix
    cp = cleaned_cp

    # cp_custom_ff_load/store requires LMUL=2; Use a fallback when this isn't possible
    if cp.startswith("cp_custom_ff") and not _ffLS_feasible(instr, sew):
        cp += "_lmul_lt2"

        eew_m = re.search(r"e(\d+)ff", instr)
        eew = int(eew_m.group(1)) if eew_m else 0
        if eew >= 32:
            cp += f"_eew{eew}"

    # Append SEW suffix for SEW-dependent coverpoints
    if cp not in templates:
        retry_cp = f"{cp}_sew{sew}"
        if retry_cp in templates:
            cp = retry_cp
        # Otherwise let the error be handled in customize template where a better error message
        # will be generated

    return cp


def _get_test_sews(cps: list[str]) -> list[int]:
    available_sews: set[int] = set()
    for cp in cps:
        if cp.startswith(("sample_", "RV32", "RV64", "VECTOR")):
            continue
        extracted_sews, _ = _extract_sews(cp)
        if not extracted_sews:
            raise ValueError(f"Could not parse vector SEWs to test in coverpoint: {cp}")
        available_sews |= extracted_sews

    return sorted(available_sews)


def _extract_sews(cp: str) -> tuple[set[int], str]:
    *pre_sew_parts, sew_parts = cp.split("_SEWS_")

    available_sews = set()
    parts = sew_parts.split("_")

    for cp_part in parts:
        available_sews.add(int(cp_part))

    return available_sews, "_".join(pre_sew_parts)


def _gen_instrs(
    instr_keys: list[tuple[str, str]],
    templates: dict[str, str],
    tp: dict[tuple[str, str], list[str]],
    arch: str,
    has_rv32: bool,
    has_rv64: bool,
    name: str,
) -> tuple[str, str]:
    """Generate covergroup definitions and init content for matching instructions.

    Returns (covergroup_content, init_content).
    """
    covergroup_lines: list[str] = []
    init_lines: list[str] = []

    for instr, _instr_type in instr_keys:
        cps = tp[(instr, _instr_type)]
        if not _matches_xlen(cps, has_rv32, has_rv64):
            continue

        is_vector = "VECTOR" in cps
        sews = [None] if not is_vector else _get_test_sews(cps)

        for sew in sews:
            # Instruction header
            if is_vector:
                covergroup_lines.append(
                    customize_template(templates, "instruction_vector", name, instr, effew=str(sew))
                )
                init_lines.append(customize_template(templates, "init_vector", name, instr, effew=str(sew)))
            else:
                covergroup_lines.append(customize_template(templates, "instruction", name, instr))
                init_lines.append(customize_template(templates, "init", name, instr))

            # SsstrictV requires that some helpers are included
            if arch.startswith(("SsstrictV", "SsstrictZv")):
                covergroup_lines.append('    `include "general/RISCV_coverage_ssstrictv_helpers.svh"\n')

            # Coverpoint entries (skip metadata columns: sample_*, RV32, RV64, EFFEW*)
            # VCS requires coverpoints to be declared before cross references.
            early_cps = ("cp_frm_2", "cp_frm_3", "cp_frm_4", "std_vec", "std_trap_vec")
            ordered_cps = sorted(
                cps, key=lambda cp: (0 if cp.startswith(early_cps) else 2 if cp.startswith("cr_") else 1, cp)
            )

            resolved_cps = [r for cp in ordered_cps if (r := _resolve_coverpoint(cp, instr, sew, templates))]
            vl_lmul_cp = next((cp for cp in resolved_cps if cp.startswith("cr_vl_lmul")), None)
            for resolved in resolved_cps:
                if sew is not None:
                    rendered = _render_vector_coverpoint(templates, resolved, arch, instr, sew, vl_lmul_cp)
                else:
                    rendered = customize_template(templates, resolved, arch, instr)
                covergroup_lines.append(rendered + "\n")

            # Instruction footer
            covergroup_lines.append(customize_template(templates, "endgroup", name, instr))

    return "".join(covergroup_lines), "".join(init_lines)


def _guard(extension: tuple[str, ...], content: str) -> str:
    """Wrap content in `ifdef <EXT>_SUPPORTED for each extension of an ExtraExtensions entry."""
    for ext in reversed(extension):
        content = f"`ifdef {ext.upper()}_SUPPORTED\n{content}`endif\n"
    return content


def _extra_name(arch: str, extension: tuple[str, ...]) -> str:
    """Name prefix for an ExtraExtensions group: the suite followed by its extensions, e.g. ZfaZfhD for Zfh:D."""
    return arch + "".join(extension)


def _gen_sample_arm(templates: dict[str, str], instr: str, calls: list[str]) -> str:
    """Generate the sample function's case arm for instr around the given sample calls."""
    return (
        customize_template(templates, "covergroup_case_begin", instr=instr)
        + "".join(calls)
        + customize_template(templates, "covergroup_case_end")
    )


def _gen_covergroup_samples(
    instr_keys: list[tuple[str, str]],
    templates: dict[str, str],
    tp: dict[tuple[str, str], list[str]],
    arch: str,
    has_rv32: bool,
    has_rv64: bool,
    extras: dict[tuple[str, ...], Testplan],
    is_vector: bool = False,
    effew: str = "",
) -> str:
    """Generate covergroup sample function calls for matching instructions and ExtraExtensions rows."""
    lines: list[str] = []
    template = "covergroup_case_sample" if not is_vector else "covergroup_sample_vector"
    for key in sorted(set(instr_keys).union(*extras.values())):
        instr = key[0]
        extra_rows = [extension for extension, group in sorted(extras.items()) if key in group]

        if key in tp and _matches_xlen(tp[key], has_rv32, has_rv64):
            base_calls = [customize_template(templates, template, arch, instr, effew=effew)]
        else:
            base_calls = []

        extra_calls = {
            ext: customize_template(templates, template, _extra_name(arch, ext), instr, effew=effew)
            for ext in extra_rows
            if _matches_xlen(extras[ext][key], has_rv32, has_rv64)
        }
        if not base_calls and len(extra_calls) == 1:
            ((ext, call),) = extra_calls.items()
            lines.append(_guard(ext, _gen_sample_arm(templates, instr, [call])))
        elif len(base_calls) + len(extra_calls) > 0:
            guarded_calls = [_guard(ext, call) for ext, call in extra_calls.items()]
            lines.append(_gen_sample_arm(templates, instr, base_calls + guarded_calls))

    return "".join(lines)


def _gen_instruction_samples(
    instr_keys: list[tuple[str, str]],
    templates: dict[str, str],
    tp: dict[tuple[str, str], list[str]],
    arch: str,
    has_rv32: bool,
    has_rv64: bool,
) -> str:
    """Generate instruction sample case entries (the decode switch body)."""
    lines: list[str] = []
    for instr, _instr_type in instr_keys:
        cps = tp[(instr, _instr_type)]
        if not _matches_xlen(cps, has_rv32, has_rv64):
            continue
        lines.extend(customize_template(templates, cp, arch, instr) for cp in cps if cp.startswith("sample_"))
    return "".join(lines)


def _gen_vector_sample_lines(
    templates: dict[str, str],
    arch: str,
    vector_instrs: list[tuple[tuple[str, str], list[str]]],
    tp: Testplan,
    extras: dict[tuple[str, ...], Testplan],
) -> str:
    all_sews = [8, 16, 32, 64]
    lines = []
    for sew in all_sews:
        relevant_instrs = [instr for instr, cps in vector_instrs if sew in _get_test_sews(cps)]
        # Only the rows that test this SEW have a covergroup for it; an ExtraExtensions row may add a SEW the base row lacks
        relevant_tp = {instr: cps for instr, cps in tp.items() if "VECTOR" in cps and sew in _get_test_sews(cps)}
        relevant_extras = {
            extensions: {instr: cps for instr, cps in group.items() if sew in _get_test_sews(cps)}
            for extensions, group in extras.items()
        }

        lines.append(customize_template(templates, "covergroup_case_header_vector", arch, effew=str(sew)))
        lines.append(
            _gen_covergroup_samples(
                relevant_instrs,
                templates,
                relevant_tp,
                arch,
                True,
                True,
                extras=relevant_extras,
                is_vector=True,
                effew=str(sew),
            )
        )
        for rv32, rv64, exclude_marker in ((True, False, "RV64"), (False, True, "RV32")):
            if any(
                _any_xlen_exclusion(exclude_marker, relevant_instrs, testplan)
                for testplan in [relevant_tp, *relevant_extras.values()]
            ):
                lines.append(customize_template(templates, "RV32" if rv32 else "RV64", arch))
                lines.append(
                    _gen_covergroup_samples(
                        relevant_instrs,
                        templates,
                        relevant_tp,
                        arch,
                        rv32,
                        rv64,
                        extras=relevant_extras,
                        is_vector=True,
                        effew=str(sew),
                    )
                )
                lines.append(customize_template(templates, "end", arch))
        lines.append(customize_template(templates, "covergroup_case_footer_vector", arch))

    return "".join(lines)


##################################
# File writers
##################################


def _write_extension_files(
    arch: str,
    tp: dict[tuple[str, str], list[str]],
    templates: dict[str, str],
    output_dir: Path,
    *,
    extras: dict[tuple[str, ...], Testplan],
) -> None:
    """Write the _coverage.svh / _coverage_init.svh pair for one extension.

    When *vector* is True the vector-flavored header/sample templates are used,
    an EFFEW substitution is made available in the header, and the instruction
    key list is filtered to the matching SEW. *extras* holds the testplan's
    ExtraExtensions rows by extension; their covergroups follow the base
    covergroups inside `ifdef <EXT>_SUPPORTED guards.
    """
    instr_keys = sorted(tp.keys())

    lines: list[str] = [customize_template(templates, "header", arch)]
    init_lines: list[str] = [customize_template(templates, "initheader", arch)]

    # Covergroup definitions: common instructions, then RV32-only, then RV64-only;
    # then the same for each group of ExtraExtensions rows inside its extension guards
    for extension, group in [((), tp), *sorted(extras.items())]:
        group_keys = instr_keys if not extension else sorted(group.keys())
        name = _extra_name(arch, extension)
        instr_content, init_content = _gen_instrs(group_keys, templates, group, arch, True, True, name)
        group_lines, group_init_lines = [instr_content], [init_content]

        for rv32, rv64, exclude_marker in ((True, False, "RV64"), (False, True, "RV32")):
            if _any_xlen_exclusion(exclude_marker, group_keys, group):
                guard = customize_template(templates, "RV32" if rv32 else "RV64", arch)
                end = customize_template(templates, "end", arch)
                instr_content, init_content = _gen_instrs(group_keys, templates, group, arch, rv32, rv64, name)
                group_lines.extend([guard, instr_content, end])
                group_init_lines.extend([guard, init_content, end])
        lines.append(_guard(extension, "".join(group_lines)))
        init_lines.append(_guard(extension, "".join(group_init_lines)))

    if arch in HYBRID_HANDWRITTEN_COVERGROUPS:
        lines.append(customize_template(templates, "covergroup_include_coverage", arch))
        init_lines.append(customize_template(templates, "covergroup_include_init", arch))

    # Figure out which instructions are vector instructions
    vector_instrs = []
    for testplan in [tp, *extras.values()]:
        vector_instrs.extend((key, cps) for key, cps in testplan.items() if "VECTOR" in cps)

    lines.append(customize_template(templates, "covergroup_sample_header", arch))

    filtered_extras = extras
    all_filtered_keys = sorted(set(instr_keys).union(*extras.values()))
    if len(vector_instrs) > 0:
        # Filter out vector instructions
        vector_instr_names = {name for name, _ in vector_instrs}
        instr_keys = [key for key in instr_keys if key not in vector_instr_names]
        all_filtered_keys = [key for key in all_filtered_keys if key not in vector_instr_names]
        filtered_extras = {
            extensions: {instr: cps for instr, cps in group.items() if instr not in vector_instr_names}
            for extensions, group in extras.items()
        }

        lines.append(_gen_vector_sample_lines(templates, arch, vector_instrs, tp, extras))

    if len(all_filtered_keys) > 0:
        lines.append(customize_template(templates, "covergroup_case_header", arch))
        lines.append(_gen_covergroup_samples(instr_keys, templates, tp, arch, True, True, extras=filtered_extras))
        for rv32, rv64, exclude_marker in ((True, False, "RV64"), (False, True, "RV32")):
            if any(
                _any_xlen_exclusion(exclude_marker, all_filtered_keys, testplan) for testplan in [tp, *extras.values()]
            ):
                lines.append(customize_template(templates, "RV32" if rv32 else "RV64", arch))
                lines.append(
                    _gen_covergroup_samples(instr_keys, templates, tp, arch, rv32, rv64, extras=filtered_extras)
                )
                lines.append(customize_template(templates, "end", arch))
        lines.append(customize_template(templates, "covergroup_case_footer", arch))

    if arch in HYBRID_HANDWRITTEN_COVERGROUPS:
        lines.append(customize_template(templates, "covergroup_sample_call_handwritten", arch))

    lines.append(customize_template(templates, "covergroup_sample_end", arch))

    _write_if_changed(output_dir / f"{arch}_coverage.svh", "".join(lines))
    _write_if_changed(output_dir / f"{arch}_coverage_init.svh", "".join(init_lines))


@dataclass
class _CovergroupJob:
    """One per-extension covergroup file pair to write."""

    arch: str
    tp: dict[tuple[str, str], list[str]]
    output_dir: Path
    extras: dict[tuple[str, ...], Testplan]


def _plan_coverage_jobs(
    test_plans: dict[str, dict[tuple[str, str], list[str]]],
    output_dir: Path,
    extra_testplans: dict[str, dict[tuple[str, ...], Testplan]],
) -> list[_CovergroupJob]:
    """Collect the unpriv per-extension covergroup jobs (writes go in output_dir/unpriv)."""
    unpriv_dir = output_dir / "unpriv"
    unpriv_dir.mkdir(parents=True, exist_ok=True)
    priv_dir = output_dir / "priv"
    priv_dir.mkdir(parents=True, exist_ok=True)
    return [
        _CovergroupJob(arch, tp, (priv_dir if _is_priv(arch) else unpriv_dir), extra_testplans.get(arch, {}))
        for arch, tp in test_plans.items()
    ]


def write_coverage_headers(
    test_plans: dict[str, dict[tuple[str, str], list[str]]],
    output_dir: Path,
    templates: dict[str, str],
) -> None:
    """Generate and write the shared coverage header files in the coverage/ subdirectory."""
    coverage_dir = output_dir / "coverage"
    coverage_dir.mkdir(parents=True, exist_ok=True)

    # Collect extension names from both unpriv testplans and existing priv covergroups
    keys = set(test_plans.keys())
    priv_path = output_dir / "priv"
    if priv_path.exists():
        keys.update(f.stem.split("_")[0] for f in priv_path.iterdir() if f.name.endswith("_coverage.svh"))
    sorted_keys = sorted(keys)

    # RISCV_coverage_config.svh — ifdef includes for each extension
    lines: list[str] = [customize_template(templates, "config_header")]
    for arch in sorted_keys:
        lines.append(f"`ifdef {arch.upper()}_COVERAGE\n")
        lines.append(f'  `include "{arch}_coverage.svh"\n')
        lines.append("`endif\n")
    _write_if_changed(coverage_dir / "RISCV_coverage_config.svh", "".join(lines))

    # RISCV_coverage_base_init.svh — init calls for each extension
    lines = [customize_template(templates, "base_init_header")]
    for arch in sorted_keys:
        lines.append(customize_template(templates, "coverageinit", arch))
    _write_if_changed(coverage_dir / "RISCV_coverage_base_init.svh", "".join(lines))

    # RISCV_coverage_base_sample.svh — sample calls for each extension
    lines = [customize_template(templates, "base_sample_header")]
    for arch in sorted_keys:
        lines.append(customize_template(templates, "coveragesample", arch))
    _write_if_changed(coverage_dir / "RISCV_coverage_base_sample.svh", "".join(lines))


def _merge_instruction_testplans(
    test_plans: dict[str, dict[tuple[str, str], list[str]]],
    instruction_formats: dict[tuple[str, str], list[str]],
    extra_testplans: dict[str, dict[tuple[str, ...], Testplan]],
) -> dict[tuple[str, str], list[str]]:
    """Merge testplan and extra instruction formats into a single mapping with unique instruction entries."""
    merged = dict(instruction_formats)
    for arch in sorted(test_plans.keys()):
        if arch == "E":
            continue  # E is a duplicate of I
        tp = test_plans[arch]
        for key in sorted(tp.keys()):
            if key not in merged:
                merged[key] = tp[key]
            elif "RV32" not in merged[key] and "RV32" in tp[key]:
                merged[key].append("RV32")
            elif "RV64" not in merged[key] and "RV64" in tp[key]:
                merged[key].append("RV64")
    # Instructions that appear only in ExtraExtensions rows
    for arch in sorted(extra_testplans):
        for _, group in sorted(extra_testplans[arch].items()):
            for key in sorted(group):
                if key not in merged:
                    merged[key] = group[key]
                elif "RV32" not in merged[key] and "RV32" in group[key]:
                    merged[key].append("RV32")
                elif "RV64" not in merged[key] and "RV64" in group[key]:
                    merged[key].append("RV64")
    return merged


def write_instruction_sample_file(
    test_plans: dict[str, dict[tuple[str, str], list[str]]],
    instruction_formats: dict[tuple[str, str], list[str]],
    templates: dict[str, str],
    output_dir: Path,
    extra_testplans: dict[str, dict[tuple[str, ...], Testplan]],
) -> None:
    """Generate and write RISCV_instruction_sample.svh with a complete instruction decode case statement.

    This file must always contain ALL instructions regardless of extension filtering,
    because the case statement is used for runtime instruction decoding.
    """
    coverage_dir = output_dir / "coverage"
    coverage_dir.mkdir(parents=True, exist_ok=True)

    merged_tp = _merge_instruction_testplans(test_plans, instruction_formats, extra_testplans)
    instr_keys = sorted(merged_tp.keys())

    lines: list[str] = [customize_template(templates, "instruction_sample_header")]
    lines.append(_gen_instruction_samples(instr_keys, templates, merged_tp, "", True, True))
    if _any_xlen_exclusion("RV64", instr_keys, merged_tp):
        lines.append(customize_template(templates, "RV32"))
        lines.append(_gen_instruction_samples(instr_keys, templates, merged_tp, "", True, False))
        lines.append(customize_template(templates, "end"))
    if _any_xlen_exclusion("RV32", instr_keys, merged_tp):
        lines.append(customize_template(templates, "RV64"))
        lines.append(_gen_instruction_samples(instr_keys, templates, merged_tp, "", False, True))
        lines.append(customize_template(templates, "end"))

    lines.append(customize_template(templates, "instruction_sample_end"))
    _write_if_changed(coverage_dir / "RISCV_instruction_sample.svh", "".join(lines))


##################################
# Entry point
##################################


def generate_covergroups(testplan_dir: Path, output_dir: Path, extensions: str = "all", exclude: str = "") -> None:
    """Main entry point: read testplans, generate all coverage files."""
    all_test_plans, extra_testplans = read_testplans(testplan_dir)
    if extensions != "all" or exclude != "":
        test_plans = _filter_testplans(all_test_plans, extensions, exclude)
    else:
        test_plans = all_test_plans

    templates = read_covergroup_templates()
    instruction_formats = _parse_testplan_groups(testplan_dir / "coverage" / "instruction_formats.csv")[()]

    jobs = _plan_coverage_jobs(test_plans, output_dir, extra_testplans)
    with _progress("Generating covergroups...") as progress:
        task_id = progress.add_task("covergroups", total=len(jobs))
        for job in jobs:
            _write_extension_files(job.arch, job.tp, templates, job.output_dir, extras=job.extras)
            progress.advance(task_id)

    write_coverage_headers(all_test_plans, output_dir, templates)
    write_instruction_sample_file(all_test_plans, instruction_formats, templates, output_dir, extra_testplans)
    rprint(f"[bold green]✓ Generated covergroups for {len(test_plans)} extension(s)[/]")
