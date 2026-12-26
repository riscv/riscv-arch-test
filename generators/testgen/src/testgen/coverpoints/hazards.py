##################################
# hazards.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""Hazard coverpoint generator (cp_hazard_<operand>).

Each testcase pairs the instruction under test (IUT) with a partner instruction that writes or reads
one IUT operand, either adjacent to the IUT or separated by 1-3 nops. Both instructions are formatted
by their registered instruction formatters; this module only chooses the shared operand and orders
the two (setup, test, check) blocks: setups, label, first test, nops, second test, second check,
first check. Only scenarios where the IUT is second at delay 0 have coverage bins.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from random import choice, randint
from typing import Any

from testgen.asm.helpers import arch_block, gated, write_sigupd
from testgen.asm.vector_helpers import load_test_vtype
from testgen.constants import VLEN_MAX
from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_instruction, get_instruction_type_config
from testgen.instructions.params import generate_random_params
from testgen.instructions.vector import get_base_lmul, parse_vector_instruction_info
from testgen.instructions.vector_params import generate_random_vector_params


@dataclass(frozen=True)
class Partner:
    """A secondary producer or consumer instruction (SPI/SCI in the CTP).

    name: mnemonic, or the CSR for CSR_READ/CSR_WRITE/CSR_SET partners. Templates: {x} is w or d for XLEN,
        {p} the IUT operand's FP precision (s, d, h, q), {m} its load/store letter (w, d, h, q), {e} the SEW
        and {shared} the shared register's number.
    instr_type: formatter type, CSR_READ (csrr rd), CSR_WRITE (csrw rs1), CSR_SET (csrw of a chosen value),
        VSET (a vsetivli to another vtype, then back to the IUT's) or ASM (name is the instruction).
    roles: partner operands that may carry the shared register (one is chosen at random); "" for none.
    category: functional-unit category from the CTP hazard tables. Vector categories (v*) pair only with vector
        IUTs and run at the IUT's SEW and LMUL; the scalar-vector paths are exercised from the vector IUT's side.
    ext: comma-separated extensions enabled with .option arch around the partner and required by its gate.
        {fp} and {fpmem} are the precision's arithmetic and load/store extensions, {vf} the vector FP
        extension for the SEW.
    gate: preprocessor condition for running the partner (defaults to all of ext being supported).
    fixed: fixed partner parameters.
    xlen: only use the partner at this XLEN.
    """

    name: str
    instr_type: str
    roles: tuple[str, ...]
    category: str
    ext: str | None = None
    gate: str | None = None
    fixed: tuple[tuple[str, Any], ...] = ()
    xlen: int | None = None


def _p(name: str, instr_type: str, roles: str, category: str, ext: str | None = None, **kw: Any) -> Partner:  # noqa: ANN401
    fixed = tuple(sorted(kw.pop("fixed", {}).items()))
    return Partner(name, instr_type, tuple(roles.split("/")), category, ext, fixed=fixed, **kw)


# Instructions that write an integer register, by category.
INT_PRODUCERS = [
    _p("addi", "I", "rd", "alu"),
    _p("auipc", "U", "rd", "alu"),
    _p("sll", "R", "rd", "complex"),
    _p("cpop", "I1", "rd", "complex", "Zbb"),
    _p("clmul", "R", "rd", "complex", "Zbc"),
    _p("sha256sig0", "I1", "rd", "complex", "Zknh"),
    _p("lw", "L", "rd", "memory"),
    _p("amoswap.w", "A", "rd", "memory", "Zaamo"),
    _p("jal", "J", "rd", "control"),
    _p("fcsr", "CSR_READ", "rd", "csr", "F"),
    _p("mul", "R", "rd", "mult", "Zmmul"),
    _p("div", "R", "rd", "mult", "M"),
    _p("fcvt.w.s", "F2X", "rd", "float", "F"),
    _p("fmv.x.w", "F2X", "rd", "float", "F"),
    _p("fclass.s", "FIX", "rd", "float", "F"),
    _p("feq.s", "FC", "rd", "float", "F"),
    _p("vmv.x.s", "VMVXS", "rd", "vint"),
]

# Producers of a pointer: each copies a source holding the pointer into rd (see _hazard_testcase): rs1, the data
# slot of a load, fs1 of fmv.x (FLEN >= XLEN), or element 0 of vs2 for vmv.x.s (which sign-extends a SEW-wide
# element, so a base address needs SEW = XLEN). No unprivileged CSR or control transfer can produce a given address.
POINTER_PRODUCERS = [
    _p("addi", "I", "rd", "alu", fixed={"immval": 0}),
    _p("sll", "R", "rd", "complex", fixed={"rs2": 0, "rs2val": 0}),
    _p("mul", "R", "rd", "mult", "Zmmul", fixed={"rs2val": 1}),
    _p("div", "R", "rd", "mult", "M", fixed={"rs2val": 1}),
    _p("l{x}", "L", "rd", "memory", fixed={"immval": 0}),
    _p("fmv.x.{x}", "F2X", "rd", "float", "{xf}"),
    _p("vmv.x.s", "VMVXS", "rd", "vint"),
]

# Instructions that read an integer register, by category.
INT_CONSUMERS = [
    _p("add", "R", "rs1/rs2", "alu"),
    _p("addi", "I", "rs1", "alu"),
    _p("srl", "R", "rs1/rs2", "complex"),
    _p("sh1add", "R", "rs1/rs2", "complex", "Zba"),
    _p("binv", "R", "rs1/rs2", "complex", "Zbs"),
    _p("aes32dsmi", "RB", "rs1/rs2", "complex", "Zknd", xlen=32),
    _p("aes64dsm", "R", "rs1/rs2", "complex", "Zknd", xlen=64),
    _p("sw", "S", "rs2", "memory"),
    _p("amoswap.w", "A", "rs2", "memory", "Zaamo"),
    _p("beq", "B", "rs1/rs2", "control"),
    _p("fflags", "CSR_WRITE", "rs1", "csr", "F"),
    _p("mul", "R", "rs1/rs2", "mult", "Zmmul"),
    _p("rem", "R", "rs1", "mult", "M"),  # a random divisor rarely changes a quotient; a remainder keeps the dividend
    _p("fcvt.s.w", "X2F", "rs1", "float", "F"),
    _p("fmv.w.x", "X2F", "rs1", "float", "F"),
    _p("vadd.vx", "VVX", "rs1", "vint"),
    _p("vmv.v.x", "VMVVX", "rs1", "vint"),
]

# Instructions that write and read a floating-point register, at the precision of the shared IUT operand.
FP_PRODUCERS = [
    _p("fl{m}", "FL", "fd", "memory", "{fpmem}"),
    _p("fmadd.{p}", "FR4", "fd", "float", "{fp}"),
    _p("fdiv.{p}", "FR", "fd", "float", "{fp}"),
    _p("fsqrt.{p}", "FI", "fd", "float", "{fp}"),
    _p("fli.{p}", "FLI", "fd", "float", "Zfa,{fp}"),
    _p("vfmv.f.s", "FVMVFS", "fd", "vfloat", "{vf}"),
]
FP_CONSUMERS = [
    _p("fs{m}", "FS", "fs2", "memory", "{fpmem}"),
    _p("fmadd.{p}", "FR4", "fs1/fs2/fs3", "float", "{fp}"),
    _p("fdiv.{p}", "FR", "fs1/fs2", "float", "{fp}"),
    _p("fsqrt.{p}", "FI", "fs1", "float", "{fp}"),
    _p("fsgnj.{p}", "FR", "fs1", "float", "{fp}"),  # copies fs1: unlike feq or fclass, every bit is visible
    _p("vfadd.vf", "FVVF", "fs1", "vfloat", "{vf}"),
    _p("vfmv.v.f", "FVMVVF", "fs1", "vfloat", "{vf}"),
    _p("fsd", "FS", "fs2", "nanbox", "D"),  # stores the NaN-box of a single- or half-precision result too
]

# Instructions that write and read a vector register group.
VEC_PRODUCERS = [
    _p("vle{e}.v", "VLUS", "vd", "vmem"),
    _p("vadd.vi", "VVI", "vd", "vint"),
    _p("vfadd.vf", "FVVF", "vd", "vfloat", "{vf}"),
]
VEC_CONSUMERS = [
    _p("vse{e}.v", "VSUS", "vs3", "vmem"),
    _p("vadd.vv", "VVV", "vs1/vs2", "vint"),
    _p("vadd.vi", "VVI", "vs2", "vint"),
    _p("vmacc.vv", "VVV_ACC", "vs1/vs2", "vint"),
    _p("vfadd.vv", "FVVV", "vs1/vs2", "vfloat", "{vf}"),
    _p("vfsqrt.v", "FVV", "vs2", "vfloat", "{vf}"),
    _p("vfmacc.vv", "FVVV_ACC", "vs1/vs2", "vfloat", "{vf}"),
]

# Instructions that write memory and that read memory; rs1 is the shared base address.
MEM_PRODUCERS = [
    _p("s{x}", "S", "rs1", "memory"),
    _p("amoswap.{x}", "A", "rs1", "memory", "Zaamo"),
    _p("cbo.zero", "CBO", "rs1", "memory", "Zicboz"),
    _p("fsw", "FS", "rs1", "float", "F"),
    _p("vse{e}.v", "VSUS", "rs1", "vmem"),
]
MEM_CONSUMERS = [
    _p("l{x}", "L", "rs1", "memory"),
    _p("amoswap.{x}", "A", "rs1", "memory", "Zaamo"),
    _p("flw", "FL", "rs1", "float", "F"),
    _p("vle{e}.v", "VLUS", "rs1", "vmem"),
]

# Taken control transfers whose target is the IUT.
PC_PRODUCERS = [
    _p("jal", "J", "rd", "control"),
    _p("jalr", "JR", "rd", "control"),
    _p("beq", "B", "rs1", "control"),
]

# Writers and readers of the accumulated FP exception flags and of the dynamic rounding mode.
# CSR partners reach the field through either alias CSR. Every fflags producer raises only DZ (a division of the
# smallest subnormal by zero), and the IUT raises other flags (see _choose_iut_values), so a lost or reordered
# update is visible.
FFLAGS_PRODUCERS = [
    _p("fflags", "CSR_SET", "", "csr", "F"),
    _p("fcsr", "CSR_SET", "", "csr", "F"),
    _p("fdiv.{p}", "FR", "", "float", "{fp}", fixed={"fs1val": 1, "fs2val": 0}),
    _p("vfdiv.vf", "FVVF", "", "vfloat", "{vf}", fixed={"fs1val": 0}),
]
FFLAGS_CONSUMERS = [
    _p("fflags", "CSR_READ", "", "csr", "F"),
    _p("fcsr", "CSR_READ", "", "csr", "F"),
]
FRM_PRODUCERS = [
    _p("frm", "CSR_SET", "", "csr", "F"),
    _p("fcsr", "CSR_SET", "", "csr", "F"),
]

# Writers and readers of the vector CSRs (vxrm and vxsat are also fields of vcsr), and of the mask register v0.
VXRM_PRODUCERS = [_p("vxrm", "CSR_SET", "", "csr"), _p("vcsr", "CSR_SET", "", "csr")]
VXSAT_PRODUCERS = [_p("vxsat", "CSR_SET", "", "csr"), _p("vcsr", "CSR_SET", "", "csr")]
VXSAT_CONSUMERS = [_p("vxsat", "CSR_READ", "", "csr"), _p("vcsr", "CSR_READ", "", "csr")]
VTYPE_PRODUCERS = [_p("vsetivli", "VSET", "", "vint")]
V0_PRODUCERS = [_p("vmnot.m v0, v0", "ASM", "", "vint")]
# vmnot.m leaves the bits of v0 from vl up agnostic. The checks of vmsbf.m, vmsif.m and vmsof.m run them again with
# vl = VLEN under that mask, so their producer flips every bit (they run at LMUL 1).
V0_WHOLE_PRODUCERS = [_p("vxor.vi v0, v0, -1", "ASM", "", "vint")]
# Instructions that write a mask. Its tail is always agnostic, so a data consumer could see implementation-defined bits;
# vcpop.m reads only the bits below vl.
MASK_TYPES = {"MM", "MMM", "MVI", "MVIC", "MVIM", "MVV", "MVVC", "MVVM", "MVX", "MVXC", "MVXM", "FMVF", "FMVV", "VLM"}
MASK_CONSUMERS = [_p("vcpop.m", "XV", "vs2", "vint")]
# A producer whose result a mask then overwrites: it has no check, which would see the mask's agnostic tail.
MASK_OVERWRITTEN = _p("vmnot.m v{shared}, v{shared}", "ASM", "", "vint")


@dataclass(frozen=True)
class Operand:
    """An IUT operand that can carry a hazard: its producers and consumers, and whether the IUT reads or writes it.

    shared: the IUT parameter holding the shared register, or None for implicit operands (pc, CSR fields).
    """

    producers: list[Partner]
    consumers: list[Partner]
    reads: bool
    writes: bool
    shared: str | None


OPERANDS: dict[str, Operand] = {
    **{op: Operand(INT_PRODUCERS, INT_CONSUMERS, True, False, op) for op in ("rs1", "rs2")},
    "rd": Operand(INT_PRODUCERS, INT_CONSUMERS, False, True, "rd"),
    **{op: Operand(FP_PRODUCERS, FP_CONSUMERS, True, False, op) for op in ("fs1", "fs2", "fs3")},
    "fd": Operand(FP_PRODUCERS, FP_CONSUMERS, False, True, "fd"),
    "mem": Operand(MEM_PRODUCERS, MEM_CONSUMERS, True, True, "rs1"),  # reads/writes refined by the IUT's class
    "pc": Operand(PC_PRODUCERS, [], True, False, None),
    "fflags": Operand(FFLAGS_PRODUCERS, FFLAGS_CONSUMERS, True, True, None),  # flags accumulate
    "frm": Operand(FRM_PRODUCERS, [], True, False, None),
    **{op: Operand(VEC_PRODUCERS, VEC_CONSUMERS, True, False, op) for op in ("vs1", "vs2", "vs3")},
    "vd": Operand(VEC_PRODUCERS, VEC_CONSUMERS, False, True, "vd"),
    "v0": Operand(V0_PRODUCERS, [], True, False, None),
    "vtype": Operand(VTYPE_PRODUCERS, [], True, False, None),
    "vxrm": Operand(VXRM_PRODUCERS, [], True, False, None),
    "vxsat": Operand(VXSAT_PRODUCERS, VXSAT_CONSUMERS, True, True, None),  # saturation flag accumulates
}

# FP precision -> (arithmetic extension, load/store extension, load/store letter)
FP_PRECISIONS = {"s": ("F", "F", "w"), "d": ("D", "D", "d"), "h": ("Zfh", "Zfhmin", "h"), "q": ("Q", "Q", "q")}
# SEW -> (FP precision, vector FP extension)
VECTOR_FP = {16: ("h", "Zvfh"), 32: ("s", "Zve32f"), 64: ("d", "Zve64d")}
VXRM_MODES = ["rnu", "rne", "rdn", "rod"]
MASK_LABEL = "hazard_mask_random"
RDN, RUP = 2, 3  # frm hazards switch between these, which round every inexact result differently
DZ = 0b01000  # the fflags bit raised by fflags producers

# IUTs whose result depends on how a shared source compares with their other source. The stale value and the other
# source get the same extreme value, so any fresh value lies on one side of it and changes the result. The pair
# gives the extreme when the shared operand is the first source and when it is the second.
ORDERED = {
    **dict.fromkeys(("beq", "bne", "feq"), ("max", "max")),
    **dict.fromkeys(("blt", "bge", "slt", "flt", "fltq"), ("max", "min")),
    **dict.fromkeys(("fle", "fleq"), ("min", "max")),
    **dict.fromkeys(("min", "fmin", "fminm"), ("max", "max")),
    **dict.fromkeys(("max", "fmax", "fmaxm"), ("min", "min")),
}
# Operand values for which element 0 of a saturating IUT saturates: (vs2, the other source).
SATURATING = {
    "vsadd": ("max", "max"),
    "vsaddu": ("umax", "umax"),
    "vssub": ("min", "max"),
    "vssubu": (0, "umax"),
    "vsmul": ("min", "min"),
}
# AMO source values that change any memory value but the extreme itself.
AMO_CHANGING = {"amoand": 0, "amoor": "umax", "amomin": "min", "amominu": 0, "amomax": "max", "amomaxu": "umax"}
_FP_FORMATS = {"half": (5, 10), "single": (8, 23), "double": (11, 52), "quad": (15, 112), "bf16": (8, 7)}
_FP_BY_WIDTH = {16: "half", 32: "single", 64: "double"}

_POINTER_CLASSES = {"load", "store", "jump"}
# Classes of the scalar memory and jump types, by testplan type; vector types carry theirs in instruction_class.
SCALAR_CLASSES = {
    **dict.fromkeys(("L", "LR", "FL", "CL", "CLB", "CLH", "CFL", "CFLS", "CILS"), ("load",)),
    **dict.fromkeys(("S", "FS", "CS", "CSB", "CSH", "CSS", "CFS", "CFSS", "CBO"), ("store",)),
    **dict.fromkeys(("A", "AC", "AP"), ("load", "store")),
    **dict.fromkeys(("JR", "CJR", "CJALR"), ("jump",)),
}
_DATA_PTR_ADVANCE = "SIG_STRIDE # increment data_ptr"
_BYTES = {"b": 1, "h": 2, "w": 4, "d": 8, "q": 16}
# Hazard tests never allocate x0, ra or sp. They share sp and ra only where an instruction names them implicitly (sp,
# the base or source of the sp-relative compressed forms, and ra, the link of c.jalr) and in the return case.
EXCLUDE_REGS = [0, 1, 2]
_SP_FORMS = (
    "c.lwsp",
    "c.ldsp",
    "c.swsp",
    "c.sdsp",
    "c.flwsp",
    "c.fldsp",
    "c.fswsp",
    "c.fsdsp",
    "c.addi4spn",
    "c.addi16sp",
)
IMPLICIT_REGS = {**dict.fromkeys(_SP_FORMS, ("rs1", 2)), "c.jalr": ("rd", 1)}
_PARTNER_TARGET = "9:"  # the partner's "1:" target label is renumbered so it can't capture the IUT's "1f"
_STALE_TARGET = "8:"  # where a jump IUT that reads a stale target goes


@dataclass(frozen=True)
class Case:
    """One hazard scenario: kind, which instruction runs first, and the partner."""

    kind: str  # raw, war, waw
    iut_first: bool
    partner: Partner
    # slow: a divide produces the store's address and data just before it (memory RAW); hi: the partner shares the
    # second register of a pair; ra: a jump IUT's base is ra, which return-address prediction treats specially.
    variant: str = ""

    def bin_name(self, delay: int, sew: int | None) -> str:
        """Label suffix; bins exist only for the IUT-second, delay-0 cases."""
        order = "_iut_first" if self.iut_first else ""
        variant = f"_{self.variant}" if self.variant else ""
        return f"{self.kind}_{self.partner.category}{variant}{order}_d{delay}" + (f"_sew{sew}" if sew else "")


@dataclass(frozen=True)
class Resolved:
    """A partner with its templates filled in for one testcase."""

    name: str
    exts: tuple[str, ...]
    gate: str | None


@dataclass
class Block:
    """Setup, test and check lines of one formatted instruction."""

    setup: list[str]
    test: list[str]
    check: list[str]


_PSEUDO_TYPES = {"CSR_READ", "CSR_WRITE", "CSR_SET", "VSET", "ASM"}  # partner types formatted here, not registered


def _classes(instr_type: str) -> set[str]:
    if instr_type in _PSEUDO_TYPES:
        return set()
    return {*SCALAR_CLASSES.get(instr_type, ()), *get_instruction_type_config(instr_type).instruction_class}


def _fp_precision(instr_name: str, operand: str, sew: int | None) -> str:
    """FP precision (s, d, h, q) of an IUT operand; bf16 values use the half-precision partners."""
    if sew is not None:
        return VECTOR_FP.get(sew, ("s",))[0]
    parts = instr_name.removeprefix("c.").split(".")
    if parts[0][:2] in ("fl", "fs") and len(parts) == 1:  # flw, fsd, flwsp, ...
        letter = parts[0][2]
    elif len(parts) == 3 and parts[0] in ("fcvt", "fcvtmod", "fmv", "fmvh", "fmvp"):
        dest, source = parts[1:]
        letter = dest if operand == "fd" or source == "x" else source
    else:
        letter = parts[-1]
    return {"d": "d", "h": "h", "bf16": "h", "q": "q"}.get(letter, "s")


def _resolve(
    partner: Partner,
    instr_name: str,
    operand: str,
    sew: int | None,
    shared: int | None,
    test_data: TestData,
    *extra: str,
) -> Resolved:
    precision = _fp_precision(instr_name, operand, sew)
    fp_ext, fpmem_ext, letter = FP_PRECISIONS[precision]
    vf_ext = VECTOR_FP[sew][1] if sew in VECTOR_FP else ""
    fill = {"x": "w" if test_data.xlen == 32 else "d", "p": precision, "m": letter, "fp": fp_ext, "fpmem": fpmem_ext}
    fill |= {"e": sew, "vf": vf_ext, "xf": "F" if test_data.xlen == 32 else "D", "shared": shared}
    exts = (*(e.format(**fill) for e in partner.ext.split(",")), *extra) if partner.ext else extra
    gate = partner.gate or (" && ".join(f"defined({e.upper()}_SUPPORTED)" for e in exts) if exts else None)
    return Resolved(partner.name.format(**fill), exts, gate)


def _available(partners: list[Partner], sew: int | None, test_data: TestData) -> list[Partner]:
    """Partners usable with an IUT: vector partners only with vector IUTs, vector FP only at an FP SEW. A cbo.zero
    could clear vector test data outside the block-aligned scratch region, so it doesn't pair with vector IUTs."""
    vector_iut = sew is not None
    return [
        p
        for p in partners
        if p.xlen in (None, test_data.xlen)
        and (vector_iut or not p.category.startswith("v"))
        and (sew in VECTOR_FP or "{vf}" not in (p.ext or ""))
        and not (vector_iut and p.instr_type == "CBO")
    ]


def _one_per_category(partners: list[Partner]) -> list[Partner]:
    categories = dict.fromkeys(p.category for p in partners)
    return [choice([p for p in partners if p.category == category]) for category in categories]


def _is_pointer(operand: str, instr_type: str) -> bool:
    """Address operands: the base of a load, store or jump, and the stride of a strided vector access."""
    classes = _classes(instr_type)
    return (operand == "rs1" and bool(_POINTER_CLASSES & classes)) or (operand == "rs2" and "strided" in classes)


def _cases(operand: str, instr_type: str, sew: int | None, test_data: TestData) -> list[Case]:
    """List the hazard scenarios for one IUT operand."""
    op = OPERANDS[operand]
    reads, writes = op.reads, op.writes
    if operand == "mem":
        reads, writes = "load" in _classes(instr_type), "store" in _classes(instr_type)
        assert reads or writes, f"{instr_type} has a memory operand: add it to SCALAR_CLASSES"
    pointer = _is_pointer(operand, instr_type)
    producers = _available(POINTER_PRODUCERS if pointer else op.producers, sew, test_data)
    if operand == "v0" and instr_type == "MM":
        producers = V0_WHOLE_PRODUCERS
    if instr_type == "CBO":  # two cbo.zero writes are indistinguishable
        producers = [p for p in producers if p.instr_type != "CBO"]
    if pointer and operand == "rs1" and sew != test_data.xlen:  # vmv.x.s can't produce an address
        producers = [p for p in producers if p.instr_type != "VMVXS"]
    mask_dest = instr_type in MASK_TYPES
    consumers = _available(MASK_CONSUMERS if mask_dest and operand == "vd" else op.consumers, sew, test_data)
    # fsd shows the NaN-box of a single or half result. Its setup loads a double, which needs the 8-byte data slots of
    # RV64: an F or Zfh test on RV32 has 4-byte slots.
    if _fp_precision(test_data.instr_name, operand, sew) not in ("s", "h") or test_data.xlen != 64:
        consumers = [p for p in consumers if p.category != "nanbox"]
    ordered = producers  # producers for the WAR and WAW cases
    if operand == "fflags":  # flags accumulate, so only a CSR write's order relative to the IUT is visible
        ordered = [p for p in producers if p.instr_type == "CSR_SET"]
    if operand == "frm":  # an fcsr write after the IUT would also clear the flags that the IUT's check reads
        ordered = [p for p in producers if p.name != "fcsr"]
    cases: list[Case] = []
    if reads:
        cases += [Case("raw", False, p) for p in _one_per_category(producers)]
        # A masked IUT's check reads v0, and a mask-producing IUT's check runs it again at VLMAX, so neither can follow
        # a partner that overwrote the source.
        if operand not in ("pc", "vtype", "v0") and not pointer and not mask_dest:
            cases.append(Case("war", True, choice(ordered)))
        if operand == "mem" and sew is None:  # a store whose address and data arrive after the load's address
            cases.append(Case("raw", False, choice([p for p in producers if p.instr_type in ("S", "A")]), "slow"))
        if pointer and "jump" in _classes(instr_type):  # a return through a just-written ra
            cases.append(Case("raw", False, choice(producers), "ra"))
    if writes:
        if consumers:
            cases += [Case("raw", True, p) for p in _one_per_category(consumers)]
            cases.append(Case("war", False, choice(consumers)))
        overwritten = MASK_OVERWRITTEN if mask_dest and operand == "vd" else choice(ordered)
        cases += [Case("waw", True, choice(ordered)), Case("waw", False, overwritten)]
    if operand in get_instruction_type_config(instr_type).pair_regs:  # through each register of the pair
        cases += [replace(case, variant="hi") for case in cases]
    return cases


def _access_bytes(name: str) -> int:
    """Bytes accessed by a scalar memory instruction; for cbo.zero, the byte its setup dirtied."""
    if name.startswith("cbo."):
        return 1
    if name.startswith(("amo", "lr.", "sc.")):
        return _BYTES[name.split(".")[1][0]]
    base = name.removeprefix("c.").removeprefix("f")
    return _BYTES[base[1]]


def _load_offset(load_name: str, load_type: str, *, store_name: str) -> int:
    """Random naturally aligned load offset inside the store's bytes, within the load's immediate range."""
    config = get_instruction_type_config(load_type)
    if not isinstance(config.imm_bits, int):
        return 0
    limit = 2 ** (config.imm_bits - 1) if config.imm_signed else 2**config.imm_bits
    size = _access_bytes(load_name)
    return choice([k for k in range(0, max(_access_bytes(store_name), size), size) if k < limit])


def _csr_value(csr: str, operand: str, iut: InstructionParams) -> int:
    """A legal value for a CSR_SET partner that changes the IUT's implicit operand."""
    vxrm = VXRM_MODES.index(iut.vxrm or "rnu")
    if operand == "vxrm":
        new_vxrm = choice([m for m in range(len(VXRM_MODES)) if m != vxrm])
        return new_vxrm if csr == "vxrm" else new_vxrm << 1
    if operand == "vxsat":  # clear vxsat, keeping the IUT's vxrm
        return 0 if csr == "vxsat" else vxrm << 1
    frm = iut.csr_frm_val or 0
    if operand == "frm":
        new_frm = RDN + RUP - frm
        return new_frm if csr == "frm" else new_frm << 5
    return DZ if csr == "fflags" else frm << 5 | DZ


def _int_extreme(kind: str | int, bits: int, *, signed: bool = True) -> int:
    """The max, min or umax (all ones) of a bits-wide integer as a signed value, or the given value."""
    if isinstance(kind, int):
        return kind
    if kind == "umax" or (kind == "max" and not signed):
        return -1
    if kind == "min" and not signed:
        return 0
    return (1 << (bits - 1)) - 1 if kind == "max" else -(1 << (bits - 1))


def _fp_value(fmt: str, kind: str) -> int:
    """Bit pattern of max (+inf), min (-inf), snan or 1.5 in an FP format."""
    exp_bits, man_bits = _FP_FORMATS[fmt]
    inf = ((1 << exp_bits) - 1) << man_bits
    return {
        "max": inf,
        "min": inf | 1 << (exp_bits + man_bits),
        "snan": inf | 1,
        "1.5": ((1 << (exp_bits - 1)) - 1) << man_bits | 1 << (man_bits - 1),
    }[kind]


def _set_elements(test_data: TestData, label: str, value: int, *, first_only: bool = True) -> str:
    """A copy of a vector data label with element 0 (or every element) set to value."""
    elements, width = test_data.vector_labels[label]
    value &= (1 << width) - 1
    new = f"{label}_{'e0' if first_only else 'all'}_{value:x}"
    test_data.register_vector_data(
        new, width, elements=[value, *elements[1:]] if first_only else [value] * len(elements)
    )
    return new


def _set_first_fp(test_data: TestData, label: str, instr_name: str, kind: str) -> str:
    """A copy of an FP vector data label whose element 0 is +inf, -inf, an sNaN or 1.5."""
    width = test_data.vector_labels[label][1]
    fmt = "bf16" if width == 16 and "bf16" in instr_name else _FP_BY_WIDTH[width]
    return _set_elements(test_data, label, _fp_value(fmt, kind))


def _choose_iut_values(
    instr_name: str, instr_type: str, operand: str, case: Case, iut: InstructionParams, test_data: TestData
) -> tuple[list[str], list[str]]:
    """Replace random IUT values that would often hide the hazard. Returns lines to run before both instructions,
    and lines for the wrong path of a transfer to the IUT."""
    xlen_mask = (1 << test_data.xlen) - 1
    mnemonic = instr_name.split(".")[0]
    base = mnemonic[:-1] if mnemonic.endswith("u") and mnemonic[:-1] in ORDERED else mnemonic
    sources = ("fs1", "fs2") if operand in ("fs1", "fs2") else ("rs1", "rs2")
    if base in ORDERED and operand in sources and getattr(iut, f"{sources[1]}val") is not None:
        kind = ORDERED[base][sources.index(operand)]
        if operand in ("fs1", "fs2"):
            value = _fp_value(test_data.fp_load_size, kind)
        else:
            value = _int_extreme(kind, test_data.xlen, signed=base == mnemonic) & xlen_mask
        for source in sources:
            setattr(iut, f"{source}val", value)
    # Zero tests: the stale value is the one that changes the result.
    if (instr_name in ("c.beqz", "c.bnez") and operand == "rs1") or (mnemonic == "czero" and operand == "rs2"):
        setattr(iut, f"{operand}val", 0)
    if mnemonic in ("beqi", "bnei") and operand == "rs1":
        iut.rs1val = (iut.immval or 0) & xlen_mask
    wrong_path: list[str] = []
    if operand == "pc" and instr_type in ("B", "CB", "BI"):
        # The branch at the target is taken, so it uses the pc. The wrong path after the transfer to it sets rs1 to a
        # value that would make it fall through.
        if instr_type == "B":
            iut.rs1val, iut.rs2val, not_taken = (1, 1, 0) if base in ("beq", "bge") else (0, 1, 1)
        elif instr_type == "CB":
            iut.rs1val = int(instr_name == "c.bnez")
            not_taken = 1 - iut.rs1val
        else:
            iut.rs1val = ((iut.immval or 0) + (mnemonic == "bnei")) & xlen_mask
            not_taken = ((iut.immval or 0) + (mnemonic == "beqi")) & xlen_mask
        wrong_path = [f"LI(x{iut.rs1}, {not_taken}) # wrong path: must not reach the IUT"]
    if mnemonic == "amocas" and operand == "rd":  # the compare fails, so rd (both registers of a pair) changes
        iut.rs1val = (iut.rdval or 0) ^ (1 | 1 << test_data.xlen if iut.rd_is_pair else 1)
    if operand == "mem" and mnemonic in AMO_CHANGING:
        iut.rs2val = _int_extreme(AMO_CHANGING[mnemonic], 8 * _access_bytes(instr_name)) & xlen_mask
    if mnemonic in ("vslideup", "vslidedown", "vrgather"):  # an offset of VLMAX or more would write no element
        if instr_name.endswith(".vx"):
            iut.rs1val = 1
        elif instr_name.endswith(".vi"):
            iut.immval = 1
    if instr_type == "CBO":  # it dirties the byte at the offset: nonzero, in the first block, aligned for amocas.q
        iut.immval = 16 * randint(1, 3)
    classes = _classes(instr_type)
    if operand == "rs2" and "strided" in classes and not iut.rs2val:  # the stale stride is the negated stride
        eew = parse_vector_instruction_info(instr_name, instr_type).load_store_eew
        assert eew is not None
        iut.rs2val = eew // 8
    if operand == "mem" and "indexed" in classes:  # element 0 accesses the scalar partner's bytes
        assert iut.vs2_val_pointer is not None
        iut.vs2_val_pointer = _set_elements(test_data, iut.vs2_val_pointer, 0)
    if operand == "fflags":  # an sNaN source raises only NV; an integer source of a conversion raises NX
        if iut.vs2_val_pointer:
            iut.vs2_val_pointer = _set_first_fp(test_data, iut.vs2_val_pointer, instr_name, "snan")
        elif iut.fs1val is not None:
            iut.fs1val = _fp_value("bf16" if instr_name.endswith("bf16") else test_data.fp_load_size, "snan")
    if operand == "frm":  # RDN and RUP round 1.5 to different integers, and its square root differently
        if iut.fs1val is not None and re.match(r"fround|fsqrt|fcvt\.[wl]u?\.", instr_name):
            iut.fs1val = _fp_value(test_data.fp_load_size, "1.5")
        elif iut.vs2_val_pointer and re.match(r"vf[wn]?cvt\.xu?\.f", instr_name):
            iut.vs2_val_pointer = _set_first_fp(test_data, iut.vs2_val_pointer, instr_name, "1.5")
        elif instr_name == "vfrec7.v":  # the reciprocal of the smallest subnormal overflows
            assert iut.vs2_val_pointer is not None
            iut.vs2_val_pointer = _set_elements(test_data, iut.vs2_val_pointer, 1)
    if operand == "vxsat":
        # The IUT saturates, except when a partner's clear of vxsat precedes it: then vxsat starts at 1 and the IUT
        # doesn't saturate, so an IUT that reads the stale vxsat leaves it set.
        assert iut.sew is not None and iut.vs2_val_pointer is not None
        saturate = case.iut_first or case.kind != "raw"
        vs2_kind, other_kind = SATURATING[mnemonic] if saturate else (0, 0)
        if saturate:
            iut.vs2_val_pointer = _set_elements(test_data, iut.vs2_val_pointer, _int_extreme(vs2_kind, iut.sew))
        other = _int_extreme(other_kind, iut.sew)
        if iut.vs1_val_pointer:
            iut.vs1_val_pointer = _set_elements(test_data, iut.vs1_val_pointer, other, first_only=saturate)
        elif instr_name.endswith(".vx"):
            iut.rs1val = max(-(1 << (test_data.xlen - 1)), min(other, (1 << (test_data.xlen - 1)) - 1)) & xlen_mask
        else:
            iut.immval = max(-16, min(other, 15))
        if not saturate:
            return ["csrwi vxsat, 1 # stale vxsat"], wrong_path
    return [], wrong_path


def _format(name: str, instr_type: str, params: InstructionParams, test_data: TestData, *, partner: bool) -> Block:
    """Format one instruction. A data-slot load advances the data pointer in its setup instead of its check,
    so a setup that runs after it reads the next slot."""
    if instr_type == "CSR_READ":
        seed = [f"fsflagsi {params.immval} # nonzero flags for the producer to read"] if params.immval else []
        return Block(seed, [f"csrr x{params.rd}, {name} # read {name}"], [write_sigupd(params.rd, test_data)])
    if instr_type == "CSR_WRITE":
        return Block(
            [],
            [f"csrw {name}, x{params.rs1} # write {name}"],
            [f"csrr x{params.rd}, {name} # read back {name}", write_sigupd(params.rd, test_data)],
        )
    if instr_type == "CSR_SET":
        return Block([f"LI(x{params.rs1}, {params.rs1val}) # new {name} value"], [f"csrw {name}, x{params.rs1}"], [])
    if instr_type == "VSET":
        other_sew = 16 if params.sew == 8 else 8
        return Block(
            [],
            [
                f"vsetivli x{params.temp_reg}, 1, e{other_sew}, m1, ta, ma # another SEW and vl",
                f"{load_test_vtype(params, '')} # back to the IUT's vtype with vl = VLMAX",
            ],
            [],
        )
    if instr_type == "ASM":
        return Block([], [name], [])
    setup, test, check = (
        [line for line in s.split("\n") if line] for s in format_instruction(name, instr_type, test_data, params)
    )
    if partner:  # renumber the partner's "1:" target so it can't capture the IUT's "1f"
        setup, test, check = (
            [_PARTNER_TARGET if line == "1:" else re.sub(r"\b1f\b", _PARTNER_TARGET[0] + "f", line) for line in lines]
            for lines in (setup, test, check)
        )
    advance = [line for line in check if line.endswith(_DATA_PTR_ADVANCE)]
    check = [line for line in check if line not in advance]
    if "store" in _classes(instr_type) and len(test) > 1:
        # A whole-register store reads its group back in its test block; move the read-back into the check so the
        # store is adjacent to the other instruction and the refill below precedes the read-back.
        test, check = test[:1], [*test[1:], *check]
    # A vector store's setup fills the tail of its read-back group. The other instruction's check may run first and
    # use that group as a temporary, so the fill (under its vsetvli) is repeated at the start of this check.
    fills = [i for i, line in enumerate(setup) if re.fullmatch(r"vmv\.v\.i v\d+, 0xd", line)]
    if fills:
        vsetvli = next(setup[i] for i in range(fills[0], -1, -1) if setup[i].startswith("vsetvli"))
        check = [vsetvli, *(setup[i] for i in fills), load_test_vtype(params, ""), *check]
    return Block([*setup, *advance], test, check)


_EXCLUSION = re.compile(r"#if (\(UDB_ELEN|defined \(ZVL)")


def _hoist_exclusion(block: Block) -> str | None:
    """Remove a vector formatter's LMUL/VLEN exclusion (an #if opening its setup, closed by the last #endif of its
    check) and return its condition, so the whole testcase can be wrapped in it."""
    for i, line in enumerate(block.setup):
        if _EXCLUSION.match(line):
            del block.setup[i]
            del block.check[max(j for j, check_line in enumerate(block.check) if check_line == "#endif")]
            # Its #else skips the block's test data, which the whole testcase's #else also does.
            for j, check_line in enumerate(block.check):
                if check_line.endswith("# skip test data"):
                    del block.check[j - 1 : j + 1]
                    break
            return line.removeprefix("#if ")
    return None


def _split_at_target(check: list[str], target: str) -> tuple[list[str], list[str]]:
    """Split a control transfer's check after its target label (no split for other instructions)."""
    labels = [line.split("#")[0].strip() for line in check]
    if target not in labels:
        return [], check
    index = labels.index(target) + 1
    return check[:index], check[index:]


def _iut_params(
    instr_name: str, instr_type: str, operand: str, sew: int | None, test_data: TestData
) -> InstructionParams:
    frm: dict[str, Any] = {"csr_frm_val": choice((RDN, RUP))} if operand == "frm" else {}
    if sew is None:
        fixed: dict[str, Any] = {"frm": "dyn", **frm} if frm else {}
        if instr_name == "c.addi16sp":  # the formatter takes the immediate as given: a nonzero multiple of 16
            fixed["immval"] = 16 * choice([i for i in range(-32, 32) if i])
        return generate_random_params(test_data, instr_type, exclude_regs=EXCLUDE_REGS, **fixed)
    # Vector IUTs run at VLMAX with full-register checks (the length suite).
    vector: dict[str, Any] = {}
    no_overlap: set[tuple[str, str]] = set()
    if "indexed" in _classes(instr_type):
        # A partner writing the shared register must not change the indices of an indexed access.
        no_overlap |= {("vs2", reg) for reg in ("vs3", "vd")}
    if operand == "v0":
        if MASK_LABEL not in test_data.vector_labels:
            test_data.register_vector_data(MASK_LABEL, 64, random_elements=VLEN_MAX // 64)
        no_overlap |= {("v0", reg) for reg in ("vs1", "vs2", "vs3", "vd")}
        vector |= {"masked": True, "maskval": MASK_LABEL}
    if instr_type in MASK_TYPES:  # a mask written over a source would reach both checks
        no_overlap |= {("vd", reg) for reg in ("vs1", "vs2")}
    if no_overlap:
        vector["additional_no_overlap"] = no_overlap
    if operand in ("vxrm", "vxsat"):  # a vxsat test sets vxrm too, so a vcsr partner can keep it
        vector["vxrm"] = choice(VXRM_MODES)
    lmul = get_base_lmul(instr_name, instr_type, sew)
    return generate_random_vector_params(
        test_data, instr_name, instr_type, lmul, sew, suite="length", vl="vlmax", **vector, **frm
    )


@dataclass
class Reservation:
    """Vector registers kept from the partner until the vector IUT is formatted."""

    held: list[int]
    iut_operands: dict[str, tuple[int, int]]


def _reserve_for_iut(instr_name: str, instr_type: str, test_data: TestData) -> Reservation:
    """Take the vector registers the IUT's formatter claims (v0 for its mask or carry, and the read-back group of a
    store, which needs as many registers as vs3), so the partner's registers avoid them; a partner uses v0 only as the
    shared register. Also pin the IUT's operands under other names: a partner formatter releases its sources by name,
    and a name that the partner doesn't randomize still refers to the IUT's group."""
    vec_regs = test_data.vec_regs
    held = [0] if 0 in vec_regs.reg_list else []
    vec_regs.consume_registers(held)
    config = get_instruction_type_config(instr_type)
    if "store" in config.instruction_class and "vs3" in vec_regs.operand_map:
        assert config.vector_data is not None
        _, width = vec_regs.operand_map["vs3"]
        segments = parse_vector_instruction_info(instr_name, instr_type).segments
        segments = segments if "vs3" in config.vector_data.segmented_regs else 1
        held += vec_regs.get_registers(1, lmul=width // segments, segments=segments)
    iut_operands = dict(vec_regs.operand_map)
    vec_regs.operand_map |= {f"iut_{name}": group for name, group in iut_operands.items()}
    return Reservation(held, iut_operands)


def _release_for_iut(reservation: Reservation, test_data: TestData) -> None:
    """Undo _reserve_for_iut before formatting the IUT, whose formatter then releases its own sources by name. The
    partner's groups leave the operand map but stay allocated, so the IUT's check temporaries avoid them."""
    vec_regs = test_data.vec_regs
    vec_regs.return_registers(reservation.held)
    for name in reservation.iut_operands:
        del vec_regs.operand_map[f"iut_{name}"]
    vec_regs.operand_map |= reservation.iut_operands


def _partner_params(
    partner: Partner, name: str, fixed: dict[str, Any], operand: str, iut: InstructionParams, test_data: TestData
) -> InstructionParams:
    if partner.instr_type == "CSR_SET":
        reg = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        return InstructionParams(rs1=reg, rs1val=_csr_value(partner.name, operand, iut))
    if partner.instr_type.startswith("CSR_"):
        params = InstructionParams(**fixed)
        if params.rd is None:
            params.rd = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        if partner.instr_type == "CSR_READ" and partner.roles == ("rd",):  # fcsr produces an integer
            params.immval = randint(1, 31)
        return params
    if partner.instr_type == "VSET":
        temp_reg = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        return InstructionParams(sew=iut.sew, lmul=iut.lmul, ta=iut.ta, ma=iut.ma, vl="vlmax", temp_reg=temp_reg)
    if partner.instr_type == "ASM":
        return InstructionParams()
    if partner.category.startswith("v"):
        assert iut.sew is not None and iut.lmul is not None, f"vector partner {name} needs a vector IUT"
        return generate_random_vector_params(
            test_data,
            name,
            partner.instr_type,
            iut.lmul,
            iut.sew,
            suite="length",
            vl="vlmax",
            label_tag="_partner",
            **fixed,
        )
    params = generate_random_params(test_data, partner.instr_type, exclude_regs=EXCLUDE_REGS, **fixed)
    if name.startswith("f"):  # precision of the partner's FP sources, from its mnemonic
        precision = {"d": "double", "h": "half", "q": "quad"}.get(name.split(".")[-1][-1], "single")
        params.fp_load_type = precision  # type: ignore[assignment]
    return params


def _hazard_testcase(
    instr_name: str,
    instr_type: str,
    operand: str,
    sew: int | None,
    coverpoint: str,
    case: Case,
    delay: int,
    test_data: TestData,
) -> TestChunk:
    partner = case.partner
    slow = case.variant == "slow"
    memory = operand == "mem"
    pointer = _is_pointer(operand, instr_type)
    vector_iut = sew is not None
    partner_stores = "store" in _classes(partner.instr_type)
    vector_partner = partner.category.startswith("v")
    role = choice(partner.roles)

    tc = test_data.begin_test_chunk()
    vec_regs = test_data.vec_regs.copy()
    iut = _iut_params(instr_name, instr_type, operand, sew, test_data)
    fixed: dict[str, Any] = dict(partner.fixed)
    shared_param = OPERANDS[operand].shared
    implicit_param, implicit_reg = ("rs1", 1) if case.variant == "ra" else IMPLICIT_REGS.get(instr_name, ("", 0))
    # Take the implicit register first, so that a signature or data pointer moves off it before any formatter uses
    # it. The IUT's formatter claims it again.
    relocate = test_data.int_regs.consume_registers([implicit_reg]) if implicit_reg else ""
    shared = getattr(iut, shared_param) if shared_param else None
    if shared_param and shared_param == implicit_param:
        if shared is not None:
            test_data.int_regs.return_register(shared)
            setattr(iut, shared_param, implicit_reg)
        shared = implicit_reg
    if shared_param:
        assert shared is not None, f"{instr_name} has no {operand}"
        shared += case.variant == "hi"
        fixed[role] = shared
    resolved = _resolve(partner, instr_name, operand, sew, shared, test_data, *(("M",) if slow else ()))
    if shared_param in test_data.vec_regs.operand_map:
        # Keep the shared group allocated when a formatter releases its own source operand of that name, so no check
        # uses it as a temporary before the other instruction's check reads it.
        test_data.vec_regs.operand_map["hazard_shared"] = test_data.vec_regs.operand_map[shared_param]
    if partner.instr_type == "B" and not case.iut_first:
        fixed["rs2val"] = fixed["rs1val"] = randint(0, 2**test_data.xlen - 1)  # taken, so the IUT follows the branch
    partner_imm = "immval" in fixed or (
        partner.instr_type not in _PSEUDO_TYPES
        and "immval" in (get_instruction_type_config(partner.instr_type).required_params or ())
    )
    if memory and vector_iut:
        if partner_imm:
            fixed["immval"] = 0  # scalar partners access the first bytes of the vector
    elif memory:
        # Stores use offset 0 from the shared base; a load reads a naturally aligned part of the store.
        load_name, load_type = (instr_name, instr_type) if partner_stores else (resolved.name, partner.instr_type)
        offset = _load_offset(load_name, load_type, store_name=resolved.name if partner_stores else instr_name)
        if iut.immval is not None:
            iut.immval = 0 if "store" in _classes(instr_type) else offset
        if partner_imm:
            fixed["immval"] = 0 if partner_stores else offset
    if partner.instr_type == "CBO":  # its setup dirties the byte at the offset (see _choose_iut_values)
        fixed["immval"] = 16 * randint(1, 3)
    prelude, wrong_path = _choose_iut_values(instr_name, instr_type, operand, case, iut, test_data)
    extra_regs = test_data.int_regs.get_registers(2, exclude_regs=EXCLUDE_REGS) if slow else []
    if slow:  # the store gets its own base register, which a divide by one produces late
        fixed["rs1"] = extra_regs[0]
    reservation = _reserve_for_iut(instr_name, instr_type, test_data) if vector_iut else None
    params = _partner_params(partner, resolved.name, fixed, operand, iut, test_data)
    # Delay instructions write a register that neither instruction nor any check uses.
    delay_reg = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS) if delay else None
    delays = [f"addi x{delay_reg}, x0, {i + 1} # delay: independent of both instructions" for i in range(delay)]
    if operand == "fflags" and vector_partner:  # every element is the smallest subnormal, divided by zero
        assert params.vs2_val_pointer is not None
        params.vs2_val_pointer = _set_elements(test_data, params.vs2_val_pointer, 1, first_only=False)

    first = "IUT" if case.iut_first else "partner"
    tc.code.append(
        f"# Testcase {coverpoint} {case.kind.upper()}: {first} first; partner {resolved.name} {role}, "
        f"IUT {instr_name} {operand}, delay {delay}" + (f", SEW {sew}" if vector_iut else "")
    )
    if relocate:
        tc.code.append(relocate)
    label = test_data.add_testcase(case.bin_name(delay, sew), coverpoint)

    # The setup that defines a shared memory address goes last: the store's, or the vector instruction's when a
    # vector IUT pairs with a scalar partner. A scalar instruction is formatted in emission order, because its setup
    # reads the next data slots. A vector partner is formatted first, so the IUT's check temporaries avoid its
    # registers (a store's read-back group is filled in its setup).
    partner_last = memory and partner_stores and (vector_partner or not vector_iut)
    iut_formatted_first = partner_last and not vector_partner
    blocks: dict[str, Block] = {}
    data_count = 0
    for who in ("IUT", "partner") if iut_formatted_first else ("partner", "IUT"):
        start = len(tc.data_values)
        if who == "IUT":
            if reservation:
                _release_for_iut(reservation, test_data)
            if implicit_reg:
                test_data.int_regs.return_register(implicit_reg)
            blocks[who] = _format(instr_name, instr_type, iut, test_data, partner=False)
        else:
            blocks[who] = _format(resolved.name, partner.instr_type, params, test_data, partner=True)
            data_count = len(tc.data_values) - start
            assert not (data_count and partner_last and not iut_formatted_first), (
                f"{resolved.name} setup would read the IUT's data slots"
            )
    iut_block, partner_block = blocks["IUT"], blocks["partner"]
    exclusions = dict.fromkeys(c for c in (_hoist_exclusion(iut_block), _hoist_exclusion(partner_block)) if c)

    # A pointer producer copies the pointer from a second register; the IUT's register gets a stale address, so a
    # DUT that misses the RAW hazard accesses the wrong location: a neighbouring doubleword, the next cache block for
    # a cbo, the negated stride, or for a jump the end of the testcase, which skips its checks.
    stale: list[str] = []
    pad: list[str] = []
    if pointer:
        if partner.instr_type == "L":
            stale = [f"SREG x{shared}, 0(x{params.rs1}) # put the pointer in the load's data slot"]
        elif partner.instr_type == "F2X":
            move = resolved.name.replace("fmv.x.", "fmv.") + ".x"
            stale = [f"{move} f{params.fs1}, x{shared} # the producer's source holds the pointer"]
        elif partner.instr_type == "VMVXS":
            stale = [f"vmv.s.x v{params.vs2}, x{shared} # the producer's source holds the pointer"]
        else:
            stale = [f"mv x{params.rs1}, x{shared} # producer copies the pointer"]
        if operand == "rs2":
            stale.append(f"neg x{shared}, x{shared} # stale stride")
        elif "jump" in _classes(instr_type):
            stale.append(f"LA(x{shared}, {_STALE_TARGET[0]}f{-(iut.immval or 0):+d}) # stale target, less the offset")
            pad = [_STALE_TARGET]
        elif instr_type == "CBO":
            stale.append(f"addi x{shared}, x{shared}, UDB_CACHE_BLOCK_SIZE # stale pointer")
        else:
            stale.append(f"xori x{shared}, x{shared}, 8 # stale pointer")
    if partner.instr_type == "B" and shared_param:
        # A branch consumer compares the shared register with its stale value, so its direction shows which it read.
        other = getattr(params, "rs2" if role == "rs1" else "rs1")
        stale.append(f"mv x{other}, x{shared} # the branch's other source is the stale value")
    if slow:
        one, late = extra_regs[1], params.rs1
        stale += [
            f"LI(x{one}, 1)",
            f"mv x{shared}, x{late} # the load's address is ready early",
            f"divu x{late}, x{late}, x{one} # the store's address arrives late",
            f"divu x{params.rs2}, x{params.rs2}, x{one} # and so does its data",
        ]
    stale += prelude

    setups = [*iut_block.setup, *partner_block.setup] if partner_last else [*partner_block.setup, *iut_block.setup]
    body = [*setups, *stale]

    # A control transfer that runs first lands on the second instruction.
    if case.iut_first:
        first_test, second_block = iut_block.test, partner_block
        target, first_rest = _split_at_target(iut_block.check, "1:")
    else:
        first_test, second_block = partner_block.test, iut_block
        target, first_rest = _split_at_target(partner_block.check, _PARTNER_TARGET)
        if target:
            target = [*target[:-1], *wrong_path, target[-1]]
    base = iut.rs1val_pointer if vector_iut else "scratch"
    restore = [f"LA(x{shared}, {base}) # restore the shared base address"] if memory else []
    if vector_iut and first_rest:
        # The second check may change vtype (mask-producing checks use e8, m8); both instructions ran at the IUT's.
        restore.append(f"{load_test_vtype(iut, '')} # restore the vtype for the first instruction's check")
    # A random nop shifts this pair and every later one, so across a suite pairs fall at every offset in a fetch block:
    # some share a block and some straddle two.
    body += ["nop # vary the pair's fetch alignment"] * randint(0, 1)
    body += [label, *first_test, *target, *delays, *second_block.test]
    body += [*second_block.check, *restore, *first_rest, *pad]

    # The testcase runs only when the partner's extensions are implemented and the vector exclusions hold; otherwise
    # the data pointer skips its test data, so later testcases stay aligned.
    config = test_data.config
    suite_exts = {config.testsuite, *config.extra_extensions}
    partner_gated = not set(resolved.exts) <= suite_exts  # the test already requires the partner's extensions
    conditions = [c for c in (resolved.gate if partner_gated else None, *exclusions) if c]
    gate = " && ".join(f"({c})" if "||" in c and len(conditions) > 1 else c for c in conditions) or None
    data_reg = test_data.int_regs.data_reg
    skip = (
        [f"addi x{data_reg}, x{data_reg}, {len(tc.data_values)}*SIG_STRIDE # skip test data"]
        if tc.data_values
        else None
    )
    tc.code.extend(gated(arch_block(body, *resolved.exts) if partner_gated else body, gate, skip))

    chunk = test_data.end_test_chunk()
    held = {*iut.used_int_regs, *params.used_int_regs, *extra_regs, *([delay_reg] if delay_reg else [])}
    test_data.int_regs.return_registers(sorted(held))
    test_data.float_regs.return_registers(sorted({*iut.used_float_regs, *params.used_float_regs}))
    test_data.vec_regs.reg_list, test_data.vec_regs.allocation_map, test_data.vec_regs.operand_map = (
        vec_regs.reg_list,
        vec_regs.allocation_map,
        vec_regs.operand_map,
    )
    return chunk


@add_coverpoint_generator("cp_hazard")
def make_cp_hazard(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate RAW, WAR and WAW hazard tests for one IUT operand at delay 0 and a random delay of 1-3,
    at each SEW of a vector IUT."""
    sews, coverpoint = extract_coverpoint_sews(coverpoint)
    operand = coverpoint.removeprefix("cp_hazard_").split("_")[0]  # cp_hazard_mem_<load|store|amo> -> mem
    if operand not in OPERANDS:
        raise ValueError(f"Unknown hazard operand {operand!r} in {coverpoint} for {instr_name}")
    return [
        _hazard_testcase(instr_name, instr_type, operand, sew, coverpoint, case, delay, test_data)
        for sew in sews or [None]
        for case in _cases(operand, instr_type, sew, test_data)
        for delay in (0, randint(1, 3))
    ]
