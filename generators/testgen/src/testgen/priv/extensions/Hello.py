##################################
# priv/extensions/Hello.py
#
# Hello bring-up suite: smoke tests for a new DUT environment.
# SPDX-License-Identifier: Apache-2.0
##################################

"""Bring-up smoke tests for a DUT environment.

One short test per layer of the contract a DUT has to satisfy, in dependency
order, so the first failing file names the thing to fix. Run this before the
certification suites: it finishes in seconds, where a full run takes hours.

Each testcase is named after the macro or value it exercises, so the framework's
own failure message points at the culprit. The suite claims no functional
coverage -- there is no Hello covergroup and no normative rule maps to it.
"""

from testgen.asm.helpers import comment_banner, write_sigupd
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.registry import add_priv_test_generator

_CG = "Hello_cg"

# Distinct, easy-to-spot values: a wrong signature pointer or stride shows up as
# one of these landing in the wrong slot rather than as an opaque mismatch.
_PATTERNS = (0x0000_0000, 0xFFFF_FFFF, 0xAAAA_5555, 0xDEAD_BEEF, 0x0000_00FF, 0x8000_0001)


def _boot(test_data: TestData) -> list[str]:
    """rvmodel_dut_boot, rvmodel_dut_io_init, rvmodel_io_write_str, rvmodel_halt_pass.

    Reaching the first instruction of the test body already proves boot, the entry
    point and the linker script; writing one signature word proves the halt path
    runs the self-check rather than falling off the end.
    """
    reg = test_data.int_regs.get_registers(1)[0]
    lines = [
        comment_banner("Hello: boot", "Reaching here proves boot, the entry point and the linker script"),
        test_data.add_testcase("rvmodel_dut_boot", "cp_boot", _CG),
        f"LI(x{reg}, 0xC0FFEE)",
        write_sigupd(reg, test_data),
    ]
    test_data.int_regs.return_registers([reg])
    return lines


def _signature(test_data: TestData) -> list[str]:
    """The self-check mechanism: signature pointer, stride and region placement."""
    reg = test_data.int_regs.get_registers(1)[0]
    lines = [comment_banner("Hello: signature", "Known values through RVTEST_SIGUPD, in order")]
    for pattern in _PATTERNS:
        lines.extend(
            [
                test_data.add_testcase(f"pattern_{pattern:08x}", "cp_signature", _CG),
                f"LI(x{reg}, {hex(pattern)})",
                write_sigupd(reg, test_data),
            ]
        )
    test_data.int_regs.return_registers([reg])
    return lines


def _trap(test_data: TestData) -> list[str]:
    """Trap entry and return: xtvec install, the trampoline, and the trap signature.

    The handler records mode, cause and xEPC for each trap, so both testcases here
    check the trap words as well as the resumption.
    """
    reg = test_data.int_regs.get_registers(1)[0]
    lines = [
        comment_banner("Hello: trap", "ecall and an illegal instruction, both taken and resumed"),
        test_data.add_testcase("ecall", "cp_trap", _CG),
        "RVTEST_TSBI_ECALL_TEST",
        # 0x00000000 is a guaranteed-illegal encoding on every hart.
        test_data.add_testcase("illegal_instruction", "cp_trap", _CG),
        ".option push",
        ".option norvc",
        ".word 0x00000000",
        ".option pop",
        # Getting here means the handler advanced xEPC past both traps.
        f"LI(x{reg}, 0x7AA97AA9)",
        write_sigupd(reg, test_data),
    ]
    test_data.int_regs.return_registers([reg])
    return lines


def _modes(test_data: TestData) -> list[str]:
    """Privilege transitions through T-SBI, and the trap handler's per-mode save areas.

    An ecall from each mode records that mode in trap signature word 0, so a DUT
    that never leaves M-mode fails here rather than silently running everything
    in M.
    """
    reg = test_data.int_regs.get_registers(1)[0]
    lines = [comment_banner("Hello: modes", "M -> S -> U -> M, with an ecall from each")]
    # A per-mode marker in the signature, so a hart that never left M-mode is caught
    # by the value as well as by the mode recorded in the trap word.
    for mode, guard, marker in (("SMODE", "S_SUPPORTED", 0x1111_0001), ("UMODE", "U_SUPPORTED", 0x1111_0000)):
        lines.extend(
            [
                f"#ifdef {guard}",
                f"RVTEST_TSBI_GOTO_{mode}",
                test_data.add_testcase(f"ecall_from_{mode.lower()}", "cp_modes", _CG),
                "RVTEST_TSBI_ECALL_TEST",
                f"LI(x{reg}, {hex(marker)})",
                write_sigupd(reg, test_data),
                "RVTEST_TSBI_GOTO_MMODE",
                f"#endif // {guard}",
            ]
        )
    test_data.int_regs.return_registers([reg])
    return lines


def _interrupts(test_data: TestData) -> list[str]:
    """The software and external interrupt entry points, and the in-handler clears.

    Machine- and supervisor-level, all taken in M-mode (mideleg is zero). Without
    RVMODEL_SET_SSW_INT or RVMODEL_SET_SEXT_INT the driver raises the S-level ones
    through mip. Enables only the interrupt under test: unmasking all of mie would
    let the reference model take a source the DUT has no hardware for, and the run
    would diverge on a trap the test never asked for.
    """
    r_idle, reg = test_data.int_regs.get_registers(2)
    lines = [comment_banner("Hello: interrupts", "Software and external interrupts, taken then cleared")]
    for kind, guard, bit in (
        ("MSW", "UDB_MSI_INTR_IMPL", "MIP_MSIP"),
        ("MEXT", "UDB_MEI_INTR_IMPL", "MIP_MEIP"),
        ("SSW", "UDB_SSI_INTR_IMPL", "MIP_SSIP"),
        ("SEXT", "UDB_SEI_INTR_IMPL", "MIP_SEIP"),
    ):
        lines.extend(
            [
                test_data.add_testcase(f"rvtest_set_{kind.lower()}_int", "cp_interrupts", _CG),
                f"#if defined({guard}) && defined(STANDARD_SM_SUPPORTED)",
                f"LI(x{reg}, {bit})",
                f"csrw mie, x{reg}    # enable only this interrupt",
                "csrsi mstatus, 8    # mstatus.MIE = 1",
                f"RVTEST_SET_{kind}_INT_M",
                f"RVTEST_IDLE_FOR_INTERRUPT(x{r_idle})",
                f"RVTEST_CLR_{kind}_INT_M",
                "csrci mstatus, 8    # mstatus.MIE = 0",
                "csrw mie, zero",
                f"#endif // {guard}",
            ]
        )
    lines.extend([f"LI(x{reg}, 0x17171717)", write_sigupd(reg, test_data)])
    test_data.int_regs.return_registers([r_idle, reg])
    return lines


def _timer(test_data: TestData) -> list[str]:
    """RVMODEL_MTIMECMP_ADDRESS and the timer set/clear path.

    Writes mtimecmp to zero so the interrupt is pending at once on any hart, however
    slowly its timer ticks; a wrong address shows up as an interrupt that never
    arrives. Only MTIE is enabled, for the reason in _interrupts.
    """
    r_idle, reg = test_data.int_regs.get_registers(2)
    lines = [
        comment_banner("Hello: timer", "Raise the timer interrupt through mtimecmp"),
        test_data.add_testcase("mtimecmp", "cp_timer", _CG),
        "#if defined(UDB_MTI_INTR_IMPL) && defined(STANDARD_SM_SUPPORTED)",
        f"LI(x{reg}, MIP_MTIP)",
        f"csrw mie, x{reg}    # enable only the timer interrupt",
        "csrsi mstatus, 8    # mstatus.MIE = 1",
        "RVTEST_SET_MTIME_INT_M",
        f"RVTEST_IDLE_FOR_INTERRUPT(x{r_idle})",
        "RVTEST_CLR_MTIME_INT_M",
        "csrci mstatus, 8    # mstatus.MIE = 0",
        "csrw mie, zero",
        "#endif // UDB_MTI_INTR_IMPL",
    ]
    test_data.int_regs.return_registers([r_idle, reg])
    return lines


def _access_fault(test_data: TestData) -> list[str]:
    """RVMODEL_ACCESS_FAULT_ADDRESS_LOAD: the address the config promises will fault on a load.

    It defaults to RVMODEL_ACCESS_FAULT_ADDRESS (check_defines.h), and a config may set it alone.

    If it points at mapped memory the load succeeds, no trap is recorded, and the
    trap signature diverges -- which is the whole point of checking it here rather
    than discovering it across a dozen suites later.
    """
    addr, dest = test_data.int_regs.get_registers(2)
    lines = [
        comment_banner("Hello: access fault", "A load from the model's fault address must trap"),
        "#ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD",
        f"LI(x{addr}, RVMODEL_ACCESS_FAULT_ADDRESS_LOAD)",
        f"LI(x{dest}, 0x1BAD0BAD)",
        test_data.add_testcase("rvmodel_access_fault_address", "cp_access_fault", _CG),
        f"lw x{dest}, 0(x{addr})",
        write_sigupd(dest, test_data),
        "#endif // RVMODEL_ACCESS_FAULT_ADDRESS_LOAD",
    ]
    test_data.int_regs.return_registers([addr, dest])
    return lines


def _hpmevent(test_data: TestData) -> list[str]:
    """RVMODEL_HPM_COUNTER, RVMODEL_MHPMEVENT_VAL and RVMODEL_MHPMEVENT_CODE (Sscofpmf).

    Selects the event, clears the counter, runs the driver's event code and records
    whether the counter moved. The reference model counts the fence its driver runs,
    through the event_selectors entry in sail.json.
    """
    addr, reg = test_data.int_regs.get_registers(2)
    lines = [
        comment_banner("Hello: HPM event", "The event code makes the selected counter count"),
        test_data.add_testcase("rvmodel_mhpmevent_code", "cp_hpmevent", _CG),
        "#ifdef SSCOFPMF_SUPPORTED",
        "csrw RVTEST_CSR_MHPMCOUNTER, zero",
        "#if __riscv_xlen == 32",
        f"LI_FIXED_LEN(x{reg}, (RVMODEL_MHPMEVENT_VAL) & 0xFFFFFFFF)",
        f"csrw RVTEST_CSR_MHPMEVENT, x{reg}",
        "csrw RVTEST_CSR_MHPMCOUNTERH, zero",
        f"LI_FIXED_LEN(x{reg}, ((RVMODEL_MHPMEVENT_VAL) >> 32) & 0xFFFFFF)",
        f"csrw RVTEST_CSR_MHPMEVENTH, x{reg}",
        "#else",
        f"LI_FIXED_LEN(x{reg}, RVMODEL_MHPMEVENT_VAL)   # the whole selector, bits 55:32 included",
        f"csrw RVTEST_CSR_MHPMEVENT, x{reg}",
        "#endif",
        f"LA(x{addr}, scratch)",
        f"RVTEST_MHPMEVENT_CODE(x{addr})",
        f"csrr x{reg}, RVTEST_CSR_MHPMCOUNTER",
        "csrw RVTEST_CSR_MHPMEVENT, zero",
        f"snez x{reg}, x{reg}",
        write_sigupd(reg, test_data),
        "#endif // SSCOFPMF_SUPPORTED",
    ]
    test_data.int_regs.return_registers([addr, reg])
    return lines


def _guest(test_data: TestData) -> list[str]:
    """RVMODEL_SET_GUEST_EXT_INT and RVMODEL_CLR_GUEST_EXT_INT, through hgeip bit 1.

    hgeip is read-only, so the platform alone can set it. Records the bit after the set
    and after the clear, polling for at most RVMODEL_INTERRUPT_LATENCY reads each.
    """
    cnt, reg = test_data.int_regs.get_registers(2)

    def poll(want_set: bool) -> list[str]:
        return [
            f"LI(x{cnt}, RVMODEL_INTERRUPT_LATENCY)",
            "1:",
            f"csrr x{reg}, CSR_HGEIP",
            f"andi x{reg}, x{reg}, 2",
            f"{'bnez' if want_set else 'beqz'} x{reg}, 2f",
            f"addi x{cnt}, x{cnt}, -1",
            f"bnez x{cnt}, 1b",
            "2:",
            write_sigupd(reg, test_data),
        ]

    lines = [
        comment_banner("Hello: guest interrupt", "The platform sets and clears hgeip bit 1"),
        "#ifdef RVTEST_SGEI_INTR_IMPL",
        test_data.add_testcase("rvmodel_set_guest_ext_int", "cp_guest", _CG),
        "RVTEST_SET_GUEST_EXT_INT_M(1)",
        *poll(True),
        test_data.add_testcase("rvmodel_clr_guest_ext_int", "cp_guest", _CG),
        "RVTEST_CLR_GUEST_EXT_INT_M(1)",
        *poll(False),
        "#endif // RVTEST_SGEI_INTR_IMPL",
    ]
    test_data.int_regs.return_registers([cnt, reg])
    return lines


@add_priv_test_generator(
    "Hello",
    required_extensions=["Sm"],
    extra_defines=["#define BOOT_TO_MMODE"],
)
def make_hello(test_data: TestData) -> list[TestChunk]:
    """One file per layer, in the order a DUT has to satisfy them."""
    chunks: list[TestChunk] = []
    for name, body in (
        ("boot", _boot),
        ("signature", _signature),
        ("trap", _trap),
        ("modes", _modes),
        ("interrupts", _interrupts),
        ("timer", _timer),
        ("fault", _access_fault),
        ("hpmevent", _hpmevent),
        ("guest", _guest),
    ):
        tc = test_data.begin_test_chunk(split_name=name)
        tc.code = body(test_data)
        chunks.append(test_data.end_test_chunk())
    return chunks
