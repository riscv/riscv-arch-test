##################################
# priv/extensions/HCommon.py
#
# Shared test generation for the hypervisor suites.
# David_Harris@hmc.edu 24 September 2026
# SPDX-License-Identifier: Apache-2.0
##################################

"""Shared definitions and test generation for the hypervisor suites."""

from collections.abc import Callable
from dataclasses import dataclass

from testgen.asm.csr import (
    clear_conditional_bits,
    csr_access_test,
    csr_walk_test,
    gen_csr_read_sigupd,
    gen_csr_write_sigupd,
)
from testgen.asm.helpers import comment_banner, gated, write_sigupd
from testgen.constants import STANDARD_INTERRUPT_BITS
from testgen.data.random import random_int
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.PrivCommon import (
    S_SSTATUS_MASK,
    addr_csr_tests,
    pmm_access_unchecked,
    pmm_legal_values,
    pmm_warl_fields,
)
from testgen.priv.extensions.sv.generate import guest_translation_setup, guest_translation_teardown, per_xlen
from testgen.priv.extensions.sv.page_tables import SV_MODES, PteFlags, SvMode, write_pte


@dataclass(frozen=True)
class HCsr:
    """A hypervisor CSR and how the access and walk tests treat it.

    mask: bits whose readback is checked (None checks all bits)
    masked: write only the mask bits, because other bits are WLRL or otherwise unsafe to write
    zero: the CSR need only hold zero, so the access test checks the readback only after writing zero and after
        clearing every bit, and the walk test skips it
    vaddr: the CSR holds a virtual address, which it may legalize when invalid, so the walk test writes only valid
        addresses (addr_csr_tests)
    gate: preprocessor condition under which the CSR exists
    warl_fields: WARL fields with reserved encodings, as for csr_walk_test
    legal_values: legal values of WARL fields, as for csr_walk_test
    access_unchecked: unchecked_bits of the access test, as for csr_access_test
    setup, restore: lines before and after the test that make the CSR accessible or its value visible
    nonzero: semantics-test initialization is guaranteed to read back a nonzero value
    asm: the operand instructions use when the assembler does not know the name (an encoding.h constant)
    """

    name: str
    mask: int | None = None
    masked: bool = False
    zero: bool = False
    vaddr: bool = False
    gate: str | None = None
    warl_fields: tuple[tuple, ...] = ()
    legal_values: dict[str, list[tuple[int, str | None]]] | None = None
    access_unchecked: tuple[tuple[int, str], ...] = ()
    setup: tuple[str, ...] = ()
    restore: tuple[str, ...] = ()
    asm: str = ""
    nonzero: bool = False

    @property
    def operand(self) -> str:
        return self.asm or self.name


# hstatus fields checked by the access and walk tests
HSTATUS_MASK = (
    (0 << 5)  # VSBE not yet supported by Sail; test in EndianH
    | (1 << 6)  # GVA:   Guest Virtual Address
    | (1 << 7)  # SPV:   Supervisor Previous Virtualization mode
    | (1 << 8)  # SPVP:  Supervisor Previous Virtual Privilege
    | (1 << 9)  # HU:    Hypervisor in U-mode
    | (0 << 12)  # VGEIN is WLRL, so it is written only with legal values in cp_hstatus_vgein
    | (1 << 20)  # VTVM:  Virtual TVM
    | (1 << 21)  # VTW:   Virtual Timeout Wait
    | (1 << 22)  # VTSR:  Virtual Trap SRET
    | (0 << 32)  # VSXL is WARL and VS-mode XLEN is not changeable in Sail yet; should be tested in Xlen suite
    | (3 << 48)  # HUPMM: pointer masking for HLV/HSV (Ssnpm), read-only zero without Ssnpm
)
HSTATUS_WARL = tuple(pmm_warl_fields("SSNPM", "hupmm", 48))

# hedeleg bits the spec requires to be writable (1-8, 12, 13, 15) or read-only zero (9-11, 16, 20-23).
# Bits 14 and 17 are unconstrained.
HEDELEG_MASK = 0xF1BFFE
# Bit 0 must be writable with IALIGN = 32 (no Zca) and is unconstrained otherwise
HEDELEG_IALIGN32_WRITABLE = 1 << 0
# Bits 18 (software check) and 19 (hardware error) must be writable only from Priv 1.13, which defined
# those cause codes; in 1.12 they are reserved, so each bit may be writable or read-only zero.
HEDELEG_P113_WRITABLE = (1 << 18) | (1 << 19)
P113_GATE = "defined(SM1P13P0_OR_LATER_SUPPORTED)"
# hideleg: VS-level interrupts 2, 6 and 10 are writable; 1, 5, 9 and 12 are read-only zero.  Bit 13 is writable
# with Shlcofideleg (when mideleg[13] = 1) and read-only zero otherwise.
HIDELEG_MASK = 0x3666
# The VS-level interrupts (MIP_VS_MASK)
VS_INTERRUPTS = 0x444
# hie and hip are walked across bits 15:0, as mie and mip are in Sm.  The reference model decides each bit:
# the VS-level bits and hie.SGEIE (when GEILEN > 0) are writable in hie, only VSSIP is writable in hip, and the
# bits that are writable in sie, the reserved bits, and hip.SGEIP (no guest external interrupt is pending)
# read zero.
HIE_HIP_MASK = 0xFFFF
# Standard portion (bits 15:0) of hvip, except bit 13 (LCOFI), which Shlcofideleg can make writable in hvip.
# Only the VS-level bits are writable; the rest are read-only zero (hvip_sz_op).
HVIP_MASK = 0xFFFF & ~(1 << 13)
# henvcfg fields, as for menvcfg in Sm
HENVCFG_MASK = (
    (1 << 0)  # FIOM
    | (1 << 2)  # LPE
    | (1 << 3)  # SSE
    | (3 << 4)  # CBIE
    | (1 << 6)  # CBCFE
    | (1 << 7)  # CBZE
    | (3 << 32)  # PMM
    | (1 << 59)  # DTE
    | (1 << 61)  # ADUE
    | (1 << 62)  # PBMTE
    | (1 << 63)  # STCE
)
HENVCFG_WARL = (("cbie", 4, 2, 0b10), *pmm_warl_fields("SSNPM"))

# vsie and vsip show only interrupts delegated by hideleg.  vstimecmp is accessible below M-mode
# only with menvcfg.STCE = 1, and hedelegh only with mstateen0.P1P13 = 1.
HIDELEG_ON = ("RVTEST_TSBI_CSR_WRITE(CSR_HIDELEG, MIP_VS_MASK)",)
HIDELEG_OFF = ("RVTEST_TSBI_CSR_WRITE(CSR_HIDELEG, 0)",)
STCE_ON = (
    "#if __riscv_xlen == 64",
    "RVTEST_TSBI_CSR_SET(CSR_MENVCFG, MENVCFG_STCE)",
    "#else",
    "RVTEST_TSBI_CSR_SET(CSR_MENVCFGH, MENVCFGH_STCE)",
    "#endif",
)
STCE_OFF = tuple(line.replace("_SET(", "_CLEAR(") for line in STCE_ON)
CDE_ON = (
    "#if __riscv_xlen == 64",
    "RVTEST_TSBI_CSR_SET(CSR_MENVCFG, MENVCFG_CDE)",
    "#else",
    "RVTEST_TSBI_CSR_SET(CSR_MENVCFGH, MENVCFGH_CDE)",
    "#endif",
)
CDE_OFF = tuple(line.replace("_SET(", "_CLEAR(") for line in CDE_ON)
P1P13_ON = ("#ifdef SMSTATEEN_SUPPORTED", "RVTEST_TSBI_CSR_SET(CSR_MSTATEEN0H, MSTATEEN0H_PRIV113)", "#endif")
P1P13_OFF = ("#ifdef SMSTATEEN_SUPPORTED", "RVTEST_TSBI_CSR_CLEAR(CSR_MSTATEEN0H, MSTATEEN0H_PRIV113)", "#endif")

# mtval2 and htval must hold zero (mtval2_val, htval_val), and mtinst and htinst must hold the zero that a trap
# may write (mtinst_val, htinst_val).  hgatp and vsatp hold zero, and their other bits are WARL.
H_M_CSRS = [HCsr("mtval2", zero=True), HCsr("mtinst", zero=True)]

H_HS_CSRS = [
    HCsr(
        "hstatus",
        HSTATUS_MASK,
        masked=True,
        warl_fields=HSTATUS_WARL,
        legal_values=pmm_legal_values("SSNPM", "hupmm"),
        access_unchecked=tuple(pmm_access_unchecked("SSNPM", 48)),
        nonzero=True,
    ),
    HCsr("hedeleg", HEDELEG_MASK, nonzero=True),
    HCsr("hideleg", HIDELEG_MASK, nonzero=True),
    HCsr("hie", HIE_HIP_MASK, nonzero=True),
    HCsr("hcounteren"),
    HCsr("hgeie"),
    HCsr(
        "henvcfg",
        HENVCFG_MASK,
        masked=True,
        warl_fields=HENVCFG_WARL,
        legal_values=pmm_legal_values("SSNPM"),
        access_unchecked=tuple(pmm_access_unchecked("SSNPM")),
    ),
    HCsr("htval", zero=True),
    HCsr("hip", HIE_HIP_MASK, nonzero=True),
    HCsr("hvip", HVIP_MASK, nonzero=True),
    HCsr("htinst", zero=True),
    HCsr("hgatp", zero=True),
    HCsr("htimedelta", gate="defined(UDB_TIME_CSR_IMPLEMENTED)", nonzero=True),
    # RV32-only high halves
    HCsr(
        "hedelegh",
        0,  # all bits reserved, as medelegh in Sm
        asm="CSR_HEDELEGH",  # LLVM does not know the name
        gate="__riscv_xlen == 32 && defined(SM1P13P0_OR_LATER_SUPPORTED)",
        setup=P1P13_ON,
        restore=P1P13_OFF,
    ),
    HCsr("htimedeltah", gate="__riscv_xlen == 32 && defined(UDB_TIME_CSR_IMPLEMENTED)", nonzero=True),
    HCsr("henvcfgh", HENVCFG_MASK >> 32, masked=True, gate="__riscv_xlen == 32"),
]

# vscause is WLRL, so it is written only with legal values (cp_vscause_write_*)
H_VS_CSRS = [
    HCsr("vsstatus", S_SSTATUS_MASK, nonzero=True),
    HCsr("vsie", STANDARD_INTERRUPT_BITS, setup=HIDELEG_ON, restore=HIDELEG_OFF, nonzero=True),
    HCsr("vstval", vaddr=True),
    HCsr("vsip", STANDARD_INTERRUPT_BITS, setup=HIDELEG_ON, restore=HIDELEG_OFF, nonzero=True),
    HCsr("vstvec", 0b10),  # as stvec: legal BASE values are implementation-defined
    HCsr("vsscratch", nonzero=True),
    HCsr("vsepc", vaddr=True, nonzero=True),
    HCsr("vsatp", zero=True),
    HCsr("vstimecmp", gate="defined(SSTC_SUPPORTED)", setup=STCE_ON, restore=STCE_OFF, nonzero=True),
    HCsr(
        "vstimecmph",
        gate="__riscv_xlen == 32 && defined(SSTC_SUPPORTED)",
        setup=STCE_ON,
        restore=STCE_OFF,
        nonzero=True,
    ),
]

# Configs where Sv39/Sv39x4 (RV64) or Sv32/Sv32x4 (RV32) can be selected
ATP_GATE = {
    "vsatp": "(__riscv_xlen == 64 && defined(UDB_SV39_VSMODE_TRANSLATION)) || "
    "(__riscv_xlen == 32 && defined(UDB_SV32_VSMODE_TRANSLATION))",
    "hgatp": "(__riscv_xlen == 64 && defined(UDB_SV39X4_TRANSLATION)) || "
    "(__riscv_xlen == 32 && defined(UDB_SV32X4_TRANSLATION))",
}
TWO_STAGE_GATE = f"({ATP_GATE['vsatp']}) && ({ATP_GATE['hgatp']})"
# satp always supports Sv39 (RV64) or Sv32 (RV32), so the satp replica tests need only a paged vsatp mode
REPLICA_ATP_GATE = ATP_GATE["vsatp"]


def hcsr_tests(
    test_data: TestData, test_chunks: list[TestChunk], csrs: list[HCsr], covergroup: str, prefix: str = ""
) -> None:
    """Access and walk each H CSR in csrs, access the read-only hgeip, and walk hgatp and vsatp with a paged MODE.

    The walk writes each bit alone, so CSRs that hold virtual addresses are walked with valid addresses instead.
    """
    tc = test_data.new_test_chunk(test_chunks, f"{prefix}hcsr_access")
    tc.section_header = comment_banner(
        "cp_hcsr_access",
        "Read, write all 1s, write all 0s, set all 1s, clear all 1s and restore each H CSR.  hgeip is read-only,\n"
        "so its writes raise illegal instruction",
    )
    for csr in csrs:
        tc = test_data.new_test_chunk(test_chunks)
        if csr.zero:
            coverpoint = "cp_hcsr_access_zero"
            save_reg, ones_reg, check_reg = test_data.int_regs.get_registers(3)
            lines = [
                f"csrr x{save_reg}, {csr.operand}",
                f"LI(x{ones_reg}, -1)",
                test_data.add_testcase(f"{csr.name}_csrrw1", coverpoint, covergroup),
                f"csrw {csr.operand}, x{ones_reg}",
                test_data.add_testcase(f"{csr.name}_csrrw0", coverpoint, covergroup),
                f"csrw {csr.operand}, zero",
                gen_csr_read_sigupd(check_reg, (csr.operand, None), test_data),
                test_data.add_testcase(f"{csr.name}_csrs_all", coverpoint, covergroup),
                f"csrs {csr.operand}, x{ones_reg}",
                test_data.add_testcase(f"{csr.name}_csrrc_all", coverpoint, covergroup),
                f"csrc {csr.operand}, x{ones_reg}",
                gen_csr_read_sigupd(check_reg, (csr.operand, None), test_data),
                f"csrw {csr.operand}, x{save_reg}",
            ]
            test_data.int_regs.return_registers([save_reg, ones_reg, check_reg])
        else:
            coverpoint = "cp_hcsr_access_masked" if csr.masked else "cp_hcsr_access"
            lines = csr_access_test(
                test_data,
                (csr.operand, csr.mask),
                covergroup,
                coverpoint,
                maskedwrites=csr.masked,
                unchecked_bits=list(csr.access_unchecked) or None,
            )
        tc.code.extend(gated([*csr.setup, *lines, *csr.restore], csr.gate))
    tc = test_data.new_test_chunk(test_chunks)
    tc.code.extend(csr_access_test(test_data, ("hgeip", None), covergroup, "cp_hcsr_access_ro"))
    if any(csr.name == "hedeleg" for csr in csrs):
        for name, mask, gate in (
            ("p113", HEDELEG_P113_WRITABLE, P113_GATE),
            ("ialign32", HEDELEG_IALIGN32_WRITABLE, "!defined(ZCA_SUPPORTED)"),
        ):
            tc = test_data.new_test_chunk(test_chunks)
            save_reg, ones_reg, check_reg, mask_reg = test_data.int_regs.get_registers(4)
            lines = [
                f"csrr x{save_reg}, hedeleg",
                f"LI(x{ones_reg}, -1)",
                f"LI(x{mask_reg}, {mask:#x})",
                test_data.add_testcase(f"hedeleg_{name}_writable", "cp_hcsr_access", covergroup),
                f"csrw hedeleg, x{ones_reg}",
                gen_csr_read_sigupd(check_reg, ("hedeleg", mask), test_data, mask_reg),
                f"csrw hedeleg, x{save_reg}",
            ]
            test_data.int_regs.return_registers([save_reg, ones_reg, check_reg, mask_reg])
            tc.code.extend(gated(lines, gate))

    tc = test_data.new_test_chunk(test_chunks, f"{prefix}hcsr_walk")
    tc.section_header = comment_banner(
        "cp_hcsrwalk", "Set and clear each bit of each H CSR that holds more than zero and is not an address"
    )
    for csr in csrs:
        if not (csr.zero or csr.vaddr):
            tc = test_data.new_test_chunk(test_chunks)
            coverpoint = "cp_hcsrwalk_masked" if csr.masked else "cp_hcsrwalk"
            lines = csr_walk_test(
                test_data,
                (csr.operand, csr.mask),
                covergroup,
                coverpoint,
                warl_fields=list(csr.warl_fields) or None,
                maskedwrites=csr.masked,
                legal_values=csr.legal_values,
            )
            tc.code.extend(gated([*csr.setup, *lines, *csr.restore], csr.gate))
    addr_csr_tests(
        test_data, test_chunks, {csr.name: (0, {}) for csr in csrs if csr.vaddr}, covergroup, f"{prefix}hcsr_addr"
    )

    tc = test_data.new_test_chunk(test_chunks)
    tc.section_header = comment_banner(
        "cp_atpwalk1, cp_atpwalk0", "Walk a 1 and a 0 through the non-MODE bits of hgatp and vsatp"
    )
    for csr in ("hgatp", "vsatp"):
        tc = test_data.new_test_chunk(test_chunks)
        tc.code.extend(_atp_walk_test(test_data, csr, covergroup))


def _hcsr_load_mask(reg: int, mask: int | None, tmp_reg: int, unchecked: tuple[tuple[int, str], ...] = ()) -> list[str]:
    """Prepare an XLEN-sized readback mask without RV32 truncation errors, less the unchecked bits whose
    legalization is implementation-defined (HCsr.access_unchecked)."""
    if mask is None:
        return []
    return [*_hcsr_mask_lines(reg, mask), *clear_conditional_bits(reg, tmp_reg, list(unchecked), "Do not check")]


def _hcsr_mask_lines(reg: int, mask: int) -> list[str]:
    """Load mask into x{reg}, truncated to 32 bits on RV32."""
    if mask > 0xFFFFFFFF:
        return [
            "#if __riscv_xlen == 32",
            f"LI(x{reg}, {mask & 0xFFFFFFFF:#x})",
            "#else",
            f"LI(x{reg}, {mask:#x})",
            "#endif",
        ]
    return [f"LI(x{reg}, {mask:#x})"]


def hcsr_semantics_tests(
    test_data: TestData,
    test_chunks: list[TestChunk],
    csrs: list[HCsr],
    covergroup: str,
    prefix: str = "",
    *,
    include_immediate: bool = True,
) -> None:
    """Check H/VS CSR old-value and operand-zero semantics in HS/M.

    Immediate forms run in HS only; Sm_H reuses the register-form checks
    without duplicating the Zicsr immediate-form test matrix in M-mode.
    """
    if include_immediate:
        first = True
        for csr in csrs:
            tc = test_data.new_test_chunk(test_chunks, f"{prefix}hcsr_imm" if first else None)
            if first:
                tc.section_header = comment_banner(
                    "cp_hcsr_imm, cp_hcsr_imm_zero, cp_hcsr_imm_masked",
                    "CSR immediate instructions with uimm=0 and 5; rd returns the pre-write CSR value",
                )
                first = False
            orig, old, rd, check, mask = test_data.int_regs.get_registers(5)
            cp = "cp_hcsr_imm_zero" if csr.zero else "cp_hcsr_imm_masked" if csr.masked else "cp_hcsr_imm"
            lines = [f"csrr x{orig}, {csr.operand}", *_hcsr_load_mask(mask, csr.mask, check, csr.access_unchecked)]
            if csr.zero:
                lines.append(f"csrw {csr.operand}, x0")
            for op in ("csrrsi", "csrrci", "csrrwi"):
                for imm in (0, 5):
                    writes = op == "csrrwi" or imm != 0
                    # Zero-only CSRs can be read-only zero (htval, htinst) or UNSPECIFIED with a nonzero
                    # PPN and MODE = Bare (hgatp, vsatp), so a nonzero immediate has no portable result.
                    if csr.zero and imm != 0:
                        continue
                    testcase = test_data.add_testcase(f"{csr.name}_{op}{imm}", cp, covergroup)
                    if op == "csrrwi" and imm == 0:
                        # Match the register old-value tests, then observe the legalized value.
                        if csr.zero or csr.mask == 0:
                            lines.append(f"LI(x{check}, 0)")
                        elif csr.vaddr:
                            lines.append(f"auipc x{check}, 0    # canonical code address")
                        elif csr.mask is not None:
                            lines.append(f"mv x{check}, x{mask}")
                        else:
                            lines.append(f"LI(x{check}, -1)")
                        lines.append(f"csrw {csr.operand}, x{check}")
                    lines.extend([f"csrr x{old}, {csr.operand}", testcase, f"{op} x{rd}, {csr.operand}, {imm}"])
                    if op == "csrrwi" and imm == 0 and csr.nonzero:
                        # Check the saved pre-write value, but emit its signature after the target label.
                        if csr.mask is not None:
                            lines.extend([f"and x{check}, x{old}, x{mask}", f"seqz x{check}, x{check}"])
                        else:
                            lines.append(f"seqz x{check}, x{old}")
                        lines.append(write_sigupd(check, test_data))
                    lines.extend([f"xor x{rd}, x{rd}, x{old}", write_sigupd(rd, test_data)])
                    # Keep the state check within the instruction's testcase: the coverage sample
                    # must refer to the CSR immediate instruction, not to the subsequent read.
                    # A zero immediate on CSRRSI/CSRRCI suppresses the write and must preserve state.
                    # WARL address/zero-only CSRs have no portable readback for nonzero writes.
                    check_state = not writes or imm == 0 or not (csr.zero or csr.vaddr)
                    if check_state:
                        lines.append(
                            gen_csr_read_sigupd(
                                check, (csr.operand, csr.mask), test_data, mask if csr.mask is not None else None
                            )
                        )
            lines.append(f"csrw {csr.operand}, x{orig}")
            tc.code.extend(gated([*csr.setup, *lines, *csr.restore], csr.gate))
            test_data.int_regs.return_registers([orig, old, rd, check, mask])

    # hgeip: always test rs1=x0 versus a nonzero register holding zero.
    # Immediate-form tests for hgeip belong only to HS, not Sm_H.
    tc = test_data.new_test_chunk(test_chunks, f"{prefix}hcsr_imm_ro" if include_immediate else f"{prefix}hcsr_ro_reg0")
    tc.section_header = comment_banner(
        "cp_hcsr_imm_ro, cp_hcsr_ro_reg0" if include_immediate else "cp_hcsr_ro_reg0",
        "Read-only hgeip write-suppression boundary",
    )
    rd, src = test_data.int_regs.get_registers(2)
    if include_immediate:
        for op in ("csrrsi", "csrrci", "csrrwi"):
            for imm in (0, 5):
                traps = op == "csrrwi" or imm != 0
                lines = [test_data.add_testcase(f"hgeip_{op}{imm}", "cp_hcsr_imm_ro", covergroup)]
                if traps:
                    lines.append(f"LI(x{rd}, 42)    # rd must survive a denied write")
                lines.extend([f"{op} x{rd}, hgeip, {imm}", write_sigupd(rd, test_data)])
                tc.code.extend(lines)
    for op in ("csrrs", "csrrc"):
        for reg_zero in (True, False):
            suffix = "x0" if reg_zero else "reg0"
            tc.code.append(test_data.add_testcase(f"hgeip_{op}_{suffix}", "cp_hcsr_ro_reg0", covergroup))
            if not reg_zero:
                tc.code.extend([f"LI(x{src}, 0)", f"LI(x{rd}, 42)"])
            tc.code.extend([f"{op} x{rd}, hgeip, {'x0' if reg_zero else f'x{src}'}", write_sigupd(rd, test_data)])
    test_data.int_regs.return_registers([rd, src])

    first = True
    for csr in csrs:
        tc = test_data.new_test_chunk(test_chunks, f"{prefix}hcsr_oldvalue" if first else None)
        if first:
            tc.section_header = comment_banner(
                "cp_hcsr_oldvalue, cp_hcsr_oldvalue_zero, cp_hcsr_oldvalue_masked",
                "RMW returns old CSR; CSRRS/CSRRC rs1=x0 suppress writes, CSRRW rs1=x0 writes zero",
            )
            first = False
        orig, expected, rd, zero, check, mask = test_data.int_regs.get_registers(6)
        zero_only = csr.zero or csr.mask == 0
        cp = "cp_hcsr_oldvalue_zero" if zero_only else "cp_hcsr_oldvalue_masked" if csr.masked else "cp_hcsr_oldvalue"
        value = "0" if zero_only else None
        lines = [
            f"csrr x{orig}, {csr.operand}",
            *_hcsr_load_mask(mask, csr.mask, check, csr.access_unchecked),
            f"LI(x{zero}, 0)",
        ]
        if value is not None:
            lines.append(f"LI(x{expected}, {value})")
        elif csr.vaddr:
            lines.append(f"auipc x{expected}, 0    # canonical code address")
        elif csr.mask is not None:
            lines.append(f"mv x{expected}, x{mask}")
        else:
            lines.append(f"LI(x{expected}, -1)")
        lines.extend([f"csrw {csr.operand}, x{expected}", f"csrr x{expected}, {csr.operand}"])
        for name, insn in (
            ("csrrw", f"csrrw x{rd}, {csr.operand}, x{orig}"),
            ("csrrs_reg0", f"csrrs x{rd}, {csr.operand}, x{zero}"),
            ("csrrc_reg0", f"csrrc x{rd}, {csr.operand}, x{zero}"),
            ("csrrs_x0", f"csrrs x{rd}, {csr.operand}, x0"),
            ("csrrc_x0", f"csrrc x{rd}, {csr.operand}, x0"),
            ("csrrw_x0", f"csrrw x{rd}, {csr.operand}, x0"),
        ):
            lines.extend(
                [
                    f"csrw {csr.operand}, x{expected}",
                    test_data.add_testcase(f"{csr.name}_{name}", cp, covergroup),
                    insn,
                    f"xor x{rd}, x{rd}, x{expected}",
                    write_sigupd(rd, test_data),
                ]
            )
            # Validate the zero-source boundary in the SAME testcase as the RMW opcode.
            # CSRRW with rs1=x0 writes zero; CSRRS/CSRRC with x0 suppress writes, while
            # a non-x0 register holding zero issues a write request with zero bit mask.
            if name in ("csrrs_reg0", "csrrc_reg0", "csrrs_x0", "csrrc_x0", "csrrw_x0"):
                lines.append(
                    gen_csr_read_sigupd(
                        check, (csr.operand, csr.mask), test_data, mask if csr.mask is not None else None
                    )
                )
        lines.append(f"csrw {csr.operand}, x{orig}")
        tc.code.extend(gated([*csr.setup, *lines, *csr.restore], csr.gate))
        test_data.int_regs.return_registers([orig, expected, rd, zero, check, mask])


def _atp_walk_test(test_data: TestData, csr: str, covergroup: str) -> list[str]:
    """Walk a 1 and a 0 through the non-MODE bits of hgatp or vsatp with MODE = Sv39(x4) or Sv32(x4).

    MODE = Bare with other bits nonzero is UNSPECIFIED, and unsupported MODEs are legalized in an
    implementation-defined way, so MODE is held at a paged mode.  The PPN need not hold page numbers beyond the
    physical address width, so the readback leaves out PPN bits UDB_PHYS_ADDR_WIDTH-12 and up.
    """
    save_reg, mode_reg, val_reg, check_reg, mask_reg = test_data.int_regs.get_registers(5)

    def mode_and_mask(g: SvMode, vs: SvMode) -> list[str]:
        ppn = f"SATP{vs.xlen}_PPN"
        return [
            f"LI(x{mode_reg}, {(g if csr == 'hgatp' else vs).atp_mode:#x})",
            f"LI(x{mask_reg}, (~{ppn} | ((1 << (UDB_PHYS_ADDR_WIDTH - 12)) - 1)))",
        ]

    lines = [f"#if {ATP_GATE[csr]}", f"csrr x{save_reg}, {csr}", *per_xlen(mode_and_mask)]
    for walking_ones in (True, False):
        if not walking_ones:
            lines.extend(per_xlen(lambda g, _: [f"LI(x{val_reg}, {(1 << (60 if g.xlen == 64 else 31)) - 1:#x})"]))
            lines.append(f"or x{mode_reg}, x{mode_reg}, x{val_reg}    # MODE with every other bit set")
        for bit in range(60):
            if bit == 31:
                lines.append("#if __riscv_xlen == 64")
            lines.extend(
                [
                    f"LI(x{val_reg}, {1 << bit:#x})",
                    f"{'or' if walking_ones else 'xor'} x{val_reg}, x{val_reg}, x{mode_reg}",
                    test_data.add_testcase(f"{csr}_{bit}", f"cp_atpwalk{int(walking_ones)}", covergroup),
                    f"csrw {csr}, x{val_reg}",
                    f"csrr x{check_reg}, {csr}",
                    f"and x{check_reg}, x{check_reg}, x{mask_reg}",
                    write_sigupd(check_reg, test_data),
                ]
            )
        lines.append("#endif // __riscv_xlen == 64")
    lines.extend([f"csrw {csr}, x{save_reg}", f"#endif // {ATP_GATE[csr]}"])
    test_data.int_regs.return_registers([save_reg, mode_reg, val_reg, check_reg, mask_reg])
    return lines


def atp_mode_test(test_data: TestData, csr: str, covergroup: str, coverpoint: str) -> list[str]:
    """Write vsatp or hgatp with MODE = Bare and with each paged MODE that satp supports, and read it back.

    The other fields are zero, because MODE = Bare with nonzero fields is UNSPECIFIED.
    """
    suffix = "x4" if csr == "hgatp" else ""
    save_reg, val_reg = test_data.int_regs.get_registers(2)
    lines = [
        comment_banner(
            coverpoint,
            f"Write {csr} with MODE = Bare and with each of Sv32{suffix}, Sv39{suffix}, Sv48{suffix} and Sv57{suffix}\n"
            "whose satp MODE is supported.  The other fields are zero",
        ),
        f"csrr x{save_reg}, {csr}",
    ]
    modes: list[tuple[str, int, str | None]] = [("bare", 0, None)]
    modes.extend(
        (f"{sv.name}{suffix}", sv.atp_mode, f"__riscv_xlen == {sv.xlen} && defined({sv.suffix}_SUPPORTED)")
        for sv in SV_MODES
    )
    for name, value, gate in modes:
        body = [
            f"LI(x{val_reg}, {value:#x})",
            test_data.add_testcase(name, coverpoint, covergroup),
            gen_csr_write_sigupd(val_reg, csr, test_data),
        ]
        lines.extend(gated(body, gate))
    lines.append(f"csrw {csr}, x{save_reg}")
    test_data.int_regs.return_registers([save_reg, val_reg])
    return lines


###########################
# Hypervisor load and store instructions and guest-page faults
###########################

# (mnemonic, RV64 only)
HLV_INSTRS = [
    ("hlv.b", False),
    ("hlv.bu", False),
    ("hlv.h", False),
    ("hlv.hu", False),
    ("hlv.w", False),
    ("hlv.wu", True),
    ("hlv.d", True),
]
HLVX_INSTRS = [("hlvx.hu", False), ("hlvx.wu", False)]
HSV_INSTRS = [("hsv.b", False), ("hsv.h", False), ("hsv.w", False), ("hsv.d", True)]

# The sign bit of every access size is set, so sign and zero extension differ
HLV_DATA = 0x8BADF00DFEEDC0DE


def hlv_tests(test_data: TestData, tc: TestChunk, covergroup: str, modes: tuple[str, ...]) -> list[str]:
    """hlv, hlvx and hsv from each of modes ("m", "hs" or "u") through non-identity two-stage translation.

    The VS-stage maps the superpage at vs.data_va to the guest physical superpage at g.data_va, which the G-stage
    maps to the superpage of H_hlv_data.  hstatus.HU = 1 throughout, as U-mode needs.  H_hlv_data is written and
    checked through its physical address.
    """
    tc.raw_data.extend([".p2align 3", "H_hlv_data:", "  .dword 0"])
    va_reg = test_data.int_regs.get_register()

    def mappings(g: SvMode, vs: SvMode) -> list[str]:
        pte, addr, tmp = test_data.int_regs.get_registers(3)
        top = vs.levels - 1
        shift = vs.page_offset_bits(top)
        lines = [
            *write_pte(
                vs,
                level=top,
                flags=PteFlags(user=True),
                virtual_address=vs.data_va,
                physical_address=g.data_va,
                regs=(pte, addr, tmp),
                pa_is_label=False,
                superpage=True,
            ),
            *write_pte(
                g,
                level=top,
                flags=PteFlags(user=True),
                virtual_address=g.data_va,
                physical_address="H_hlv_data",
                regs=(pte, addr, tmp),
                superpage=True,
            ),
            f"LA(x{va_reg}, H_hlv_data)",
            f"slli x{va_reg}, x{va_reg}, {vs.xlen - shift}",
            f"srli x{va_reg}, x{va_reg}, {vs.xlen - shift}",
            f"LI(x{tmp}, (({vs.data_va}) >> {shift}) << {shift})",
            f"or x{va_reg}, x{va_reg}, x{tmp}    # guest virtual address of H_hlv_data",
        ]
        test_data.int_regs.return_registers([pte, addr, tmp])
        return [*lines, *guest_translation_setup(test_data, g, vs, "VSmode")]

    lines = [
        comment_banner(
            "cp_hlv, cp_hlvx, cp_hsv",
            f"Load and store through two-stage translation from {' and '.join(f'{m.upper()}-mode' for m in modes)}",
        ),
        f"#if {TWO_STAGE_GATE}",
        *per_xlen(mappings),
    ]
    pa_reg, val_reg, rd = test_data.int_regs.get_registers(3)
    load_data = [
        "#if __riscv_xlen == 64",
        f"LI(x{val_reg}, {HLV_DATA:#x})",
        "#else",
        f"LI(x{val_reg}, {HLV_DATA & 0xFFFFFFFF:#x})",
        "#endif",
    ]
    lines.extend([f"LI(x{pa_reg}, HSTATUS_HU)", f"csrs hstatus, x{pa_reg}"])
    for mode in modes:
        if mode == "u":
            lines.append("RVTEST_TSBI_GOTO_UMODE")
        lines.append(f"LA(x{pa_reg}, H_hlv_data)")
        for instrs, coverpoint in ((HLV_INSTRS, "cp_hlv"), (HLVX_INSTRS, "cp_hlvx")):
            for instr, rv64 in instrs:
                body = [
                    *load_data,
                    f"SREG x{val_reg}, 0(x{pa_reg})",
                    test_data.add_testcase(f"{mode}_{instr}", coverpoint, covergroup),
                    f"{instr} x{rd}, (x{va_reg})",
                    write_sigupd(rd, test_data),
                ]
                lines.extend(gated(body, "__riscv_xlen == 64" if rv64 else None))
        for instr, rv64 in HSV_INSTRS:
            body = [
                f"SREG x0, 0(x{pa_reg})",
                *load_data,
                test_data.add_testcase(f"{mode}_{instr}", "cp_hsv", covergroup),
                f"{instr} x{val_reg}, (x{va_reg})",
                f"LREG x{rd}, 0(x{pa_reg})",
                write_sigupd(rd, test_data),
            ]
            lines.extend(gated(body, "__riscv_xlen == 64" if rv64 else None))
        if mode == "u":
            lines.append("RVTEST_TSBI_GOTO_SMODE")
    lines.extend([f"LI(x{pa_reg}, HSTATUS_HU)", f"csrc hstatus, x{pa_reg}"])
    test_data.int_regs.return_registers([va_reg, pa_reg, val_reg, rd])
    return [*lines, *guest_translation_teardown(test_data), f"#endif // {TWO_STAGE_GATE}"]


# Guest physical addresses that no G-stage leaf maps: the page accessed and the VS-stage root table
GPF_GPA = 0x1000
GPF_VS_ROOT_GPA = 0x2000


def guest_page_fault_tests(test_data: TestData, covergroup: str) -> list[str]:
    """hlv.w and hsv.w that raise guest-page faults, whose trap records hold mtval2/htval and mtinst/htinst.

    With vsatp = Bare the fault is on the final translation, where xtinst may be zero.  With the VS-stage root table
    at an unmapped guest physical address the fault is on an implicit access, where xtinst holds a pseudoinstruction
    if mtval2/htval is nonzero.  Runs in M-mode or HS-mode with an empty G-stage root table.
    """
    mode_reg, va_reg, rd = test_data.int_regs.get_registers(3)
    lines = [
        f"#if {TWO_STAGE_GATE}",
        f"SET_MSB(x{mode_reg})    # Sv39x4/Sv39 or Sv32x4/Sv32",
        f"LA(x{va_reg}, rvtest_Hroot_pg_tbl)",
        f"srli x{va_reg}, x{va_reg}, 12",
        f"or x{va_reg}, x{va_reg}, x{mode_reg}",
        f"csrw hgatp, x{va_reg}",
        "csrw vsatp, zero",
        "hfence.gvma",
        f"LI(x{va_reg}, {GPF_GPA:#x})",
    ]
    for vsatp in ("bare", "paged"):
        if vsatp == "paged":
            lines.extend(
                [
                    f"LI(x{rd}, {GPF_VS_ROOT_GPA >> 12:#x})",
                    f"or x{rd}, x{rd}, x{mode_reg}",
                    f"csrw vsatp, x{rd}",
                    "hfence.vvma",
                ]
            )
        lines.extend(
            [
                f"LI(x{rd}, 42)",
                test_data.add_testcase(f"hlv_w_{vsatp}", "cp_guest_page_fault", covergroup),
                f"hlv.w x{rd}, (x{va_reg})",
                write_sigupd(rd, test_data),
                test_data.add_testcase(f"hsv_w_{vsatp}", "cp_guest_page_fault", covergroup),
                f"hsv.w x{rd}, (x{va_reg})",
            ]
        )
    lines.extend(["csrw vsatp, zero", "csrw hgatp, zero", "hfence.gvma", "hfence.vvma", f"#endif // {TWO_STAGE_GATE}"])
    test_data.int_regs.return_registers([mode_reg, va_reg, rd])
    return lines


# (bin, coverpoint, instruction, guest virtual address for a VS-stage mode) of a fault taken by guest_fault_tests
GuestFault = tuple[str, str, str, Callable[[SvMode], int]]


def _guest_access(instr: str, rd: int, addr_reg: int) -> str:
    """instr accessing the address in addr_reg: a jalr to it, or a load, store, LR or AMO with data register rd."""
    if instr == "jalr":
        return f"jalr x1, 0(x{addr_reg})"
    if instr.startswith("amo"):
        return f"{instr} x{rd}, x{rd}, (x{addr_reg})"
    if instr.startswith("lr."):
        return f"{instr} x{rd}, (x{addr_reg})"
    return f"{instr} x{rd}, 0(x{addr_reg})"


def guest_fault_tests(
    test_data: TestData,
    covergroup: str,
    tval_csr: str,
    leaves: Callable[[SvMode, SvMode, bool, tuple[int, int, int]], list[str]],
    faults: list[GuestFault],
) -> list[str]:
    """Take each fault from VS-mode and from VU-mode under two-stage translation, after writing tval_csr randomly.

    leaves(g, vs, user, regs) writes the faulting VS-stage PTEs with three scratch registers.  Faulting loads leave
    rd unchanged, which HS-mode checks because VU-mode cannot write the signature through the supervisor-only
    identity map.
    """
    addr_reg, rd = test_data.int_regs.get_registers(2)
    lines = [f"#if {TWO_STAGE_GATE}"]
    for mode in ("vs", "vu"):

        def mappings(g: SvMode, vs: SvMode, user: bool = mode == "vu") -> list[str]:
            pte, addr, tmp = test_data.int_regs.get_registers(3)
            ptes = leaves(g, vs, user, (pte, addr, tmp))
            test_data.int_regs.return_registers([pte, addr, tmp])
            return [*ptes, *guest_translation_setup(test_data, g, vs, "VUmode" if user else "VSmode")]

        lines.extend([*per_xlen(mappings), f"LI(x{rd}, 42)", f"RVTEST_TSBI_GOTO_{mode.upper()}MODE"])
        for bin_name, coverpoint, instr, address in faults:
            lines.extend(
                [
                    *per_xlen(lambda _, vs, va=address: [f"LI(x{addr_reg}, {va(vs):#x})"]),
                    f"RVTEST_TSBI_CSR_WRITE(CSR_{tval_csr.upper()}, {random_int(32, signed=False):#x})",
                    test_data.add_testcase(f"{mode}_{bin_name}", coverpoint, covergroup),
                    _guest_access(instr, rd, addr_reg),
                ]
            )
        lines.extend(["RVTEST_TSBI_GOTO_SMODE", write_sigupd(rd, test_data)])
    test_data.int_regs.return_registers([addr_reg, rd])
    return [*lines, *guest_translation_teardown(test_data), f"#endif // {TWO_STAGE_GATE}"]


###########################
# sret from M-mode and HS-mode
###########################


def sret_tests(test_data: TestData, covergroup: str, coverpoint: str, home: str) -> list[str]:
    """Execute sret in home ("m" or "s") with each SPP, SPIE and hstatus.SPV.

    home writes SPP and SPIE through its own status CSR, which the coverage samples.  After each sret, a read of
    mscratch traps and the trap record shows the mode reached.  home then checks SPP, SPIE, SIE and hstatus.SPV.
    For home "s" the trap and the return to HS-mode are traps into HS-mode, which rewrite SPP, SPIE and SPV from
    the mode and SIE that the sret produced, so the checked values still depend only on the sret.
    """
    status = "mstatus" if home == "m" else "sstatus"
    save_reg, save_h_reg, temp_reg, rd = test_data.int_regs.get_registers(4)
    lines = [
        comment_banner(
            coverpoint, f"Execute sret with {status}.SPP = {{0, 1}}, SPIE = {{0, 1}} and hstatus.SPV = {{0, 1}}"
        )
    ]
    lines.extend([f"csrr x{save_reg}, {status}", f"csrr x{save_h_reg}, hstatus"])
    for spp in (0, 1):
        for spie in (0, 1):
            for spv in (0, 1):
                name = f"spp{spp}_spie{spie}_spv{spv}"
                bits = " | ".join(bit for bit, on in (("SSTATUS_SPP", spp), ("SSTATUS_SPIE", spie)) if on) or "0"
                lines.extend(
                    [
                        f"LI(x{temp_reg}, SSTATUS_SPP | SSTATUS_SPIE)",
                        f"csrc {status}, x{temp_reg}",
                        f"LI(x{temp_reg}, {bits})",
                        f"csrs {status}, x{temp_reg}",
                        f"LI(x{temp_reg}, HSTATUS_SPV)",
                        f"{'csrs' if spv else 'csrc'} hstatus, x{temp_reg}",
                        f"LA(x{temp_reg}, 1f)",
                        f"csrw sepc, x{temp_reg}",
                        test_data.add_testcase(name, coverpoint, covergroup),
                        "sret",
                        "1:",
                        f"LI(x{rd}, 42)",
                        test_data.add_testcase(f"{name}_mode", coverpoint, covergroup),
                        f"csrr x{rd}, mscratch",
                        write_sigupd(rd, test_data),
                        f"RVTEST_TSBI_GOTO_{home.upper()}MODE",
                        f"LI(x{temp_reg}, SSTATUS_SPP | SSTATUS_SPIE | SSTATUS_SIE)",
                        test_data.add_testcase(f"{name}_{status}", coverpoint, covergroup),
                        f"csrr x{rd}, {status}",
                        f"and x{rd}, x{rd}, x{temp_reg}",
                        write_sigupd(rd, test_data),
                        f"LI(x{temp_reg}, HSTATUS_SPV)",
                        test_data.add_testcase(f"{name}_hstatus", coverpoint, covergroup),
                        f"csrr x{rd}, hstatus",
                        f"and x{rd}, x{rd}, x{temp_reg}",
                        write_sigupd(rd, test_data),
                    ]
                )
    lines.extend([f"csrw {status}, x{save_reg}", f"csrw hstatus, x{save_h_reg}"])
    test_data.int_regs.return_registers([save_reg, save_h_reg, temp_reg, rd])
    return lines


###########################
# Replicated S/VS CSRs
###########################

# sstatus fields the replica tests change.  SIE stays 0 so no interrupt is taken.
REPLICA_SSTATUS_MASK = (1 << 5) | (1 << 8) | (1 << 18) | (1 << 19)  # SPIE, SPP, SUM, MXR


@dataclass(frozen=True)
class Replica:
    """An S CSR, its VS replica, the bits checked, and the values written by each step.

    values are (S initial, VS initial, S new, VS new).  For stvec a value is an offset in 256-byte
    units into the code region; for satp it names the page table that the Sv39/Sv32 value points
    to, or None for Bare.  Enabled and pending interrupt bits never coincide, so no interrupt is taken.
    """

    s: str
    vs: str
    mask: int | None
    values: tuple


REPLICAS = [
    Replica("sstatus", "vsstatus", REPLICA_SSTATUS_MASK, (0x40020, 0x80100, 0x80020, 0x40100)),
    Replica("sie", "vsie", 0x222, (0x200, 0x000, 0x000, 0x200)),
    Replica("stvec", "vstvec", None, (1, 2, 3, 4)),
    Replica("sscratch", "vsscratch", None, (0x1D2C3B4A, 0x5E6F7081, 0x2468ACE0, 0x13579BDF)),
    Replica("sepc", "vsepc", None, (0x1A2B3C4C, 0x7E8F9AA8, 0x55AA55A4, 0x0F0F0F00)),
    Replica("scause", "vscause", None, (2, 13, 5, 7)),
    Replica("stval", "vstval", None, (0x6B5A4938, 0x3C4D5E6F, 0x7A7A0101, 0x10203040)),
    Replica("sip", "vsip", 0x222, (0x002, 0x000, 0x000, 0x002)),
    # satp stays Bare while HS-mode runs
    Replica("satp", "vsatp", None, (None, "rvtest_Vroot_pg_tbl", None, "rvtest_Hroot_pg_tbl")),
]


def replica_write(test_data: TestData, rep: Replica, csr: str, value: int | str | None, reg: int) -> list[str]:
    """Write one replica test value to csr, ending with the csrw that cp_replica samples."""
    tmp = test_data.int_regs.get_register()
    if rep.s == "sstatus":
        lines = [
            f"csrr x{reg}, {csr}",
            f"LI(x{tmp}, {REPLICA_SSTATUS_MASK:#x})",
            f"or x{reg}, x{reg}, x{tmp}",
            f"xor x{reg}, x{reg}, x{tmp}",
            f"LI(x{tmp}, {value:#x})",
            f"or x{reg}, x{reg}, x{tmp}",
        ]
    elif rep.s == "stvec":
        lines = [
            f"LA(x{reg}, rvtest_code_begin)",
            f"srli x{reg}, x{reg}, 8",
            f"addi x{reg}, x{reg}, {value}",
            f"slli x{reg}, x{reg}, 8",
        ]
    elif rep.s == "satp" and value is not None:
        lines = [
            f"LA(x{reg}, {value})",
            f"srli x{reg}, x{reg}, 12",
            *per_xlen(lambda _, vs: [f"LI(x{tmp}, {vs.atp_mode:#x})"]),
            f"or x{reg}, x{reg}, x{tmp}",
        ]
    else:
        lines = [f"LI(x{reg}, {value or 0:#x})"]
    test_data.int_regs.return_register(tmp)
    return [*lines, f"csrw {csr}, x{reg}"]


def replica_read(
    test_data: TestData,
    rep: Replica,
    csr: str,
    mask_reg: int,
    bin_name: str,
    covergroup: str,
    coverpoint: str = "cp_replica",
) -> list[str]:
    """Read csr and check the replica test's bits.  mask_reg already holds rep.mask if there is one."""
    check = test_data.int_regs.get_register()
    lines = [
        test_data.add_testcase(bin_name, coverpoint, covergroup),
        gen_csr_read_sigupd(check, (csr, rep.mask), test_data, mask_reg if rep.mask is not None else None),
    ]
    test_data.int_regs.return_register(check)
    return lines


def replica_rw_tests(test_data: TestData, covergroup: str, steps: tuple[tuple[int, int, str], ...]) -> list[str]:
    """Write different values to each S CSR and its VS replica and read both back, in the current mode.

    Each step is (S value index, VS value index, bin name format with {csr}) into Replica.values.  Each pair is
    saved first and restored after.  The caller sets mideleg and hideleg so sie, sip, vsie and vsip show the bits.
    """
    save_s, save_vs, mask_reg, val_reg = test_data.int_regs.get_registers(4)
    lines = []
    for rep in REPLICAS:
        body = [
            f"csrr x{save_s}, {rep.s}",
            f"csrr x{save_vs}, {rep.vs}",
            *([f"LI(x{mask_reg}, {rep.mask:#x})"] if rep.mask else []),
        ]
        for s_idx, vs_idx, bin_fmt in steps:
            body.extend(
                [
                    *replica_write(test_data, rep, rep.s, rep.values[s_idx], val_reg),
                    *replica_write(test_data, rep, rep.vs, rep.values[vs_idx], val_reg),
                    *replica_read(test_data, rep, rep.s, mask_reg, bin_fmt.format(csr=rep.s), covergroup),
                    *replica_read(test_data, rep, rep.vs, mask_reg, bin_fmt.format(csr=rep.vs), covergroup),
                ]
            )
        body.extend([f"csrw {rep.s}, x{save_s}", f"csrw {rep.vs}, x{save_vs}"])
        lines.extend(gated(body, REPLICA_ATP_GATE if rep.s == "satp" else None))
    test_data.int_regs.return_registers([save_s, save_vs, mask_reg, val_reg])
    return lines
