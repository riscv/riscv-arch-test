##################################
# priv/extensions/SvukteH.py
#
# SvukteH test generator: hypervisor Svukte behavior.
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""SvukteH - Tests Svukte qualification of explicit guest accesses and VU-mode accesses."""

from __future__ import annotations

from dataclasses import dataclass

from testgen.asm.helpers import comment_banner
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.sv.generate import identity_map_image, set_atp
from testgen.priv.extensions.sv.page_tables import SV39X4, SV48X4, SV57X4, VS_SV39, VS_SV48, VS_SV57, PteFlags
from testgen.priv.extensions.sv.page_tables import SvMode as TranslationMode
from testgen.priv.extensions.SvukteCommon import (
    PTE_SUPERVISOR_RWX,
    PTE_USER_RWX,
    PTE_USER_RX,
    SENTINEL,
    SV_MODES,
    SvMode,
    SvukteRegs,
    access_test,
    allocate_regs,
    bump_store_value,
    data_payload,
    deferred_sigupds,
    disable_translation,
    init_store_value,
    mode_guarded,
    release_regs,
    set_csr_bits,
    set_ukte,
    target_va,
    vs_stage_pte,
)
from testgen.priv.registry import add_priv_test_generator

covergroup = "Svukte_H_cg"

# hlv/hlvx/hsv, in the order every explicit-guest-access case emits them. hlvx is a read
# that checks execute permission rather than read permission, so it faults as a load.
_GUEST_ACCESS_KINDS = ("hsv", "hlv", "hlvx")

# Ordinary accesses, for the VU-mode cases.
_ORDINARY_KINDS = ("store", "load", "exec")

_QUALIFIED_HS = (
    "cp_svukte_qualified_hs_write_fault",
    "cp_svukte_qualified_hs_read_fault",
    "cp_svukte_qualified_hs_read_fault",
)
_QUALIFIED_HUKTE = (
    "cp_svukte_qualified_hukte_write_fault",
    "cp_svukte_qualified_hukte_read_fault",
    "cp_svukte_qualified_hukte_read_fault",
)
_QUALIFIED_VU = (
    "cp_svukte_qualified_vu_write_fault",
    "cp_svukte_qualified_vu_read_fault",
    "cp_svukte_qualified_vu_exec_fault",
)


def _same(name: str) -> tuple[str, str, str]:
    """A coverpoint triple where every access kind contributes to one rw_acc cross."""
    return (name, name, name)


def _data_and_instr(name: str) -> tuple[str, str, str]:
    """A coverpoint triple whose execute access contributes to the instruction-side cross."""
    return (name, name, f"{name}_i")


@dataclass(frozen=True)
class _GuestCase:
    """An hlv/hlvx/hsv case: which CSR fields to set, which address, which coverpoints.

    Attributes:
        bin_name: Distinguishing part of the testcase names.
        ukte: Value for senvcfg.UKTE.
        hukte: Value for hstatus.HUKTE.
        eff_vs: Set hstatus.SPVP, making the effective privilege VS instead of VU.
        umode: Execute the instructions in U-mode (with hstatus.HU set) rather than HS-mode.
        va_attr: Which SvMode address to target.
        coverpoints: One coverpoint per entry of _GUEST_ACCESS_KINDS.
    """

    bin_name: str
    ukte: bool
    hukte: bool
    eff_vs: bool
    umode: bool
    va_attr: str
    coverpoints: tuple[str, str, str]


# Group A: HS-mode, hstatus.SPVP=0, so the effective privilege is VU and senvcfg.UKTE
# governs. Group B: hstatus.SPVP=1, so the effective privilege is VS and nothing
# qualifies the access; it targets the supervisor-half page mapped without PTE_U so it
# succeeds without depending on vsstatus.SUM.
_HS_CASES = (
    _GuestCase(
        "hs_ukte_clear_high", False, False, False, False, "va_data", _same("cp_not_svukte_qualified_hs_disabled")
    ),
    _GuestCase("hs_ukte_set_high", True, False, False, False, "va_data", _QUALIFIED_HS),
    _GuestCase("hs_ukte_set_low", True, False, False, False, "va_data_lower", _same("cp_not_svukte_qualified_hs_addr")),
    _GuestCase("hs_eff_vs_high", True, False, True, False, "va_data_super", _same("cp_not_svukte_qualified_hs_eff_vs")),
)

# Group C: U-mode with hstatus.HU set. hstatus.HUKTE replaces senvcfg.UKTE, so each case
# sets the two to opposite values.
_UMODE_CASES = (
    _GuestCase("u_hukte_clear_high", True, False, False, True, "va_data", _same("cp_not_svukte_qualified_hukte_clear")),
    _GuestCase("u_hukte_set_high", False, True, False, True, "va_data", _QUALIFIED_HUKTE),
    _GuestCase(
        "u_hukte_set_low", False, True, False, True, "va_data_lower", _same("cp_not_svukte_qualified_hukte_addr")
    ),
)


@dataclass(frozen=True)
class _VuCase:
    """A VU-mode ordinary-access case."""

    bin_name: str
    ukte: bool
    va_attr: str
    coverpoints: tuple[str, str, str]


# Group D: ordinary loads, stores and jumps executed in VU-mode.
_VU_CASES = (
    _VuCase("vu_ukte_clear_high", False, "va_data", _data_and_instr("cp_not_svukte_qualified_vu_disabled")),
    _VuCase("vu_ukte_set_high", True, "va_data", _QUALIFIED_VU),
    _VuCase("vu_ukte_set_low", True, "va_data_lower", _data_and_instr("cp_not_svukte_qualified_vu_addr")),
)


def _enable_hypervisor_translation(mode: SvMode, regs: SvukteRegs) -> list[str]:
    """Put the hart in the configuration every case below shares.

    S-stage and G-stage translation are Bare and only the VS stage is active.
    """
    vs = {"sv39": VS_SV39, "sv48": VS_SV48, "sv57": VS_SV57}[mode.name]
    # Access results and the target VA are initialized by each case, so setup may clobber them.
    reg, tmp = regs.load_dst, regs.exec_dst
    pte_regs = (reg, tmp, regs.scratch)
    return [
        f"# ---- {mode.name}: hypervisor Svukte behavior ----",
        "# S-stage Bare: the HS-mode and U-mode code below runs untranslated, so only the",
        "# VS-stage mappings matter and no S-stage page tables are needed.",
        "csrw satp, zero",
        "sfence.vma",
        "# G-stage Bare, so guest physical addresses are physical addresses.",
        "csrw hgatp, zero",
        "hfence.gvma",
        "# VS-stage mappings. Superpages only, so rvtest_Vroot_pg_tbl holds every leaf PTE.",
        *vs_stage_pte(vs, "rvtest_code_begin", PTE_USER_RX, mode.va_code, regs=pte_regs, fence=False),
        *vs_stage_pte(vs, "rvtest_data_1", PTE_USER_RWX, mode.va_data, regs=pte_regs, fence=False),
        *vs_stage_pte(vs, "rvtest_data_1", PTE_SUPERVISOR_RWX, mode.va_data_super, regs=pte_regs, fence=False),
        *vs_stage_pte(vs, "rvtest_data_1", PTE_USER_RWX, mode.va_data_lower, regs=pte_regs, fence=False),
        "hfence.vvma",
        "RVTEST_FENCEI",
        "# Register the guest code alias for T-SBI mode switches.",
        f"LI(x{reg}, {hex(mode.superpage_base(mode.va_code))})",
        f"LA(x{tmp}, rvtest_code_begin)",
        f"slli x{tmp}, x{tmp}, {64 - mode.va_shift}",
        f"srli x{tmp}, x{tmp}, {64 - mode.va_shift}",
        f"or x{reg}, x{reg}, x{tmp}",
        f"LA(x{tmp}, Vtramptbl_sv)",
        f"SREG x{reg}, code_bgn_off(x{tmp})",
        *set_atp(vs, reg, tmp),
        "hfence.vvma",
    ]


def _disable_hypervisor_translation(regs: SvukteRegs) -> list[str]:
    """Return every translation stage to Bare before the next mode's block."""
    return [
        "csrw vsatp, zero",
        "csrw hgatp, zero",
        "hfence.gvma",
        "hfence.vvma",
        f"LA(x{regs.va}, rvtest_code_begin)",
        f"LA(x{regs.scratch}, Vtramptbl_sv)",
        f"SREG x{regs.va}, code_bgn_off(x{regs.scratch})",
        *disable_translation(),
    ]


def _guest_case(test_data: TestData, mode: SvMode, regs: SvukteRegs, case: _GuestCase) -> list[str]:
    """Emit one hlv/hlvx/hsv case, run either in HS-mode or in U-mode."""
    where = "U-mode" if case.umode else "HS-mode"
    effective = "VS" if case.eff_vs else "VU"
    lines = [
        "",
        (
            f"# {case.bin_name}: {where}, effective privilege {effective}, "
            f"senvcfg.UKTE {'set' if case.ukte else 'clear'}, hstatus.HUKTE {'set' if case.hukte else 'clear'}"
        ),
        *set_ukte(regs, qualified=case.ukte),
        "# hstatus.SPVP picks the effective privilege of hlv/hlvx/hsv.",
        *set_csr_bits("hstatus", "HSTATUS_SPVP", regs.scratch, set_bits=case.eff_vs),
        "# hstatus.HUKTE qualifies these instructions when they execute in U-mode.",
        *set_csr_bits("hstatus", "HSTATUS_HUKTE", regs.scratch, set_bits=case.hukte),
        "# hstatus.HU permits hlv/hlvx/hsv in U-mode.",
        *set_csr_bits("hstatus", "HSTATUS_HU", regs.scratch, set_bits=case.umode),
        *target_va(mode, getattr(mode, case.va_attr), regs),
        *bump_store_value(regs),
    ]
    if case.umode:
        lines.append("RVTEST_TSBI_GOTO_UMODE")

    results: list[tuple[str, int]] = []
    for kind, coverpoint in zip(_GUEST_ACCESS_KINDS, case.coverpoints):
        asm, label, check_reg = access_test(
            test_data,
            regs,
            covergroup=covergroup,
            coverpoint=coverpoint,
            bin_name=f"{mode.name}_{case.bin_name}_{kind}",
            kind=kind,
        )
        lines.extend(asm)
        results.append((label, check_reg))

    lines.append("RVTEST_TSBI_GOTO_SMODE")
    lines.extend(deferred_sigupds(test_data, results))
    return lines


def _vu_case(test_data: TestData, mode: SvMode, regs: SvukteRegs, case: _VuCase) -> list[str]:
    """Emit one VU-mode ordinary-access case."""
    lines = [
        "",
        f"# {case.bin_name}: VU-mode ordinary accesses, senvcfg.UKTE {'set' if case.ukte else 'clear'}",
        *set_ukte(regs, qualified=case.ukte),
        "# hstatus.HUKTE and hstatus.HU only affect hlv/hlvx/hsv executed in U-mode; clear",
        "# them so the state sampled for these VU-mode accesses is unambiguous.",
        *set_csr_bits("hstatus", "HSTATUS_HUKTE | HSTATUS_HU", regs.scratch, set_bits=False),
        *target_va(mode, getattr(mode, case.va_attr), regs),
        *_vu_accesses(test_data, regs, f"{mode.name}_{case.bin_name}", case.coverpoints),
    ]
    return lines


def _vu_accesses(
    test_data: TestData, regs: SvukteRegs, bin_prefix: str, coverpoints: tuple[str, str, str]
) -> list[str]:
    """Run the store, load, and fetch in VU-mode and sign the results in HS-mode."""
    lines = [*bump_store_value(regs), "RVTEST_TSBI_GOTO_VUMODE"]
    results: list[tuple[str, int]] = []
    for kind, coverpoint in zip(_ORDINARY_KINDS, coverpoints):
        asm, label, check_reg = access_test(
            test_data,
            regs,
            covergroup=covergroup,
            coverpoint=coverpoint,
            bin_name=f"{bin_prefix}_{kind}",
            kind=kind,
        )
        lines.extend(asm)
        results.append((label, check_reg))

    lines.append("RVTEST_TSBI_GOTO_SMODE")
    lines.extend(deferred_sigupds(test_data, results))
    return lines


def _vu_g_stage_only(test_data: TestData, g: TranslationMode, regs: SvukteRegs) -> list[str]:
    """Check that VU accesses are not qualified when only G-stage translation is active."""
    lines = [
        "",
        "# VU-mode with UKTE set, VS-stage Bare, and G-stage translation enabled.",
        *identity_map_image(((g, PteFlags(user=True)),), (regs.load_dst, regs.exec_dst, regs.scratch)),
        *set_atp(g, regs.load_dst, regs.exec_dst),
        "hfence.gvma",
        "RVTEST_FENCEI",
        *set_ukte(regs, qualified=True),
    ]
    for high, address, coverpoints in (
        (False, "low", _data_and_instr("cp_not_svukte_qualified_vu_vs_bare")),
        (
            True,
            "high",
            (
                "cp_not_svukte_qualified_vu_vs_bare_store_fault",
                "cp_not_svukte_qualified_vu_vs_bare_load_fault",
                "cp_not_svukte_qualified_vu_vs_bare_exec_fault",
            ),
        ),
    ):
        lines.append(f"LA(x{regs.va}, rvtest_data_1)")
        if high:
            lines.extend(
                [
                    "# Bit 63 exceeds the unsigned GPA width of every paged G-stage mode.",
                    f"LI(x{regs.scratch}, 0x8000000000000000)",
                    f"or x{regs.va}, x{regs.va}, x{regs.scratch}",
                ]
            )
        lines.extend(
            [
                f"LI(x{regs.load_dst}, {hex(SENTINEL)})",
                f"LI(x{regs.exec_dst}, {hex(SENTINEL)})",
                *_vu_accesses(test_data, regs, f"{g.name}_vu_vs_bare_{address}", coverpoints),
            ]
        )
    lines.extend(["csrw hgatp, zero", "hfence.gvma"])
    return lines


def _mode_block(test_data: TestData, mode: SvMode, regs: SvukteRegs) -> list[str]:
    """Emit every hypervisor case for one translation mode."""
    lines = _enable_hypervisor_translation(mode, regs)

    lines.append("")
    lines.append("# Explicit guest accesses from HS-mode (senvcfg.UKTE qualifies)")
    for case in _HS_CASES:
        lines.extend(_guest_case(test_data, mode, regs, case))

    lines.append("")
    lines.append("# Explicit guest accesses from U-mode (hstatus.HUKTE qualifies)")
    for case in _UMODE_CASES:
        lines.extend(_guest_case(test_data, mode, regs, case))

    lines.append("")
    lines.append("# Ordinary accesses from VU-mode (senvcfg.UKTE qualifies, vsatp is the active satp)")
    for case in _VU_CASES:
        lines.extend(_vu_case(test_data, mode, regs, case))

    lines.extend(["", *_disable_hypervisor_translation(regs)])
    return mode_guarded(mode, lines)


@add_priv_test_generator(
    "Svukte",
    required_extensions=["Svukte", "H", "Sm"],
    march_extensions=["H"],
    params=["MXLEN: 64"],
    extra_defines=["#define BOOT_TO_SMODE"],
)
def make_svukteh(test_data: TestData) -> list[TestChunk]:
    """Generate the Svukte hypervisor tests for every supported RV64 translation mode."""
    tc = test_data.begin_test_chunk("H")
    regs = allocate_regs(test_data)

    body = ["main:", *data_payload(regs), *init_store_value(regs)]
    for mode in SV_MODES:
        body.extend(["", *_mode_block(test_data, mode, regs)])
    for g in (SV39X4, SV48X4, SV57X4):
        guard = f"UDB_{g.name.upper()}_TRANSLATION"
        body.extend(["", f"#ifdef {guard}", *_vu_g_stage_only(test_data, g, regs), f"#endif // {guard}"])

    tc.code.append(comment_banner("Svukte_H", make_svukteh.__doc__))
    tc.code.extend(body)
    tc.trap_sigupd_count = 256

    release_regs(test_data, regs)
    return [test_data.end_test_chunk()]
