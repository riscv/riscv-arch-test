##################################
# priv/extensions/InterruptsSm.py
#
# Interrupts privileged test generator: the Interrupts_Sm_cg group, which boots to M-mode.
# David_Harris@hmc.edu 7 September 2026
# SPDX-License-Identifier: Apache-2.0
##################################


"""Interrupts test generator for interrupts relying on M-mode (covergroup Interrupts_Sm_cg)."""

from itertools import product

from testgen.asm.csr import write_stce
from testgen.asm.helpers import comment_banner, write_sigupd
from testgen.constants import STANDARD_INTERRUPT_BITS
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.InterruptsCommon import (
    InterruptSuite,
    csr_raised_ints,
    emit_interrupts,
    flavor,
    generate_cp_enable,
    generate_cp_priority,
    generate_cp_priority_pending,
    generate_cp_priority_status,
    generate_cp_trigger_vsti_sstc,
    generate_cp_undeleg,
    generate_cp_wfi,
    generate_cp_wfi_timeout,
    generate_cp_wfi_vsti,
    generate_cp_xret_same_mode,
    guard_symbol,
    hideleg_vs_target,
    int_coverpoint,
    int_macro,
    int_xepc_checked,
    label_coverpoint,
    machine_ints,
    mode_enter,
    mode_exit,
    reg_ints,
    sstc_ints,
    supervisor_ints,
    vs_ints,
)
from testgen.priv.registry import add_priv_test_generator

# Boots to M-mode. mideleg is cleared before each case so every interrupt is enabled by mie alone, except
# that with H the VS-level interrupts are always delegated: H makes their mideleg bits read-only one.
SUITE = InterruptSuite(
    group="Sm",
    boot="M",
    types=[*machine_ints, *supervisor_ints, *vs_ints],
    # MEI and SEI usually share one PLIC source, so priority pairs raise SEI through mip.SEIP instead
    priority_types=["MEI", "MTI", "MSI", "MIP_SEIP", "STI", "SSI", "LCOFI", *vs_ints],
    ip="mip",
    ie="mie",
    status={"csr": "mstatus", "mask": 0x88, "field": "MIE"},
    # cp_wfi: wake on the machine timer, enabled by mie.MTIE, pending in mip.MTIP
    wfi={
        "timer": "MTIME",
        "ie": ("MTIE", 0x80),
        "ip": ("mip", "MTIP", 0x80),
        "stce": False,
    },
    deleg=["#ifdef S_SUPPORTED", "csrw mideleg, zero # mideleg = zeros", "#endif // S_SUPPORTED"],
)
COVERGROUP = SUITE.covergroup


def _generate_cp_trigger_sm(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """Raise each M- and S-level interrupt in ``priv`` mode with every bit of mie set, for each mideleg = 0s/1s,
    mtvec.MODE, mstatus.SIE and mstatus.MIE.
    """
    # The interrupts raised by a register write (_generate_cp_trigger_sm_reg) and the VS-level interrupts
    # (_generate_cp_trigger_sm_vs) have their own files, which keeps each file short enough for slow targets.
    _trigger_sm_file(test_data, test_chunks, suite, priv, "", [*machine_ints, *supervisor_ints])


def _generate_cp_trigger_sm_reg(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """As _generate_cp_trigger_sm, for the interrupts raised by writing a pending bit or stimecmp, all S-level."""
    _trigger_sm_file(test_data, test_chunks, suite, priv, "_reg", [*reg_ints, *sstc_ints])


def _generate_cp_trigger_sm_vs(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """Raise each VS-level interrupt in ``priv`` mode with every bit of mie set, for each mideleg = 0s/1s,
    mtvec.MODE, mstatus.SIE and mstatus.MIE, then again with hideleg delegating it to VS-mode, for each
    vstvec.MODE and vsstatus.SIE.
    """
    _trigger_sm_file(test_data, test_chunks, suite, priv, "_vs", [*vs_ints])


def _trigger_sm_file(
    test_data: TestData,
    test_chunks: list[TestChunk],
    suite: InterruptSuite,
    priv: str,
    suffix: str,
    int_types: list[str],
) -> None:
    """One cp_trigger test file, trigger_<priv><suffix>, raising each of ``int_types``."""

    ######################################
    banner = "cp_trigger / cp_trigger_reg / cp_trigger_sti_sstc"
    ######################################
    title = (
        f"Trigger each interrupt in {priv} mode with mie=1s x mideleg = zeros/ones x mtvec.MODE=DIRECT/VECTORED"
        " x mstatus.SIE=0/1 x mstatus.MIE=0/1 (x hideleg=0/1 for the VS-level interrupts)"
    )
    tc = test_data.new_test_chunk(test_chunks, f"trigger_{priv}{suffix}")
    tc.section_header = comment_banner(banner, title)
    for int_type in int_types:
        _trigger_sm_cases(test_data, tc, suite, priv, int_type)


def _trigger_sm_cases(test_data: TestData, tc: TestChunk, suite: InterruptSuite, priv: str, int_type: str) -> None:
    """The _generate_cp_trigger_sm cases for one interrupt."""
    tmp_reg = test_data.int_regs.get_register()
    macro = int_macro[int_type]
    guard = guard_symbol(int_type)
    hidelegs = [0, 1] if int_type in vs_ints else [0]
    for hideleg, mideleg in product(hidelegs, [0, -1]):
        delegstr = "zeros" if mideleg == 0 else "ones"
        cp = label_coverpoint(suite, int_coverpoint.get(int_type, "cp_trigger"), priv, int_type, mideleg == -1)
        if hideleg:
            cp += "_vs"
        # mideleg exists only with S-mode. Without S, the mideleg = zeros cases run without the write,
        # and the mideleg = ones cases are left out.
        case_open = ["#ifdef S_SUPPORTED // only test delegation if S_SUPPORTED"] if mideleg == -1 else []
        case_close = ["#endif // S_SUPPORTED"] if mideleg == -1 else []
        write_open = ["#ifdef S_SUPPORTED // only write mideleg if S_SUPPORTED"] if mideleg == 0 else []
        write_close = ["#endif // S_SUPPORTED"] if mideleg == 0 else []
        for mode in [0, 1]:
            for sie in [0, 1]:
                for mie in [0, 1]:
                    # In VS-mode and VU-mode, the SIE bit of the mode that does not take a VS-level interrupt must
                    # have no effect. This "other" bit is vsstatus.SIE when hideleg = 0, and mstatus.SIE when
                    # hideleg = 1. With H, the VS-level bits of mideleg are read-only one, so mideleg has no effect
                    # on these interrupts. Thus the mideleg loop also sets the other bit, and no cases are added:
                    # the bit has its usual value when mideleg = all 1s, and the opposite value when mideleg = 0.
                    other = None
                    default_other = sie if hideleg else 0
                    if priv in ("VS", "VU") and int_type in vs_ints:
                        other = default_other if mideleg == -1 else 1 - default_other
                    mstatus_sie = other if hideleg and other is not None else sie
                    modecmd = "csrs" if mode == 1 else "csrc"
                    siecmd = "csrs" if mstatus_sie == 1 else "csrc"
                    miecmd = "csrs" if mie == 1 else "csrc"
                    vs_sie = [] if hideleg or other is None else [f"LI(x{tmp_reg}, 0x22) # SIE, SPIE"]
                    vs_sie_open = vs_sie + (
                        [f"{'csrs' if other else 'csrc'} vsstatus, x{tmp_reg} # vsstatus.SIE = {other}"]
                        if vs_sie
                        else []
                    )
                    vs_sie_close = vs_sie + ([f"csrc vsstatus, x{tmp_reg} # vsstatus.SIE = SPIE = 0"] if vs_sie else [])
                    # Cases with the usual value of the other bit use cp. Cases with the opposite value use
                    # cp_trigger_tsbi_other_sie (hideleg = 0) or cp_trigger_tsbi_vs_other_sie (hideleg = 1).
                    other_cp = "cp_trigger_tsbi_vs_other_sie" if hideleg else "cp_trigger_tsbi_other_sie"
                    case_cp = cp if other is None or other == default_other else other_cp
                    other_name = "" if other is None else f"_other_sie_{other}"
                    # mtvec.MODE, or vstvec.MODE (set and gated by hideleg_vs_target) for a case delegated to VS-mode
                    vs_open, vs_close = hideleg_vs_target(hideleg, int_type, mode, sie, tmp_reg)
                    mtvec_open = [] if hideleg else [f"#ifdef UDB_MTVEC_MODES_{mode}"]
                    mtvec_close = [] if hideleg else [f"#endif // UDB_MTVEC_MODES_{mode}"]
                    mtvec_write = (
                        [] if hideleg else [f"LI(x{tmp_reg}, 1)", f"{modecmd} mtvec, x{tmp_reg} # mtvec.mode = {mode}"]
                    )
                    tc.code += [
                        f"#ifdef {guard}",
                        *case_open,
                        *mtvec_open,
                        *vs_open,
                        *vs_sie_open,
                        *write_open,
                        f"LI(x{tmp_reg}, {mideleg})",
                        f"csrw mideleg, x{tmp_reg} # mideleg = {delegstr}",
                        *write_close,
                        *mtvec_write,
                        # The trap handler clears the taken interrupt's xIE bit, so re-enable before every case
                        f"LI(x{tmp_reg}, {STANDARD_INTERRUPT_BITS:#x})",
                        f"csrw mie, x{tmp_reg} # mie = 1s",
                        f"LI(x{tmp_reg}, 0x88) # MIE, MPIE",
                        f"{miecmd} mstatus, x{tmp_reg} # mstatus.MIE = {mie}",
                        f"LI(x{tmp_reg}, 0x22) # SIE, SPIE",
                        f"{siecmd} mstatus, x{tmp_reg} # mstatus.SIE = {mstatus_sie}",
                        # Set xtval nonzero, so the trap handler's xtval == 0 check shows that the interrupt wrote it.
                        # The T-SBI ecall into S or U writes mtval = 0 again. It does not change stval.
                        f"auipc x{tmp_reg}, 0 # nonzero valid address",
                        f"csrw mtval, x{tmp_reg} # mtval = nonzero",
                        "#ifdef S_SUPPORTED",
                        f"csrw stval, x{tmp_reg} # stval = nonzero",
                        "#endif // S_SUPPORTED",
                        # Also make the second trap value, xtinst and hstatus.GVA nonzero. The T-SBI ecall sets mtval2
                        # and mtinst to zero again. It does not change htval, htinst or hstatus.GVA. xtinst gets a
                        # transformed load, lw x1, 0(x0).
                        "#ifdef H_SUPPORTED",
                        f"csrw mtval2, x{tmp_reg} # mtval2 = nonzero",
                        f"csrw htval, x{tmp_reg} # htval = nonzero",
                        f"LI(x{tmp_reg}, 0x2083) # transformed lw x1, 0(x0)",
                        f"csrw mtinst, x{tmp_reg} # mtinst = nonzero",
                        f"csrw htinst, x{tmp_reg} # htinst = nonzero",
                        f"LI(x{tmp_reg}, HSTATUS_GVA)",
                        f"csrs hstatus, x{tmp_reg} # hstatus.GVA = 1",
                        "#endif // H_SUPPORTED",
                        test_data.add_testcase(
                            f"priv_{priv}_{int_type}_mideleg_{delegstr}_mode_{mode}_sie_{sie}_mie_{mie}"
                            + ("_hideleg" if hideleg else "")
                            + other_name,
                            case_cp,
                            COVERGROUP,
                        ),
                        *mode_enter(suite, priv),
                        # A CSR write (mip, sip or hvip) raises these, so an enabled one is taken before the next
                        # instruction
                        *int_xepc_checked(
                            test_data,
                            tmp_reg,
                            [f"RVTEST_SET_{macro}_INT_{flavor(priv)} # Set the interrupt"],
                            int_type in csr_raised_ints,
                        ),
                        f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait for interrupt to fire",
                        f"RVTEST_CLR_{macro}_INT_{flavor(priv)} # Clear the interrupt if the handler hasn't done so",
                        *mode_exit(suite, priv),
                        *vs_sie_close,
                        *vs_close,
                        *mtvec_close,
                        *case_close,
                        f"#endif // {guard}",
                        "",
                    ]

    test_data.int_regs.return_register(tmp_reg)


def _generate_cp_priority_mideleg(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """Priority of delegated interrupts: pair pending and enabled, one of them delegated."""
    generate_cp_priority(test_data, test_chunks, suite, priv, "mideleg")


def _generate_cp_priority_mie_sm(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """Priority of enabled interrupts, for the pairs without a VS-level interrupt."""
    generate_cp_priority(test_data, test_chunks, suite, priv, "ie", vs_pairs=False)


def _generate_cp_priority_mie_sm_vs(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """Priority of enabled interrupts, for the pairs that include a VS-level interrupt."""
    generate_cp_priority(test_data, test_chunks, suite, priv, "ie", vs_pairs=True)


def _generate_cp_write_stip_sstc(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """With menvcfg.STCE = 1, mip.STIP follows stimecmp and ignores writes (M-mode only)."""

    ######################################
    coverpoint = "cp_write_stip_sstc"
    ######################################
    tc = test_data.new_test_chunk(test_chunks, "write_stip_sstc")
    tc.section_header = comment_banner(
        coverpoint, "With menvcfg.STCE = 1, write stimecmp = 0s/1s x mip.STIP = 0/1 and read STIP back"
    )
    tmp_reg = test_data.int_regs.get_register()

    tc.code += [
        "csrw mideleg, zero # mideleg = zeros",
        "csrw mie, zero # mie = 0 so a pending STIP is not taken",
        *write_stce(test_data, True, priv),
    ]
    for stimecmp, stimecmp_macro in [("zeros", "SET"), ("ones", "CLR")]:
        for stip, stip_macro in [(0, "CLR"), (1, "SET")]:
            tc.code += [
                f"RVTEST_{stimecmp_macro}_SSTC_INT_{priv} # stimecmp = {stimecmp}",
                # RVTEST_SET_STIME_INT writes mip.STIP with csrs, RVTEST_CLR_STIME_INT with csrc
                test_data.add_testcase(
                    f"priv_{priv}_stimecmp_{stimecmp}_STIP_{stip}",
                    f"{coverpoint}_{'csrrs' if stip else 'csrrc'}",
                    COVERGROUP,
                ),
                f"RVTEST_{stip_macro}_STIME_INT_{priv} # Write mip.STIP = {stip}",
                f"csrr x{tmp_reg}, mip # mip.STIP = 1 only when stimecmp = 0s",
                f"andi x{tmp_reg}, x{tmp_reg}, 0x20 # STIP",
                write_sigupd(tmp_reg, test_data),
                "",
            ]
    tc.code.append("")

    test_data.int_regs.return_register(tmp_reg)


def _generate_cp_mip_seip(test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str) -> None:
    """mip.SEIP reads the OR of the software SEIP bit and the platform's SEI, and csrrs and csrrc write back only the
    software bit.

    Needs a platform interrupt controller (RVMODEL_SET/CLR_SEXT_INT) that can drop SEI without touching mip.SEIP.
    With SEI asserted and software SEIP = 0, csrrs and csrrc of mip with rs1 = 0 or SSIP return SEIP = 1.  Once the
    platform drops SEI, mip.SEIP reads 0: none of the writes set the software bit.
    """

    ######################################
    coverpoint = "cp_mip_seip"
    ######################################
    tc = test_data.new_test_chunk(test_chunks, "mip_seip")
    tc.section_header = comment_banner(
        coverpoint, "With the platform asserting SEI and software SEIP = 0, csrrs/csrrc mip with rs1 = 0/SSIP"
    )
    tmp_reg, check_reg = test_data.int_regs.get_registers(2)

    tc.code += [
        "#if defined(UDB_SEI_INTR_IMPL) && defined(RVMODEL_SET_SEXT_INT_M)",
        "csrw mideleg, zero # mideleg = zeros",
        "csrw mie, zero # mie = 0 so SEI and SSI are not taken",
        f"LI(x{tmp_reg}, MIP_SEIP)",
        f"csrc mip, x{tmp_reg} # software SEIP = 0",
        "RVTEST_SET_SEXT_INT_M # the platform asserts SEI",
        f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg})",
    ]
    for op in ("csrrs", "csrrc"):
        for rs1 in ("zero", "SSIP"):
            tc.code += [
                f"LI(x{tmp_reg}, {'MIP_SSIP' if rs1 == 'SSIP' else 0})",
                test_data.add_testcase(f"{op}_{rs1.lower()}", coverpoint, suite.covergroup),
                f"{op} x{check_reg}, mip, x{tmp_reg} # SEIP reads 1",
                f"LI(x{tmp_reg}, MIP_SEIP | MIP_SSIP)",
                f"and x{check_reg}, x{check_reg}, x{tmp_reg}",
                write_sigupd(check_reg, test_data),
                "csrci mip, MIP_SSIP",
            ]
    tc.code += [
        "RVMODEL_CLR_SEXT_INT_M(a0, a1) # the platform drops SEI; software SEIP is untouched",
        f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg})",
        f"csrr x{check_reg}, mip",
        f"LI(x{tmp_reg}, MIP_SEIP)",
        f"and x{check_reg}, x{check_reg}, x{tmp_reg} # SEIP reads 0: the writes left the software bit clear",
        write_sigupd(check_reg, test_data),
        "RVTEST_CLR_SEXT_INT_M",
        "#endif",
        "",
    ]

    test_data.int_regs.return_registers([tmp_reg, check_reg])


_COMMON_GENERATORS = [
    _generate_cp_trigger_sm,
    generate_cp_enable,
    generate_cp_priority_pending,
    _generate_cp_priority_mie_sm,
]
# Tests of S-level interrupts only, which require S
_S_INT_GENERATORS = [_generate_cp_trigger_sm_reg, _generate_cp_priority_mideleg]
# The VS-level interrupt tests, which require H
_VS_INT_GENERATORS = [_generate_cp_trigger_sm_vs, _generate_cp_priority_mie_sm_vs]


# One generator per test mode and section, each requiring the extensions and parameters its section needs, so no
# test file is compiled away entirely on a target without them.  cp_wfi waits for the machine timer, so it needs
# MTI_INTR_IMPL; cp_trigger_reg, cp_trigger_sti_sstc, cp_mip_seip, cp_priority_mideleg and cp_undeleg_mideleg use only
# S-level interrupts, so they need S; the VS-level interrupts need H; cp_wfi_vsti and cp_trigger_vsti_sstc need H and
# Sstc.


@add_priv_test_generator("Interrupts", required_extensions=["Sm"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_m(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm tests that run in M-mode."""
    return emit_interrupts(
        test_data, SUITE, "M", [*_COMMON_GENERATORS, generate_cp_priority_status, generate_cp_xret_same_mode]
    )


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "H"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_m_vs(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm VS-level interrupt tests that run in M-mode."""
    return emit_interrupts(test_data, SUITE, "M", _VS_INT_GENERATORS)


@add_priv_test_generator(
    "Interrupts", required_extensions=["Sm"], params=["MTI_INTR_IMPL: true"], extra_defines=["#define BOOT_TO_MMODE"]
)
def make_interrupts_sm_m_wfi(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm WFI test that runs in M-mode."""
    return emit_interrupts(test_data, SUITE, "M", [generate_cp_wfi])


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "S"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_m_s(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm S-level interrupt tests that run in M-mode."""
    generators = _S_INT_GENERATORS + [_generate_cp_mip_seip, generate_cp_undeleg]
    return emit_interrupts(test_data, SUITE, "M", generators)


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "Sstc"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_m_sstc(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm stimecmp test that runs in M-mode."""
    return emit_interrupts(test_data, SUITE, "M", [_generate_cp_write_stip_sstc])


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "H", "Sstc"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_m_vsti_sstc(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm VS-level timer WFI and vstimecmp tests that run in M-mode."""
    return emit_interrupts(test_data, SUITE, "M", [generate_cp_wfi_vsti, generate_cp_trigger_vsti_sstc])


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "S"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_s(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm tests that run in S-mode."""
    generators = _COMMON_GENERATORS + _S_INT_GENERATORS + [generate_cp_wfi_timeout]
    return emit_interrupts(test_data, SUITE, "S", generators)


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "H"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_s_vs(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm VS-level interrupt tests that run in S-mode."""
    return emit_interrupts(test_data, SUITE, "S", _VS_INT_GENERATORS)


@add_priv_test_generator(
    "Interrupts",
    required_extensions=["Sm", "S"],
    params=["MTI_INTR_IMPL: true"],
    extra_defines=["#define BOOT_TO_MMODE"],
)
def make_interrupts_sm_s_wfi(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm WFI test that runs in S-mode."""
    return emit_interrupts(test_data, SUITE, "S", [generate_cp_wfi])


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "U"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_u(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm tests that run in U-mode."""
    generators = _COMMON_GENERATORS + [generate_cp_wfi_timeout]
    return emit_interrupts(test_data, SUITE, "U", generators)


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "H"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_u_vs(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm VS-level interrupt tests that run in U-mode."""
    return emit_interrupts(test_data, SUITE, "U", _VS_INT_GENERATORS)


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "S"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_u_s(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm S-level interrupt tests that run in U-mode."""
    return emit_interrupts(test_data, SUITE, "U", _S_INT_GENERATORS)


# U-mode WFI waits only when S-mode is not implemented (with S it traps after a bounded time), and only where
# WFI_U_MODE makes it legal at all
@add_priv_test_generator(
    "Interrupts",
    required_extensions=["Sm", "U"],
    forbidden_extensions=["S"],
    params=["MTI_INTR_IMPL: true", "WFI_U_MODE: true"],
    extra_defines=["#define BOOT_TO_MMODE"],
)
def make_interrupts_sm_u_wfi(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm WFI test that runs in U-mode."""
    return emit_interrupts(test_data, SUITE, "U", [generate_cp_wfi])


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "H"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_vs(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm tests that run in VS-mode."""
    generators = _COMMON_GENERATORS + _S_INT_GENERATORS + _VS_INT_GENERATORS + [generate_cp_wfi_timeout]
    return emit_interrupts(test_data, SUITE, "VS", generators)


@add_priv_test_generator(
    "Interrupts",
    required_extensions=["Sm", "H"],
    params=["MTI_INTR_IMPL: true"],
    extra_defines=["#define BOOT_TO_MMODE"],
)
def make_interrupts_sm_vs_wfi(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm WFI test that runs in VS-mode."""
    return emit_interrupts(test_data, SUITE, "VS", [generate_cp_wfi])


@add_priv_test_generator("Interrupts", required_extensions=["Sm", "H"], extra_defines=["#define BOOT_TO_MMODE"])
def make_interrupts_sm_vu(test_data: TestData) -> list[TestChunk]:
    """Interrupts_Sm tests that run in VU-mode."""
    # VU-mode WFI never waits: it raises virtual instruction with TW = 0, so only test the timeout.
    generators = _COMMON_GENERATORS + _S_INT_GENERATORS + _VS_INT_GENERATORS + [generate_cp_wfi_timeout]
    return emit_interrupts(test_data, SUITE, "VU", generators)
