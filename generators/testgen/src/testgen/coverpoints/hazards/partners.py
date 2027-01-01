##################################
# hazards/partners.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""Partner instructions of the hazard tests: the tables of producers and consumers for each IUT operand."""

from dataclasses import dataclass, field
from typing import Any

from testgen.formatters import get_instruction_type_config


@dataclass(frozen=True)
class Partner:
    """A secondary producer or consumer instruction (SPI/SCI in the CTP).

    name: mnemonic, or the CSR for CSR_READ/CSR_WRITE/CSR_SET partners. Templates: {x} is w or d for XLEN,
        {p} the IUT operand's FP precision (s, d, h, q), {m} its load/store letter (w, d, h, q) and {e} the SEW.
    instr_type: formatter type, CSR_READ (csrr rd), CSR_WRITE (csrw rs1), CSR_SET (csrw of a chosen value),
        VSET (a vsetivli to another vtype and vl, then name sets those the IUT needs) or ASM (name is the instruction).
    roles: partner operands that may carry the shared register, separated by / (one is chosen at random), or "".
    category: functional-unit category from the CTP hazard tables. Vector categories (v*) pair only with vector
        IUTs and run at the IUT's SEW and LMUL, except that a VSET partner also pairs with a vset{i}vl{i} IUT; the
        scalar-vector paths are exercised from the vector IUT's side.
    ext: comma-separated extensions enabled with .option arch around the partner and required by its gate.
        {xf} is the one with fmv.x at XLEN, {fp} and {fpmem} are the precision's arithmetic and load/store extensions,
        {vf} the vector FP
        extension for the SEW.
    fixed: fixed partner parameters.
    xlen: only use the partner at this XLEN.
    """

    name: str
    instr_type: str
    roles: str
    category: str
    ext: str | None = None
    fixed: dict[str, Any] = field(default_factory=dict)
    xlen: int | None = None


# Instructions that write an integer register, by category.
INT_PRODUCERS = [
    Partner("addi", "I", "rd", "alu"),
    Partner("auipc", "U", "rd", "alu"),
    Partner("sll", "R", "rd", "complex"),
    Partner("cpop", "I1", "rd", "complex", "Zbb"),
    Partner("clmul", "R", "rd", "complex", "Zbc"),
    Partner("sha256sig0", "I1", "rd", "complex", "Zknh"),
    Partner("lw", "L", "rd", "memory"),
    Partner("amoswap.w", "A", "rd", "memory", "Zaamo"),
    Partner("jal", "J", "rd", "control"),
    Partner("fcsr", "CSR_READ", "rd", "csr", "F"),
    Partner("mul", "R", "rd", "mult", "Zmmul"),
    Partner("div", "R", "rd", "mult", "M"),
    Partner("fcvt.w.s", "F2X", "rd", "float", "F"),
    Partner("fmv.x.w", "F2X", "rd", "float", "F"),
    Partner("fclass.s", "FIX", "rd", "float", "F"),
    Partner("feq.s", "FC", "rd", "float", "F"),
    Partner("vmv.x.s", "VMVXS", "rd", "vint"),
]
# Producers of a pointer, AVL or vtype: each copies a source holding it into rd (see _stale_pointer): rs1, the data
# slot of a load, fs1 of fmv.x (FLEN >= XLEN), or element 0 of vs2 for vmv.x.s (which sign-extends a SEW-wide
# element, so a base address needs SEW = XLEN). No unprivileged CSR or control transfer can produce a given address.
POINTER_PRODUCERS = [
    Partner("addi", "I", "rd", "alu", fixed={"immval": 0}),
    Partner("sll", "R", "rd", "complex", fixed={"rs2": 0, "rs2val": 0}),
    Partner("mul", "R", "rd", "mult", "Zmmul", fixed={"rs2val": 1}),
    Partner("div", "R", "rd", "mult", "M", fixed={"rs2val": 1}),
    Partner("l{x}", "L", "rd", "memory", fixed={"immval": 0}),
    Partner("fmv.x.{x}", "F2X", "rd", "float", "{xf}"),
    Partner("vmv.x.s", "VMVXS", "rd", "vint"),
]
# Instructions that read an integer register, by category.
INT_CONSUMERS = [
    Partner("add", "R", "rs1/rs2", "alu"),
    Partner("addi", "I", "rs1", "alu"),
    Partner("srl", "R", "rs1/rs2", "complex"),
    Partner("sh1add", "R", "rs1/rs2", "complex", "Zba"),
    Partner("binv", "R", "rs1/rs2", "complex", "Zbs"),
    Partner("aes32dsmi", "RB", "rs1/rs2", "complex", "Zknd", xlen=32),
    Partner("aes64dsm", "R", "rs1/rs2", "complex", "Zknd", xlen=64),
    Partner("sw", "S", "rs2", "memory"),
    Partner("amoswap.w", "A", "rs2", "memory", "Zaamo"),
    Partner("beq", "B", "rs1/rs2", "control"),
    Partner("fflags", "CSR_WRITE", "rs1", "csr", "F"),
    Partner("mul", "R", "rs1/rs2", "mult", "Zmmul"),
    Partner(
        "rem", "R", "rs1", "mult", "M"
    ),  # a random divisor rarely changes a quotient; a remainder keeps the dividend
    Partner("fcvt.s.w", "X2F", "rs1", "float", "F"),
    Partner("fmv.w.x", "X2F", "rs1", "float", "F"),
    Partner("vadd.vx", "VVX", "rs1", "vint"),
    Partner("vmv.v.x", "VMVVX", "rs1", "vint"),
]
# Instructions that write and read a floating-point register, at the precision of the shared IUT operand.
FP_PRODUCERS = [
    Partner("fl{m}", "FL", "fd", "memory", "{fpmem}"),
    Partner("fmadd.{p}", "FR4", "fd", "float", "{fp}"),
    Partner("fdiv.{p}", "FR", "fd", "float", "{fp}"),
    Partner("fsqrt.{p}", "FI", "fd", "float", "{fp}"),
    Partner("fli.{p}", "FLI", "fd", "float", "Zfa,{fp}"),
    Partner("vfmv.f.s", "FVMVFS", "fd", "vfloat", "{vf}"),
]
FP_CONSUMERS = [
    Partner("fs{m}", "FS", "fs2", "memory", "{fpmem}"),
    Partner("fmadd.{p}", "FR4", "fs1/fs2/fs3", "float", "{fp}"),
    Partner("fdiv.{p}", "FR", "fs1/fs2", "float", "{fp}"),
    Partner("fsqrt.{p}", "FI", "fs1", "float", "{fp}"),
    Partner("fsgnj.{p}", "FR", "fs1", "float", "{fp}"),  # copies fs1: unlike feq or fclass, every bit is visible
    Partner("vfadd.vf", "FVVF", "fs1", "vfloat", "{vf}"),
    Partner("vfmv.v.f", "FVMVVF", "fs1", "vfloat", "{vf}"),
    Partner("fsd", "FS", "fs2", "nanbox", "D"),  # stores the NaN-box of a single- or half-precision result too
]
# Instructions that write and read a vector register group. The whole-register ones access one register, which can be
# any register of the IUT's group.
WHOLE_REGISTER_TYPES = ("VMVR", "VLR", "VSR")
VEC_PRODUCERS = [
    Partner("vle{e}.v", "VLUS", "vd", "vmem"),
    Partner("vl1re{e}.v", "VLR", "vd", "vmem"),
    Partner("vadd.vi", "VVI", "vd", "vint"),
    Partner("vmv1r.v", "VMVR", "vd", "vint"),
    Partner("vfadd.vf", "FVVF", "vd", "vfloat", "{vf}"),
]
VEC_CONSUMERS = [
    Partner("vse{e}.v", "VSUS", "vs3", "vmem"),
    Partner("vs1r.v", "VSR", "vs3", "vmem"),
    Partner("vmv1r.v", "VMVR", "vs2", "vint"),
    Partner("vadd.vv", "VVV", "vs1/vs2", "vint"),
    Partner("vadd.vi", "VVI", "vs2", "vint"),
    Partner("vmacc.vv", "VVV_ACC", "vs1/vs2", "vint"),
    Partner("vfadd.vv", "FVVV", "vs1/vs2", "vfloat", "{vf}"),
    Partner("vfsqrt.v", "FVV", "vs2", "vfloat", "{vf}"),
    Partner("vfmacc.vv", "FVVV_ACC", "vs1/vs2", "vfloat", "{vf}"),
]
# Instructions that write memory and that read memory; rs1 is the shared base address.
MEM_PRODUCERS = [
    Partner("s{x}", "S", "rs1", "memory"),
    Partner("amoswap.{x}", "A", "rs1", "memory", "Zaamo"),
    Partner("cbo.zero", "CBO", "rs1", "memory", "Zicboz"),
    Partner("fsw", "FS", "rs1", "float", "F"),
    Partner("vse{e}.v", "VSUS", "rs1", "vmem"),
]
MEM_CONSUMERS = [
    Partner("l{x}", "L", "rs1", "memory"),
    Partner("amoswap.{x}", "A", "rs1", "memory", "Zaamo"),
    Partner("flw", "FL", "rs1", "float", "F"),
    Partner("vle{e}.v", "VLUS", "rs1", "vmem"),
]
# Taken control transfers whose target is the IUT.
PC_PRODUCERS = [
    Partner("jal", "J", "rd", "control"),
    Partner("jalr", "JR", "rd", "control"),
    Partner("beq", "B", "rs1", "control"),
]
# Writers and readers of the accumulated FP exception flags and of the dynamic rounding mode.
# CSR partners reach the field through either alias CSR. Every fflags producer raises only DZ (a division of the
# smallest subnormal by zero), and the IUT raises other flags (see _set_fp_source), so a lost or reordered
# update is visible.
FFLAGS_PRODUCERS = [
    Partner("fflags", "CSR_SET", "", "csr", "F"),
    Partner("fcsr", "CSR_SET", "", "csr", "F"),
    Partner("fdiv.{p}", "FR", "", "float", "{fp}", fixed={"fs1val": 1, "fs2val": 0}),
    Partner("vfdiv.vf", "FVVF", "", "vfloat", "{vf}", fixed={"fs1val": 0}),
]
FFLAGS_CONSUMERS = [
    Partner("fflags", "CSR_READ", "", "csr", "F"),
    Partner("fcsr", "CSR_READ", "", "csr", "F"),
]
FRM_PRODUCERS = [
    Partner("frm", "CSR_SET", "", "csr", "F"),
    Partner("fcsr", "CSR_SET", "", "csr", "F"),
]
# Writers and readers of the vector CSRs (vxrm and vxsat are also fields of vcsr), and of the mask register v0.
VXRM_PRODUCERS = [Partner("vxrm", "CSR_SET", "", "csr"), Partner("vcsr", "CSR_SET", "", "csr")]
VXSAT_PRODUCERS = [Partner("vxsat", "CSR_SET", "", "csr"), Partner("vcsr", "CSR_SET", "", "csr")]
VXSAT_CONSUMERS = [Partner("vxsat", "CSR_READ", "", "csr"), Partner("vcsr", "CSR_READ", "", "csr")]
# vsetivli can't set the VLMAX that a vector IUT needs.
VTYPE_PRODUCERS = [Partner("vsetvli", "VSET", "", "vint"), Partner("vsetvl", "VSET", "", "vint")]
VL_PRODUCERS = [*VTYPE_PRODUCERS, Partner("vsetivli", "VSET", "", "vint")]
# The mask producers other than vl1re8.v, which loads random bits, invert every mask bit below vl (see invert_mask).
V0_PRODUCERS = [
    Partner("vmnot.m v0, v0", "ASM", "", "vint"),
    Partner("vmsne.vi", "MVI", "", "vint", fixed={"vd": 0, "immval": 0}),
    Partner("vlm.v", "VLM", "", "vmem", fixed={"vd": 0}),
    Partner("vl1re8.v", "VLR", "", "vmem", fixed={"vd": 0}),
]
# Mask writes leave the bits of v0 from vl up agnostic. The checks of vmsbf.m, vmsif.m and vmsof.m run them again with
# vl = VLEN under that mask, so their producers write every bit (they run at LMUL 1).
V0_WHOLE_PRODUCERS = [
    Partner("vxor.vi v0, v0, -1", "ASM", "", "vint"),
    Partner("vl1re8.v", "VLR", "", "vmem", fixed={"vd": 0}),
]
# Readers of a mask result. Its tail is always agnostic, so a data consumer could see implementation-defined bits;
# vcpop.m reads only the bits below vl.
MASK_CONSUMERS = [Partner("vcpop.m", "XV", "vs2", "vint")]
# A producer whose result a mask then overwrites. It writes the whole register, because the bits from vl up may keep its
# value, and its check is left out, because it would see the mask's agnostic tail.
MASK_OVERWRITTEN = Partner("vl1re8.v", "VLR", "vd", "vmem")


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
    "vl": Operand(VL_PRODUCERS, [], True, False, None),  # vset{i}vl{i} with rd = rs1 = x0 keeps vl
    "vxrm": Operand(VXRM_PRODUCERS, [], True, False, None),
    "vxsat": Operand(VXSAT_PRODUCERS, VXSAT_CONSUMERS, True, True, None),  # saturation flag accumulates
}
# FP precision -> (arithmetic extension, load/store extension, load/store letter)
FP_PRECISIONS = {"s": ("F", "F", "w"), "d": ("D", "D", "d"), "h": ("Zfh", "Zfhmin", "h"), "q": ("Q", "Q", "q")}
# SEW -> (FP precision, vector FP extension)
VECTOR_FP = {16: ("h", "Zvfh"), 32: ("s", "Zve32f"), 64: ("d", "Zve64d")}
VSET_TYPES = ("VSETVLI", "VSETIVLI", "VSETVL")
_POINTER_CLASSES = {"load", "store", "jump"}
# Classes of the scalar memory and jump types, by testplan type; vector types carry theirs in instruction_class.
SCALAR_CLASSES = {
    **dict.fromkeys(("L", "LR", "FL", "CL", "CLB", "CLH", "CFL", "CFLS", "CILS"), ("load",)),
    **dict.fromkeys(("S", "FS", "CS", "CSB", "CSH", "CSS", "CFS", "CFSS", "CBO"), ("store",)),
    **dict.fromkeys(("A", "AC", "AP"), ("load", "store")),
    **dict.fromkeys(("JR", "CJR", "CJALR"), ("jump",)),
}
ZILX_TYPES = ("XL", "XLS", "XLUW")  # indexed loads: rs1 is the index and rs2 the base


PSEUDO_TYPES = {
    "CSR_READ",
    "CSR_WRITE",
    "CSR_SET",
    "VSET",
    "ASM",
}  # partner types formatted in pseudo.py, not registered


def instr_classes(instr_type: str) -> set[str]:
    if instr_type in PSEUDO_TYPES:
        return set()
    return {*SCALAR_CLASSES.get(instr_type, ()), *get_instruction_type_config(instr_type).instruction_class}


def writes_mask(instr_type: str) -> bool:
    """Whether a vector instruction's vd is a mask."""
    config = get_instruction_type_config(instr_type).vector_data
    return config is not None and "vd" in config.mask_regs


def fp_precision(instr_name: str, operand: str, sew: int | None) -> str:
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


def resolve(partner: Partner, instr_name: str, operand: str, sew: int | None, xlen: int) -> tuple[str, tuple[str, ...]]:
    """Fill in a partner's templates for an IUT operand. Returns its mnemonic and its extensions."""
    precision = fp_precision(instr_name, operand, sew)
    fp_ext, fpmem_ext, letter = FP_PRECISIONS[precision]
    vf_ext = VECTOR_FP[sew][1] if sew in VECTOR_FP else ""
    fill = {"x": "w" if xlen == 32 else "d", "xf": "F" if xlen == 32 else "D", "e": sew, "p": precision, "m": letter}
    fill |= {"fp": fp_ext, "fpmem": fpmem_ext, "vf": vf_ext}
    return partner.name.format(**fill), tuple(partner.ext.format(**fill).split(",")) if partner.ext else ()


def is_pointer(operand: str, instr_type: str) -> bool:
    """Operands that need a particular value: the base of a load, store or jump, the index of a Zilx load, the stride of
    a strided vector access, and the AVL and vtype of vsetvl and vsetvli."""
    classes = instr_classes(instr_type)
    return (
        (operand == "rs1" and bool(_POINTER_CLASSES & classes))
        or (operand == "rs2" and instr_type in ZILX_TYPES)
        or (operand == "rs2" and "strided" in classes)
        or (operand in ("rs1", "rs2") and instr_type in VSET_TYPES)
    )
