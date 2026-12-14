##################################
# priv/extensions/Interrupts.py
#
# Interrupts privileged test generator: the Interrupts_cg group, which boots to S-mode.
# David_Harris@hmc.edu 7 September 2026
# SPDX-License-Identifier: Apache-2.0
##################################


"""Interrupts test generator for interrupts not relying on M-mode (covergroup Interrupts_cg)."""

from itertools import product

from testgen.asm.helpers import comment_banner, gated, unless_required
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.InterruptsCommon import (
    InterruptSuite,
    emit_interrupts,
    flavor,
    generate_cp_enable,
    generate_cp_priority_enable,
    generate_cp_priority_pending,
    generate_cp_trigger_vsti_sstc,
    generate_cp_wfi,
    generate_cp_wfi_timeout,
    guard_symbol,
    hideleg_vs_target,
    int_coverpoint,
    int_macro,
    label_coverpoint,
    mode_enter,
    mode_exit,
    reg_ints,
    sstc_ints,
    supervisor_ints,
    vs_ints,
    write_ie,
)
from testgen.priv.registry import add_priv_test_generator

# Boots to S-mode, which requires S and therefore U. With H, the tests also run in VS and VU modes and raise
# the VS-level interrupts, whose enables are in hie.
SUITE = InterruptSuite(
    group="",
    boot="S",
    types=[*supervisor_ints, *vs_ints],
    priority_types=["SEI", "STI", "SSI", "LCOFI", *vs_ints],
    ip="sip",
    ie="sie",
    status={"csr": "sstatus", "mask": 0x22, "field": "SIE"},
    # cp_wfi: wake on the Sstc supervisor timer, enabled by sie.STIE, pending in sip.STIP. sie.STIE and sip.STIP
    # are read-only zero unless mideleg can delegate STI, so the WFI would never wake without it.
    wfi={
        "guard": "defined(UDB_MIDELEG_DELEGATABLE_5)",
        "timer": "SSTC",
        "ie": ("STIE", 0x20),
        "ip": ("sip", "STIP", 0x20),
        "stce": True,
    },
    deleg=[],
    hie=True,
)
COVERGROUP = SUITE.covergroup


def _generate_cp_trigger_s(test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str) -> None:
    """Raise each S-level interrupt in ``priv`` mode with every bit of sie (and hie) set, for each stvec.MODE and
    sstatus.SIE.
    """
    _trigger_s_file(test_data, test_chunks, suite, priv, "", [*supervisor_ints, *reg_ints, *sstc_ints])


def _generate_cp_trigger_s_vs(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """Raise each VS-level interrupt in ``priv`` mode with every bit of sie and hie set, for each stvec.MODE and
    sstatus.SIE, then again with hideleg delegating it to VS-mode, for each vstvec.MODE and vsstatus.SIE.
    """
    _trigger_s_file(test_data, test_chunks, suite, priv, "_vs", [*vs_ints])


def _trigger_s_file(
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
        f"Trigger each interrupt in {priv} mode with sie=1s (and hie=1s with H) x stvec.MODE=DIRECT/VECTORED"
        " x sstatus.SIE=0/1 (x hideleg=0/1 for the VS-level interrupts)"
    )
    tc = test_data.new_test_chunk(test_chunks, f"trigger_{priv}{suffix}")
    tc.section_header = comment_banner(banner, title)
    for int_type in int_types:
        _trigger_s_cases(test_data, tc, suite, priv, int_type)


def _trigger_s_cases(test_data: TestData, tc: TestChunk, suite: InterruptSuite, priv: str, int_type: str) -> None:
    """The _generate_cp_trigger_s cases for one interrupt."""
    if priv in ("U", "VS", "VU") and int_type == "SSTC_STCE0":
        # In U, VS, and VU-mode, the stimecmp write goes through T-SBI to the S-mode handler. With
        # menvcfg.STCE = 0, the write traps in the handler after it has swapped sscratch, so the nested
        # trap overwrites the saved context. Interrupts_Sm covers this case: it boots to M-mode, so the
        # T-SBI call goes to M-mode, which can write stimecmp.
        return
    tmp_reg = test_data.int_regs.get_register()
    macro = int_macro[int_type]
    cp = label_coverpoint(suite, int_coverpoint.get(int_type, "cp_trigger"), priv, int_type)
    hidelegs = [0, 1] if int_type in vs_ints else [0]
    for hideleg, mode, enable in product(hidelegs, [0, 1], [0, 1]):
        # stvec.MODE, or vstvec.MODE (set and gated by hideleg_vs_target) for a case delegated to VS-mode
        modecmd = "csrs" if mode == 1 else "csrc"
        enablecmd = "csrs" if enable == 1 else "csrc"
        vs_open, vs_close = hideleg_vs_target(hideleg, int_type, mode, enable, tmp_reg)
        stvec_open = [] if hideleg else [f"#ifdef UDB_STVEC_MODES_{mode}"]
        stvec_close = [] if hideleg else [f"#endif // UDB_STVEC_MODES_{mode}"]
        stvec_write = [] if hideleg else [f"LI(x{tmp_reg}, 1)", f"{modecmd} stvec, x{tmp_reg} # stvec.mode = {mode}"]
        case = [
            *stvec_open,
            *vs_open,
            f"LI(x{tmp_reg}, -1)",
            *write_ie(test_data, suite, tmp_reg, "1s"),
            *stvec_write,
            f"LI(x{tmp_reg}, 0x22) # SIE, SPIE",
            f"{enablecmd} sstatus, x{tmp_reg} # sstatus.SIE = {enable}",
            # Leave a nonzero stval so the trap handler's stval == 0 check sees the interrupt write it
            f"auipc x{tmp_reg}, 0 # nonzero valid address",
            f"csrw stval, x{tmp_reg} # stval = nonzero",
            # Likewise htval and htinst, which an interrupt taken into HS-mode must also zero.
            # htinst gets a transformed load, lw x1, 0(x0).
            *gated(
                [
                    f"csrw htval, x{tmp_reg} # htval = nonzero",
                    f"LI(x{tmp_reg}, 0x2083) # transformed lw x1, 0(x0)",
                    f"csrw htinst, x{tmp_reg} # htinst = nonzero",
                ],
                unless_required(test_data, "H_SUPPORTED"),
            ),
            test_data.add_testcase(
                f"priv_{priv}_{int_type}_mode_{mode}_enable_{enable}{'_hideleg' if hideleg else ''}",
                f"{cp}_vs" if hideleg else cp,
                COVERGROUP,
            ),
            *mode_enter(suite, priv),
            f"RVTEST_SET_{macro}_INT_{flavor(priv)} # Set the interrupt",
            f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait for interrupt to fire",
            f"RVTEST_CLR_{macro}_INT_{flavor(priv)} # Clear the interrupt if the handler hasn't done so",
            *mode_exit(suite, priv),
            *vs_close,
            *stvec_close,
        ]
        tc.code += [*gated(case, unless_required(test_data, guard_symbol(int_type))), ""]

    test_data.int_regs.return_register(tmp_reg)


_COMMON_GENERATORS = [
    _generate_cp_trigger_s,
    generate_cp_enable,
    generate_cp_priority_pending,
    generate_cp_priority_enable,
]
# VS-mode and VU-mode require H, so their tests also raise the VS-level interrupts
_H_GENERATORS = [_generate_cp_trigger_s, _generate_cp_trigger_s_vs, *_COMMON_GENERATORS[1:]]


# One generator per test mode and section, each requiring the extensions its section needs, so no test file is
# compiled away entirely on a target without them.  cp_wfi waits for the Sstc timer, the VS-level interrupts
# need H, and cp_trigger_vsti_sstc needs H and Sstc.
@add_priv_test_generator("Interrupts", required_extensions=["S"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_s(test_data: TestData) -> list[TestChunk]:
    """Interrupts tests that run in S-mode."""
    generators = _COMMON_GENERATORS + [generate_cp_wfi_timeout]
    return emit_interrupts(test_data, SUITE, "S", generators)


@add_priv_test_generator("Interrupts", required_extensions=["S", "Sstc"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_s_wfi(test_data: TestData) -> list[TestChunk]:
    """Interrupts WFI test that runs in S-mode."""
    return emit_interrupts(test_data, SUITE, "S", [generate_cp_wfi])


@add_priv_test_generator("Interrupts", required_extensions=["S", "H", "Sstc"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_s_vsti_sstc(test_data: TestData) -> list[TestChunk]:
    """Interrupts vstimecmp test that runs in S-mode."""
    return emit_interrupts(test_data, SUITE, "S", [generate_cp_trigger_vsti_sstc])


@add_priv_test_generator("Interrupts", required_extensions=["H"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_s_vs(test_data: TestData) -> list[TestChunk]:
    """Interrupts VS-level interrupt test that runs in S-mode."""
    return emit_interrupts(test_data, SUITE, "S", [_generate_cp_trigger_s_vs])


@add_priv_test_generator("Interrupts", required_extensions=["S"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_u(test_data: TestData) -> list[TestChunk]:
    """Interrupts tests that run in U-mode."""
    # U-mode WFI traps after a bounded time when S-mode is implemented, so only test the timeout.
    generators = _COMMON_GENERATORS + [generate_cp_wfi_timeout]
    return emit_interrupts(test_data, SUITE, "U", generators)


@add_priv_test_generator("Interrupts", required_extensions=["S", "H", "Sstc"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_u_vsti_sstc(test_data: TestData) -> list[TestChunk]:
    """Interrupts vstimecmp test that runs in U-mode."""
    return emit_interrupts(test_data, SUITE, "U", [generate_cp_trigger_vsti_sstc])


@add_priv_test_generator("Interrupts", required_extensions=["H"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_u_vs(test_data: TestData) -> list[TestChunk]:
    """Interrupts VS-level interrupt test that runs in U-mode."""
    return emit_interrupts(test_data, SUITE, "U", [_generate_cp_trigger_s_vs])


@add_priv_test_generator("Interrupts", required_extensions=["H"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_vs(test_data: TestData) -> list[TestChunk]:
    """Interrupts tests that run in VS-mode."""
    generators = _H_GENERATORS + [generate_cp_wfi_timeout]
    return emit_interrupts(test_data, SUITE, "VS", generators)


@add_priv_test_generator("Interrupts", required_extensions=["H", "Sstc"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_vs_sstc(test_data: TestData) -> list[TestChunk]:
    """Interrupts WFI and vstimecmp tests that run in VS-mode."""
    return emit_interrupts(test_data, SUITE, "VS", [generate_cp_wfi, generate_cp_trigger_vsti_sstc])


@add_priv_test_generator("Interrupts", required_extensions=["H"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_vu(test_data: TestData) -> list[TestChunk]:
    """Interrupts tests that run in VU-mode."""
    # VU-mode WFI never waits: it raises virtual instruction with TW = 0, so only test the timeout.
    generators = _H_GENERATORS + [generate_cp_wfi_timeout]
    return emit_interrupts(test_data, SUITE, "VU", generators)


@add_priv_test_generator("Interrupts", required_extensions=["H", "Sstc"], extra_defines=["#define BOOT_TO_SMODE"])
def make_interrupts_vu_vsti_sstc(test_data: TestData) -> list[TestChunk]:
    """Interrupts vstimecmp test that runs in VU-mode."""
    return emit_interrupts(test_data, SUITE, "VU", [generate_cp_trigger_vsti_sstc])
