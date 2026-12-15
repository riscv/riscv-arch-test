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
from testgen.asm.helpers import comment_banner, gated, unless_required, write64_csr, write_sigupd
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
# Interrupts that RVTEST_SET_<int>_INT raises with a CSR write (mip, sip or hvip), directly or through
# T-SBI, so an enabled one is taken right after that write (or the T-SBI xRET) and its xEPC is checked.
# SSI and SEI may be raised through the platform (RVMODEL_SET_SSW_INT, RVMODEL_SET_SEXT_INT), and MSI,
# MTI and MEI always are, so they become pending after an unspecified delay.
csr_raised_ints = reg_ints | vs_ints | {"LCOFI": 13, "STI": 5}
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
    # cp_wfi timer: timer macro, ie (name, mask), ip (csr, name, mask), stce.  The generators that run cp_wfi
    # require the timer, as those that run cp_wfi_vsti and cp_trigger_vsti_sstc require H and Sstc
    wfi: dict
    deleg: list[str]  # default delegation setup before each case, which needs S-mode
    hie: bool = False  # also write the enables to hie, which holds the VS-level enables that sie cannot reach

    @property
    def covergroup(self) -> str:
        """Covergroup that samples this suite's testcases."""
        return f"Interrupts_{self.group}_cg" if self.group else "Interrupts_cg"


Generator = Callable[[TestData, list[TestChunk], InterruptSuite, str], None]


def write_ie(test_data: TestData, suite: InterruptSuite, reg: int, comment: str) -> list[str]:
    """Write x``reg`` to the suite's enable CSR and, with H, to hie, whose VS-level bits share their positions."""
    lines = [f"csrw {suite.ie}, x{reg} # {suite.ie} = {comment}"]
    if suite.hie:
        lines += gated([f"csrw hie, x{reg} # hie = {comment}"], unless_required(test_data, "H_SUPPORTED"))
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


def int_xepc_arm(reg: int) -> list[str]:
    """Make the trap handler record xEPC in the trap signature entry of each interrupt.

    Emit right before the CSR write or xRET that enables an interrupt that is already pending (or the
    CSR write that raises an enabled one). Such an interrupt must be taken before the next instruction
    (norm:intr_mip_mie_xret_csrwr), so its xEPC is the same on every hart. Interrupts that arrive after
    an unspecified delay must not be taken while armed. The rule is new in Priv 1.12, so earlier harts
    may take the interrupt a few instructions later and are not checked.
    """
    return [
        "#ifdef SM1P12P0_OR_LATER_SUPPORTED",
        f"LA(x{reg}, rvtest_int_xepc)",
        f"SREG x{reg}, 0(x{reg}) # arm: the trap handler records the xEPC of interrupts",
        "#endif // SM1P12P0_OR_LATER_SUPPORTED",
    ]


def int_xepc_label(test_data: TestData) -> str:
    """Label of the instruction after the current testcase's checked CSR write or xRET (see int_xepc_checked)."""
    return f"{test_data.current_testcase_label}_xepc"


def int_xepc_checked(test_data: TestData, reg: int, lines: list[str], checked: bool = True) -> list[str]:
    """Check the xEPC of the interrupts that ``lines`` enable or raise: arm the check before them (int_xepc_arm),
    and after them place int_xepc_label, where those interrupts are taken, and disarm. The handler of one returns
    there and its xRET enables the next, which is taken there too. An interrupt taken in the two instructions
    before the disarming store records its late xEPC, and a later one records 0, so both mismatch. ``lines``
    alone if not ``checked``.
    """
    if not checked:
        return lines
    return [
        *int_xepc_arm(reg),
        *lines,
        f"{int_xepc_label(test_data)}: # an interrupt enabled by the previous instruction is taken here",
        "#ifdef SM1P12P0_OR_LATER_SUPPORTED",
        f"LA(x{reg}, rvtest_int_xepc)",
        f"SREG x0, 0(x{reg}) # disarm",
        "#endif // SM1P12P0_OR_LATER_SUPPORTED",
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
        bit = int_bit[int_type]
        # enable only this interrupt (fires), then every interrupt except this one (does not fire)
        for enable, ie_val in [("only", 1 << bit), ("others", STANDARD_INTERRUPT_BITS & ~(1 << bit))]:
            # A CSR write raises these, so an enabled one is taken right after it: check its xEPC
            checked = enable == "only" and int_type in csr_raised_ints
            case = [
                *gated(suite.deleg, unless_required(test_data, "S_SUPPORTED")),
                f"LI(x{tmp_reg}, {status['mask']:#x})",
                f"csrs {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = 1",
                f"LI(x{tmp_reg}, {ie_val})",
                *write_ie(test_data, suite, tmp_reg, f"{int_type} {enable}"),
                test_data.add_testcase(
                    f"priv_{priv}_{int_type}_{ie}_{enable}",
                    label_coverpoint(suite, "cp_enable_one", priv, int_type) if enable == "only" else "cp_enable_zero",
                    suite.covergroup,
                ),
                *mode_enter(suite, priv),
                *int_xepc_checked(
                    test_data, tmp_reg, [f"RVTEST_SET_{macro}_INT_{flavor(priv)} # Set the interrupt"], checked
                ),
                f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait for interrupt to fire",
                f"RVTEST_CLR_{macro}_INT_{flavor(priv)} # Clear the interrupt if the interrupt handler hasn't done so",
                *mode_exit(suite, priv),
            ]
            tc.code += [*gated(case, unless_required(test_data, guard_symbol(int_type))), ""]
        if suite.hie and priv in ("VS", "VU") and int_type in vs_ints:
            case = [
                *gated(suite.deleg, unless_required(test_data, "S_SUPPORTED")),
                f"LI(x{tmp_reg}, {1 << bit:#x})",
                f"csrw hideleg, x{tmp_reg} # hideleg delegates {int_type} to VS-mode",
                f"LI(x{tmp_reg}, 0x22) # SIE, SPIE",
                f"csrs vsstatus, x{tmp_reg} # vsstatus.SIE = 1",
                f"LI(x{tmp_reg}, {status['mask']:#x})",
                f"csrs {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = 1",
                f"LI(x{tmp_reg}, {~(1 << bit)})",
                *write_ie(test_data, suite, tmp_reg, f"{int_type} others"),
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
            ]
            tc.code += [*gated(case, unless_required(test_data, guard_symbol(int_type))), ""]

    test_data.int_regs.return_register(tmp_reg)


def _raise(test_data: TestData, raised: list[str], pair: list[str], op: str, priv: str) -> list[str]:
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
            lines += gated([line], unless_required(test_data, guard_symbol(int_type)))
    return lines


def _enable_pair(
    test_data: TestData, suite: InterruptSuite, reg: int, value: int, pair: list[str], priv: str
) -> list[str]:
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
    hie_lines = gated(
        [tsbi_call_or_direct(f"csrw hie, x{reg} # hie = {value:#x}", flavor(priv))],
        unless_required(test_data, "H_SUPPORTED"),
    )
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
    vs_pairs: bool | None = None,
) -> None:
    """Raise pairs of interrupts so the higher priority one is taken first.

    ``vary`` is the CSR that distinguishes the pair: "ip" (pair pending, all enabled), "ie" (all pending,
    pair enabled), or "mideleg" (pair pending and enabled, one of the pair delegated). With H, the "ip" cases of
    the S-mode suite are repeated with hideleg delegating each nonempty subset of the pair's VS-level members to
    VS-mode, with vsstatus.SIE = 1. HS-mode takes an undelegated member first. A delegated member is taken only
    when the test runs in VS-mode or VU-mode.

    With ``vs_pairs`` False, only the pairs without a VS-level interrupt are raised. With True, only the pairs
    with one, in their own test file, so a generator that requires H can raise them.
    """
    ie = suite.ie
    status = suite.status
    csr = {"ip": suite.ip, "ie": ie, "mideleg": "mideleg"}[vary]
    ######################################
    coverpoint = f"cp_priority_{csr}"
    ######################################
    split_name = f"priority_{csr}_{priv}{'_vs' if vs_pairs else ''}"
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
    if vs_pairs is not None:
        pairs = [pair for pair in pairs if any(int_type in vs_ints for int_type in pair) == vs_pairs]
    for first, second in pairs:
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
                    f"LI(x{tmp_reg}, {1 << int_bit[deleg]:#x})",
                    f"csrw mideleg, x{tmp_reg} # mideleg = {deleg}",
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
            # The instruction that enables the pending pair is last, so they are arbitrated together and
            # taken in priority order, before the next instruction. It is the write to the enable CSR
            # (through T-SBI below the CSR's mode, so the T-SBI xRET enables them). In the boot mode,
            # the pending flavor also runs with the global enable (mstatus.MIE or sstatus.SIE) written last.
            for last in ["ie", "status"] if vary == "ip" and priv == suite.boot and not hideleg else ["ie"]:
                case_name = bin_name if last == "ie" else f"{bin_name}_status_last"
                if last == "ie":
                    setup = [
                        f"LI(x{tmp_reg}, {status_mask:#x})",
                        f"csrs {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = 1",
                        f"LI(x{tmp_reg}, 0)",
                        *write_ie(test_data, suite, tmp_reg, "0"),
                    ]
                    enable = [
                        f"LI(x{tmp_reg}, {ie_after})",
                        *_enable_pair(test_data, suite, tmp_reg, ie_after, pair, priv),
                    ]
                else:
                    setup = [
                        f"LI(x{tmp_reg}, {status_mask:#x})",
                        f"csrc {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = 0",
                        f"LI(x{tmp_reg}, {ie_after})",
                        *write_ie(test_data, suite, tmp_reg, f"{ie_after:#x}"),
                    ]
                    enable = [
                        f"LI(x{tmp_reg}, {status_mask:#x})",
                        f"csrs {status['csr']}, x{tmp_reg} # {status['csr']}.{status['field']} = 1",
                    ]
                case = [
                    *gated(deleg_lines, unless_required(test_data, "S_SUPPORTED")),
                    *hideleg_lines,
                    *setup,
                    *mode_enter(suite, priv),
                    *_raise(test_data, raised, pair, "SET", priv),
                    f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait until every raised interrupt is pending",
                    test_data.add_testcase(case_name, _priority_label(suite, coverpoint, priv, pair), suite.covergroup),
                    tsbi_call_or_direct(f"csrr x{check_reg}, {suite.ip}", flavor(priv)),
                    *(
                        gated(
                            [
                                tsbi_call_or_direct(f"csrr x{tmp_reg}, hip", flavor(priv)),
                                f"or x{check_reg}, x{check_reg}, x{tmp_reg} # the VS-level pending bits are in hip",
                            ],
                            unless_required(test_data, "H_SUPPORTED"),
                        )
                        if suite.hie
                        else []
                    ),
                    f"LI(x{tmp_reg}, {raised_mask:#x})",
                    f"and x{check_reg}, x{check_reg}, x{tmp_reg} # raised interrupts that are pending",
                    write_sigupd(check_reg, test_data),
                    *int_xepc_checked(test_data, tmp_reg, enable),
                    *_raise(test_data, raised, pair, "CLR", priv),
                    *mode_exit(suite, priv),
                    *hideleg_clear,
                ]
                case = gated(case, unless_required(test_data, guard_symbol(second)))
                tc.code += [*gated(case, unless_required(test_data, guard_symbol(first))), ""]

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


def generate_cp_xret_same_mode(
    test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str
) -> None:
    """xRET from the boot mode back to itself restores the global enable from xPIE.

    One interrupt is pending and enabled in the enable CSR, but masked by mstatus.MIE = 0 (sstatus.SIE = 0).
    With xPIE = 1 the xRET enables it, so it is taken at the xRET's target, the next instruction
    (norm:intr_mip_mie_xret_csrwr). With xPIE = 0 it stays masked. VS-level interrupts are never taken
    in M-mode, so Interrupts_Sm records no interrupt for them.
    """

    ######################################
    coverpoint = "cp_xret_same_mode"
    ######################################
    m = suite.boot == "M"
    csr = suite.status["csr"]
    xie, xpie, xpp = ("MIE", "MPIE", "MPP") if m else ("SIE", "SPIE", "SPP")
    xepc, xret = ("mepc", "mret") if m else ("sepc", "sret")
    ie_bit, pie_bit, pp_bits = (0x8, 0x80, 0x1800) if m else (0x2, 0x20, 0x100)
    tc = test_data.new_test_chunk(test_chunks, f"xret_same_mode_{priv}")
    tc.section_header = comment_banner(
        coverpoint,
        f"{xret} to {priv}-mode with {csr}.{xie} = 0, {xpie} = 0/1 and one pending interrupt enabled in {suite.ie}",
    )
    tmp_reg = test_data.int_regs.get_register()

    for int_type in suite.types:
        macro = int_macro[int_type]
        for pie in [0, 1]:
            case_name = f"priv_{priv}_{int_type}_{xpie.lower()}_{pie}"
            case = [
                *gated(suite.deleg, unless_required(test_data, "S_SUPPORTED")),
                f"LI(x{tmp_reg}, {ie_bit:#x})",
                f"csrc {csr}, x{tmp_reg} # {csr}.{xie} = 0",
                f"LI(x{tmp_reg}, {1 << int_bit[int_type]:#x})",
                *write_ie(test_data, suite, tmp_reg, f"{int_type} only"),
                test_data.add_testcase(case_name, coverpoint, suite.covergroup),
                f"RVTEST_SET_{macro}_INT_{priv} # pending, masked by {csr}.{xie} = 0",
                f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait until the interrupt is pending",
                f"LI(x{tmp_reg}, {pie_bit:#x})",
                f"{'csrs' if pie else 'csrc'} {csr}, x{tmp_reg} # {csr}.{xpie} = {pie}",
                f"LI(x{tmp_reg}, {pp_bits:#x})",
                f"csrs {csr}, x{tmp_reg} # {csr}.{xpp} = {priv}",
                *(
                    []
                    if m
                    else gated(
                        [f"LI(x{tmp_reg}, 0x80)", f"csrc hstatus, x{tmp_reg} # hstatus.SPV = 0: sret stays in HS-mode"],
                        unless_required(test_data, "H_SUPPORTED"),
                    )
                ),
                f"LA(x{tmp_reg}, {int_xepc_label(test_data)})",
                f"csrw {xepc}, x{tmp_reg} # {xret} to the next instruction",
                *int_xepc_checked(test_data, tmp_reg, [f"{xret} # {csr}.{xie} = {xpie} = {pie}"]),
                f"RVTEST_CLR_{macro}_INT_{priv} # Clear the interrupt if the handler hasn't done so",
            ]
            tc.code += [*gated(case, unless_required(test_data, guard_symbol(int_type))), ""]

    test_data.int_regs.return_register(tmp_reg)


def generate_cp_undeleg(test_data: TestData, test_chunks: list[TestChunk], suite: InterruptSuite, priv: str) -> None:
    """A delegation write that takes back a pending, enabled interrupt.

    Interrupts_Sm in M-mode delegates one S-level interrupt with mideleg, and Interrupts in HS-mode one
    VS-level interrupt with hideleg, so the pending interrupt is not taken in the current mode. Clearing
    the delegation bit makes it a pending, enabled interrupt of the current mode, which is taken before
    the next instruction (norm:intr_mip_mie_xret_csrwr).
    """

    m = suite.boot == "M"
    deleg_csr, deleg_guard = ("mideleg", "S_SUPPORTED") if m else ("hideleg", "H_SUPPORTED")
    ######################################
    coverpoint = f"cp_undeleg_{deleg_csr}"
    ######################################
    csr = suite.status["csr"]
    xie, ie_bit = ("MIE", 0x8) if m else ("SIE", 0x2)
    # mideleg delegates the S-level interrupts (SEI raised through mip.SEIP, as in cp_priority);
    # hideleg delegates the VS-level ones
    types = ["MIP_SEIP", "STI", "SSI", "LCOFI"] if m else list(vs_ints)
    # mie gets only bits 15:0, which hold every interrupt this test raises.  Bits 16 and up are platform,
    # custom or AIA local interrupts, and with mstatus.MIE = 1 an always-pending one would be taken.  sie and
    # hie bits 16 and up are read-only zero unless delegated, so they get all 1s.
    ie_val = f"{STANDARD_INTERRUPT_BITS:#x}" if m else "-1"
    ie_desc = ie_val if m else "1s"
    tc = test_data.new_test_chunk(test_chunks, f"undeleg_{deleg_csr}_{priv}")
    tc.section_header = comment_banner(
        coverpoint,
        f"Clear the {deleg_csr} bit of a pending interrupt enabled by {suite.ie} = {ie_desc} and {csr}.{xie} = 1 in "
        f"{priv}-mode",
    )
    tmp_reg = test_data.int_regs.get_register()

    body = []
    for int_type in types:
        macro = int_macro[int_type]
        case_name = f"priv_{priv}_{int_type}"
        case = [
            f"LI(x{tmp_reg}, {1 << int_bit[int_type]:#x})",
            f"csrw {deleg_csr}, x{tmp_reg} # {deleg_csr} = {int_type}",
            f"LI(x{tmp_reg}, {ie_val})",
            *write_ie(test_data, suite, tmp_reg, ie_desc),
            f"LI(x{tmp_reg}, {ie_bit:#x})",
            f"csrs {csr}, x{tmp_reg} # {csr}.{xie} = 1",
            test_data.add_testcase(case_name, coverpoint, suite.covergroup),
            f"RVTEST_SET_{macro}_INT_{priv} # pending, but delegated below {priv}-mode",
            f"RVTEST_IDLE_FOR_INTERRUPT(x{tmp_reg}) # Wait until the interrupt is pending",
            *int_xepc_checked(test_data, tmp_reg, [f"csrw {deleg_csr}, zero # {int_type} is now taken in {priv}-mode"]),
            f"RVTEST_CLR_{macro}_INT_{priv} # Clear the interrupt if the handler hasn't done so",
        ]
        body += [*gated(case, unless_required(test_data, guard_symbol(int_type))), ""]
    tc.code += gated(body, unless_required(test_data, deleg_guard))

    test_data.int_regs.return_register(tmp_reg)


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
                *gated(suite.deleg, unless_required(test_data, "S_SUPPORTED")),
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
                "",
            ]

    test_data.int_regs.return_registers([addr_reg, tmp_reg])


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
        *gated(suite.deleg, unless_required(test_data, "S_SUPPORTED")),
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
    tc.code += ["csrw hideleg, zero", ""]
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
        guard = priv == "U" and tw == 0 and unless_required(test_data, "S_SUPPORTED") is not None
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
