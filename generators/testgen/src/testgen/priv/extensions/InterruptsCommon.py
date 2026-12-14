##################################
# priv/extensions/InterruptsCommon.py
#
# Shared interrupt test generation for the Interrupts suite.
# David_Harris@hmc.edu 6 September 2026
# SPDX-License-Identifier: Apache-2.0
##################################


"""Shared interrupt test generators"""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations, product

from testgen.asm.csr import write_stce
from testgen.asm.helpers import comment_banner, write64_csr, write_sigupd
from testgen.asm.tsbi import tsbi_call, tsbi_call_or_direct
from testgen.asm.wait import wait_loop, wait_loop_arm
from testgen.constants import STANDARD_INTERRUPT_BITS
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk

machine_ints = {"MEI": 11, "MTI": 7, "MSI": 3}
supervisor_ints = {"LCOFI": 13, "SEI": 9, "STI": 5, "SSI": 1}
# Interrupts raised by writing a pending bit directly instead of through the platform (cp_trigger_reg)
reg_ints = {"MIP_SEIP": 9, "MIP_SSIP": 1, "SIP_SSIP": 1, "SIP_LCOFIP": 13}
# STI raised through stimecmp with menvcfg.STCE = 1, and with STCE = 0, where the same stimecmp
# write must not raise it (cp_trigger_sti_sstc)
sstc_ints = {"SSTC_STCE0": 5, "SSTC_STCE1": 5}
# VS-level interrupts, raised through hvip. They trap to HS-mode unless hideleg delegates them to VS-mode.
vs_ints = {"VSEI": 10, "VSTI": 6, "VSSI": 2}
# mip/mie bit position of every interrupt type
int_bit = machine_ints | supervisor_ints | reg_ints | sstc_ints | vs_ints
# Guard symbol and coverpoint for types that do not use the UDB_<int>_INTR_IMPL / cp_trigger defaults
int_guard = {"MIP_SEIP": "UDB_SEI_INTR_IMPL", "MIP_SSIP": "UDB_SSI_INTR_IMPL", "SIP_SSIP": "UDB_SSI_INTR_IMPL"}
int_guard |= {"LCOFI": "SSCOFPMF_SUPPORTED", "SIP_LCOFIP": "SSCOFPMF_SUPPORTED"}
int_guard |= {name: "SSTC_SUPPORTED" for name in sstc_ints}
# H makes every hvip bit writable, so each VS-level interrupt can be raised whenever H is implemented
int_guard |= {name: "H_SUPPORTED" for name in vs_ints}
# sip.LCOFIP writes land in the plain cp_trigger cross; the other register writes have their own crosses.
int_coverpoint = {
    "MIP_SEIP": "cp_trigger_reg_mip_seip",
    "MIP_SSIP": "cp_trigger_reg_mip_ssip",
    "SIP_SSIP": "cp_trigger_reg_sip_ssip",
}
int_coverpoint |= {name: "cp_trigger_sti_sstc" for name in sstc_ints}


def label_coverpoint(
    suite: "InterruptSuite", coverpoint: str, priv: str, int_type: str = "", delegated: bool = False
) -> str:
    """Coverpoint for a testcase: ``coverpoint``, or ``<coverpoint>_tsbi`` when ``priv`` cannot raise the
    interrupt itself. T-SBI then raises it, and it is taken on the xret back to the test. Keep this in sync
    with the tsbi ignore_bins in Interrupts_coverage.svh.
    """
    lower = priv != suite.boot
    # U-mode, VS-mode, and VU-mode can raise the same interrupts. Only M-mode and HS-mode write hvip, so
    # in these modes T-SBI raises the VS-level interrupts.
    below_s = priv in ("U", "VS", "VU")
    if suite.boot == "M":  # Interrupts_Sm
        tsbi = {
            "cp_trigger": (lower and int_type in ("MSI", "MTI"))
            or (below_s and int_type in ("STI", "LCOFI", "SIP_LCOFIP", *vs_ints))
            or (priv == "S" and int_type in ("LCOFI", "SIP_LCOFIP") and not delegated),
            "cp_trigger_sti_sstc": below_s and int_type == "SSTC_STCE1",
            "cp_enable_one": (lower and int_type in ("MSI", "MTI", "STI", "LCOFI"))
            or (below_s and int_type in vs_ints),
            "cp_priority_mip": lower,
            "cp_priority_mie": lower,
            "cp_priority_mideleg": lower,
        }
    else:  # Interrupts
        tsbi = {
            "cp_trigger": below_s and int_type in ("STI", "LCOFI", "SIP_LCOFIP", *vs_ints),
            "cp_trigger_sti_sstc": below_s and int_type == "SSTC_STCE1",
            "cp_enable_one": int_type in ("STI", "LCOFI") or (below_s and int_type in vs_ints),
            "cp_priority_sip": lower,
            "cp_priority_sie": lower,
        }
    return f"{coverpoint}_tsbi" if tsbi.get(coverpoint, False) else coverpoint


def guard_symbol(int_type: str) -> str:
    """Preprocessor symbol that must be defined for ``int_type`` to be raised on the target."""
    return int_guard.get(int_type, f"UDB_{int_type}_INTR_IMPL")


# <name> in the RVTEST_SET/CLR_<name>_INT_<priv> macros (tests/env/utils.h) for each interrupt type.
# M-mode cases use the _M macros to set and to clear. These call the platform hooks directly, without T-SBI.
int_macro = {"MEI": "MEXT", "MTI": "MTIME", "MSI": "MSW", "SEI": "SEXT", "STI": "STIME", "SSI": "SSW"}
int_macro |= {name: name for name in ["LCOFI", *reg_ints, *sstc_ints]}
int_macro |= {"VSEI": "VSEXT", "VSTI": "VSTIME", "VSSI": "VSSW"}

# Modes below M, named as in RVTEST_TSBI_GOTO_<mode>MODE (S is HS-mode with H)
lower_modes = ["S", "U", "VS", "VU"]


def flavor(priv: str) -> str:
    """Mode suffix of the RVTEST_SET/CLR_<name>_INT_<mode> macros and CSR accesses for a test in ``priv``.

    VS-mode and VU-mode use the U-mode form. In VS-mode, the S-level CSR names access the VS CSRs, so
    the HS-mode and M-mode interrupt CSRs need T-SBI.
    """
    return "U" if priv in ("VS", "VU") else priv


@dataclass(frozen=True)
class InterruptSuite:
    """Per-suite setup shared by the interrupt coverpoint generators."""

    group: str  # covergroup Interrupts_<group>_cg and test file prefix, or "" for Interrupts_cg
    boot: str  # mode the suite boots into and returns to after each case
    types: list[str]  # interrupts raised by cp_enable
    priority_types: list[str]  # interrupts paired by cp_priority
    ip: str  # pending CSR
    ie: str  # enable CSR
    status: dict  # global enable written in the boot mode: csr, mask, field
    wfi: dict  # cp_wfi timer: guard, timer macro, ie (name, mask), ip (csr, name, mask), stce
    deleg: list[str]  # default delegation setup before each case
    hie: bool = False  # also write the enables to hie, which holds the VS-level enables that sie cannot reach

    @property
    def covergroup(self) -> str:
        """Covergroup that samples this suite's testcases."""
        return f"Interrupts_{self.group}_cg" if self.group else "Interrupts_cg"


Generator = Callable[[TestData, list[TestChunk], InterruptSuite, str], None]


def write_ie(suite: InterruptSuite, reg: int, comment: str) -> list[str]:
    """Write x``reg`` to the suite's enable CSR and, with H, to hie, whose VS-level bits share their positions."""
    lines = [f"csrw {suite.ie}, x{reg} # {suite.ie} = {comment}"]
    if suite.hie:
        lines += ["#ifdef H_SUPPORTED", f"csrw hie, x{reg} # hie = {comment}", "#endif // H_SUPPORTED"]
    return lines


def mode_enter(suite: InterruptSuite, priv: str) -> list[str]:
    """Switch from the suite's boot mode into ``priv``.

    Cases can go in different test files, and each file starts in the boot mode, so every case enters
    ``priv`` itself. Clobbers a0 only.
    """
    if priv == suite.boot:
        return []
    return [f"RVTEST_TSBI_GOTO_{priv}MODE # enter {priv}-mode"]


def mode_exit(suite: InterruptSuite, priv: str) -> list[str]:
    """Return from ``priv`` to the suite's boot mode at the end of a chunk. Clobbers a0 only."""
    if priv == suite.boot:
        return []
    return [f"RVTEST_TSBI_GOTO_{suite.boot}MODE # return to {suite.boot}-mode"]


def hideleg_vs_target(hideleg: int, int_type: str, mode: int, sie: int, reg: int) -> tuple[list[str], list[str]]:
    """Return the open and close lines for a case where hideleg delegates int_type to VS-mode.

    The open sets vstvec.MODE = mode and vsstatus.SIE = sie. It also writes a nonzero value to vstval, because an
    interrupt taken into VS-mode must set vstval to zero. The close sets hideleg, vstvec.MODE, vsstatus.SIE and
    vsstatus.SPIE back to their boot values. If hideleg = 0, both lists are empty."""
    if not hideleg:
        return [], []
    modecmd = "csrs" if mode == 1 else "csrc"
    siecmd = "csrs" if sie == 1 else "csrc"
    return [
        f"#ifdef UDB_VSTVEC_MODES_{mode}",
        f"auipc x{reg}, 0 # nonzero valid address",
        f"csrw vstval, x{reg} # vstval = nonzero",
        f"LI(x{reg}, {1 << int_bit[int_type]:#x})",
        f"csrw hideleg, x{reg} # hideleg delegates {int_type} to VS-mode",
        f"LI(x{reg}, 1)",
        f"{modecmd} vstvec, x{reg} # vstvec.mode = {mode}",
        f"LI(x{reg}, 0x22) # SIE, SPIE",
        f"{siecmd} vsstatus, x{reg} # vsstatus.SIE = {sie}",
    ], [
        "csrw hideleg, zero # hideleg = 0",
        # Boot sets vstvec.MODE = 0 when direct mode is supported, else 1
        *(
            ["#ifdef UDB_VSTVEC_MODES_0", f"LI(x{reg}, 1)", f"csrc vstvec, x{reg} # vstvec.mode = 0", "#endif"]
            if mode == 1
            else []
        ),
        f"LI(x{reg}, 0x22) # SIE, SPIE",
        f"csrc vsstatus, x{reg} # vsstatus.SIE = SPIE = 0",
        "#endif // UDB_VSTVEC_MODES",
    ]


def generate_cp_enable(test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str) -> None:
    """Raise each interrupt with only its enable bit set, then with every enable bit but its own.

    cp_enable_zero_vs: in VS-mode and VU-mode, the S-mode suite also raises each VS-level interrupt with these
    settings: hideleg delegates the interrupt to VS-mode, vsstatus.SIE = 1, and all enable bits are set except the
    bit of the interrupt. The interrupt must not be taken, and it must stay pending in vsip.
    """

    ######################################
    banner = "cp_enable_one / cp_enable_zero"
    ######################################
    ie = suite.ie
    status = suite.status
    tc = test_data.new_test_chunk(test_chunks, f"enable_{priv}")
    tc.section_header = comment_banner(
        banner,
        f"Enable each interrupt in {priv} mode with {status['csr']}.{status['field']} = 1, {ie} = only/others",
    )
    tmp_reg = test_data.int_regs.get_register()

    for int_type in suite.types:
        macro = int_macro[int_type]
        guard = guard_symbol(int_type)
        bit = int_bit[int_type]
        # enable only this interrupt (fires), then every interrupt except this one (does not fire)
        for enable, ie_val in [("only", 1 << bit), ("others", STANDARD_INTERRUPT_BITS & ~(1 << bit))]:
            tc.code += [
                f"#ifdef {guard}",
                *suite.deleg,
                f"LI(x{tmp_reg}, {status['mask']:#x})",
                f"csrs {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = 1",
                f"LI(x{tmp_reg}, {ie_val})",
                *write_ie(suite, tmp_reg, f"{int_type} {enable}"),
                test_data.add_testcase(
                    f"priv_{priv}_{int_type}_{ie}_{enable}",
                    label_coverpoint(suite, "cp_enable_one", priv, int_type) if enable == "only" else "cp_enable_zero",
                    suite.covergroup,
                ),
                *mode_enter(suite, priv),
                f"RVTEST_SET_{macro}_INT_{flavor(priv)} # Set the interrupt",
                f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait for interrupt to fire",
                f"RVTEST_CLR_{macro}_INT_{flavor(priv)} # Clear the interrupt if the interrupt handler hasn't done so",
                *mode_exit(suite, priv),
                f"#endif // {guard}",
                "",
            ]
        if suite.hie and priv in ("VS", "VU") and int_type in vs_ints:
            tc.code += [
                f"#ifdef {guard}",
                *suite.deleg,
                f"LI(x{tmp_reg}, {1 << bit:#x})",
                f"csrw hideleg, x{tmp_reg} # hideleg delegates {int_type} to VS-mode",
                f"LI(x{tmp_reg}, 0x22) # SIE, SPIE",
                f"csrs vsstatus, x{tmp_reg} # vsstatus.SIE = 1",
                f"LI(x{tmp_reg}, {status['mask']:#x})",
                f"csrs {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = 1",
                f"LI(x{tmp_reg}, {~(1 << bit)})",
                *write_ie(suite, tmp_reg, f"{int_type} others"),
                test_data.add_testcase(
                    f"priv_{priv}_{int_type}_{ie}_others_hideleg", "cp_enable_zero_vs", suite.covergroup
                ),
                *mode_enter(suite, priv),
                f"RVTEST_SET_{macro}_INT_{flavor(priv)} # Set the interrupt",
                f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # It must not be taken",
                *mode_exit(suite, priv),
                f"csrr x{tmp_reg}, vsip # The interrupt must be pending in vsip",
                write_sigupd(tmp_reg, test_data),
                f"RVTEST_CLR_{macro}_INT_{suite.boot}",
                "csrw hideleg, zero # hideleg = 0",
                f"LI(x{tmp_reg}, 0x22) # SIE, SPIE",
                f"csrc vsstatus, x{tmp_reg} # vsstatus.SIE = SPIE = 0",
                f"#endif // {guard}",
                "",
            ]

    test_data.int_regs.return_register(tmp_reg)


def _raise(raised: list[str], pair: list[str], op: str, priv: str) -> list[str]:
    """RVTEST_<op>_<int>_INT_<priv> lines (op = SET or CLR) for every interrupt in ``raised``.

    The caller already guards both members of ``pair``. For vary = "ie", ``raised`` also has every other
    interrupt. Each of those gets its own guard, so a target without that interrupt (for example an
    S-level interrupt without S-mode) does not use a macro or handler routine that it does not have.
    """
    lines = []
    for int_type in raised:
        line = f"RVTEST_{op}_{int_macro[int_type]}_INT_{flavor(priv)} # {op} {int_type}"
        if int_type in pair:
            lines.append(line)
        else:
            lines += [f"#ifdef {guard_symbol(int_type)}", line, f"#endif // {guard_symbol(int_type)}"]
    return lines


def _enable_pair(suite: InterruptSuite, reg: int, value: int, pair: list[str], priv: str) -> list[str]:
    """Write x``reg`` to the enable CSR from ``priv`` and, with H in the S suite, to hie.

    One write must enable both members of the pair, so the higher-priority one is taken first. When both
    are in the same CSR, the other CSR is written first. When one is in sie and the other in hie, one
    T-SBI csrs of mie enables both. sie and hie are 0 before the write.
    """
    ie_line = tsbi_call_or_direct(f"csrw {suite.ie}, x{reg} # {suite.ie} = {value:#x}", flavor(priv))
    if not suite.hie:
        return [ie_line]
    if _split_pair(suite, pair):
        # the case is already inside the H_SUPPORTED guard of its VS-level member
        mask = value & sum(1 << int_bit[int_type] for int_type in suite.types)
        return [
            f"LI(x{reg}, {mask:#x})",
            tsbi_call(f"csrs mie, x{reg} # mie |= {mask:#x}: sie and hie at once"),
        ]
    hie_lines = [
        "#ifdef H_SUPPORTED",
        tsbi_call_or_direct(f"csrw hie, x{reg} # hie = {value:#x}", flavor(priv)),
        "#endif // H_SUPPORTED",
    ]
    return [ie_line, *hie_lines] if pair[0] in vs_ints else [*hie_lines, ie_line]


def _split_pair(suite: InterruptSuite, pair: list[str]) -> bool:
    """With H in the S suite, whether one member of ``pair`` is enabled in sie and the other in hie."""
    in_hie = [int_type in vs_ints for int_type in pair]
    return suite.hie and any(in_hie) and not all(in_hie)


def _priority_label(suite: InterruptSuite, coverpoint: str, priv: str, pair: list[str]) -> str:
    """Coverpoint for a priority testcase. An S-mode test enables a split pair through T-SBI
    (_enable_pair), so coverage records it on the mret in <coverpoint>_split_tsbi.
    """
    if priv == suite.boot and _split_pair(suite, pair):
        return f"{coverpoint}_split_tsbi"
    return label_coverpoint(suite, coverpoint, priv)


def generate_cp_priority(
    test_data: TestData,
    test_chunks: list[TestChunk],
    suite: InterruptSuite,
    priv: str,
    vary: str,
    *,
    split_vs: bool = False,
) -> None:
    """Raise pairs of interrupts so the higher priority one is taken first.

    ``vary`` is the CSR that distinguishes the pair: "ip" (pair pending, all enabled), "ie" (all pending,
    pair enabled), or "mideleg" (pair pending and enabled, one of the pair delegated). With H, the "ip" cases of
    the S-mode suite are repeated with hideleg delegating each nonempty subset of the pair's VS-level members to
    VS-mode, with vsstatus.SIE = 1. HS-mode takes an undelegated member first. A delegated member is taken only
    when the test runs in VS-mode or VU-mode.

    With ``split_vs``, the pairs that include a VS-level interrupt go in their own test file.
    """
    ie = suite.ie
    status = suite.status
    csr = {"ip": suite.ip, "ie": ie, "mideleg": "mideleg"}[vary]
    ######################################
    coverpoint = f"cp_priority_{csr}"
    ######################################
    split_name = f"priority_{csr}_{priv}"
    title = (
        f"Priority of pairs of interrupts distinguished by {csr} in {priv} mode that are otherwise enabled and pending"
    )
    tc = test_data.new_test_chunk(test_chunks, split_name)
    tc.section_header = comment_banner(coverpoint, title)
    tmp_reg, check_reg = test_data.int_regs.get_registers(2)

    types = suite.priority_types
    if vary == "mideleg":
        # H makes the VS-level bits of mideleg read-only one, so only pairs of other interrupts vary it
        types = [int_type for int_type in types if int_type not in vs_ints]
    # Also set sstatus.SIE, so an S-mode test takes the delegated member
    status_mask = status["mask"] | 0x22 if vary == "mideleg" else status["mask"]
    # Only S-level interrupts can be delegated; the register-triggered ones share their bit positions
    supervisor_bits = supervisor_ints.values()
    delegatable = []
    for int_type in types:
        if int_bit[int_type] in supervisor_bits:
            delegatable.append(int_type)
    pairs = list(combinations(types, 2))
    if split_vs:
        pairs.sort(key=lambda pair: any(int_type in vs_ints for int_type in pair))
    for first, second in pairs:
        if split_vs and tc.split_name == split_name and (first in vs_ints or second in vs_ints):
            tc = test_data.new_test_chunk(test_chunks, f"{split_name}_vs")
            tc.section_header = comment_banner(coverpoint, title)
        pair = [first, second]
        # ie: everything is pending and only the pair is enabled; otherwise only the pair is pending
        raised = types if vary == "ie" else pair
        # ie: enable only the pair; otherwise enable everything
        ie_after = (1 << int_bit[first]) | (1 << int_bit[second]) if vary == "ie" else STANDARD_INTERRUPT_BITS
        raised_mask = sum({1 << int_bit[int_type] for int_type in raised})
        # mideleg: one case per delegatable member of the pair, delegating that member;
        # otherwise a single case with nothing delegated
        delegations: list[str | None] = [m for m in pair if m in delegatable] if vary == "mideleg" else [None]
        # hideleg: 0, then each nonempty subset of the VS-level members (the case is already guarded by H_SUPPORTED)
        hidelegs = [0]
        if vary == "ip" and suite.hie:
            vs_bits = [1 << int_bit[int_type] for int_type in pair if int_type in vs_ints]
            hidelegs += [sum(bits) for r in range(1, len(vs_bits) + 1) for bits in combinations(vs_bits, r)]
        for deleg, hideleg in product(delegations, hidelegs):
            deleg_lines = suite.deleg
            bin_name = f"priv_{priv}_{first}_{second}"
            if deleg is not None:
                deleg_lines = [
                    "#ifdef S_SUPPORTED",
                    f"LI(x{tmp_reg}, {1 << int_bit[deleg]:#x})",
                    f"csrw mideleg, x{tmp_reg} # mideleg = {deleg}",
                    "#endif // S_SUPPORTED",
                ]
                bin_name += f"_deleg_{deleg}"
            hideleg_lines, hideleg_clear = [], []
            if hideleg:
                hideleg_lines = [
                    f"LI(x{tmp_reg}, {hideleg:#x})",
                    f"csrw hideleg, x{tmp_reg} # hideleg = {hideleg:#x}",
                    f"LI(x{tmp_reg}, SSTATUS_SIE)",
                    f"csrs vsstatus, x{tmp_reg} # vsstatus.SIE = 1",
                ]
                hideleg_clear = [
                    "csrw hideleg, zero # hideleg = 0",
                    f"LI(x{tmp_reg}, 0x22) # SIE, SPIE",
                    f"csrc vsstatus, x{tmp_reg} # vsstatus.SIE = SPIE = 0",
                ]
                bin_name += f"_hideleg_{hideleg:03x}"
            tc.code += [
                f"#ifdef {guard_symbol(first)}",
                f"#ifdef {guard_symbol(second)}",
                *deleg_lines,
                *hideleg_lines,
                f"LI(x{tmp_reg}, {status_mask:#x})",
                f"csrs {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = 1",
                f"LI(x{tmp_reg}, 0)",
                *write_ie(suite, tmp_reg, "0"),
                *mode_enter(suite, priv),
                *_raise(raised, pair, "SET", priv),
                f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait until every raised interrupt is pending",
                test_data.add_testcase(bin_name, _priority_label(suite, coverpoint, priv, pair), suite.covergroup),
                tsbi_call_or_direct(f"csrr x{check_reg}, {suite.ip}", flavor(priv)),
                *(
                    [
                        "#ifdef H_SUPPORTED",
                        tsbi_call_or_direct(f"csrr x{tmp_reg}, hip", flavor(priv)),
                        f"or x{check_reg}, x{check_reg}, x{tmp_reg} # the VS-level pending bits are in hip",
                        "#endif // H_SUPPORTED",
                    ]
                    if suite.hie
                    else []
                ),
                f"LI(x{tmp_reg}, {raised_mask:#x})",
                f"and x{check_reg}, x{check_reg}, x{tmp_reg} # raised interrupts that are pending",
                write_sigupd(check_reg, test_data),
                # Enable last, so the pending interrupts are taken in priority order
                f"LI(x{tmp_reg}, {ie_after})",
                *_enable_pair(suite, tmp_reg, ie_after, pair, priv),
                *_raise(raised, pair, "CLR", priv),
                *mode_exit(suite, priv),
                *hideleg_clear,
                f"#endif // {guard_symbol(second)}",
                f"#endif // {guard_symbol(first)}",
                "",
            ]

    test_data.int_regs.return_registers([tmp_reg, check_reg])


def generate_cp_priority_pending(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """Priority of pending interrupts: pair pending, all enabled."""
    generate_cp_priority(test_data, test_chunks, suite, priv, "ip")


def generate_cp_priority_enable(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """Priority of enabled interrupts: all pending, pair enabled."""
    generate_cp_priority(test_data, test_chunks, suite, priv, "ie")


def generate_cp_wfi(test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str) -> None:
    """WFI waits for a timer interrupt whether or not the interrupt is globally enabled.

    Not for U-mode when S-mode is implemented: U-mode WFI then traps after a bounded time (cp_wfi_timeout).
    Not for VU-mode either, where WFI with mstatus.TW = 0 always raises a virtual-instruction exception.
    VS-mode WFI waits with hstatus.VTW = 0 (cp_wfi_vs).
    """

    ######################################
    coverpoint = "cp_wfi"
    ######################################
    wfi = suite.wfi
    boot = suite.boot
    status = suite.status
    ie_name, ie_mask = wfi["ie"]
    ip_csr, _, ip_mask = wfi["ip"]
    tc = test_data.new_test_chunk(test_chunks, f"wfi_{priv}")
    tc.section_header = comment_banner(
        coverpoint,
        f"WFI until the timer interrupt in {priv} mode with {status['csr']}.{status['field']} = 0/1",
    )
    if priv == "U":
        # With S-mode, U-mode WFI traps after a bounded time; without it, WFI_U_MODE says whether it is legal at all
        tc.code.append("#if !defined(S_SUPPORTED) && defined(UDB_WFI_U_MODE) // U-mode WFI waits only without S")
    addr_reg, tmp_reg = test_data.int_regs.get_registers(2)

    # mstatus.TW only affects modes below M, so sweep it in M-mode where it must not matter
    for tw in [0, 1] if priv == "M" else [0]:
        for enable in [0, 1]:
            twcmd = "csrs" if tw == 1 else "csrc"
            enablecmd = "csrs" if enable == 1 else "csrc"
            # The interrupt is taken unless it is masked in the boot mode itself (M with MIE = 0, or the
            # S-mode suite with SIE = 0); lower modes take it regardless of the global enable.
            taken = enable == 1 or priv != boot
            tc.code += [
                f"#ifdef {wfi['guard']}",
                *suite.deleg,
                *(write_stce(test_data, True, boot) if wfi["stce"] else []),
                f"LI(x{tmp_reg}, 0x200000)",
                tsbi_call_or_direct(f"{twcmd} mstatus, x{tmp_reg} # mstatus.TW = {tw}", boot),
                *(write_vtw(tmp_reg, False, boot) if priv == "VS" else []),
                f"LI(x{tmp_reg}, {status['mask']:#x})",
                f"{enablecmd} {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = {enable}",
                f"LI(x{tmp_reg}, {ie_mask:#x})",
                f"csrw {suite.ie}, x{tmp_reg} # {suite.ie}.{ie_name} = 1",
                test_data.add_testcase(
                    f"priv_{priv}_tw_{tw}_{status['field']}_{enable}",
                    # Interrupts_Sm_cg records M-mode WFI in cp_wfi_m; both groups record VS-mode WFI in cp_wfi_vs
                    {"M": "cp_wfi_m", "VS": "cp_wfi_vs"}.get(priv, coverpoint),
                    suite.covergroup,
                ),
                *mode_enter(suite, priv),
                *wait_loop_arm(test_data, addr_reg, tmp_reg),
                f"RVTEST_SET_{wfi['timer']}_INT_SOON_{flavor(priv)} # timer interrupt after RVMODEL_TIMER_INT_SOON_DELAY",
                # WFI can return before the timer fires (it can be a no-op), so repeat it until the interrupt
                # arrives. A masked interrupt is not taken, so then the loop checks the pending bit.
                *wait_loop(test_data, tmp_reg, ["wfi"], None if taken else (ip_csr, ip_mask)),
                f"RVTEST_CLR_{wfi['timer']}_INT_{flavor(priv)} # Clear the timer interrupt",
                *mode_exit(suite, priv),
                f"#endif // {wfi['guard']}",
                "",
            ]

    test_data.int_regs.return_registers([addr_reg, tmp_reg])
    if priv == "U":
        tc.code.append("#endif // !S_SUPPORTED && UDB_WFI_U_MODE")


def generate_cp_wfi_vsti(test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str) -> None:
    """WFI wakes up for a VS-level timer interrupt (VSTI) when hie.VSTIE = 1.

    WFI must wake up for all values of hideleg.VSTI and of the global interrupt enable of the waiting mode. The boot
    mode sets vstimecmp (Sstc) to cause VSTI. mstatus.TW = 0 and hstatus.VTW = 0, so WFI does not trap.

    - HS-mode waits with sstatus.SIE = 0 or 1. It takes VSTI only if hideleg.VSTI = 0 and sstatus.SIE = 1.
    - VS-mode waits with vsstatus.SIE = 0 or 1. It takes VSTI unless hideleg.VSTI = 1 and vsstatus.SIE = 0.
    - M-mode waits with mstatus.MIE = 0 or 1. It never takes VSTI, because mideleg.VSTI is read-only one.

    If VSTI is not taken, the wait loop stops when the interrupt is pending: hip.VSTIP in HS-mode, vsip.STIP in
    VS-mode, and mip.VSTIP in M-mode.
    """

    ######################################
    coverpoint = {"S": "cp_wfi_vsti", "VS": "cp_wfi_vsti_vs", "M": "cp_wfi_vsti_m"}[priv]
    ######################################
    boot = suite.boot
    # Global interrupt enable of the waiting mode. The boot mode writes it.
    status = {"csr": "vsstatus", "mask": 0x22, "field": "SIE"} if priv == "VS" else suite.status
    pending = {"S": ("hip", 0x40), "VS": ("sip", 0x20), "M": ("mip", 0x40)}[priv]
    tc = test_data.new_test_chunk(test_chunks, f"wfi_{priv}")
    tc.section_header = comment_banner(
        coverpoint,
        f"WFI in {priv} mode wakes up for VSTI. hie.VSTIE = 1, hideleg.VSTI = 0/1,"
        f" {status['csr']}.{status['field']} = 0/1",
    )
    addr_reg, tmp_reg = test_data.int_regs.get_registers(2)
    tc.code += [
        "#ifdef H_SUPPORTED",
        "#ifdef SSTC_SUPPORTED",
        *suite.deleg,
        f"csrw {suite.ie}, zero # Only hie.VSTIE is set below",
        *write_stce(test_data, True, boot),
        *write_stce(test_data, True, boot, henvcfg=True),
        f"LI(x{tmp_reg}, 0x200000)",
        tsbi_call_or_direct(f"csrc mstatus, x{tmp_reg} # mstatus.TW = 0", boot),
        *(write_vtw(tmp_reg, False, boot) if priv == "VS" else []),
        # vstimecmp has no reset value. Set it to all 1s, so VSTIP stays clear until a case sets the timer.
        f"RVTEST_CLR_VSSTC_INT_{boot}",
    ]
    for deleg in (0, 1):
        for enable in (0, 1):
            taken = {"S": not deleg and enable, "VS": not deleg or enable, "M": False}[priv]
            tc.code += [
                f"LI(x{tmp_reg}, {'MIP_VSTIP' if deleg else 0})",
                f"csrw hideleg, x{tmp_reg} # hideleg.VSTI = {deleg}",
                f"LI(x{tmp_reg}, {status['mask']:#x})",
                f"{'csrs' if enable else 'csrc'} {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = {enable}",
                f"LI(x{tmp_reg}, MIP_VSTIP)",
                f"csrw hie, x{tmp_reg} # hie.VSTIE = 1",
                test_data.add_testcase(
                    f"priv_{priv}_hideleg_{deleg}_{status['field']}_{enable}", coverpoint, suite.covergroup
                ),
                # Arm the wait loop before the boot mode sets vstimecmp. VS-mode can take VSTI before its wait
                # starts, and that trap releases the loop.
                *wait_loop_arm(test_data, addr_reg, tmp_reg),
                f"RVTEST_SET_VSSTC_INT_SOON_{boot} # VSTI after RVMODEL_TIMER_INT_SOON_DELAY",
                *mode_enter(suite, priv),
                # WFI can return before VSTI occurs, and WFI can be a no-op. Thus, repeat WFI until VSTI occurs.
                # If VSTI is not taken, the loop stops when VSTI is pending.
                *wait_loop(test_data, tmp_reg, ["wfi"], None if taken else pending),
                *mode_exit(suite, priv),
                f"RVTEST_CLR_VSSTC_INT_{boot}",
                "csrw hie, zero",
                f"LI(x{tmp_reg}, {status['mask']:#x})",
                f"csrc {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = 0",
                "",
            ]
    tc.code += ["csrw hideleg, zero", "#endif // SSTC_SUPPORTED", "#endif // H_SUPPORTED", ""]
    test_data.int_regs.return_registers([addr_reg, tmp_reg])


# cp_trigger_vsti_htimedelta cases: (name, htimedelta, vstimecmp, hideleg.VSTI).
# In each case, time < vstimecmp but (time + htimedelta) mod 2^64 >= vstimecmp. Thus VSTI is pending only because
# htimedelta is not zero. This is true while time < 2^60.
_HTIMEDELTA_CASES = (("pos", 1 << 60, 1 << 60, 0), ("neg", -(1 << 60), 1 << 63, 1))


def generate_cp_trigger_vsti_sstc(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """VSTI through vstimecmp. As for STI in cp_trigger_sti_sstc, vstimecmp = 0 raises the interrupt at once.

    With hie.VSTIE = 1, VS-mode takes it as STI when hideleg.VSTI = 1, and HS-mode takes it as VSTI otherwise. The
    boot mode (HS or M) writes vstimecmp. VS-mode writes stimecmp, which is vstimecmp in VS-mode. For U-mode and
    VU-mode, HS-mode writes vstimecmp and then enters the mode. HS-mode takes an undelegated VSTI with
    sstatus.SIE = 1. M-mode does not take VSTI, so Interrupts_Sm enters VS-mode. U-mode does not take a delegated
    VSTI, because V = 0.
    """

    ######################################
    coverpoint = "cp_trigger_vsti_sstc"
    ######################################
    boot = suite.boot
    in_vs = priv == "VS"
    tc = test_data.new_test_chunk(test_chunks, f"trigger_vsti_sstc_{priv}")
    tc.section_header = comment_banner(
        coverpoint,
        "With menvcfg.STCE = henvcfg.STCE = 1 and hie.VSTIE = 1, set "
        + ("stimecmp = 0 in VS-mode" if in_vs else f"vstimecmp = 0 in {boot}-mode, then run in {priv}-mode")
        + " x hideleg.VSTI = 0/1",
    )
    tmp_reg = test_data.int_regs.get_register()
    tc.code += [
        "#ifdef H_SUPPORTED",
        "#ifdef SSTC_SUPPORTED",
        *write_stce(test_data, True, boot),
        *write_stce(test_data, True, boot, henvcfg=True),
        f"LI(x{tmp_reg}, SSTATUS_SIE)",
        f"csrs vsstatus, x{tmp_reg} # vsstatus.SIE = 1",
        # vstimecmp has no reset value. All 1s keeps VSTIP clear until a case writes 0.
        f"RVTEST_CLR_VSSTC_INT_{boot}",
    ]
    for deleg in (0, 1):
        # Mode the test runs in while VSTIP is pending
        target = priv if priv != boot else "S" if boot == "S" and not deleg else "VS"
        enable = [f"LI(x{tmp_reg}, MIP_VSTIP)", f"csrw hie, x{tmp_reg} # hie.VSTIE = 1"]
        tc.code += [
            f"LI(x{tmp_reg}, {'MIP_VSTIP' if deleg else 0})",
            f"csrw hideleg, x{tmp_reg} # hideleg.VSTI = {deleg}",
        ]
        if in_vs:
            # vstimecmp is all 1s here, so VSTI cannot fire before VS-mode writes stimecmp
            tc.code += [
                *enable,
                *mode_enter(suite, "VS"),
                test_data.add_testcase(f"priv_{priv}_hideleg_{deleg}", f"{coverpoint}_vs", suite.covergroup),
                "#if __riscv_xlen == 32",
                "csrw stimecmph, zero",
                "#endif",
                "csrw stimecmp, zero # stimecmp is vstimecmp in VS-mode",
            ]
        else:
            tc.code += [
                test_data.add_testcase(
                    f"priv_{priv}_hideleg_{deleg}",
                    coverpoint if priv == boot else f"{coverpoint}_tsbi",
                    suite.covergroup,
                ),
                f"RVTEST_SET_VSSTC_INT_{boot} # vstimecmp = 0",
                *enable,
                *(["csrsi sstatus, SSTATUS_SIE"] if target == "S" else []),
                *mode_enter(suite, target),
            ]
        tc.code += [
            f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait for interrupt to fire",
            *mode_exit(suite, target),
            *(["csrci sstatus, SSTATUS_SIE"] if target == "S" else []),
            "csrw hie, zero",
            f"RVTEST_CLR_VSSTC_INT_{boot}",
            "",
        ]
    if priv == boot == "S":
        # Set hie.VSTIE only after htimedelta and vstimecmp have their final values
        tc.code.append(
            comment_banner(
                "cp_trigger_vsti_htimedelta",
                "menvcfg.STCE = henvcfg.STCE = 1 and vsstatus.SIE = 1. Set htimedelta and vstimecmp, then hie.VSTIE.\n"
                "Case 1: hideleg.VSTI = 0, htimedelta = vstimecmp = 2^60, sstatus.SIE = 1. HS-mode takes VSTI (cause 6).\n"
                "Case 2: hideleg.VSTI = 1, htimedelta = -2^60, vstimecmp = 2^63. VS-mode takes STI (cause 5).",
            )
        )
        for name, delta, compare, deleg in _HTIMEDELTA_CASES:
            target = "VS" if deleg else "S"
            tc.code += [
                f"LI(x{tmp_reg}, {'MIP_VSTIP' if deleg else 0})",
                f"csrw hideleg, x{tmp_reg} # hideleg.VSTI = {deleg}",
                *write64_csr("htimedelta", delta, tmp_reg),
                *write64_csr("vstimecmp", compare, tmp_reg),
                f"LI(x{tmp_reg}, MIP_VSTIP)",
                f"csrw hie, x{tmp_reg} # hie.VSTIE = 1",
                test_data.add_testcase(
                    f"htimedelta_{name}_hideleg_{deleg}", "cp_trigger_vsti_htimedelta", suite.covergroup
                ),
                *(["csrsi sstatus, SSTATUS_SIE"] if target == "S" else []),
                *mode_enter(suite, target),
                f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait for interrupt to fire",
                *mode_exit(suite, target),
                *(["csrci sstatus, SSTATUS_SIE"] if target == "S" else []),
                "csrw hie, zero",
                f"RVTEST_CLR_VSSTC_INT_{boot}",
                "",
            ]
        tc.code += write64_csr("htimedelta", 0, tmp_reg)
    tc.code += [
        "csrw hideleg, zero",
        f"LI(x{tmp_reg}, SSTATUS_SIE)",
        f"csrc vsstatus, x{tmp_reg} # vsstatus.SIE = 0",
        *write_stce(test_data, False, boot, henvcfg=True),
        *write_stce(test_data, False, boot),
        "#endif // SSTC_SUPPORTED",
        "#endif // H_SUPPORTED",
        "",
    ]
    test_data.int_regs.return_register(tmp_reg)


def write_vtw(reg: int, vtw: bool, boot: str) -> list[str]:
    """Set or clear hstatus.VTW from the boot mode."""
    return [
        f"LI(x{reg}, HSTATUS_VTW)",
        tsbi_call_or_direct(f"{'csrs' if vtw else 'csrc'} hstatus, x{reg} # hstatus.VTW = {int(vtw)}", boot),
    ]


# (mstatus.TW, hstatus.VTW) cases of cp_wfi_timeout in each mode, and the coverpoint of each case.  None leaves
# VTW alone.  Below M, TW = 1 makes WFI time out and raise illegal instruction.  U-mode WFI also times out with
# TW = 0 when S-mode is implemented.  VS-mode WFI with TW = 0 and VTW = 1 times out and raises virtual
# instruction; with VTW = 0 it waits (cp_wfi_vs).  VU-mode WFI with TW = 0 raises virtual instruction whatever
# VTW is.
_WFI_TIMEOUT_CASES = {
    "S": [(1, None, "cp_wfi_timeout")],
    "U": [(1, None, "cp_wfi_timeout"), (0, None, "cp_wfi_timeout_tw_zero")],
    "VS": [(1, False, "cp_wfi_timeout_vs"), (1, True, "cp_wfi_timeout_vs"), (0, True, "cp_wfi_timeout_vs_vtw_one")],
    "VU": [
        (1, False, "cp_wfi_timeout_vu"),
        (1, True, "cp_wfi_timeout_vu"),
        (0, False, "cp_wfi_timeout_vu"),
        (0, True, "cp_wfi_timeout_vu"),
    ],
}


def generate_cp_wfi_timeout(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """With nothing pending, WFI below M-mode times out and traps (see _WFI_TIMEOUT_CASES)."""

    ######################################
    coverpoint = "cp_wfi_timeout"
    ######################################
    status = suite.status
    ie_name, ie_mask = suite.wfi["ie"]
    tc = test_data.new_test_chunk(test_chunks, f"wfi_timeout_{priv}")
    tc.section_header = comment_banner(
        coverpoint,
        f"WFI timeout in {priv} mode with {status['csr']}.{status['field']} = 0/1 x {suite.ie}.{ie_name} = 0/1",
    )
    tmp_reg = test_data.int_regs.get_register()

    for tw, vtw, case_coverpoint in _WFI_TIMEOUT_CASES[priv]:
        twcmd = "csrs" if tw == 1 else "csrc"
        # U-mode WFI only times out with TW = 0 when S-mode exists
        guard = priv == "U" and tw == 0
        vtw_name = "" if vtw is None else f"_vtw_{int(vtw)}"
        for enable in [0, 1]:
            for ie in [0, 1]:
                enablecmd = "csrs" if enable == 1 else "csrc"
                tc.code += [
                    *(["#ifdef S_SUPPORTED"] if guard else []),
                    f"LI(x{tmp_reg}, 0x200000)",
                    tsbi_call_or_direct(f"{twcmd} mstatus, x{tmp_reg} # mstatus.TW = {tw}", suite.boot),
                    *([] if vtw is None else write_vtw(tmp_reg, vtw, suite.boot)),
                    f"LI(x{tmp_reg}, {status['mask']:#x})",
                    f"{enablecmd} {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = {enable}",
                    f"LI(x{tmp_reg}, {ie * ie_mask:#x})",
                    f"csrw {suite.ie}, x{tmp_reg} # {suite.ie}.{ie_name} = {ie}",
                    test_data.add_testcase(
                        f"priv_{priv}_tw_{tw}{vtw_name}_{status['field']}_{enable}_{ie_name}_{ie}",
                        case_coverpoint,
                        suite.covergroup,
                    ),
                    *mode_enter(suite, priv),
                    "wfi # nothing is pending, so this times out and traps",
                    *mode_exit(suite, priv),
                    *([] if vtw is None else write_vtw(tmp_reg, False, suite.boot)),
                    *(["#endif // S_SUPPORTED"] if guard else []),
                    "",
                ]

    test_data.int_regs.return_register(tmp_reg)


def emit_interrupts(
    test_data: TestData, suite: InterruptSuite, priv: str, generators: list[Generator]
) -> list[TestChunk]:
    """Run each coverpoint generator for one privilege mode."""
    test_chunks: list[TestChunk] = []
    for generate in generators:
        generate(test_data, test_chunks, suite, priv)

    test_chunks.append(test_data.end_test_chunk())
    # Prefix split names with the group so each group's test files start with its name
    if suite.group:
        for tc in test_chunks:
            if tc.split_name is not None:
                tc.split_name = f"{suite.group}_{tc.split_name}"
    return test_chunks


# Pending and enable CSRs that hold the VS-level interrupt bits, with the bit offset of their view: vsip and vsie
# hold VSSI, VSTI and VSEI one bit lower, as SSI, STI and SEI
IP_CSRS = (("mip", 0), ("hvip", 0), ("hip", 0), ("vsip", 1))
IE_CSRS = (("mie", 0), ("hie", 0), ("vsie", 1))
# csrw, csrs and csrc: csrrw, csrrs and csrrc with rd = x0
ALIAS_OPS = ("csrw", "csrs", "csrc")
# The written bits, in mip positions: each VS-level interrupt alone, and all three
ALIAS_BITS = (("vssi", 0x4), ("vsti", 0x40), ("vsei", 0x400), ("vs", 0x444))
# Bits read back, in mip positions; the VS views are shifted right by one
ALIAS_MASK = 0x1444
VS_ALIAS_MASK = 0x222


def alias_readback(test_data: TestData, csrs: tuple[str, ...], check_reg: int, mask_reg: int, mode: str) -> list[str]:
    """Read each CSR, keep the VS-level and SGEI bits of its view, and check them."""
    lines = []
    for csr in csrs:
        mask = VS_ALIAS_MASK if csr.startswith("vs") else ALIAS_MASK
        lines.extend(
            [
                tsbi_call_or_direct(f"csrr x{check_reg}, {csr}", mode),
                f"LI(x{mask_reg}, {mask:#x})",
                f"and x{check_reg}, x{check_reg}, x{mask_reg}",
                write_sigupd(check_reg, test_data),
            ]
        )
    return lines


def alias_write_tests(
    test_data: TestData,
    covergroup: str,
    coverpoint: str,
    writers: tuple[tuple[str, int], ...],
    source: str,
    readers: tuple[str, ...],
    mode: str,
    hideleg_values: tuple[tuple[str, int], ...],
    write_in_vs: bool = False,
) -> list[str]:
    """
    Write each VS-level interrupt bit, and all three, through each writer CSR with csrw, csrs and csrc, starting
    with the bits clear and set in source (hvip for the pending bits, hie for the enable bits), and read back
    every reader.  With write_in_vs the write runs in VS-mode, where sip and sie are vsip and vsie.  Clobbers
    hideleg, hvip and hie.
    """
    # a0 and a1 carry T-SBI calls
    val_reg, check_reg, mask_reg = test_data.int_regs.get_registers(3, exclude_regs=[10, 11])
    lines = []
    for hname, hideleg in hideleg_values:
        lines.extend([f"LI(x{val_reg}, {hideleg:#x})", f"csrw hideleg, x{val_reg}"])
        for (csr, shift), op, (bname, bits), start in product(writers, ALIAS_OPS, ALIAS_BITS, (0, 1)):
            name = f"{csr}_{op}_{bname}_{'set' if start else 'clear'}" + (f"_hideleg_{hname}" if hname else "")
            lines.extend(
                [
                    "csrw hvip, zero",
                    "csrw hie, zero",
                    *([f"LI(x{val_reg}, {bits:#x})", f"csrw {source}, x{val_reg}"] if start else []),
                    f"LI(x{val_reg}, {bits >> shift:#x})",
                    *(["RVTEST_TSBI_GOTO_VSMODE"] if write_in_vs else []),
                    test_data.add_testcase(name, coverpoint, covergroup),
                    f"{op} {csr}, x{val_reg}",
                    *(["RVTEST_TSBI_GOTO_SMODE"] if write_in_vs else []),
                    *alias_readback(test_data, readers, check_reg, mask_reg, mode),
                ]
            )
    lines.extend(["csrw hideleg, zero", "csrw hvip, zero", "csrw hie, zero"])
    test_data.int_regs.return_registers([val_reg, check_reg, mask_reg])
    return lines
