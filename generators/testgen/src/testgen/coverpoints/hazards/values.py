##################################
# hazards/values.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""Operand values for the hazard tests: a hazard that the DUT misses must change the result."""

import re
from random import choice, randint

from testgen.constants import VLEN_MAX
from testgen.coverpoints.hazards.cases import Case
from testgen.coverpoints.hazards.partners import ZILX_TYPES, instr_classes
from testgen.coverpoints.hazards.vector import MASK_LABEL, MAX_GROUP
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.formatters import get_instruction_type_config
from testgen.instructions.vector import parse_vector_instruction_info

VXRM_MODES = ["rnu", "rne", "rdn", "rod"]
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
_BYTES = {"b": 1, "h": 2, "w": 4, "d": 8, "q": 16}


def access_bytes(name: str) -> int:
    """Bytes accessed by a scalar memory instruction; for cbo.zero, the byte its setup dirtied."""
    if name.startswith("cbo."):
        return 1
    if name.startswith(("amo", "lr.", "sc.")):
        return _BYTES[name.split(".")[1][0]]
    if name.startswith("lx"):
        return _BYTES[name.removesuffix("u")[-1]]
    base = name.removeprefix("c.").removeprefix("f")
    return _BYTES[base[1]]


def load_offset(load_name: str, load_type: str, *, store_name: str) -> int:
    """Random naturally aligned load offset inside the store's bytes, within the load's immediate range."""
    config = get_instruction_type_config(load_type)
    size = access_bytes(load_name)
    if load_type in ZILX_TYPES:  # the offset is in the index register
        limit = _BYTES["q"]  # more than any store writes
    elif isinstance(config.imm_bits, int):
        limit = 2 ** (config.imm_bits - 1) if config.imm_signed else 2**config.imm_bits
    else:
        return 0
    return choice([k for k in range(0, max(access_bytes(store_name), size), size) if k < limit])


def csr_value(csr: str, operand: str, iut: InstructionParams) -> int:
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


def set_elements(test_data: TestData, label: str, value: int, *, first_only: bool = True) -> str:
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
    return set_elements(test_data, label, _fp_value(fmt, kind))


def invert_mask(name: str, params: InstructionParams, test_data: TestData) -> None:
    """Make a partner that writes v0 produce the complement of the IUT's mask, so a stale mask changes every element."""
    mask, _ = test_data.vector_labels[MASK_LABEL]
    if name == "vlm.v":
        params.rs1val_pointer = f"{MASK_LABEL}_inverted"
        test_data.register_vector_data(params.rs1val_pointer, 64, elements=[word ^ 2**64 - 1 for word in mask])
    elif name == "vmsne.vi":  # sets the mask bits of nonzero elements
        assert params.vs2_val_pointer is not None
        elements, width = test_data.vector_labels[params.vs2_val_pointer]
        params.vs2_val_pointer += "_inverted_mask"
        elements = [0 if mask[i // 64] >> i % 64 & 1 else element or 1 for i, element in enumerate(elements)]
        test_data.register_vector_data(params.vs2_val_pointer, width, elements=elements)


def use_small_offsets(instr_name: str, iut: InstructionParams, test_data: TestData) -> None:
    """Give slides and gathers offsets below VLMAX: a larger one would write no element, or zeros."""
    mnemonic = instr_name.split(".")[0]
    if mnemonic in ("vslideup", "vslidedown", "vrgather"):
        if instr_name.endswith(".vx"):
            iut.rs1val = 1
        elif instr_name.endswith(".vi"):
            iut.immval = 1
        else:  # vrgather.vv swaps neighbouring elements
            assert iut.sew is not None
            iut.vs1_val_pointer = f"hazard_swap_indices_sew{iut.sew}"
            indices = [(i ^ 1) % 2**iut.sew for i in range(VLEN_MAX * MAX_GROUP // iut.sew)]
            test_data.register_vector_data(iut.vs1_val_pointer, iut.sew, elements=indices)


def _set_comparison(instr_name: str, operand: str, iut: InstructionParams, test_data: TestData) -> None:
    """Choose sources for which the stale value of the shared one changes the result of a comparison, min or max."""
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
    if mnemonic in ("vmseq", "vmsne", "vmfeq", "vmfne") and operand in ("vs1", "vs2"):
        # The stale value equals the other source in every element.
        assert iut.vs2_val_pointer is not None and iut.sew is not None
        if iut.vs1_val_pointer:
            iut.vs1_val_pointer = iut.vs2_val_pointer
        else:
            scalar = next(value for value in (iut.rs1val, iut.fs1val, iut.immval) if value is not None)
            iut.vs2_val_pointer = set_elements(test_data, iut.vs2_val_pointer, scalar, first_only=False)


def _set_taken_branch(instr_name: str, instr_type: str, iut: InstructionParams, test_data: TestData) -> list[str]:
    """The branch at the target of a control transfer is taken, so it uses the pc. Returns the wrong path after that
    transfer, which sets rs1 to a value that would make the branch fall through."""
    xlen_mask = (1 << test_data.xlen) - 1
    if instr_type == "B":
        iut.rs1val, iut.rs2val, not_taken = (1, 1, 0) if instr_name in ("beq", "bge", "bgeu") else (0, 1, 1)
    elif instr_type == "CB":
        iut.rs1val = int(instr_name == "c.bnez")
        not_taken = 1 - iut.rs1val
    else:
        iut.rs1val = ((iut.immval or 0) + (instr_name == "bnei")) & xlen_mask
        not_taken = ((iut.immval or 0) + (instr_name == "beqi")) & xlen_mask
    return [f"LI(x{iut.rs1}, {not_taken}) # wrong path: must not reach the IUT"]


def _set_memory_access(
    instr_name: str, instr_type: str, operand: str, iut: InstructionParams, test_data: TestData
) -> None:
    """Choose the values of an IUT that accesses memory, so that a write changes it and a stale stride is legal."""
    mnemonic = instr_name.split(".")[0]
    classes = instr_classes(instr_type)
    if mnemonic == "amocas" and operand == "rd":  # the compare fails, so rd (both registers of a pair) changes
        iut.rs1val = (iut.rdval or 0) ^ (1 | 1 << test_data.xlen if iut.rd_is_pair else 1)
    if operand == "mem" and mnemonic in AMO_CHANGING:
        extreme = _int_extreme(AMO_CHANGING[mnemonic], 8 * access_bytes(instr_name))
        iut.rs2val = extreme & ((1 << test_data.xlen) - 1)
    if instr_type == "CBO":  # it dirties the byte at the offset: nonzero, in the first block, aligned for amocas.q
        iut.immval = 16 * randint(1, 3)
    if operand == "rs2" and "strided" in classes and not iut.rs2val:  # the stale stride is the negated stride
        eew = parse_vector_instruction_info(instr_name, instr_type).load_store_eew
        assert eew is not None
        iut.rs2val = eew // 8
    if operand == "mem" and "indexed" in classes and iut.sew is not None:
        # Element 0 accesses the scalar partner's bytes. The XOR keeps the indices of an unordered store unique.
        assert iut.vs2_val_pointer is not None
        indices, width = test_data.vector_labels[iut.vs2_val_pointer]
        iut.vs2_val_pointer += "_from_0"
        test_data.register_vector_data(iut.vs2_val_pointer, width, elements=[index ^ indices[0] for index in indices])


def _set_fp_source(instr_name: str, operand: str, iut: InstructionParams, test_data: TestData) -> None:
    """Choose a source that raises flags other than the partner's (fflags), or whose result depends on frm."""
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
            iut.vs2_val_pointer = set_elements(test_data, iut.vs2_val_pointer, 1)


def _set_saturation(instr_name: str, case: Case, iut: InstructionParams, test_data: TestData) -> list[str]:
    """The IUT saturates, except when a partner's clear of vxsat precedes it: then vxsat starts at 1 and the IUT doesn't
    saturate, so an IUT that reads the stale vxsat leaves it set. Returns the line that sets vxsat."""
    assert iut.sew is not None and iut.vs2_val_pointer is not None
    saturate = case.iut_first or case.kind != "raw"
    vs2_kind, other_kind = SATURATING[instr_name.split(".")[0]] if saturate else (0, 0)
    if saturate:
        iut.vs2_val_pointer = set_elements(test_data, iut.vs2_val_pointer, _int_extreme(vs2_kind, iut.sew))
    other = _int_extreme(other_kind, iut.sew)
    if iut.vs1_val_pointer:
        iut.vs1_val_pointer = set_elements(test_data, iut.vs1_val_pointer, other, first_only=saturate)
    elif instr_name.endswith(".vx"):
        largest = (1 << (test_data.xlen - 1)) - 1
        iut.rs1val = max(-largest - 1, min(other, largest)) & ((1 << test_data.xlen) - 1)
    else:
        iut.immval = max(-16, min(other, 15))
    return [] if saturate else ["csrwi vxsat, 1 # stale vxsat"]


def choose_iut_values(
    instr_name: str, instr_type: str, operand: str, case: Case, iut: InstructionParams, test_data: TestData
) -> tuple[list[str], list[str]]:
    """Replace random IUT values that would often hide the hazard. Returns lines to run before both instructions,
    and lines for the wrong path of a transfer to the IUT."""
    _set_comparison(instr_name, operand, iut, test_data)
    _set_memory_access(instr_name, instr_type, operand, iut, test_data)
    use_small_offsets(instr_name, iut, test_data)
    if instr_type == "VCOMPRESS" and case.variant == "repeat":  # select every element, to write the whole group
        assert iut.vs1_val_pointer is not None
        iut.vs1_val_pointer = set_elements(test_data, iut.vs1_val_pointer, -1, first_only=False)
    _set_fp_source(instr_name, operand, iut, test_data)
    prelude = _set_saturation(instr_name, case, iut, test_data) if operand == "vxsat" else []
    branch = operand == "pc" and instr_type in ("B", "CB", "BI")
    return prelude, _set_taken_branch(instr_name, instr_type, iut, test_data) if branch else []
