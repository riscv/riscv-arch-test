##################################
# priv/extensions/Sstvala.py
# Written by : Ayesha Anwar ayesha.anwaar2005@gmail.com
# Sstvala test generator
# ayesha.anwaar2005@gmail.com Apr 2026
# SPDX-License-Identifier: Apache-2.0
##################################

"""Sstvala test generator: traps into S-mode write stval with the faulting address or instruction.

Each exception is raised in S-mode and in U-mode after stval is set to a random value, so a hart that does not write
stval fails, and the S-mode trap handler records stval.  The page faults are raised in S-mode under Sv39 or Sv32.
Shvstvala tests vstval the same way in VS-mode and VU-mode.
"""

from testgen.asm.helpers import comment_banner
from testgen.data.random import random_int
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.exceptions.ExceptionsCommon import (
    generate_illegal_instruction_tests,
    generate_instr_access_fault_tests,
    generate_instr_adr_misaligned_jalr_tests,
    generate_load_access_fault_tests,
    generate_load_address_misaligned_tests,
    generate_store_access_fault_tests,
    generate_store_address_misaligned_tests,
)
from testgen.priv.registry import add_priv_test_generator

covergroup = "Sstvala_cg"


# ---------------------------------------------------------------------------
# Page-fault test infrastructure
#
# Each page-fault test:
#   1. Builds a small page table with an identity superpage for code/data and
#      a single 4 KiB leaf entry for `_VA_PF_PAGE_*`.
#   2. The leaf PTE permissions are chosen to provoke the desired fault:
#         load page fault  – W only (reserved encoding, no R)
#         store page fault – R|X    (no W)
#         instr page fault – R|W    (no X)
#   3. Performs the access in S-mode, then disables translation.
#
# Page-table labels (declared in _generate_page_table_data_section):
#   rvtest_Sroot_pg_tbl  — root PT (emitted by the framework)
#   rvtest_slvl1_pg_tbl  — Sv39 L1 intermediate PT
#   rvtest_slvl0_pg_tbl  — Sv39/Sv32 leaf PT
#   rvtest_pf_data       — physical backing page for the fault VA
# ---------------------------------------------------------------------------

# Virtual address for RV64/Sv39 page-fault tests (canonical, page-aligned)
_VA_PF_PAGE_RV64 = 0x140300000

# Virtual address for RV32/Sv32 page-fault tests (fits in 32 bits, page-aligned)
_VA_PF_PAGE_RV32 = 0xC0300000


def _generate_page_table_data_section() -> list[str]:
    """Inject the additional page-table labels needed by `PTE_SETUP_SV*` macros.

    `rvtest_Sroot_pg_tbl` is already emitted by the framework (RVTEST_DATA_END),
    so we only declare the intermediate Sv39 PT, the shared leaf PT, and the
    physical backing page for the fault VA. All three are 4 KiB and 4 KiB-aligned.
    """
    return [
        "",
        "# Page-table labels for Sstvala page-fault tests (rvtest_Sroot_pg_tbl is",
        "# already declared by the framework). Injected into .data via .pushsection.",
        ".pushsection .data",
        "#ifdef SV39_SUPPORTED",
        ".p2align 12",
        "rvtest_slvl1_pg_tbl: .zero 4096   # Sv39 L1 intermediate PT (unused on Sv32)",
        "#endif  // SV39_SUPPORTED",
        "#if defined(SV39_SUPPORTED) || defined(SV32_SUPPORTED)",
        ".p2align 12",
        "rvtest_slvl0_pg_tbl: .zero 4096   # leaf PT (Sv39/Sv32)",
        ".p2align 12",
        "rvtest_pf_data:      .zero 4096   # physical backing page for the fault VA",
        "#endif  // SV39_SUPPORTED || SV32_SUPPORTED",
        ".popsection",
        "",
    ]


def _pf_identity_map(test_data: TestData) -> list[str]:
    """Identity superpage covering the code/data region.

    RV64/Sv39 uses a 1 GiB superpage (VPN[2], 8-byte PTEs); RV32/Sv32 uses a 4 MiB
    superpage (VPN[1], 4-byte PTEs). Hand-rolled (rather than `SUPERPAGE_PTE_SETUP_SV*`)
    because the framework macro requires the VA to be a constant immediate, but we need
    to map whatever PA the linker chose for `rvtest_code_begin` back to itself.
    """
    pte_reg, tmp_reg, slot_reg = test_data.int_regs.get_registers(3)
    lines = [
        "#ifndef RVMODEL_VA_OFFSET  // otherwise the boot map is used",
        "# Identity superpage for code+data (PC-relative, link-address agnostic)",
        f"auipc x{pte_reg}, 0",
        "#if __riscv_xlen == 64",
        f"LI(x{tmp_reg}, (~((1 << 30) - 1)))",  # 1 GiB alignment mask
        "#else",
        f"LI(x{tmp_reg}, (~((1 << 22) - 1)))",  # 4 MiB alignment mask
        "#endif",
        f"and x{pte_reg}, x{pte_reg}, x{tmp_reg}",  # superpage base PA
        f"srli x{pte_reg}, x{pte_reg}, 12",
        f"slli x{pte_reg}, x{pte_reg}, 10",  # PPN in PTE position
        f"LI(x{tmp_reg}, (PTE_D | PTE_A | PTE_R | PTE_W | PTE_X | PTE_V))",
        f"or x{pte_reg}, x{pte_reg}, x{tmp_reg}",  # leaf PTE value
        f"LA(x{slot_reg}, rvtest_Sroot_pg_tbl)",
        f"LA(x{tmp_reg}, rvtest_code_begin)",
        "#if __riscv_xlen == 64",
        f"srli x{tmp_reg}, x{tmp_reg}, 30",  # VPN[2]
        f"andi x{tmp_reg}, x{tmp_reg}, 0x1FF",
        f"slli x{tmp_reg}, x{tmp_reg}, 3",  # 8 bytes/entry
        f"add x{slot_reg}, x{slot_reg}, x{tmp_reg}",
        f"sd x{pte_reg}, 0(x{slot_reg})",
        "#else",
        f"srli x{tmp_reg}, x{tmp_reg}, 22",  # VPN[1]
        f"andi x{tmp_reg}, x{tmp_reg}, 0x3FF",
        f"slli x{tmp_reg}, x{tmp_reg}, 2",  # 4 bytes/entry
        f"add x{slot_reg}, x{slot_reg}, x{tmp_reg}",
        f"sw x{pte_reg}, 0(x{slot_reg})",
        "#endif",
        "sfence.vma",
        "#endif  // RVMODEL_VA_OFFSET",
    ]
    test_data.int_regs.return_registers([pte_reg, tmp_reg, slot_reg])
    return lines


def _pf_pte_setup_sv39(va: int, pte_flags: str) -> list[str]:
    """Wire up the Sv39 page-table chain that maps `va` to a leaf with `pte_flags`."""
    return [
        f"PTE_SETUP_SV39(rvtest_slvl1_pg_tbl, (PTE_V), {hex(va)}, LEVEL2)",
        f"PTE_SETUP_SV39(rvtest_slvl0_pg_tbl, (PTE_V), {hex(va)}, LEVEL1)",
        f"PTE_SETUP_SV39(rvtest_pf_data, ({pte_flags}), {hex(va)}, LEVEL0)",
        "sfence.vma",
    ]


def _pf_pte_setup_sv32(va: int, pte_flags: str) -> list[str]:
    """Wire up the Sv32 page-table chain that maps `va` to a leaf with `pte_flags`."""
    return [
        f"PTE_SETUP_SV32(rvtest_slvl0_pg_tbl, (PTE_V), {hex(va)}, LEVEL1)",
        f"PTE_SETUP_SV32(rvtest_pf_data, ({pte_flags}), {hex(va)}, LEVEL0)",
        "sfence.vma",
    ]


def _emit_pf_block(
    test_data: TestData,
    *,
    coverpoint: str,
    covergroup: str,
    pte_flags: str,
    instrs_rv64: list[tuple[str, list[str]]],
    instrs_rv32: list[tuple[str, list[str]]],
    section_title: str,
    extra_setup: list[str] | None = None,
) -> list[str]:
    """Emit one page-fault test section.

    `instrs_*` is a list of (testcase_name, asm_lines) pairs for the inner XLEN block.
    The wrapper takes care of SATP setup, identity map, page-table wiring, and tearing
    the VM back down on the way out. Everything runs in S-mode, which the suite boots into.
    """
    extra_setup = extra_setup or []

    def _xlen_block(setup: list[str], pf_setup: list[str], instrs: list[tuple[str, list[str]]]) -> list[str]:
        block: list[str] = [*setup, "sfence.vma", *_pf_identity_map(test_data), *pf_setup]
        for name, asm in instrs:
            block.append(f"\n# Testcase: {name}")
            block.extend(extra_setup)
            block.append(test_data.add_testcase(name, coverpoint, covergroup))
            block.extend(asm)
        block.extend(["RVTEST_SATP_WRITE(x0)", "sfence.vma", ""])
        return block

    lines = [comment_banner(coverpoint, section_title), ""]
    lines.append("#if __riscv_xlen == 64")
    lines.append("#ifdef SV39_SUPPORTED")
    lines.append("# RV64: Sv39")
    lines.extend(_xlen_block(["RVTEST_SATP(sv39)"], _pf_pte_setup_sv39(_VA_PF_PAGE_RV64, pte_flags), instrs_rv64))
    lines.append("#endif  // SV39_SUPPORTED")
    lines.append("#else")
    lines.append("#ifdef SV32_SUPPORTED")
    lines.append("# RV32: Sv32")
    lines.extend(_xlen_block(["RVTEST_SATP(sv32)"], _pf_pte_setup_sv32(_VA_PF_PAGE_RV32, pte_flags), instrs_rv32))
    lines.append("#endif  // SV32_SUPPORTED")
    lines.append("#endif  // xlen")
    return lines


def _generate_load_page_fault_tests(test_data: TestData, covergroup: str) -> list[str]:
    """cp_load_page_fault — W-only PTE → load page fault on lw/ld."""
    addr_reg, data_reg = test_data.int_regs.get_registers(2)

    def _load(mnemonic: str, va: int, suffix: str) -> tuple[str, list[str]]:
        return (
            f"{mnemonic}_load_page_fault_{suffix}",
            [f"LI(x{addr_reg}, {hex(va)})", f"{mnemonic} x{data_reg}, 0(x{addr_reg})"],
        )

    lines = _emit_pf_block(
        test_data,
        coverpoint="cp_load_page_fault",
        covergroup=covergroup,
        pte_flags="PTE_D | PTE_A | PTE_W | PTE_V",
        instrs_rv64=[_load("lw", _VA_PF_PAGE_RV64, "rv64"), _load("ld", _VA_PF_PAGE_RV64, "rv64")],
        instrs_rv32=[_load("lw", _VA_PF_PAGE_RV32, "rv32")],
        section_title="Load Page Fault (W-only PTE, no R)",
        extra_setup=_stval_preset(),
    )
    test_data.int_regs.return_registers([addr_reg, data_reg])
    return lines


def _generate_store_page_fault_tests(test_data: TestData, covergroup: str) -> list[str]:
    """cp_store_page_fault — R|X PTE (no W) → store page fault on sw/sd."""
    addr_reg, data_reg = test_data.int_regs.get_registers(2)

    def _store(mnemonic: str, va: int, value: int, suffix: str) -> tuple[str, list[str]]:
        return (
            f"{mnemonic}_store_page_fault_{suffix}",
            [
                f"LI(x{addr_reg}, {hex(va)})",
                f"LI(x{data_reg}, {hex(value)})",
                f"{mnemonic} x{data_reg}, 0(x{addr_reg})",
            ],
        )

    lines = _emit_pf_block(
        test_data,
        coverpoint="cp_store_page_fault",
        covergroup=covergroup,
        pte_flags="PTE_D | PTE_A | PTE_R | PTE_X | PTE_V",
        instrs_rv64=[
            _store("sw", _VA_PF_PAGE_RV64, 0xDEADBEEF, "rv64"),
            _store("sd", _VA_PF_PAGE_RV64, 0xDEADBEEFDEADBEEF, "rv64"),
        ],
        instrs_rv32=[_store("sw", _VA_PF_PAGE_RV32, 0xDEADBEEF, "rv32")],
        section_title="Store Page Fault (R|X PTE, no W)",
        extra_setup=_stval_preset(),
    )
    test_data.int_regs.return_registers([addr_reg, data_reg])
    return lines


def _generate_instr_page_fault_tests(test_data: TestData, covergroup: str) -> list[str]:
    """cp_instr_page_fault — R|W PTE (no X) → instruction page fault on jalr.

    The jalr uses x1 (ra) as its link register, so ra holds the fall-through
    address; the trap handler resumes there after the instruction page fault
    (advancing past a fetch fault would just re-fault).
    """
    addr_reg = test_data.int_regs.get_register()

    def _jalr(va: int, suffix: str) -> tuple[str, list[str]]:
        return (
            f"jalr_instr_page_fault_{suffix}",
            [f"LI(x{addr_reg}, {hex(va)})", f"jalr x1, 0(x{addr_reg})"],
        )

    lines = _emit_pf_block(
        test_data,
        coverpoint="cp_instr_page_fault",
        covergroup=covergroup,
        pte_flags="PTE_D | PTE_A | PTE_R | PTE_W | PTE_V",
        instrs_rv64=[_jalr(_VA_PF_PAGE_RV64, "rv64")],
        instrs_rv32=[_jalr(_VA_PF_PAGE_RV32, "rv32")],
        section_title="Instruction Page Fault (R|W PTE, no X)",
        extra_setup=_stval_preset(),
    )
    test_data.int_regs.return_registers([addr_reg])
    return lines


def _stval_preset() -> list[str]:
    """Set stval to a random value through T-SBI, which works from S-mode and U-mode."""
    return [f"RVTEST_TSBI_CSR_WRITE(CSR_STVAL, {random_int(32, signed=False):#x})"]


def _exception_tests(test_data: TestData, mode: str) -> list[str]:
    """Access faults, misaligned accesses and fetches, and illegal instructions in S-mode or U-mode.

    Misaligned loads and stores fault only without UDB_MISALIGNED_LDST, and misaligned fetches only without Zca.
    """
    setup = _stval_preset()
    return [
        *(["RVTEST_TSBI_GOTO_UMODE"] if mode == "u" else []),
        *generate_load_access_fault_tests(test_data, covergroup, setup=setup),
        *generate_store_access_fault_tests(test_data, covergroup, setup=setup),
        *generate_instr_access_fault_tests(test_data, covergroup, setup=setup),
        "#ifndef UDB_MISALIGNED_LDST",
        *generate_load_address_misaligned_tests(test_data, covergroup, setup=setup),
        *generate_store_address_misaligned_tests(test_data, covergroup, setup=setup),
        "#endif",
        "#ifndef ZCA_SUPPORTED",
        *generate_instr_adr_misaligned_jalr_tests(test_data, covergroup, setup=setup),
        "#endif",
        *generate_illegal_instruction_tests(test_data, covergroup, setup=setup),
        *(["RVTEST_TSBI_GOTO_SMODE"] if mode == "u" else []),
    ]


@add_priv_test_generator(
    "Sstvala",
    required_extensions=["Sstvala"],
    march_extensions=["S"],
    extra_defines=["#define BOOT_TO_SMODE"],
)
def make_sstvala(test_data: TestData) -> list[TestChunk]:
    """Generate tests for Sstvala coverpoints.  Exceptions reach the S-mode handler through the boot delegation."""
    test_chunks: list[TestChunk] = []
    # One file per mode, because the ExceptionsCommon testcase labels do not name the mode
    for mode in ("s", "u"):
        tc = test_data.new_test_chunk(test_chunks, mode)
        tc.code.extend(_exception_tests(test_data, mode))
    tc = test_data.new_test_chunk(test_chunks, "page_fault")
    tc.code.extend(_generate_page_table_data_section())
    tc.code.extend(_generate_load_page_fault_tests(test_data, covergroup))
    tc.code.extend(_generate_store_page_fault_tests(test_data, covergroup))
    tc.code.extend(_generate_instr_page_fault_tests(test_data, covergroup))
    test_chunks.append(test_data.end_test_chunk())
    return test_chunks
