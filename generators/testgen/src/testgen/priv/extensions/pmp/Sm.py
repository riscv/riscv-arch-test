##################################
# priv/extensions/pmp/Sm.py
#
# PMP Sm: machine-mode PMP configuration and enforcement.
# SPDX-License-Identifier: Apache-2.0
##################################

"""PMP Sm group: pmpcfg/pmpaddr WARL behaviour and M-mode PMP enforcement."""

from collections.abc import Callable
from functools import partial

from testgen.asm.csr import gen_csr_write_sigupd
from testgen.asm.helpers import comment_banner, write_sigupd
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.pmp.helpers import (
    CSR_CHECK_REG,
    LOCKED_LXWR_CASES,
    PARTIAL_CASES,
    PARTIAL_DATA,
    REGION_BLOBS,
    RETURN_TRAMPOLINE,
    TOR_ENTRIES,
    TOR_REGION_WORDS,
    TOR_TWIN_BYTES,
    cfg_byte,
    cfg_shift,
    entry_walk,
    lxwr_walk_body,
    napot_mask_defines,
    partial_match_body,
    set_pmpaddr,
    set_pmpcfg,
    zero_pmp_regs,
)
from testgen.priv.extensions.pmp.probes import (
    cross_by_access,
    gen_lw_bounds,
    gen_rwx,
    gen_rwx_all,
    gen_rwx_legal,
    gen_rwx_na4,
    gen_rwx_napot,
    gen_rwx_tor_bot,
    gen_rwx_tor_zero,
)
from testgen.priv.registry import add_priv_test_generator

#####################################################################
# pmpcfg_walk: WARL readback of every pmpcfg CSR bit
#####################################################################

_MAX_PMP_ENTRIES = 64


def _packed_pmpcfg_writes(values: list[str], xlen: int) -> list[str]:
    """Pack entry values into the legal pmpcfg CSRs for one XLEN."""
    entries_per_csr = xlen // 8
    csr_step = xlen // 32
    lines = []
    for base in range(0, len(values), entries_per_csr):
        packed = "|".join(values[base : base + entries_per_csr])
        lines.extend([f"LI(x4, ({packed}))", f"csrw pmpcfg{(base // entries_per_csr) * csr_step}, x4"])
    return lines


def _csr_walk(value: str, label: str) -> list[str]:
    """Write ``value`` to every implemented pmpcfg CSR and check the readback."""
    return [
        ".set pmpcfgi, CSR_PMPCFG0",
        ".rept UDB_NUM_PMP_ENTRIES / (UDB_MXLEN / 8)",
        f"1:  LI(t2, {value})",
        f"RVTEST_SIGUPD_CSR_WRITE(pmpcfgi, t2, 1b, {label}_str)",
        ".set pmpcfgi, pmpcfgi + (UDB_MXLEN / 32)",
        ".endr",
    ]


def _make_zero_walk_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_pmpcfg_walk_01")
    chunk.section_header = comment_banner("cp_pmpcfg_walk", "Write zero to every pmpcfg CSR and check the readback.")
    chunk.code.extend(
        [
            test_data.add_testcase("zero", "cp_pmpcfg_walk", "PMP_Sm_cg"),
            "// Write zero to every pmpcfg CSR",
            *_csr_walk("0", test_data.current_testcase_label),
        ]
    )
    chunk.sigupd_count = _MAX_PMP_ENTRIES // 4
    return test_data.end_test_chunk()


def _make_pmpcfg_walk_chunk(test_data: TestData, number: int, byte: int) -> TestChunk:
    """Walk a one through the legal bits of configuration byte ``byte`` of every pmpcfg CSR."""
    chunk = test_data.begin_test_chunk(f"Sm_pmpcfg_walk_{number:02d}")
    chunk.section_header = comment_banner(
        "cp_pmpcfg_walk",
        f"Write a walking one through bits {8 * byte}..{8 * byte + 7} of every pmpcfg CSR and check\n"
        "the readback, skipping the reserved R=0/W=1 encoding and the A=TOR and A=NA4 bits.",
    )
    cases = 0
    for bit in range(8 * byte, 8 * byte + 8):
        if bit % 8 in (1, 3, 4):  # W without R is reserved; A=TOR and A=NA4 are optional.
            continue
        if chunk.code:
            chunk.code.append("")
        chunk.code.extend(
            [
                test_data.add_testcase(f"bit{bit}", "cp_pmpcfg_walk", "PMP_Sm_cg"),
                f"// Write 1 << {bit} to every pmpcfg CSR",
                *_csr_walk(f"1 << {bit}", test_data.current_testcase_label),
            ]
        )
        cases += 1
    chunk.sigupd_count = cases * (_MAX_PMP_ENTRIES // 4)
    return test_data.end_test_chunk()


#####################################################################
# pmpcfg_xwr: every XWR value, including the reserved R=0/W=1
#####################################################################

_XWR_VALUES = ("000", "001", "010", "011", "100", "101", "110", "111")


def _make_pmpcfg_xwr_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_pmpcfg_xwr")
    chunk.section_header = comment_banner(
        "cp_pmpcfg_xwr_all and cp_pmpcfg_rw01_rsv",
        "Write pmpcfg0 with pmp0cfg = L = 0, A = OFF or NAPOT and each XWR value, and read it back.\n"
        "A legal XWR reads back as written. R = 0, W = 1 is reserved, and the WARL field may read back\n"
        "any legal value, so for those writes the test records only whether pmp0cfg reads R = 0, W = 1.",
    )
    chunk.code.extend([*zero_pmp_regs(), "", "RVTEST_PMP_SET_BACKGROUND x4"])
    for amode in ("off", "napot"):
        block: list[str] = []
        for xwr in _XWR_VALUES:
            value = cfg_byte(f"0{xwr}", amode, "0")
            block.extend(
                ["", f"// pmp0cfg = L = 0, A = {amode.upper()}, XWR = {xwr}", f"LI(x{CSR_CHECK_REG}, {value})"]
            )
            if xwr[1:] == "10":
                block.extend(
                    [
                        test_data.add_testcase(f"{amode}_xwr{xwr}", "cp_pmpcfg_rw01_rsv", "PMP_Sm_cg"),
                        f"csrw pmpcfg0, x{CSR_CHECK_REG}",
                        f"csrr x{CSR_CHECK_REG}, pmpcfg0",
                        f"andi x{CSR_CHECK_REG}, x{CSR_CHECK_REG}, PMP_W | PMP_R",
                        f"xori x{CSR_CHECK_REG}, x{CSR_CHECK_REG}, PMP_W",
                        f"snez x{CSR_CHECK_REG}, x{CSR_CHECK_REG}  // 1 unless pmp0cfg reads R = 0, W = 1",
                        write_sigupd(CSR_CHECK_REG, test_data),
                    ]
                )
            else:
                block.extend(
                    [
                        test_data.add_testcase(f"{amode}_xwr{xwr}", "cp_pmpcfg_xwr_all", "PMP_Sm_cg"),
                        gen_csr_write_sigupd(CSR_CHECK_REG, "pmpcfg0", test_data),
                    ]
                )
        chunk.code.extend(["#ifdef UDB_PMP_NAPOT_SUPPORTED", *block, "#endif"] if amode == "napot" else block)
    chunk.code.extend(["", "csrw pmpcfg0, x0"])
    return test_data.end_test_chunk()


#####################################################################
# na4_boundary / tor_boundary: an entry that matches part of an access
#####################################################################


def _make_partial_chunk(test_data: TestData, amode: str, part: int) -> TestChunk:
    chunk = test_data.begin_test_chunk(f"Sm_{amode}_boundary-{part:02d}")
    chunk.section_header = comment_banner(
        f"cp_{amode}_boundary",
        f"sd and ld in M mode at an aligned doubleword whose lower or upper word is a {amode.upper()} region with\n"
        "XWR = 111: the entry matches only part of each access, so both fault, with L = 0 as well as L = 1.",
    )
    chunk.code.extend(partial_match_body(test_data, amode, PARTIAL_CASES[part - 1]))
    chunk.raw_data.extend(PARTIAL_DATA)
    return test_data.end_test_chunk()


#####################################################################
# cfg_*: pmpcfg A/L/XWR enforcement
#####################################################################

#: The 15 PMP entries below the background entry of a 16-entry PMP, lowest priority first.
_ENTRIES = tuple(range(14, -1, -1))

#: The TOR twins' entries below a 16-entry background: each is bounded below by the preceding
#: pmpaddr, and entry 14 is left alone because pmpaddr14 is the bottom of a TOR background.
_TOR_ENTRIES = tuple(range(13, 0, -1))
_TOR_ODD_ENTRIES = tuple(range(13, 0, -2))

#: The pmpcfg CSRs, in groups with the #if condition the config needs for each: the odd CSRs exist only on RV32,
#: and pmpcfg4-15 only with 64 PMP entries
_PMPCFG_CSR_GROUPS = (
    ((0, 2), None),
    ((1, 3), "__riscv_xlen == 32"),
    ((4, 6, 8, 10, 12, 14), "UDB_NUM_PMP_ENTRIES == 64"),
    ((5, 7, 9, 11, 13, 15), "UDB_NUM_PMP_ENTRIES == 64 && __riscv_xlen == 32"),
)


def _for_each_pmpcfg_group(code: list[str], emit: Callable[[tuple[int, ...]], None]) -> None:
    """emit(csrs) for each group of pmpcfg CSRs the config has, inside the group's #if."""
    for csrs, cond in _PMPCFG_CSR_GROUPS:
        if cond:
            code.append(f"#if {cond}")
        emit(csrs)
        if cond:
            code.append("#endif")


# ---------------------------------------------------------------------------
# cfg_A_all: pmpcfg.A is writable in every region
# ---------------------------------------------------------------------------


def _make_a_all_chunk(test_data: TestData, chunk_name: str, amodes: tuple[str, ...]) -> TestChunk:
    chunk = test_data.begin_test_chunk(f"Sm_{chunk_name}")
    chunk.section_header = comment_banner(
        "cp_cfg_A_all_even and cp_cfg_A_all_odd",
        f"Write A = {', '.join(amodes)} into every byte of every pmpcfg CSR and read it back.",
    )
    chunk.code.extend([*zero_pmp_regs(), "", "RVTEST_PMP_SET_BACKGROUND x4"])

    def add_csr_checks(name: str, const: str | None, csrs: tuple[int, ...]) -> None:
        # x13 holds the value for every CSR; the readback overwrites CSR_CHECK_REG.
        for csr in csrs:
            chunk.code.extend(
                [
                    f"mv x{CSR_CHECK_REG}, x{13 if const else 0}",
                    test_data.add_testcase(
                        f"{name}_pmpcfg{csr}", f"cp_cfg_A_all_{'odd' if csr % 2 else 'even'}", "PMP_Sm_cg"
                    ),
                    gen_csr_write_sigupd(CSR_CHECK_REG, f"pmpcfg{csr}", test_data),
                ]
            )

    for name in amodes:
        const = None if name == "OFF" else f"PMP_{name}"
        if name == "NAPOT":
            # Without NAPOT, cp_cfg_A_unsupported checks only that A does not read back NAPOT.
            chunk.code.extend(["", "#ifdef UDB_PMP_NAPOT_SUPPORTED"])
        chunk.code.extend(["", f"// PMP configuration: write A = {name} to every byte of every pmpcfg CSR"])
        if const:
            rv32_bytes = "|".join(f"(({const}&0xFF) << PMP{i}_CFG_SHIFT)" for i in range(4))
            rv64_bytes = "|".join(f"(({const}&0xFF) << PMP{i}_CFG_SHIFT)" for i in range(8))
            chunk.code.extend(
                [
                    "#if __riscv_xlen == 64",
                    f"LI(x13, {rv64_bytes})",
                    "#else",
                    f"LI(x13, {rv32_bytes})",
                    "#endif",
                ]
            )
        _for_each_pmpcfg_group(chunk.code, partial(add_csr_checks, name, const))
        if name == "NAPOT":
            chunk.code.append("#endif // UDB_PMP_NAPOT_SUPPORTED")
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_A_unsupported: an unsupported A mode is not stored
# ---------------------------------------------------------------------------


def _li_xlen(reg: int, value: int) -> list[str]:
    """Load the byte ``value`` repeated in every byte of ``reg``."""
    rv64, rv32 = (hex(int.from_bytes(bytes([value]) * n, "little")) for n in (8, 4))
    return ["#if __riscv_xlen == 64", f"LI(x{reg}, {rv64})", "#else", f"LI(x{reg}, {rv32})", "#endif"]


def _make_a_unsupported_chunk(test_data: TestData, name: str, amode: int) -> TestChunk:
    """Write the unsupported address-matching mode ``name`` (A = ``amode``) into every pmpcfg byte."""
    chunk = test_data.begin_test_chunk(f"Sm_cfg_A_{name.lower()}_unsupported")
    chunk.section_header = comment_banner(
        "cp_cfg_A_unsupported",
        f"{name} is not supported. Write every byte of every pmpcfg CSR with L = 0, XWR = 111 and A = OFF,\n"
        f"then with the same bytes and A = {name}, and read the CSR back. A is WARL, so it may read back\n"
        f"any supported mode: the test records only whether some byte reads A = {name}. The other bits\n"
        "are checked exactly; they read XWR = 111 whether the second write updates them or is ignored.",
    )
    chunk.code.extend(zero_pmp_regs())
    xwr = 0x07  # L = 0, A = OFF, XWR = 111
    rd = CSR_CHECK_REG

    def csr_checks(csrs: tuple[int, ...]) -> None:
        for csr in csrs:
            chunk.code.extend(
                [
                    "",
                    f"// pmpcfg{csr}: XWR = 111 with A = OFF, then with A = {name}",
                    *_li_xlen(13, xwr),
                    f"csrw pmpcfg{csr}, x13",
                    *_li_xlen(13, xwr | amode),
                    *_li_xlen(14, 0xFF & ~0x18),
                    test_data.add_testcase(f"{name.lower()}_pmpcfg{csr}", "cp_cfg_A_unsupported", "PMP_Sm_cg"),
                    f"csrrw x0, pmpcfg{csr}, x13",
                    f"csrr x{rd}, pmpcfg{csr}",
                    f"and x14, x{rd}, x14  // every bit but A, checked exactly",
                    write_sigupd(14, test_data),
                    f"xor x{rd}, x{rd}, x13  // the A bits of a byte become 00 where it reads A = {name}",
                    *_li_xlen(15, 0x18),
                    f"and x{rd}, x{rd}, x15",
                    f"srli x15, x{rd}, 1",
                    f"or x{rd}, x{rd}, x15",
                    *_li_xlen(15, 0x08),
                    f"and x{rd}, x{rd}, x15",
                    f"xor x{rd}, x{rd}, x15  // 0 unless some byte reads A = {name}",
                    write_sigupd(rd, test_data),
                    f"csrw pmpcfg{csr}, x0",
                ]
            )

    _for_each_pmpcfg_group(chunk.code, csr_checks)
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_A_off_all: A=OFF never matches
# ---------------------------------------------------------------------------


def _make_a_off_all_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_cfg_A_off_all")
    body = [
        *zero_pmp_regs(),
        "",
        "#define REGIONSTART TEST_FOR_EXECUTION",
        *napot_mask_defines(),
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        *entry_walk(
            test_data,
            _ENTRIES,
            "napot",
            lambda e: f"({cfg_byte('1000', 'off', '0')} << {cfg_shift(e)})",
            gen_rwx,
            cross_by_access(
                execute="cp_cfg_A_OFF_all_exec", load="cp_cfg_A_OFF_all_read", store="cp_cfg_A_OFF_all_write"
            ),
        ),
    ]
    chunk.section_header = comment_banner(
        "cp_cfg_A_OFF_all_exec, cp_cfg_A_OFF_all_read and cp_cfg_A_OFF_all_write",
        "{jalr, sw, lw} at a region whose entry has L = 1, A = OFF, XWR = 000, for every entry; all succeed.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["napot_pad"]))
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_A_tor_bot: region 1 extends from pmpaddr0 to pmpaddr1
# ---------------------------------------------------------------------------


def _tor_bot_crosses(lock: int) -> Callable[[str], str]:
    prefix = f"cp_cfg_A_tor_bot_L{lock}"
    return cross_by_access(execute=f"{prefix}_x", load=f"{prefix}_r", store=f"{prefix}_w")


def _make_a_tor_bot_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_cfg_A_tor_bot")
    body = [
        *zero_pmp_regs(),
        "",
        f"#define PMPREGION_UPPER_BOUND {cfg_byte('1101', 'tor', 'PMP1_CFG_SHIFT')}",
        f"#define PMPREGION_LOWER_BOUND {cfg_byte('1000', 'off', 'PMP0_CFG_SHIFT')}",
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        *set_pmpaddr("tor", 1, "TEST_FOR_EXECUTION"),
        "",
        "// PMP configuration 1: pmpcfg1 = L, TOR, XR; pmpcfg0 = OFF, unlocked",
        *set_pmpcfg(0, "PMPREGION_UPPER_BOUND"),
        "RVTEST_SFENCE_VMA_IF_SUPPORTED",
        *gen_rwx_tor_bot(test_data, "unlocked", _tor_bot_crosses(0)),
        "",
        "// PMP configuration 2: pmpcfg1 = L, TOR, XR; pmpcfg0 = OFF, locked",
        *set_pmpcfg(0, "PMPREGION_UPPER_BOUND|PMPREGION_LOWER_BOUND"),
        "RVTEST_SFENCE_VMA_IF_SUPPORTED",
        *gen_rwx_tor_bot(test_data, "locked", _tor_bot_crosses(1)),
    ]
    chunk.section_header = comment_banner(
        "cp_cfg_A_tor_bot_L0_x, cp_cfg_A_tor_bot_L0_w, cp_cfg_A_tor_bot_L0_r, "
        "cp_cfg_A_tor_bot_L1_x, cp_cfg_A_tor_bot_L1_w and cp_cfg_A_tor_bot_L1_r",
        "{sw, lw, jalr} at pmpaddr0-4, pmpaddr0, pmpaddr1-4 and pmpaddr1 with entry 1 = L, TOR, XR and entry 0 = OFF, unlocked then locked.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["tor"]))
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_A_tor_zero: region 0 extends from address 0 to pmpaddr0
# ---------------------------------------------------------------------------


def _make_a_tor_zero_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_cfg_A_tor_zero")
    body = [
        *zero_pmp_regs(),
        "",
        f"#define PMPREGION_TOR {cfg_byte('1000', 'tor', 'PMP0_CFG_SHIFT')}",
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "// Entry 0 denies [0, PMP_TOR_REGION_BYTES), so skip the probes if the image or the trap vector is there.",
        "LI(x4, PMP_TOR_REGION_BYTES)",
        "LA(x5, rvtest_entry_point)",
        "bltu x5, x4, pmp_tor_zero_skip",
        "csrr x5, mtvec",
        "andi x5, x5, -4",
        "bltu x5, x4, pmp_tor_zero_skip",
        "",
        "LI(x5, PMP_TOR_REGION_BYTES >> 2)",
        "csrw pmpaddr0, x5",
        "",
        "// pmpcfg0 = L, TOR, no permissions: region 0 spans [0, PMP_TOR_REGION_BYTES)",
        *set_pmpcfg(0, "PMPREGION_TOR"),
        "RVTEST_SFENCE_VMA_IF_SUPPORTED",
        *gen_rwx_tor_zero(
            test_data,
            "region0",
            cross_by_access(execute="cp_cfg_A_tor0_x", load="cp_cfg_A_tor0_r", store="cp_cfg_A_tor0_w"),
        ),
        "pmp_tor_zero_skip:",
    ]
    chunk.section_header = comment_banner(
        "cp_cfg_A_tor0_x, cp_cfg_A_tor0_r and cp_cfg_A_tor0_w",
        "{sw, lw, jalr} at 0 and pmpaddr0-4 with entry 0 = L, TOR, no permissions: each faults on entry 0, "
        "whatever the platform maps at 0, while the background entry would allow it.",
    )
    chunk.code.extend(body)
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_L_access_all: L=0 never restricts M-mode
# ---------------------------------------------------------------------------


def _make_l_access_all_chunk(test_data: TestData, amode: str = "napot") -> TestChunk:
    """L = 0 never restricts M-mode. The TOR twin walks entries 13..1, each bounded below by the
    preceding pmpaddr; entries that would reach the background entry are compiled out."""
    tor = amode == "tor"
    chunk = test_data.begin_test_chunk("Sm_cfg_L_access_all" + ("_tor" if tor else ""))
    body = [
        *zero_pmp_regs(),
        "",
        "#define REGIONSTART TEST_FOR_EXECUTION",
        *([] if tor else napot_mask_defines()),
        "",
        "// PMP configuration 0: M-mode access succeeds when every PMP entry is off",
        "RVTEST_SFENCE_VMA_IF_SUPPORTED",
        *gen_rwx(test_data, "all_off", cross_by_access(execute="cp_none_jalr", load="cp_none_lw", store="cp_none_sw")),
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        *entry_walk(
            test_data,
            _TOR_ENTRIES if tor else _ENTRIES,
            amode,
            lambda e: f"({cfg_byte('0000', amode, '0')} << {cfg_shift(e)})",
            gen_rwx,
            cross_by_access(
                execute=f"cp_cfg_L_access_exec{'_tor' if tor else ''}",
                load=f"cp_cfg_L_access_read{'_tor' if tor else ''}",
                store=f"cp_cfg_L_access_write{'_tor' if tor else ''}",
            ),
            tor_bytes=TOR_TWIN_BYTES,
        ),
    ]
    entries = "entries 13..1 (bounded below by the preceding pmpaddr)" if tor else "every entry"
    suffix = "_tor" if tor else ""
    chunk.section_header = comment_banner(
        f"cp_cfg_L_access_exec{suffix}, cp_cfg_L_access_read{suffix}, cp_cfg_L_access_write{suffix}, "
        "cp_none_jalr, cp_none_lw and cp_none_sw",
        "{jalr, sw, lw} with every PMP entry off, then at a region whose entry has L = 0, "
        f"A = {amode.upper()}, XWR = 000, for {entries}; all succeed.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["napot_pad"]))
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_L_modify_{off,tor,napot}: locked entries reject writes
# ---------------------------------------------------------------------------

#: (name, setup lines with {cfg} = the entry-1 configuration and {r} = CSR_CHECK_REG, CSR, source register)
_L_MODIFY_STEPS = (
    ("write_pmpaddr1", "addi x{r}, x0, 0x100", "pmpaddr1", CSR_CHECK_REG),
    ("write_pmpcfg0", "LI(x{r}, {cfg})", "pmpcfg0", CSR_CHECK_REG),
    ("modify_pmpcfg0", "addi x5, x{r}, 7", "pmpcfg0", 5),
    # All ones in the implemented address bits only: bits above the physical address width are WARL.
    ("modify_pmpaddr0", "LI(x{r}, ((1 << (UDB_PHYS_ADDR_WIDTH - 2)) - 1))", "pmpaddr0", CSR_CHECK_REG),
    ("clear_pmpaddr1", "mv x{r}, x0", "pmpaddr1", CSR_CHECK_REG),
    ("clear_pmpcfg0", "mv x{r}, x0", "pmpcfg0", CSR_CHECK_REG),
)
_L_MODIFY_RESET = (
    ("reset_pmpaddr0", "mv x{r}, x0", "pmpaddr0", CSR_CHECK_REG),
    ("reset_pmpcfg0", "mv x{r}, x0", "pmpcfg0", CSR_CHECK_REG),
)


def _make_l_modify_chunk(test_data: TestData, amode: str) -> TestChunk:
    chunk = test_data.begin_test_chunk(f"Sm_cfg_L_modify_{amode}")
    chunk.section_header = comment_banner(
        "cp_cfg_L_modify",
        f"Write and read back pmpaddr1/pmpcfg0 with entry 1 = {amode.upper()}, L = {{0, 1}}: locked entries and, for TOR, "
        "the preceding pmpaddr reject writes.",
    )
    chunk.code.extend([*zero_pmp_regs(), "", "RVTEST_PMP_SET_BACKGROUND x4"])
    for lock in (0, 1):
        chunk.code.extend(
            [
                "",
                f"// PMP configuration {lock + 1}: entry 1 = {amode.upper()}, L = {lock}, XWR = {lock}111, pmpaddr1 = 0x100",
            ]
        )
        steps = [*_L_MODIFY_STEPS, *(_L_MODIFY_RESET if lock == 0 else [])]
        for step, setup, csr, src in steps:
            chunk.code.extend(
                setup.format(cfg=cfg_byte(f"{lock}111", amode, "PMP1_CFG_SHIFT"), r=CSR_CHECK_REG).splitlines()
            )
            chunk.code.extend(
                [
                    f"{test_data.add_testcase(f'L{lock}_{step}', 'cp_cfg_L_modify', 'PMP_Sm_cg')}",
                    gen_csr_write_sigupd(src, csr, test_data),
                ]
            )
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_XWR_all: every legal XWR encoding in every region
# ---------------------------------------------------------------------------

#: The XWR code written to each region, lowest priority first, across the four files.
_XWR_ROLL = (
    "000 100 001 101 011 111 000 100 001 101 011 111 000 100 001",
    "101 011 111 000 100 001 101 011 111 000 100 001 101 011 111",
    "111 001 101 001 100 000 111 001 101 001 101 000 111 001 101",
    "001 100 000 111 001 101 001 100 000 111 011 101 001 100 000",
)


def _make_xwr_all_chunk(test_data: TestData, part: int) -> TestChunk:
    chunk = test_data.begin_test_chunk(f"Sm_cfg_XWR_all-{part:02d}")
    codes = _XWR_ROLL[part - 1].split()
    body = [
        *zero_pmp_regs(),
        "",
        *(f"#define PMPREGION_XWR_{xwr} {cfg_byte(f'1{xwr}', 'napot', '0')}" for xwr in sorted(set(codes))),
        "#define REGIONSTART TEST_FOR_EXECUTION",
        *napot_mask_defines(),
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "// Every entry covers the region; only its permissions vary below.",
        *set_pmpaddr("napot", 0)[:-1],
        ".set pmpaddri, CSR_PMPADDR0",
        ".rept UDB_NUM_PMP_ENTRIES",
        "csrw pmpaddri, x5",
        ".set pmpaddri, pmpaddri+1",
        ".endr",
        "",
    ]
    first = 15 * (part - 1) + 1
    for n, (entry, xwr) in enumerate(zip(_ENTRIES, codes, strict=True), start=first):
        body.extend(["", f"// PMP configuration {n}: L = 1 and XWR = {xwr} on PMP entry {entry}"])
        body.extend(set_pmpcfg(entry, f"(PMPREGION_XWR_{xwr} << {cfg_shift(entry)})"))
        crosses = cross_by_access(
            execute=f"cp_cfg_X{xwr[0]}_all",
            load=f"cp_cfg_Rw{xwr[2]}{xwr[1]}_all",
            store=f"cp_cfg_rW{xwr[2]}{xwr[1]}_all",
        )
        body.extend(["RVTEST_SFENCE_VMA_IF_SUPPORTED", *gen_rwx_all(test_data, f"entry{entry}_lxwr{xwr}", crosses)])
    chunk.section_header = comment_banner(
        "cp_cfg_X0_all, cp_cfg_X1_all, cp_cfg_Rw00_all, cp_cfg_Rw10_all, cp_cfg_Rw11_all, "
        "cp_cfg_rW00_all, cp_cfg_rW10_all and cp_cfg_rW11_all",
        "Every load and store width plus a jalr at a locked NAPOT region, rolling the six legal XWR over entries 14..0.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["napot_pad"]))
    return test_data.end_test_chunk()


#: The six legal XWR, rolled over the odd TOR entries 13..1 so that each entry gets each one
#: across the six TOR twin files.
_LEGAL_XWR = ("000", "100", "001", "101", "011", "111")


def _make_xwr_all_tor_chunk(test_data: TestData, part: int) -> TestChunk:
    """TOR twin of cfg_XWR_all: locked TOR regions on entries 13, 11, ..., 1 (each bounded below by
    the preceding pmpaddr), with the six legal XWR rolled over the entries across six files.
    Entries that would reach the bottom of the background entry are compiled out."""
    chunk = test_data.begin_test_chunk(f"Sm_cfg_XWR_all_tor-{part:02d}")
    codes = [_LEGAL_XWR[(part - 1 + index) % 6] for index in range(len(_TOR_ODD_ENTRIES))]
    body = [
        *zero_pmp_regs(),
        "",
        *(f"#define PMPREGION_XWR_{xwr} {cfg_byte(f'1{xwr}', 'tor', '0')}" for xwr in sorted(set(codes))),
        "#define REGIONSTART TEST_FOR_EXECUTION",
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
    ]
    first = len(_TOR_ODD_ENTRIES) * (part - 1) + 1
    for n, (entry, xwr) in enumerate(zip(_TOR_ODD_ENTRIES, codes, strict=True), start=first):
        crosses = cross_by_access(
            execute=f"cp_cfg_X{xwr[0]}_all_tor",
            load=f"cp_cfg_Rw{xwr[2]}{xwr[1]}_all_tor",
            store=f"cp_cfg_rW{xwr[2]}{xwr[1]}_all_tor",
        )
        body.extend(
            [
                "",
                f"#if UDB_NUM_USABLE_PMP_ENTRIES >= {entry + 3}",
                f"// PMP configuration {n}: L = 1 and XWR = {xwr} on PMP entry {entry}",
                *set_pmpaddr("tor", entry, tor_bytes=TOR_TWIN_BYTES),
                *set_pmpcfg(entry, f"(PMPREGION_XWR_{xwr} << {cfg_shift(entry)})"),
                "RVTEST_SFENCE_VMA_IF_SUPPORTED",
                *gen_rwx_all(test_data, f"entry{entry}_lxwr{xwr}", crosses),
                "#endif",
            ]
        )
    chunk.section_header = comment_banner(
        "cp_cfg_X0_all_tor, cp_cfg_X1_all_tor, cp_cfg_Rw00_all_tor, cp_cfg_Rw10_all_tor, cp_cfg_Rw11_all_tor, "
        "cp_cfg_rW00_all_tor, cp_cfg_rW10_all_tor and cp_cfg_rW11_all_tor",
        "Every load and store width plus a jalr at a locked TOR region, rolling the six legal XWR over entries 13, 11, ..., 1.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["napot_pad"]))
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_na4_all / cfg_napot_all: A=NA4 / A=NAPOT works in every region
# ---------------------------------------------------------------------------


_AMODE_ALL_CROSS = {"na4": "cp_cfg_A_NA4_all", "napot": "cp_cfg_A_napot_all"}


def _make_amode_all_chunk(test_data: TestData, amode: str) -> TestChunk:
    chunk = test_data.begin_test_chunk(f"Sm_cfg_{amode}_all")
    beyond = "4" if amode == "na4" else "PMP_NAPOT_REGION_BYTES"
    body = [
        *zero_pmp_regs(),
        "",
        "#define REGIONSTART TEST_FOR_EXECUTION",
        *(napot_mask_defines() if amode == "napot" else []),
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
    ]
    body.extend(
        entry_walk(
            test_data,
            _ENTRIES,
            amode,
            lambda e: cfg_byte("1000", amode, cfg_shift(e)),
            lambda data, case, coverpoint, region: gen_lw_bounds(data, case, coverpoint, region, beyond),
            _AMODE_ALL_CROSS[amode],
        )
    )
    chunk.section_header = comment_banner(
        _AMODE_ALL_CROSS[amode],
        f"lw at, 4 below and just beyond a locked no-permission {amode.upper()} region, for every entry.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["off" if amode == "na4" else "napot_pad"]))
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_tor_all: A=TOR works in every region
# ---------------------------------------------------------------------------


def _make_tor_all_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_cfg_tor_all")
    body = [
        *zero_pmp_regs(),
        "",
        *(
            f"#define PMPREGION{i}_XWR_{'111' if i == 0 else ('001' if i % 2 else '000')} "
            f"{cfg_byte('1111' if i == 0 else ('1001' if i % 2 else '1000'), 'tor', cfg_shift(i))}"
            for i in range(15)
        ),
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "// pmpaddr_i = TEST_FOR_EXECUTION_i, so TOR region i+1 is [TEST_FOR_EXECUTION_i, TEST_FOR_EXECUTION_i+1)",
    ]
    for entry in range(15):
        body.extend([f"LA(x5, TEST_FOR_EXECUTION_{entry})", "srl x5, x5, PMP_SHIFT", f"csrw pmpaddr{entry}, x5"])
    body.extend(
        [
            "",
            "// PMP configuration 1: every region L = 1, A -> TOR, XWR = 00(i%2); lw at the start of each region",
        ]
    )
    cfg_values = [
        f"PMPREGION{entry}_XWR_{'111' if entry == 0 else ('001' if entry % 2 else '000')}" for entry in range(15)
    ]
    body.extend(
        [
            "#if __riscv_xlen == 64",
            *_packed_pmpcfg_writes(cfg_values, 64),
            "#else",
            *_packed_pmpcfg_writes(cfg_values, 32),
            "#endif",
        ]
    )
    body.append("RVTEST_SFENCE_VMA_IF_SUPPORTED")
    # Region 0 is [0, TEST_FOR_EXECUTION_0); probe its last word.
    body.extend(
        [
            "",
            "LA(a5, TEST_FOR_EXECUTION_0)",
            "addi a5, a5, -4",
            test_data.add_testcase("entry0_1_lw", "cp_cfg_A_tor_all0", "PMP_Sm_cg"),
            "lw a4, 0(a5)",
            write_sigupd(14, test_data),
        ]
    )
    # Region n is [TEST_FOR_EXECUTION_{n-1}, TEST_FOR_EXECUTION_n). The last probe, at
    # TEST_FOR_EXECUTION_14, lies just above region 14 and checks that TOR's top bound is exclusive.
    for n in range(1, 16):
        body.extend(
            [
                "RVTEST_SFENCE_VMA_IF_SUPPORTED",
                "",
                f"LA(a5, TEST_FOR_EXECUTION_{n - 1})",
                # cp_cfg_A_tor_all14 covers the highest region; entry 15 probes just above it.
                test_data.add_testcase(f"entry{n}_1_lw", f"cp_cfg_A_tor_all{min(n, 14)}", "PMP_Sm_cg"),
                "lw a4, 0(a5)",
                write_sigupd(14, test_data),
            ]
        )
    data = [
        ".p2align 12",
        ".p2align (UDB_PMP_GRANULARITY)",
        "TEST_FOR_EXECUTION_X:",
        f".rept {TOR_REGION_WORDS}",
        "jr ra",
        ".endr",
    ]
    for i in range(15):
        data.extend([f"TEST_FOR_EXECUTION_{i}:", f".rept ({i + 1} * (PMP_TOR_REGION_BYTES / 4))", "nop", ".endr"])
    data.extend(RETURN_TRAMPOLINE)
    chunk.section_header = comment_banner(
        "cp_cfg_A_tor_all0 to cp_cfg_A_tor_all14",
        "Fifteen locked TOR regions of increasing size with XWR = 00(i%2); lw in region 0 and at the start of each other.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(data))
    return test_data.end_test_chunk()


# ---------------------------------------------------------------------------
# cfg_tor_check: a TOR region with pmpaddr0 >= pmpaddr1 never matches
# ---------------------------------------------------------------------------

_TOR_CHECK_CASES = (
    ("pmpaddr0 = pmpaddr1", ["csrw pmpaddr0, x5"]),
    (
        "pmpaddr0 = pmpaddr1 + g",
        ["LI(x6, PMP_TOR_REGION_BYTES >> PMP_SHIFT)", "add x6, x5, x6", "csrw pmpaddr0, x6"],
    ),
    ("pmpaddr0 = all ones", ["LI(x6, -1)", "csrw pmpaddr0, x6"]),
)


def _make_tor_check_chunk(test_data: TestData, part: int) -> TestChunk:
    chunk = test_data.begin_test_chunk(f"Sm_cfg_tor_check-{part:02d}")
    case, addr0 = _TOR_CHECK_CASES[part - 1]
    body = [
        *zero_pmp_regs(),
        "",
        f"#define PMPREGION_UPPER_BOUND {cfg_byte('1000', 'tor', 'PMP1_CFG_SHIFT')}",
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "LA(x5, TEST_FOR_EXECUTION)",
        "srl x5, x5, PMP_SHIFT",
        "csrw pmpaddr1, x5",
        *addr0,
        "",
        f"// PMP configuration 1: pmpcfg1 = L, TOR, no permissions; {case}",
        *set_pmpcfg(0, "PMPREGION_UPPER_BOUND"),
        "RVTEST_SFENCE_VMA_IF_SUPPORTED",
        *gen_rwx_na4(
            test_data,
            f"non_overlap{part}",
            cross_by_access(
                execute=f"cp_cfg_A_tor_nonoverlap{part}_x",
                load=f"cp_cfg_A_tor_nonoverlap{part}_r",
                store=f"cp_cfg_A_tor_nonoverlap{part}_w",
            ),
        ),
    ]
    chunk.section_header = comment_banner(
        f"cp_cfg_A_tor_nonoverlap{part}_x, cp_cfg_A_tor_nonoverlap{part}_r and cp_cfg_A_tor_nonoverlap{part}_w",
        f"{{jalr, sw, lw}} around a locked TOR entry 1 with no permissions while {case}; no match, so all succeed.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["off"]))
    return test_data.end_test_chunk()


#####################################################################
# pmpsm_grain / pmpsm_grain_check: pmpaddr readback versus the grain
#####################################################################


def _make_grain_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_grain")
    chunk.section_header = comment_banner(
        "cp_grain_NAPOT_to_OFF, cp_grain_NAPOT_to_NAPOT, cp_grain_NAPOT_to_TOR, "
        "cp_grain_OFF_to_OFF, cp_grain_OFF_to_NAPOT and cp_grain_OFF_to_TOR",
        "Write zeros, ones and a checkerboard to pmpaddr0 with A = NAPOT and OFF; read back with A = OFF, NAPOT and TOR.",
    )
    chunk.code.extend(
        [
            *zero_pmp_regs(),
            "",
            *(
                f"#define PMPREGION_{mode} {cfg_byte('0111', mode.lower(), 'PMP0_CFG_SHIFT')}"
                for mode in ("OFF", "NAPOT", "TOR")
            ),
            "#define PMP_GRAIN_MASK ((1 << (UDB_PMP_GRANULARITY - 2)) - 1)",
            "#if __riscv_xlen == 64",
            "#define CHECKERBOARD 0xAAAAAAAAAAAAAAAA",
            "#else",
            "#define CHECKERBOARD 0xAAAAAAAA",
            "#endif",
            "",
            "RVTEST_PMP_SET_BACKGROUND x4",
            "",
            "LI(t3, PMP_GRAIN_MASK)",
            "",
        ]
    )
    for pattern, value in (("zeros", "0"), ("ones", "-1"), ("checkerboard", "CHECKERBOARD")):
        for write_mode in ("NAPOT", "OFF"):
            for read_mode in ("OFF", "NAPOT", "TOR"):
                block = [
                    "",
                    test_data.add_testcase(
                        f"{pattern}_write_{write_mode}_read_{read_mode}",
                        f"cp_grain_{write_mode}_to_{read_mode}",
                        "PMP_Sm_cg",
                    ),
                    f"// Write {pattern} to pmpaddr0 with A = {write_mode}, read back with A = {read_mode}",
                    f"LI(x6, PMPREGION_{write_mode})",
                    "csrw pmpcfg0, x6",
                    f"LI(x6, {value})",
                    "csrw pmpaddr0, x6",
                    f"LI(x6, PMPREGION_{read_mode})",
                    "csrw pmpcfg0, x6",
                    "csrr x7, pmpaddr0",
                    "and x7, x7, t3",
                    write_sigupd(7, test_data),
                ]
                modes = sorted({write_mode, read_mode} - {"OFF"})
                if modes:
                    guard = " && ".join(f"defined(UDB_PMP_{mode}_SUPPORTED)" for mode in modes)
                    block = [f"#if {guard}", *block, "#endif"]
                chunk.code.extend(block)
    return test_data.end_test_chunk()


def _make_grain_check_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_grain_check")
    chunk.section_header = comment_banner(
        "cp_grain_check_write and cp_grain_check_read",
        "Write all ones to pmpaddr0 with pmpcfg0 = 0 and read it back; the lowest set bit gives the grain.",
    )
    chunk.code.extend(
        [
            *zero_pmp_regs(),
            "",
            "#define PMP_GRAIN_CHECK_MASK ((1 << (UDB_PMP_GRANULARITY - 1)) - 1)",
            "",
            "RVTEST_PMP_SET_BACKGROUND x4",
            "",
            test_data.add_testcase("readback", "cp_grain_check_read", "PMP_Sm_cg"),
            "// Write 0 to pmpcfg0 and all ones to pmpaddr0, then read back pmpaddr0",
            "csrw pmpcfg0, x0",
            "LI(x6, -1)",
            "csrw pmpaddr0, x6",
            "LI(t3, PMP_GRAIN_CHECK_MASK)",
            "csrr x7, pmpaddr0",
            "and x7, x7, t3",
            write_sigupd(7, test_data),
        ]
    )
    return test_data.end_test_chunk()


#####################################################################
# pmpsm_pmpaddr_upper: the architecturally zero high pmpaddr bits
#####################################################################


def _make_pmpaddr_upper_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_pmpaddr_upper")
    chunk.section_header = comment_banner(
        "cp_pmpaddr_upper_zero", "Write ones to pmpaddr CSRs and check bits 63:54 read back as zero."
    )
    chunk.code.extend(
        [
            test_data.add_testcase("all_ones", "cp_pmpaddr_upper_zero", "PMP_Sm_cg"),
            "// Write ones to every pmpaddr CSR and check bits 63:54 read back as zero",
            "LI(t0, -1)",
            "LI(t1, 0xFFC0000000000000)",
            ".set pmpaddri, CSR_PMPADDR0",
            ".rept UDB_NUM_PMP_ENTRIES",
            "1:  csrw pmpaddri, t0",
            "csrr t2, pmpaddri",
            "and t2, t2, t1",
            f"RVTEST_SIGUPD(x2, x5, x4, x7, 1b, {test_data.current_testcase_label}_str)",
            ".set pmpaddri, pmpaddri+1",
            ".endr",
        ]
    )
    chunk.sigupd_count += 64
    return test_data.end_test_chunk()


#####################################################################
# pmpsm_{na4,napot,tor}_legal_lxwr: every legal locked LXWR against
# one region in each address mode
#####################################################################


def _make_legal_chunk(test_data: TestData, amode: str, part: int | None = None) -> TestChunk:
    generator = {"na4": gen_rwx_na4, "napot": gen_rwx_napot, "tor": gen_rwx_legal}[amode]
    if part is None:
        cases, first, name = LOCKED_LXWR_CASES, 1, f"{amode}_legal_lxwr"
    else:
        cases = LOCKED_LXWR_CASES[3 * (part - 1) : 3 * part]
        if amode == "tor":
            cases = list(zip([lxwr for lxwr, _ in cases], TOR_ENTRIES, strict=True))
        first, name = 3 * (part - 1) + 1, f"{amode}_legal_lxwr-{part:02d}"
    chunk = test_data.begin_test_chunk(f"Sm_{name}")
    chunk.section_header = comment_banner(
        f"cp_cfg_A_{amode}_x, cp_cfg_A_{amode}_r and cp_cfg_A_{amode}_w",
        f"{{jalr, sw, lw}} in M mode at and around a locked {amode.upper()} region, each legal XWR.",
    )
    crosses = cross_by_access(
        execute=f"cp_cfg_A_{amode}_x",
        load="cp_cfg_R",
        store="cp_cfg_W",
        lw=f"cp_cfg_A_{amode}_r",
        sw=f"cp_cfg_A_{amode}_w",
    )
    chunk.code.extend(lxwr_walk_body(test_data, cases, amode, generator, crosses, first=first))
    chunk.raw_data.extend(tuple(REGION_BLOBS[amode]))
    return test_data.end_test_chunk()


#####################################################################
# pmpsm_priority / pmpsm_priority_off: overlapping regions
#####################################################################

#: LXWR code of each of the seven nested NAPOT regions, smallest (highest priority) first.
_PRIORITY_CODES = ("1000", "1101", "1011", "1100", "1001", "1111", "1000")


def _make_priority_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_priority")
    body = [
        *zero_pmp_regs(),
        "",
        *(
            f"#define PMPREGION{e}_LXWR_{lxwr} {cfg_byte(lxwr, 'napot', cfg_shift(e))}"
            for e, lxwr in enumerate(_PRIORITY_CODES)
        ),
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "// Seven overlapping NAPOT regions based at TEST_FOR_EXECUTION, of sizes",
        "// PMP_NAPOT_REGION_BYTES times 1, 2, 4, ..., 64: pmpaddr_i = (base >> 2) | (2^i * bytes/8 - 1)",
        "LA(x5, TEST_FOR_EXECUTION)",
        "srl x5, x5, PMP_SHIFT",
        ".set i, 0",
        ".set pmpaddri, CSR_PMPADDR0",
        ".rept 7",
        "LI(x6, (1 << i) * (PMP_NAPOT_REGION_BYTES / 8) - 1)",
        "or x6, x5, x6",
        "csrw pmpaddri, x6",
        ".set i, i+1",
        ".set pmpaddri, pmpaddri+1",
        ".endr",
    ]
    cfg_values = [f"PMPREGION{entry}_LXWR_{lxwr}" for entry, lxwr in enumerate(_PRIORITY_CODES)]
    body.extend(
        [
            "#if __riscv_xlen == 64",
            *_packed_pmpcfg_writes(cfg_values, 64),
            "#else",
            *_packed_pmpcfg_writes(cfg_values, 32),
            "#endif",
        ]
    )
    body.extend(["RVTEST_SFENCE_VMA_IF_SUPPORTED"])
    for n, lxwr in enumerate(_PRIORITY_CODES, start=1):
        size = 1 << (n - 1)
        body.extend(
            [
                "",
                f"// PMP configuration {n}: access the last word of region {n - 1} (size {size}x), permissions {lxwr}",
                "RVTEST_SFENCE_VMA_IF_SUPPORTED",
                *gen_rwx(
                    test_data,
                    f"region{n - 1}_lxwr{lxwr}",
                    cross_by_access(execute="cp_priority_jalr", load="cp_priority_lw", store="cp_priority_sw"),
                    f"(TEST_FOR_EXECUTION + {size} * PMP_NAPOT_REGION_BYTES - 4)",
                ),
            ]
        )
    data = [
        ".p2align 12",
        "TEST_FOR_EXECUTION_0:",
        "jr ra",
        ".balign (64 * PMP_NAPOT_REGION_BYTES)",
        "TEST_FOR_EXECUTION:",
        ".rept (16 * PMP_NAPOT_REGION_BYTES)",
        "nop",
        ".endr",
        *RETURN_TRAMPOLINE,
    ]
    chunk.section_header = comment_banner(
        "cp_priority_jalr, cp_priority_lw and cp_priority_sw",
        "{jalr, sw, lw} at the last word of each of seven nested NAPOT regions cycling the six legal XWR; the smallest matching region decides.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(data))
    return test_data.end_test_chunk()


def _make_priority_off_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_priority_off")
    codes = (("1000", "off"), ("1101", "napot"), ("1000", "off"), ("1111", "napot"))
    body = [
        *zero_pmp_regs(),
        "",
        *(
            f"#define PMPREGION{e}_LXWR_{lxwr} {cfg_byte(lxwr, amode, cfg_shift(e))}"
            for e, (lxwr, amode) in enumerate(codes)
        ),
        "#define REGIONSTART TEST_FOR_EXECUTION",
        *napot_mask_defines(),
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "// pmpaddr0 and pmpaddr2: OFF regions; pmpaddr1 and pmpaddr3: NAPOT regions at REGIONSTART",
        *set_pmpaddr("na4", 0),
        "csrw pmpaddr2, x5",
        *set_pmpaddr("napot", 1),
        "csrw pmpaddr3, x5",
        "",
        "// PMP configuration 1: an OFF region does not match, and the first matching region takes priority",
        *set_pmpcfg(0, "|".join(f"PMPREGION{e}_LXWR_{lxwr}" for e, (lxwr, _) in enumerate(codes))),
        "RVTEST_SFENCE_VMA_IF_SUPPORTED",
        *gen_rwx(
            test_data,
            "entry1",
            cross_by_access(execute="cp_priority_off_jalr", load="cp_priority_off_lw", store="cp_priority_off_sw"),
        ),
    ]
    chunk.section_header = comment_banner(
        "cp_priority_off_jalr, cp_priority_off_lw and cp_priority_off_sw",
        "{jalr, sw, lw} at a region covered by entries 0..3 = OFF, NAPOT XR, OFF, NAPOT XWR; entry 1 decides.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["napot_pad"]))
    return test_data.end_test_chunk()


#####################################################################
# pmpsm_all_entries_check: every PMP entry enforces load/store access
#####################################################################


#: cp_pmp64_{read,write} sample only lw and sw; the jalr probes of the XR region belong to cp_cfg_X.
_ALL_ENTRIES_CROSSES = cross_by_access(execute="cp_cfg_X", load="cp_pmp64_read", store="cp_pmp64_write")


def _make_all_entries_chunk(test_data: TestData) -> TestChunk:
    chunk = test_data.begin_test_chunk("Sm_all_entries_check")

    def _all_entries_cfg(entry: int) -> str:
        return f"(PMP_REGION_CFG << {cfg_shift(entry)})"

    body = [
        *zero_pmp_regs(),
        "",
        f"#define PMP_REGION_CFG {cfg_byte('1101', 'napot', '0')}",
        "#define REGIONSTART TEST_FOR_EXECUTION",
        *napot_mask_defines(),
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "// Every entry below the background entry, lowest priority first.",
        "#if UDB_NUM_PMP_ENTRIES == 64",
        *entry_walk(
            test_data,
            range(62, -1, -1),
            "napot",
            _all_entries_cfg,
            gen_rwx,
            _ALL_ENTRIES_CROSSES,
            case_prefix="pmp64_entry",
        ),
        "#else",
        *entry_walk(
            test_data,
            range(14, -1, -1),
            "napot",
            _all_entries_cfg,
            gen_rwx,
            _ALL_ENTRIES_CROSSES,
            case_prefix="pmp16_entry",
        ),
        "#endif",
    ]
    chunk.section_header = comment_banner(
        "cp_pmp64_read, cp_pmp64_write and cp_cfg_X",
        "{jalr, sw, lw} at a locked NAPOT XR region, for every entry below the background entry (16 or 64 entries).",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["napot_pad"]))
    return test_data.end_test_chunk()


#####################################################################
# TOR twins of the priority and all-entries checks
#####################################################################

#: LXWR of the three nested TOR regions on entries 1, 3 and 5, smallest (highest priority) first.
_PRIORITY_TOR_CODES = ("1000", "1101", "1011")


def _make_priority_tor_chunk(test_data: TestData) -> TestChunk:
    """Three nested TOR regions with a common base on entries 1, 3 and 5; entry 2i+1 covers
    PMP_NAPOT_REGION_BYTES * 2^i bytes. The last word of region i lies in regions i..2 only."""
    chunk = test_data.begin_test_chunk("Sm_priority_tor")
    entries = (1, 3, 5)
    body = [
        *zero_pmp_regs(),
        "",
        *(
            f"#define PMPREGION{e}_LXWR_{lxwr} {cfg_byte(lxwr, 'tor', cfg_shift(e))}"
            for e, lxwr in zip(entries, _PRIORITY_TOR_CODES, strict=True)
        ),
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "// Three nested TOR regions based at TEST_FOR_EXECUTION, of PMP_NAPOT_REGION_BYTES times 1, 2 and 4",
    ]
    for index, entry in enumerate(entries):
        body.extend(
            set_pmpaddr("tor", entry, "TEST_FOR_EXECUTION", tor_bytes=f"({1 << index} * PMP_NAPOT_REGION_BYTES)")
        )
    codes = dict(zip(entries, _PRIORITY_TOR_CODES, strict=True))
    cfg_values = [f"PMPREGION{e}_LXWR_{codes[e]}" if e in codes else "0" for e in range(max(entries) + 1)]
    body.extend(
        [
            "#if __riscv_xlen == 64",
            *_packed_pmpcfg_writes(cfg_values, 64),
            "#else",
            *_packed_pmpcfg_writes(cfg_values, 32),
            "#endif",
            "RVTEST_SFENCE_VMA_IF_SUPPORTED",
        ]
    )
    for index, (entry, lxwr) in enumerate(zip(entries, _PRIORITY_TOR_CODES, strict=True)):
        size = 1 << index
        body.extend(
            [
                "",
                f"// PMP configuration {index + 1}: access the last word of region {index} (entry {entry}, size {size}x), permissions {lxwr}",
                *gen_rwx(
                    test_data,
                    f"region{index}_lxwr{lxwr}",
                    cross_by_access(
                        execute="cp_priority_tor_jalr", load="cp_priority_tor_lw", store="cp_priority_tor_sw"
                    ),
                    f"(TEST_FOR_EXECUTION + {size} * PMP_NAPOT_REGION_BYTES - 4)",
                ),
            ]
        )
    data = [
        ".p2align 12",
        "TEST_FOR_EXECUTION_0:",
        "jr ra",
        ".balign (64 * PMP_NAPOT_REGION_BYTES)",
        "TEST_FOR_EXECUTION:",
        ".rept (16 * PMP_NAPOT_REGION_BYTES)",
        "nop",
        ".endr",
        *RETURN_TRAMPOLINE,
    ]
    chunk.section_header = comment_banner(
        "cp_priority_tor_jalr, cp_priority_tor_lw and cp_priority_tor_sw",
        "{jalr, sw, lw} at the last word of each of three nested TOR regions on entries 1, 3 and 5; "
        "the lowest-numbered matching entry decides.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(data))
    return test_data.end_test_chunk()


def _make_priority_off_tor_chunk(test_data: TestData) -> TestChunk:
    """Entries 0..3 = OFF, TOR XR, OFF, TOR XWR over one region: each OFF entry holds the bottom
    of the TOR entry above it and never matches, and entry 1 decides."""
    chunk = test_data.begin_test_chunk("Sm_priority_off_tor")
    codes = (("1000", "off"), ("1101", "tor"), ("1000", "off"), ("1111", "tor"))
    body = [
        *zero_pmp_regs(),
        "",
        *(
            f"#define PMPREGION{e}_LXWR_{lxwr} {cfg_byte(lxwr, amode, cfg_shift(e))}"
            for e, (lxwr, amode) in enumerate(codes)
        ),
        "#define REGIONSTART TEST_FOR_EXECUTION",
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "// pmpaddr0 and pmpaddr2: OFF entries at REGIONSTART; entries 1 and 3: TOR regions above them",
        *set_pmpaddr("tor", 1, tor_bytes=TOR_TWIN_BYTES),
        *set_pmpaddr("tor", 3, tor_bytes=TOR_TWIN_BYTES),
        "",
        "// PMP configuration 1: an OFF region does not match, and the first matching region takes priority",
        *set_pmpcfg(0, "|".join(f"PMPREGION{e}_LXWR_{lxwr}" for e, (lxwr, _) in enumerate(codes))),
        "RVTEST_SFENCE_VMA_IF_SUPPORTED",
        *gen_rwx(
            test_data,
            "entry1",
            cross_by_access(
                execute="cp_priority_off_tor_jalr", load="cp_priority_off_tor_lw", store="cp_priority_off_tor_sw"
            ),
        ),
    ]
    chunk.section_header = comment_banner(
        "cp_priority_off_tor_jalr, cp_priority_off_tor_lw and cp_priority_off_tor_sw",
        "{jalr, sw, lw} at a region covered by entries 0..3 = OFF, TOR XR, OFF, TOR XWR; entry 1 decides.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["napot_pad"]))
    return test_data.end_test_chunk()


def _make_all_entries_tor_chunk(test_data: TestData) -> TestChunk:
    """TOR twin of all_entries_check: a locked TOR XR region on every odd entry below the background
    entry, each bounded below by the preceding pmpaddr."""
    chunk = test_data.begin_test_chunk("Sm_all_entries_check_tor")

    def _all_entries_cfg(entry: int) -> str:
        return f"(PMP_REGION_CFG << {cfg_shift(entry)})"

    crosses = cross_by_access(
        execute="cp_all_entries_tor_jalr", load="cp_all_entries_tor_lw", store="cp_all_entries_tor_sw"
    )
    body = [
        *zero_pmp_regs(),
        "",
        f"#define PMP_REGION_CFG {cfg_byte('1101', 'tor', '0')}",
        "#define REGIONSTART TEST_FOR_EXECUTION",
        "",
        "RVTEST_PMP_SET_BACKGROUND x4",
        "",
        "// Every odd entry below the background entry, lowest priority first.",
        "#if UDB_NUM_PMP_ENTRIES == 64",
        *entry_walk(
            test_data,
            range(61, 0, -2),
            "tor",
            _all_entries_cfg,
            gen_rwx,
            crosses,
            case_prefix="pmp64_entry",
            tor_bytes=TOR_TWIN_BYTES,
        ),
        "#else",
        *entry_walk(
            test_data,
            _TOR_ODD_ENTRIES,
            "tor",
            _all_entries_cfg,
            gen_rwx,
            crosses,
            case_prefix="pmp16_entry",
            tor_bytes=TOR_TWIN_BYTES,
        ),
        "#endif",
    ]
    chunk.section_header = comment_banner(
        "cp_all_entries_tor_jalr, cp_all_entries_tor_lw and cp_all_entries_tor_sw",
        "{jalr, sw, lw} at a locked TOR XR region, for every odd entry below the background entry.",
    )
    chunk.code.extend(body)
    chunk.raw_data.extend(tuple(REGION_BLOBS["napot_pad"]))
    return test_data.end_test_chunk()


#####################################################################


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["NUM_PMP_ENTRIES: '>0'"],
)
def make_pmpsm_base(test_data: TestData) -> list[TestChunk]:
    return [
        _make_zero_walk_chunk(test_data),
        *(_make_pmpcfg_walk_chunk(test_data, byte + 2, byte) for byte in range(4)),
        _make_a_all_chunk(test_data, "cfg_A_all", ("NAPOT", "OFF")),
        _make_a_off_all_chunk(test_data),
        _make_l_modify_chunk(test_data, "off"),
        _make_grain_chunk(test_data),
        _make_grain_check_chunk(test_data),
        _make_pmpcfg_xwr_chunk(test_data),
    ]


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["MXLEN: 64", "NUM_PMP_ENTRIES: '>0'"],
)
def make_pmpsm_rv64(test_data: TestData) -> list[TestChunk]:
    return [
        *(_make_pmpcfg_walk_chunk(test_data, byte + 2, byte) for byte in range(4, 8)),
        _make_pmpaddr_upper_chunk(test_data),
    ]


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_NA4_SUPPORTED: true"],
)
def make_pmpsm_na4(test_data: TestData) -> list[TestChunk]:
    return [
        _make_a_all_chunk(test_data, "cfg_A_all_na4", ("NA4",)),
        _make_amode_all_chunk(test_data, "na4"),
        _make_legal_chunk(test_data, "na4"),
    ]


# NA4 is not selectable when G >= 1, so PMP_NA4_SUPPORTED is false there too.
@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_NA4_SUPPORTED: false"],
)
def make_pmpsm_no_na4(test_data: TestData) -> list[TestChunk]:
    return [_make_a_unsupported_chunk(test_data, "NA4", 0x10)]


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_TOR_SUPPORTED: false"],
)
def make_pmpsm_no_tor(test_data: TestData) -> list[TestChunk]:
    return [_make_a_unsupported_chunk(test_data, "TOR", 0x08)]


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_NAPOT_SUPPORTED: false"],
)
def make_pmpsm_no_napot(test_data: TestData) -> list[TestChunk]:
    return [_make_a_unsupported_chunk(test_data, "NAPOT", 0x18)]


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_NAPOT_SUPPORTED: true"],
)
def make_pmpsm_napot(test_data: TestData) -> list[TestChunk]:
    return [
        _make_l_access_all_chunk(test_data),
        *(_make_xwr_all_chunk(test_data, part) for part in range(1, 5)),
        _make_l_modify_chunk(test_data, "napot"),
        _make_amode_all_chunk(test_data, "napot"),
        *(_make_legal_chunk(test_data, "napot", part) for part in (1, 2)),
        _make_priority_chunk(test_data),
        _make_priority_off_chunk(test_data),
        _make_all_entries_chunk(test_data),
    ]


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_TOR_SUPPORTED: true"],
)
def make_pmpsm_tor(test_data: TestData) -> list[TestChunk]:
    return [
        _make_a_all_chunk(test_data, "cfg_A_all_tor", ("TOR",)),
        _make_a_tor_bot_chunk(test_data),
        _make_a_tor_zero_chunk(test_data),
        _make_l_modify_chunk(test_data, "tor"),
        _make_tor_all_chunk(test_data),
        *(_make_tor_check_chunk(test_data, part) for part in (1, 2, 3)),
        *(_make_legal_chunk(test_data, "tor", part) for part in (1, 2)),
        _make_l_access_all_chunk(test_data, "tor"),
        *(_make_xwr_all_tor_chunk(test_data, part) for part in range(1, 7)),
        _make_priority_tor_chunk(test_data),
        _make_priority_off_tor_chunk(test_data),
        _make_all_entries_tor_chunk(test_data),
    ]


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["MXLEN: 64", "NUM_PMP_ENTRIES: '>0'", "PMP_NA4_SUPPORTED: true"],
)
def make_pmpsm_na4_boundary(test_data: TestData) -> list[TestChunk]:
    return [_make_partial_chunk(test_data, "na4", part) for part in (1, 2)]


# A 4-byte TOR region needs a 4-byte grain.
@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Sm"],
    params=["MXLEN: 64", "NUM_PMP_ENTRIES: '>0'", "PMP_TOR_SUPPORTED: true", "PMP_GRANULARITY: 2"],
)
def make_pmpsm_tor_boundary(test_data: TestData) -> list[TestChunk]:
    return [_make_partial_chunk(test_data, "tor", part) for part in (1, 2)]
