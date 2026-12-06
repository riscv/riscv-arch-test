##################################
# priv/extensions/Ssstrict.py
#
# Ssstrict privileged test generator, one group per privilege mode (Sm, S, U), plus group H for the
# virtual modes (VS, VU). Tests CSR encodings and reserved instruction encodings from each mode.
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""Shared infrastructure for the Ssstrict test generators.

A Ssstrict suite checks that reserved/illegal instruction encodings and CSR
accesses trap as expected from a given privilege mode. The mode-specific
generators (groups Sm, S, U and H) call ``generate_ssstrict_suite`` with a suite
name, privilege mode, and the set of CSR addresses to skip; covergroup names
and per-mode setup are derived from those. Group H runs the S and U sweeps in
VS and VU modes.

Instruction encodings are expanded from template strings (see ``_gen_encodings``)
and emitted as raw ``.word``/``.hword`` directives. Operand registers come from
the standard integer allocator (``test_data.int_regs``), which has already
reserved the framework's signature/data/temp/link registers, so any register it
hands out is safe to clobber. One register is reserved per template as a scratch
base pointing at mapped memory; load/store/atomic templates use it as rs1 (the
'B' field) so their accesses always land in the scratch region.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from random import randint, seed

from testgen.asm.helpers import comment_banner, gated, reproducible_hash
from testgen.constants import INDENT
from testgen.data.registers import IntegerRegisterFile
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.PrivCommon import csr_existence_gate, unless_sail_gap
from testgen.priv.registry import add_priv_test_generator

# Number of CSR addresses per CSR-sweep chunk. Each CSR contributes 5 testcases
# (read / write-ones / write-zeros / set / clear), so this keeps each chunk well
# under TESTCASES_PER_PRIV_FILE while giving the splitter enough boundaries.
CSRS_PER_CHUNK = 100

# Maximum number of encoding words per chunk. Large templates (e.g. the 14-E-bit
# compressed quadrants = 16384 encodings) are split into several chunks so no
# single block becomes an oversized, unsplittable file. Kept below
# TESTCASES_PER_PRIV_FILE so the splitter can still pack a few chunks per file.
MAX_WORDS_PER_CHUNK = 1000


@dataclass(frozen=True)
class RawSweep:
    comment: str
    template: str
    length: int = 32
    exclusion: tuple[str, ...] = ()
    xlen: int | None = None  # emit only when __riscv_xlen equals this value


SetupFn = Callable[[list[str], TestData, int], None]


USER_CUSTOM_CSR_RANGES = (range(0x800, 0x900), range(0xCC0, 0xD00))
S_CUSTOM_CSR_RANGES = (range(0x5C0, 0x600), range(0x9C0, 0xA00), range(0xDC0, 0xE00))
H_CUSTOM_CSR_RANGES = (range(0x6C0, 0x700), range(0xAC0, 0xB00), range(0xEC0, 0xF00))
M_CUSTOM_CSR_RANGES = (range(0x7C0, 0x800), range(0xBC0, 0xC00))
M_PRIV_CSR_RANGES = (range(0x300, 0x400), range(0x700, 0x800), range(0xB00, 0xC00), range(0xF00, 0x1000))


def csr_range_set(*ranges: range) -> set[int]:
    return {csr for csr_range in ranges for csr in csr_range}


# ── Global exclusion lists ────────────────────────────────────────────────

# Privileged/SYSTEM instruction exclusions shared by all modes.
PRIVILEGED_000_EXCLUSIONS: tuple[str, ...] = (
    "1XXX11XXXXXX00000000000001110011",  # custom system
    "00X10000001000000000000001110011",  # mret/sret
    "00000000000000000000000001110011",  # ecall
    "00010000010100000000000001110011",  # wfi
)

# Encodings of ratified extensions that Sail does not implement yet, each with the preprocessor condition under
# which the hart has the extension.  Sail treats them as illegal, so where the hart has the extension it cannot
# predict them.  The sweeps assemble such an encoding only where its condition is false (the encoding is then
# illegal on the hart too), so its coverage reports missing elsewhere.  These are the CSR sweeps' SAIL_GAP_CSRS
# for instructions.
# TODO: remove each entry once Sail implements its extension.
SAIL_GAP_ENCODINGS: tuple[tuple[str, str], ...] = (
    # Zilsd: ld and sd on RV32
    ("XXXXXXXXXXXXXXXXX011XXXXX0000011", "defined(ZILSD_SUPPORTED) && __riscv_xlen == 32"),
    ("XXXXXXXXXXXXXXXXX011XXXXX0100011", "defined(ZILSD_SUPPORTED) && __riscv_xlen == 32"),
    # Zalasr: l{b,h,w}.aq[rl] (funct5 00110, aq = 1, rs2 = 0) and s{b,h,w}.[aq]rl (funct5 00111, rl = 1, rd = 0);
    # l{d}.aq[rl] and s{d}.[aq]rl only on RV64.  Other encodings in these funct5 values stay reserved.
    ("001101X00000XXXXX00XXXXXX0101111", "defined(ZALASR_SUPPORTED)"),
    ("001101X00000XXXXX010XXXXX0101111", "defined(ZALASR_SUPPORTED)"),
    ("001101X00000XXXXX011XXXXX0101111", "defined(ZALASR_SUPPORTED) && __riscv_xlen == 64"),
    ("00111X1XXXXXXXXXX00X000000101111", "defined(ZALASR_SUPPORTED)"),
    ("00111X1XXXXXXXXXX010000000101111", "defined(ZALASR_SUPPORTED)"),
    ("00111X1XXXXXXXXXX011000000101111", "defined(ZALASR_SUPPORTED) && __riscv_xlen == 64"),
    # Smctr/Ssctr: sctrclr
    ("00010000010000000000000001110011", "defined(SMCTR_SUPPORTED) || defined(SSCTR_SUPPORTED)"),
    # Smrnmi: mnret
    ("01110000001000000000000001110011", "defined(SMRNMI_SUPPORTED)"),
)


def _sail_gap_condition(encoding: str) -> str | None:
    """Condition under which the hart has an extension that Sail lacks and that defines encoding, or None."""
    for pattern, cond in SAIL_GAP_ENCODINGS:
        if len(pattern) == len(encoding) and _excluded(encoding, (pattern,)):
            return cond
    return None


# ── Encoding helpers ──────────────────────────────────────────────────────


def _excluded(encoding: str, patterns: Sequence[str]) -> bool:
    """True if `encoding` matches any pattern, where 'X' in a pattern is a wildcard."""
    return any(all(p in ("X", c) for p, c in zip(pattern, encoding)) for pattern in patterns)


def _gen_encodings(
    int_regs: IntegerRegisterFile,
    scratch_base: int,
    template: str,
    length: int = 32,
    exclusion: Sequence[str] | None = None,
) -> list[str]:
    """Expand a template string into every matching instruction encoding (MSB-first).

    Template characters:
      '0'/'1' — fixed bit
      'R'     — random bit
      'E'     — exhaustive bit (every combination of the E bits is enumerated)
      'B'     — scratch-base field; rs1 of memory templates, set to scratch_base

    Fully-'R' register fields (rs1/rs2/rd of 32-bit templates) are replaced with
    distinct allocator registers, so a load never self-clobbers its base. The
    scratch base is reserved out of the pool, so no field can collide with it.
    Encodings matching any `exclusion` pattern are dropped.
    """
    exclusion = exclusion or ()
    # Fill the rs1 base field, if present, before enumerating (it is constant).
    template = template.replace("BBBBB", f"{scratch_base:05b}")

    # Start indices of the 5-bit register fields (rs2, rs1, rd) that are fully random.
    reg_fields = [(7, 12), (12, 17), (20, 25)] if length == 32 else []
    random_fields = [start for start, end in reg_fields if all(c == "R" for c in template[start:end])]

    ebits = template.count("E")
    results: list[str] = []
    for combo in range(2**ebits):
        ebit = iter(f"{combo:0{ebits}b}")
        instr = [str(randint(0, 1)) if c == "R" else next(ebit) if c == "E" else c for c in template]

        regs = int_regs.get_registers(len(random_fields))
        for start, reg in zip(random_fields, regs):
            instr[start : start + 5] = f"{reg:05b}"
        int_regs.return_registers(regs)

        encoding = "".join(instr)
        if not _excluded(encoding, exclusion):
            results.append(encoding)
    return results


# The sweeps include legal loads and stores with random 12-bit offsets (such as the scalar FP widths
# of the vector load/store opcodes). The suites enlarge the scratch region to 4 KiB plus the widest
# access (16 bytes) and point the base at its middle, so every access stays inside it.
SCRATCH_SIZE = 4096 + 16
SCRATCH_SIZE_DEFINE = f"#define SCRATCH_SIZE {SCRATCH_SIZE}"


def _scratch_setup(lines: list[str], test_data: TestData, scratch_base: int) -> None:
    """Per-chunk setup: point the scratch base register at the middle of the scratch region.

    Each chunk may begin a fresh split file, so it must re-establish the scratch
    base. Memory templates use this register as rs1, so it is the only one that
    must hold a valid mapped address before the encodings run. FP/vector state
    (mstatus.FS/VS) is already enabled by RVTEST_BEGIN in every file.
    """
    lines += [
        "",
        f"\t# x{scratch_base} = scratch base pointer",
        "\tnop",
        "\tnop",
        f"\tla x{scratch_base}, scratch+2048",
        "",
    ]


def _finalize_chunk(test_data: TestData, lines: list[str], test_chunks: list[TestChunk]) -> None:
    """Set code + trap-based sigupd_count on the active chunk, end it, and collect it.

    Every counted testcase (each illegal encoding word and each CSR op) traps and
    writes 4 signature words (mstatus/mcause/mepc/mtval), so the per-file
    signature region is sized from 4 * num_testcases.
    """
    tc = test_data.test_chunk
    assert tc is not None, "No active test chunk to finalize"
    tc.code.extend(lines)
    tc.sigupd_count = 4 * tc.num_testcases
    test_chunks.append(test_data.end_test_chunk())


def _emit_raw_words(
    test_data: TestData,
    test_chunks: list[TestChunk],
    comment: str,
    template: str,
    length: int = 32,
    exclusion: Sequence[str] | None = None,
    setup: SetupFn | None = None,
    label: tuple[str, str, str] | None = None,
    section_header: str | None = None,
    split_name: str | None = None,
    xlen: int | None = None,
) -> None:
    """Emit a template's encodings as one or more self-contained .word/.hword chunks.

    Each chunk re-runs `setup` so it is valid wherever the file splitter places
    it. `label` and `section_header` are attached to the first chunk only.
    Templates over MAX_WORDS_PER_CHUNK encodings are split across chunks so no
    single block produces an oversized file. If `xlen` is set, the encodings are
    assembled only when __riscv_xlen equals it.
    """
    seed(reproducible_hash(template))  # reproducible register/immediate choices per template
    directive = ".word" if length == 32 else ".hword"
    # Reserve one register as the scratch base; the rest of the pool stays
    # available for the encodings and per-chunk setup.
    # Exclude x12-x15: partially-fixed rd fields (011RR/011RE) land there, and a
    # legal lr/sc/amocas writing its own base register turns later legal memory
    # encodings into access faults, whose slow-handler +8 mepc adjustment skips
    # the following sweep word entirely (lost coverage on RV64).
    scratch_base = test_data.int_regs.get_register(exclude_regs=[12, 13, 14, 15])
    encodings = _gen_encodings(test_data.int_regs, scratch_base, template, length, exclusion)
    if not encodings:
        test_data.int_regs.return_register(scratch_base)
        return

    total = len(encodings)
    for grp_start in range(0, total, MAX_WORDS_PER_CHUNK):
        group = encodings[grp_start : grp_start + MAX_WORDS_PER_CHUNK]
        tc = test_data.begin_test_chunk(split_name)
        if section_header is not None and grp_start == 0:
            tc.section_header = section_header
        lines: list[str] = []
        if setup is not None:
            setup(lines, test_data, scratch_base)
        if label is not None and grp_start == 0:
            bin_name, coverpoint, covergroup = label
            lines.append(f"\t{test_data.add_testcase(bin_name, coverpoint, covergroup)}")
        lines.append("")
        if xlen is not None:
            lines.append(f"#if __riscv_xlen == {xlen}")
        if length == 32:
            lines.append("\t.balign 4")
        part = f" part {grp_start // MAX_WORDS_PER_CHUNK}" if total > MAX_WORDS_PER_CHUNK else ""
        lines.append(f"# {comment}{part}  ({len(group)} of {total} encodings) template {template}")
        for enc in group:
            cond = _sail_gap_condition(enc)
            lines += gated([f"\t{directive} 0b{enc}"], None if cond is None else f"!({cond})")
        if length == 16:
            # Without Zca (IALIGN=32) the hart can reach only 4-byte-aligned code after an odd count of halfwords
            lines.append("\t.balign 4")
        if xlen is not None:
            lines.append("#endif")
        tc.num_testcases += len(group)
        _finalize_chunk(test_data, lines, test_chunks)
    test_data.int_regs.return_register(scratch_base)


def _emit_raw_sweeps(
    test_data: TestData,
    test_chunks: list[TestChunk],
    sweeps: Sequence[RawSweep],
    *,
    setup: SetupFn | None = None,
    label: tuple[str, str, str] | None = None,
    section_header: str | None = None,
    split_name: str | None = None,
) -> None:
    next_label = label
    next_header = section_header
    next_split_name = split_name
    for sweep in sweeps:
        _emit_raw_words(
            test_data,
            test_chunks,
            sweep.comment,
            sweep.template,
            length=sweep.length,
            exclusion=sweep.exclusion or None,
            setup=setup,
            label=next_label,
            section_header=next_header,
            split_name=next_split_name,
            xlen=sweep.xlen,
        )
        next_label = None
        next_header = None
        next_split_name = None


# ── CSR sweep body ────────────────────────────────────────────────────────


def _generate_csr_sweep_body(
    test_data: TestData,
    covergroup: str,
    csr_addresses: list[int],
    priv_mode: str,
    chunk_preamble: list[str] | None = None,
    section_header: str | None = None,
) -> list[TestChunk]:
    """Emit the CSR read/write/set/clear sweep as self-contained chunks.

    CSRs are batched CSRS_PER_CHUNK per chunk. `chunk_preamble` is prepended to
    every chunk so each is valid as the first body of a split file;
    `section_header` is attached to the first chunk only. A CSR whose existence
    the config may leave open from priv_mode (csr_existence_gate) is swept only
    where the config settles it.
    """
    test_chunks: list[TestChunk] = []
    for batch_start in range(0, len(csr_addresses), CSRS_PER_CHUNK):
        batch = csr_addresses[batch_start : batch_start + CSRS_PER_CHUNK]
        tc = test_data.begin_test_chunk("CSR")
        if section_header is not None and batch_start == 0:
            tc.section_header = section_header
        lines: list[str] = []
        if chunk_preamble:
            lines.extend(chunk_preamble)
        for idx, csr_addr in enumerate(batch):
            if idx > 0 and idx % 10 == 0:
                lines.append("")

            r1, r2, r3 = test_data.int_regs.get_registers(3)

            ih = hex(csr_addr)
            lines.extend(
                unless_sail_gap(
                    csr_addr,
                    gated(
                        [
                            f"# CSR {ih}",
                            f"\t{test_data.add_testcase(f'csrr_{ih}', 'cp_csrr', covergroup)}",
                            f"\tcsrr x{r1}, {ih}",  # save CSR value
                            f"\tli x{r2}, -1",  # all-ones value
                            f"\t{test_data.add_testcase(f'csrw_ones_{ih}', 'cp_csrw_edges', covergroup)}",
                            f"\tcsrrw x{r3}, {ih}, x{r2}",  # write all-ones
                            f"\t{test_data.add_testcase(f'csrw_zeros_{ih}', 'cp_csrw_edges', covergroup)}",
                            f"\tcsrrw x{r3}, {ih}, x0",  # write all-zeros
                            f"\t{test_data.add_testcase(f'csrrs_{ih}', 'cp_csrcs', covergroup)}",
                            f"\tcsrrs x{r3}, {ih}, x{r2}",  # set all bits
                            f"\t{test_data.add_testcase(f'csrrc_{ih}', 'cp_csrcs', covergroup)}",
                            f"\tcsrrc x{r3}, {ih}, x{r2}",  # clear all bits
                            f"\tcsrrw x{r3}, {ih}, x{r1}",  # restore
                        ],
                        csr_existence_gate(csr_addr, priv_mode),
                    ),
                )
            )
            lines.append("")
            test_data.int_regs.return_registers([r1, r2, r3])
        _finalize_chunk(test_data, lines, test_chunks)
    return test_chunks


# ── Illegal 32-bit instruction sweep ─────────────────────────────────────


def _generate_illegal_instr(
    test_data: TestData,
    covergroup: str,
    bin_prefix: str = "",
) -> list[TestChunk]:
    """Reserved/illegal 32-bit encoding sweep (testplan cp_illegal_instruction).

    Each encoding block becomes a self-contained chunk that re-runs
    _scratch_setup (reload the scratch base) so it is valid in any split file.
    Each sweep's comment names the covergroup cross it covers.
    """
    test_chunks: list[TestChunk] = []
    # Only the first chunk carries the testcase label (on the cp_illegal sweep) and section banner.
    label: tuple[str, str, str] | None = (f"{bin_prefix}illegal_instr_sweep", "cp_illegal", covergroup)
    section_header: str | None = comment_banner("Illegal 32-bit instruction sweep")
    split_name = "IllegalInstr"

    scalar_sweeps = [
        [
            RawSweep("cp_illegal op7", "RRRRRRRRRRRRRRRRRRRRRRRRR0011111"),
            RawSweep("cp_illegal op15", "RRRRRRRRRRRRRRRRRRRRRRRRR0111111"),
            RawSweep("cp_illegal op23", "RRRRRRRRRRRRRRRRRRRRRRRRR1011111"),
            RawSweep("cp_illegal op26", "RRRRRRRRRRRRRRRRRRRRRRRRR1101011"),
            RawSweep("cp_illegal op31", "RRRRRRRRRRRRRRRRRRRRRRRRR1111111"),
        ],
        [
            RawSweep("cp_load", "000000000000BBBBBEEE011RR0000011"),
            RawSweep("cp_fload", "000000000000BBBBBEEE011RR0000111"),
            RawSweep("cp_store", "0000000RRRRRBBBBBEEE000000100011"),
            RawSweep("cp_fstore", "0000000RRRRRBBBBBEEE000000100111"),
        ],
        [
            RawSweep("cp_fence_cbo", "000000000000BBBBBEEE000000001111"),
            RawSweep("cp_cbo_immediate", "EEEEEEEEEEEEBBBBB010000000001111"),
            RawSweep("cp_cbo_rd", "000000000000BBBBB010EEEEE0001111"),
        ],
        [
            RawSweep(
                "cp_atomic_funct3",
                "RRRRRRRRRRRRBBBBBEEE011RR0101111",
                exclusion=("01001XXXXXXX0100001XXXXXX0101111",),
            ),
            RawSweep(
                "cp_atomic_funct7",
                "EEEEERRRRRRRBBBBB01E011RR0101111",
                exclusion=("01001XXXXXXXXXXXX01XXXXXX0101111",),
            ),
            RawSweep("lrsc", "00010RREEEEEBBBBB01E011RR0101111"),
            RawSweep("cp_amocas_odd", "00101RRRRRREBBBBBEEE011RE0101111"),
        ],
        [
            RawSweep("cp_Itype", "EEEEEEEEEEEERRRRRE01RRRRR0010011"),
            RawSweep("cp_Itypef3", "RRRRRRRRRRRRRRRRREEERRRRR0010011"),
            RawSweep("cp_aes64ks1i", "0011000EEEEERRRRR001RRRRR0010011"),
            RawSweep("cp_IWtype", "RRRRRRRRRRRRRRRRREEERRRRR0011011"),
            RawSweep("cp_IWshift", "EEEEEEERRRRRRRRRRE01RRRRR0011011"),
            RawSweep("cp_Rtype", "EEEEEEERRRRRRRRRREEERRRRR0110011"),
            RawSweep("cp_RWtype", "EEEEEEERRRRRRRRRREEERRRRR0111011"),
        ],
        [
            RawSweep("cp_Ftype", "EEEEERRRRRRRRRRRREEERRRRR1010011"),
            RawSweep("cp_fsqrt", "0101100EEEEERRRRRRRRRRRRR1010011"),
            RawSweep("cp_fclass", "1110000EEEEERRRRR001RRRRR1010011"),
            RawSweep("cp_fcvtif", "1100000EEE00RRRRR000RRRRR1010011"),
            RawSweep("cp_fcvtif_fmt", "11000EE000EERRRRR000RRRRR1010011"),
            RawSweep("cp_fcvtfi", "1101000EEER00RRRR000RRRRR1010011"),
            RawSweep("cp_fcvtfi_fmt", "11010EE000EERRRRR000RRRRR1010011"),
            RawSweep("cp_fcvtff", "0100000EEER00RRRR000RRRRR1010011"),
            RawSweep("cp_fcvtff_fmt", "01000EEEEEEERRRRR000RRRRR1010011"),
            RawSweep("cp_fmvif", "11100EEEEEEERRRRR000RRRRR1010011"),
            RawSweep("cp_fli", "11110EEEEEEERRRRR000RRRRR1010011"),
            RawSweep("cp_fmvfi", "11110EEEEEEERRRRR000RRRRR1010011"),
            RawSweep("cp_fmvh", "11100EEEEEEERRRRR000RRRRR1010011"),
            RawSweep("cp_fmvp", "10110EERRRRRRRRRR000RRRRR1010011"),
            RawSweep("cp_cvtmodwd", "11000EEEEEEERRRRR001RRRRR1010011"),
            RawSweep("cp_cvtmodwdfrm", "110000101000RRRRREEERRRRR1010011"),
        ],
        [
            RawSweep("cp_branch funct3=010", "RRRRRRRRRRRRRRRRR010RRRRR1100011"),
            RawSweep("cp_branch funct3=011", "RRRRRRRRRRRRRRRRR011RRRRR1100011"),
            RawSweep("cp_jalr funct3=xx1", "RRRRRRRRRRRRRRRRREE1RRRRR1100111"),
            RawSweep("cp_jalr funct3=010", "RRRRRRRRRRRRRRRRR010RRRRR1100111"),
            RawSweep("cp_jalr funct3=100", "RRRRRRRRRRRRRRRRR100RRRRR1100111"),
            RawSweep("cp_jalr funct3=110", "RRRRRRRRRRRRRRRRR110RRRRR1100111"),
        ],
        [
            RawSweep(
                "cp_privileged_funct3",
                "00000000000100000EEE000001110011",
                # funct3=000 is ebreak: legal, traps as breakpoint (cause 3), and the
                # slow handler's +8 sepc adjustment would skip the funct3=001 word.
                # The funct3=000 cross bin is amply covered by the privileged_000 sweep.
                exclusion=("00000000000100000000000001110011",),
            ),
            RawSweep(
                "cp_privileged_000",
                "EEEEEEEEEEEE00000000000001110011",
                exclusion=PRIVILEGED_000_EXCLUSIONS,
            ),
            RawSweep(
                "cp_privileged_rd",
                "00000000000000000000EEEEE1110011",
                exclusion=PRIVILEGED_000_EXCLUSIONS,
            ),
            RawSweep(
                "cp_privileged_rd",
                "RRRRRRRRRRRR00000000EEEEE1110011",
                exclusion=PRIVILEGED_000_EXCLUSIONS,
            ),
            RawSweep(
                "cp_privileged_rs2", "000000000000EEEEE000000001110011", exclusion=("00000000000000000000000001110011",)
            ),
        ],
        [
            RawSweep("cp_reserved fma rm", "RRRRRRRRRRRRRRRRREEERRRRR100EE11"),
            RawSweep("cp_reserved fence fm", "EEEE00000000RRRRR000RRRRR0001111"),
            RawSweep(
                "cp_reserved fence rs1",
                "00001111111100001000RRRRE0001111",
                exclusion=("XXXXXXXXXXXXXXXXXXXX00010XXXXXXX", "XXXXXXXXXXXXXXXXXXXX01000XXXXXXX"),
            ),
            RawSweep("cp_reserved fence rd", "000011111111RRRRE000000010001111"),
        ],
    ]
    for sweep_group in scalar_sweeps:
        _emit_raw_sweeps(
            test_data,
            test_chunks,
            sweep_group,
            setup=_scratch_setup,
            label=label,
            section_header=section_header,
            split_name=split_name,
        )
        label = None
        section_header = None

    # ── Upper register sweep (E extension) ── x16-x31 trap when E active ──
    upperreg_header: str | None = comment_banner(
        "cp_upperreg_rs1/rs2/rd/imm_rs1/imm_rd/fmv_rs1/fmv_rd", "x16-x31 — trap when E extension active"
    )
    _emit_raw_sweeps(
        test_data,
        test_chunks,
        [
            RawSweep("cp_upperreg_rs1 add", "0000000000011EEEE000000010110011"),
            RawSweep("cp_upperreg_rs2 add", "00000001EEEE00001000011100110011"),
            RawSweep("cp_upperreg_rd add", "000000000001000010001EEEE0110011"),
            RawSweep("cp_upperreg_rs1 mul", "0000001000011EEEE000000010110011"),
            RawSweep("cp_upperreg_rs2 mul", "00000011EEEE00001000011100110011"),
            RawSweep("cp_upperreg_rd mul", "000000100001000010001EEEE0110011"),
            RawSweep("cp_upperreg_rs1 fadd.s", "0000000000011EEEE000000011010011"),
            RawSweep("cp_upperreg_rs2 fadd.s", "00000001EEEE00001000011101010011"),
            RawSweep("cp_upperreg_rd fadd.s", "000000000001000010001EEEE1010011"),
            RawSweep("cp_upperreg_imm_rs1 imm=0", "0000000000001EEEE000011100010011"),
            RawSweep("cp_upperreg_imm_rs1 imm=-1", "1111111111111EEEE000011100010011"),
            RawSweep("cp_upperreg_imm_rd imm=0", "000000000000000010001EEEE0010011"),
            RawSweep("cp_upperreg_imm_rd imm=-1", "111111111111000010001EEEE0010011"),
            RawSweep("cp_upperreg_fmv_rs1 fmv.x.w", "1110000000001EEEE000000011010011"),
            RawSweep("cp_upperreg_fmv_rd fmv.x.w", "111000000000000010001EEEE1010011"),
            RawSweep("cp_upperreg_fmv_rs1 fmv.w.x", "1111000000001EEEE000011101010011"),
            RawSweep("cp_upperreg_fmv_rd fmv.w.x", "111100000000000010001EEEE1010011"),
        ],
        setup=_scratch_setup,
        section_header=upperreg_header,
    )

    return test_chunks


# ── Vector illegal instruction sweep ─────────────────────────────────────


def _vector_setup(sew: str = "8", avl: int = 0, lmul: int = 1) -> SetupFn:
    """Per-chunk setup factory for vector blocks: reload scratch base + set vl/vtype.

    mstatus.VS is already enabled by RVTEST_BEGIN; only vl/vtype must be set so
    any legal vector load/store among the swept encodings behaves predictably
    (avl=0 makes them no-ops).
    """

    def setup(lines: list[str], test_data: TestData, scratch_base: int) -> None:
        _scratch_setup(lines, test_data, scratch_base)
        lines.append(f"\tvsetivli x0, {avl}, e{sew}, m{lmul}, ta, ma")
        lines.append("")

    return setup


def _generate_vector_illegal_instr(
    test_data: TestData,
    covergroup: str,
    bin_prefix: str = "",
) -> list[TestChunk]:
    """Reserved/illegal vector encoding sweep (testplan cp_illegal_vector_instruction).

    Each encoding block becomes a self-contained chunk that re-runs the vector
    setup (reload the scratch base + the right vsetivli for the block) so it is
    valid in any split file. Each sweep's comment names the covergroup cross it covers.
    """
    test_chunks: list[TestChunk] = []
    # Only the first chunk carries the testcase label (on the cp_v_vsetvl sweep).
    label: tuple[str, str, str] | None = (f"{bin_prefix}vector_illegal_sweep", "cp_v_vsetvl", covergroup)

    # ── vset* configuration instructions ──────────────────────────────
    vset_header = comment_banner(
        "Vector illegal instruction sweep",
        "Exhaustive reserved/illegal vector encoding sweep.",
    ) + comment_banner("vset* reserved encodings", "Reserved bits in vsetvl/vsetvli/vsetivli")
    _emit_raw_sweeps(
        test_data,
        test_chunks,
        [
            RawSweep("cp_v_vsetvl", "10EEEEERRRRRRRRRR111RRRRR1010111"),
            RawSweep("cp_v_vsetvli_sew", "0000RR1EERRRRRRRR111RRRRR1010111"),
            RawSweep("cp_v_vsetvli_res", "0EEERR0RRRRRRRRRR111RRRRR1010111"),
            RawSweep("cp_v_vsetivli_sew", "1100RR1EERRRRRRRR111RRRRR1010111"),
            RawSweep("cp_v_vsetivli_res", "11EERR0RRRRRRRRRR111RRRRR1010111"),
        ],
        setup=_vector_setup(),
        label=label,
        section_header=vset_header,
        split_name="VectorInstr",
    )

    # ── Reserved vector loads ── rs1 is the scratch base (B field) ──
    # For lumop templates, mop is fixed to 00 (unit-stride) so the lumop E bits
    # are interpreted as lumop, not as a stride register.
    _emit_raw_sweeps(
        test_data,
        test_chunks,
        [
            RawSweep("cp_vl_width", "RRRERRRRRRRRBBBBBEEE011RR0000111"),
            RawSweep("cp_vl_lumop width=8", "RRR000REEEEEBBBBB000011RR0000111"),
            RawSweep("cp_vl_lumop width=16", "RRR000REEEEEBBBBB101011RR0000111"),
            RawSweep("cp_vl_lumop width=32", "RRR000REEEEEBBBBB110011RR0000111"),
            RawSweep("cp_vl_lumop width=64", "RRR000REEEEEBBBBB111011RR0000111"),
        ],
        setup=_vector_setup(),
        section_header=comment_banner("Vector load reserved encodings", "Reserved mew/width/lumop for vector loads"),
    )

    # ── Reserved vector stores ────────────────────────────────────────
    _emit_raw_sweeps(
        test_data,
        test_chunks,
        [
            RawSweep("cp_vs_width", "RRRERRRRRRRRBBBBBEEE011RR0100111"),
            RawSweep("cp_vs_sumop width=8", "RRR000REEEEEBBBBB000011RR0100111"),
            RawSweep("cp_vs_sumop width=16", "RRR000REEEEEBBBBB101011RR0100111"),
            RawSweep("cp_vs_sumop width=32", "RRR000REEEEEBBBBB110011RR0100111"),
            RawSweep("cp_vs_sumop width=64", "RRR000REEEEEBBBBB111011RR0100111"),
        ],
        setup=_vector_setup(),
        section_header=comment_banner("Vector store reserved encodings", "Reserved mew/width/lumop for vector stores"),
    )

    # ── Vector arithmetic per-SEW sweeps ──────────────────────────────
    for sew in ["8", "16", "32", "64"]:
        sew_header: str | None = comment_banner(f"Vector arithmetic SEW={sew}", f"funct6 sweeps with e{sew}")
        _emit_raw_sweeps(
            test_data,
            test_chunks,
            [
                RawSweep(f"cp_v_IVV_f6 e{sew}", "EEEEEEERRRRRRRRRR000RRRRR1010111"),
                RawSweep(f"cp_v_FVV_f6 e{sew}", "EEEEEEERRRRRRRRRR001RRRRR1010111"),
                RawSweep(f"cp_v_MVV_f6 e{sew}", "EEEEEEERRRRRRRRRR010RRRRR1010111"),
                RawSweep(f"cp_v_IVI_f6 e{sew}", "EEEEEEERRRRRRRRRR011RRRRR1010111"),
                RawSweep(f"cp_v_IVX_f6 e{sew}", "EEEEEEERRRRRRRRRR100RRRRR1010111"),
                RawSweep(f"cp_v_FVF_f6 e{sew}", "EEEEEEERRRRRRRRRR101RRRRR1010111"),
                RawSweep(f"cp_v_MVX_f6 e{sew}", "EEEEEEERRRRRRRRRR110RRRRR1010111"),
                RawSweep(f"cp_v_VWRXUNARY0 e{sew}", "010000ERRRRREEEEE010RRRRR1010111"),
                RawSweep(f"cp_v_VRXUNARY0 e{sew}", "010000EEEEEERRRRR110RRRRR1010111"),
                RawSweep(f"cp_v_VXUNARY0 e{sew}", "010010ERRRRREEEEE010RRRRR1010111"),
                RawSweep(f"cp_v_VMUNARY0 e{sew}", "010100ERRRRREEEEE010RRRRR1010111"),
                RawSweep(f"cp_v_VWFUNARY0 e{sew}", "010000ERRRRREEEEE001RRRRR1010111"),
                RawSweep(f"cp_v_VRFUNARY0 e{sew}", "010000EEEEEERRRRR101RRRRR1010111"),
                RawSweep(f"cp_v_VFUNARY0 e{sew}", "010010ERRRRREEEEE001RRRRR1010111"),
                RawSweep(f"cp_v_VFUNARY1 e{sew}", "010011ERRRRREEEEE001RRRRR1010111"),
                RawSweep(f"cp_v_vaesvv e{sew}", "101000ERRRRREEEEE010RRRRR1110111"),
                RawSweep(f"cp_v_vaesvs e{sew}", "101001ERRRRREEEEE010RRRRR1110111"),
            ],
            setup=_vector_setup(sew, avl=1),
            section_header=sew_header,
        )

    # ── Vector arithmetic per-SEW sweeps ──────────────────────────────
    for sew in ["8", "16", "32", "64"]:
        for vl in [4, 8]:
            sew_header: str | None = comment_banner(
                f"Vector crypto SEW={sew} VL={vl}",
                f"funct6 sweeps with e{sew}, lmul = 4 to fit short VLEN per ISA manual recommendation",
            )
            _emit_raw_sweeps(
                test_data,
                test_chunks,
                [
                    RawSweep(f"cp_vopve e{sew}", "EEEEEEERRR00RRR00EEERRR001110111"),
                ],
                setup=_vector_setup(sew, avl=vl, lmul=4),
                section_header=sew_header,
            )

    return test_chunks


# ── Compressed 16-bit instruction sweep ──────────────────────────────────


def _generate_compressed_instr(
    test_data: TestData,
    covergroup: str,
    bin_prefix: str = "",
) -> list[TestChunk]:
    """Exhaustive 16-bit quadrant sweeps (testplan cp_illegal_compressed_instruction).

    Compressed encodings need no scratch setup. Loads, stores, jumps, branches,
    and writes to x2 (the signature pointer) are excluded so no chunk faults,
    jumps away, or corrupts the signature area. The reserved code points inside
    those ranges are swept separately with operands that are harmless if a hart
    executes them as the neighboring legal instruction: c.lwsp/c.ldsp with
    rd=x0 only read x2+uimm (at most 504 bytes into the signature and trap
    signature regions), c.addi16sp with nzimm=0 adds 0 to x2, and c.addiw with
    rd=x0 writes x0.
    """
    test_chunks: list[TestChunk] = []
    compressed_sweeps = [
        # Quadrant 00: Exclude loads and stores that could cause exceptions for bad addresses
        RawSweep(
            "cp_compressed00",
            "EEEEEEEEEEEEEE00",
            length=16,
            exclusion=(
                "001XXXXXXXXXXX00",  # c.fld
                "010XXXXXXXXXXX00",  # c.lw
                "011XXXXXXXXXXX00",  # c.flw/c.ld
                "100000XXXXXXXX00",  # c.lbu
                "100001XXXXXXXX00",  # c.lh/lhu
                "100010XXXXXXXX00",  # c.sb
                "100011XXX0XXXX00",  # c.sh
                "101XXXXXXXXXXX00",  # c.fsd
                "110XXXXXXXXXXX00",  # c.sw
                "111XXXXXXXXXXX00",  # c.fsw/c.sd
            ),
        ),
        # Quadrant 01: exclude jumps and branches that could go to unknown places.
        # Avoid clobbering signature pointer in x2
        RawSweep(
            "cp_compressed01",
            "EEEEEEEEEEEEEE01",
            length=16,
            exclusion=(
                "101XXXXXXXXXXX01",  # c.j — random jump
                "11XXXXXXXXXXXX01",  # c.beqz/c.bnez — random branch
                "001XXXXXXXXXXX01",  # c.jal (RV32) — random jump; c.addiw (RV64)
                "0XXX00010XXXXX01",  # rd = x2 — clobbers signature pointer
            ),
        ),
        # Quadrant 10:
        RawSweep(
            "cp_compressed10",
            "EEEEEEEEEEEEEE10",
            length=16,
            exclusion=(
                "1000XXXXX0000010",  # c.jr — random jump
                "1001XXXXX0000010",  # c.jalr/c.ebreak — random jump or debug trap
                "X01XXXXXXXXXXX10",  # c.fldsp/c.fsdsp — sp-relative load into rd / store into signature area
                "X10XXXXXXXXXXX10",  # c.lwsp/c.swsp — sp-relative load into rd / store into signature area
                "011XXXXXXXXXXX10",  # c.ldsp/c.flwsp — sp-relative load into rd
                "1001000000000010",  # c.ebreak — legal, tested elsewhere
                "0X0X00010XXXXX10",  # CI with rd = x2 (sp) — clobbers signature pointer
                "100X00010XXXXX10",  # CR with rd = x2 (sp) — clobbers signature pointer
                "111XXXXXXXXXXX10",  # c.sdsp/c.fswsp — sp-relative store into signature area
            ),
        ),
        # Reserved code points inside the excluded ranges above
        RawSweep("cp_compressed10 illegal_c_jr", "1000000000000010", length=16),
        RawSweep("cp_compressed10 illegal_c_lwsp", "010E00000EEEEE10", length=16),
        # c.ldsp rd=x0 is reserved on RV64 and on RV32 with Zclsd; on RV32 with Zcf it is c.flwsp f0
        RawSweep("cp_compressed10 illegal_c_ldsp", "011E00000EEEEE10", length=16),
        RawSweep("cp_compressed01 illegal_c_addi16sp", "0110000100000001", length=16),
        # On RV32 these encodings are c.jal
        RawSweep("cp_compressed01 illegal_c_addiw", "001E00000EEEEE01", length=16, xlen=64),
    ]
    _emit_raw_sweeps(
        test_data,
        test_chunks,
        compressed_sweeps,
        label=(f"{bin_prefix}compressed_sweep", "cp_compressed00", covergroup),
        section_header=comment_banner("cp_compressed00/01/10", "Exhaustive 16-bit quadrant sweep."),
        split_name="CompressedInstr",
    )

    return test_chunks


# ── Suite assembly ─────────────────────────────────────────────────────────

_MODE_LABEL = {"M": "M-mode", "S": "S-mode", "U": "U-mode", "VS": "VS-mode", "VU": "VU-mode"}

# M-mode only: lock PMP region 0 before each CSR chunk so later CSR writes
# cannot corrupt the PMP configuration regardless of which split file the chunk
# lands in. RVTEST_BOOT_TO_MMODE has already set up pmpaddr0/pmpcfg0; this only
# sets pmp0cfg.L.
_M_MODE_PMP_LOCK = [
    "# Lock PMP region 0 so PMP CSR writes cannot corrupt config",
    "\tli x10, 0x80",
    "\tcsrs pmpcfg0, x10",
    "",
]


def _generate_csr_sweep(test_data: TestData, suite: str, priv_mode: str, csr_skip: frozenset[int]) -> list[TestChunk]:
    """CSR read/write/set/clear sweep, with covergroup and setup derived from priv mode.

    The covergroup is ``{suite}_{m,s,u,vs,vu}csr_cg``. M-mode prepends the PMP lock to
    every chunk. ``csr_skip`` holds the suite's excluded CSRs (higher-privilege,
    custom, and reserved addresses), documented at its definition site.
    """
    label = _MODE_LABEL[priv_mode]
    covergroup = f"{suite}_{priv_mode.lower()}csr_cg"
    all_csrs = [a for a in range(4096) if a not in csr_skip]
    preamble = _M_MODE_PMP_LOCK if priv_mode == "M" else None
    section_header = comment_banner(
        f"cp_csrr / cp_csrw_edges / cp_csrcs ({label})",
        f"Read, write 0s/1s, set, clear every swept CSR from {label}.\n"
        "Higher-privilege, custom, and reserved CSRs are excluded via the\n"
        "suite's skip set (architecturally-known traps add no coverage).",
    )
    return _generate_csr_sweep_body(
        test_data, covergroup, all_csrs, priv_mode, chunk_preamble=preamble, section_header=section_header
    )


def generate_ssstrict_suite(
    test_data: TestData,
    suite: str,
    priv_mode: str,
    csr_skip: frozenset[int],
    bin_prefix: str = "",
) -> list[TestChunk]:
    """Assemble a full Ssstrict suite for ``priv_mode`` ("M"/"S"/"U"/"VS"/"VU").

    All covergroup names are derived from ``suite`` and ``priv_mode``; the only
    suite-specific input is the CSR skip set. ``bin_prefix`` keeps the labels of
    two modes that share the instruction covergroups distinct.
    """
    seed(42)
    instr_covergroup = f"{suite}_instr_cg"
    compressed_covergroup = f"{suite}_comp_instr_cg"
    test_chunks: list[TestChunk] = []
    test_chunks.extend(_generate_csr_sweep(test_data, suite, priv_mode, csr_skip))
    test_chunks.extend(_generate_illegal_instr(test_data, instr_covergroup, bin_prefix))
    test_chunks.extend(_generate_compressed_instr(test_data, compressed_covergroup, bin_prefix))
    test_chunks.extend(_generate_vector_illegal_instr(test_data, instr_covergroup, bin_prefix))
    return test_chunks


# ── CSR skip set (U-mode) ─────────────────────────────────────────────────

# Sweep only user-level CSRs (bits[9:8]=00) from U-mode, so skip everything
# else. S/H/M CSRs are higher privilege and always raise illegal-instruction
# from U-mode — that is an architecturally known fact, so testing them here
# adds no value.  Custom and reserved ranges are skipped (undefined behaviour).

_U_CSR_SKIP: frozenset[int] = frozenset(
    a
    for a in range(4096)
    if ((a >> 8) & 3) != 0  # non-user-level (bits[9:8]!=00)
) | csr_range_set(*USER_CUSTOM_CSR_RANGES)


# ── CSR skip set (S-mode) ─────────────────────────────────────────────────

_S_CSR_SKIP: frozenset[int] = frozenset(
    csr_range_set(*M_PRIV_CSR_RANGES, *S_CUSTOM_CSR_RANGES, *H_CUSTOM_CSR_RANGES, *USER_CUSTOM_CSR_RANGES)
    | {
        0x180,  # satp: TLB flush / address-translation mode change
        0x105,  # stvec: overwriting stvec breaks the delegated-trap handler
        0x140,  # sscratch: avoid corrupting framework save area
    }
)


# ── CSR skip set ──────────────────────────────────────────────────────────

_M_CSR_SKIP: frozenset[int] = frozenset(
    csr_range_set(
        range(0x3A0, 0x3F0),  # PMP regs
        range(0x7A0, 0x7B0),  # debug trigger regs
        range(0xFC0, 0x1000),  # M-mode read-only
        *M_CUSTOM_CSR_RANGES,
        *S_CUSTOM_CSR_RANGES,
        *H_CUSTOM_CSR_RANGES,
        *USER_CUSTOM_CSR_RANGES,
    )
    | {
        0x340,  # mscratch: corrupts trap stack
        0x305,  # mtvec: breaks trap handler
        0x747,  # mseccfg: confuses M-mode
    }
)


# ── Entry points ──────────────────────────────────────────────────────────


def _in_virtual_mode(mode: str, chunks: list[TestChunk]) -> list[TestChunk]:
    """Run each chunk in ``mode`` ("VS"/"VU"): enter it from HS-mode first and return to HS-mode last.

    Each chunk may begin a fresh split file, which boots to HS-mode, so each one enters the mode itself.
    """
    for tc in chunks:
        tc.code[:0] = [f"{INDENT}RVTEST_TSBI_GOTO_{mode}MODE"]
        tc.code.append(f"{INDENT}RVTEST_TSBI_GOTO_SMODE")
    return chunks


def _group_chunks(group: str, chunks: list[TestChunk]) -> list[TestChunk]:
    """Prefix named splits with the group so each group numbers its own files."""
    for tc in chunks:
        if tc.split_name is not None:
            tc.split_name = f"{group}_{tc.split_name}"
    if chunks and chunks[0].split_name is None:
        chunks[0].split_name = group
    return chunks


@add_priv_test_generator(
    "Ssstrict",
    required_extensions=["Sm", "Ssstrict"],
    march_extensions=[
        "I",
        "V",
    ],
    extra_defines=["#define RVTEST_USE_FAST_TRAP_HANDLER", SCRATCH_SIZE_DEFINE, "#define BOOT_TO_MMODE"],
)
def make_ssstrictsm(test_data: TestData) -> list[TestChunk]:
    """Ssstrict machine-mode group (formerly SsstrictSm)."""
    return _group_chunks("Sm", generate_ssstrict_suite(test_data, "Ssstrict_Sm", "M", _M_CSR_SKIP))


@add_priv_test_generator(
    "Ssstrict",
    required_extensions=["S", "Ssstrict"],
    march_extensions=[
        "I",
        "V",  # V included: sets vl/vtype for vector loads and stores in the encoding sweep
    ],
    extra_defines=["#define RVTEST_USE_FAST_TRAP_HANDLER", SCRATCH_SIZE_DEFINE, "#define BOOT_TO_SMODE"],
)
def make_ssstrictss(test_data: TestData) -> list[TestChunk]:
    """Ssstrict supervisor-mode group (formerly SsstrictS)."""
    return _group_chunks("S", generate_ssstrict_suite(test_data, "Ssstrict_S", "S", _S_CSR_SKIP))


@add_priv_test_generator(
    "Ssstrict",
    required_extensions=["U", "Ssstrict"],
    march_extensions=[
        "I",
        "V",
    ],
    extra_defines=["#define RVTEST_USE_FAST_TRAP_HANDLER", SCRATCH_SIZE_DEFINE],
)
def make_ssstrictu(test_data: TestData) -> list[TestChunk]:
    """Ssstrict user-mode group (formerly SsstrictU)."""
    return _group_chunks("U", generate_ssstrict_suite(test_data, "Ssstrict_U", "U", _U_CSR_SKIP))


@add_priv_test_generator(
    "Ssstrict",
    required_extensions=["H", "Ssstrict"],
    march_extensions=[
        "I",
        "V",
    ],
    extra_defines=["#define RVTEST_USE_FAST_TRAP_HANDLER", SCRATCH_SIZE_DEFINE, "#define BOOT_TO_SMODE"],
)
def make_ssstricth(test_data: TestData) -> list[TestChunk]:
    """Ssstrict hypervisor group: the S group's sweeps from VS-mode and the U group's from VU-mode.

    The suite boots to HS-mode. Boot delegates illegal-instruction and virtual-instruction exceptions to
    HS-mode and leaves hedeleg = 0, so the HS-mode fast trap handler records every trap from VS and VU.
    """
    test_chunks = _group_chunks(
        "H_vs", _in_virtual_mode("VS", generate_ssstrict_suite(test_data, "Ssstrict_H", "VS", _S_CSR_SKIP, "vs_"))
    )
    test_chunks += _group_chunks(
        "H_vu", _in_virtual_mode("VU", generate_ssstrict_suite(test_data, "Ssstrict_H", "VU", _U_CSR_SKIP, "vu_"))
    )
    return test_chunks
