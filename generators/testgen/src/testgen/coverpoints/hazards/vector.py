##################################
# hazards/vector.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""LMUL and register choice for vector instructions under test (IUTs) in the hazard tests."""

from collections.abc import Collection
from dataclasses import dataclass
from random import choice, randint
from typing import Any, Literal

from testgen.constants import VLEN_MAX
from testgen.coverpoints.hazards.partners import instr_classes, writes_mask
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.formatters import get_instruction_type_config
from testgen.instructions.vector import get_base_lmul, get_legal_lmuls, parse_vector_instruction_info
from testgen.instructions.vector_params import generate_random_vector_params

MASK_LABEL = "hazard_mask_random"
# Registers in the largest group of a vector IUT, unless it needs more at its smallest LMUL or cp_hazard_vd_all asks
# for 8
MAX_GROUP = 4


def free_group(test_data: TestData, lmul: float | None) -> int:
    """Allocate a random vector register group, if possible not from a free group of 8, which a check may need."""
    size = int(max(lmul or 1, 1))
    free, whole = (test_data.vec_regs.free_registers(width, 1) for width in (size, 8))
    reg = choice([reg for reg in free if reg - reg % 8 not in whole] or free)
    return test_data.vec_regs.get_register(lmul=size, reg_range=[reg])


def _operand_size(register: str, instr_name: str, instr_type: str, sew: int) -> tuple[float, int]:
    """The EMUL of a vector operand at LMUL 1 and its number of segments; (0, 1) if it doesn't grow with LMUL."""
    info = parse_vector_instruction_info(instr_name, instr_type)
    config = get_instruction_type_config(instr_type).vector_data
    assert config is not None
    fixed_size = register in config.mask_regs | config.scalar_regs or info.whole_registers is not None
    if fixed_size or (instr_type == "VCOMPRESS" and register == "vs1"):
        return 0, 1
    segments = info.segments if register in config.segmented_regs else 1
    return info.get_size_multiplier(register, sew, config), segments


def iut_lmuls(instr_name: str, instr_type: str, sew: int, max_group: int = MAX_GROUP) -> list[float]:
    """The LMULs, smallest first, that suit every vector operand of an IUT and leave registers for other instructions.
    An operand of more than MAX_GROUP registers at every LMUL (many segments, vl8re8.v) limits LMUL and EMUL to 1,
    and max_group limits them otherwise."""
    registers = {"vs1", "vs2", "vs3", "vd"} & (get_instruction_type_config(instr_type).required_params or set())
    sizes = [_operand_size(register, instr_name, instr_type, sew) for register in sorted(registers)]
    info = parse_vector_instruction_info(instr_name, instr_type)
    limit = 1 if max(info.segments, info.whole_registers or 1) > MAX_GROUP else max_group
    return [
        lmul
        for lmul in sorted(2**exponent for exponent in get_legal_lmuls(sew))
        if lmul <= limit
        and all(
            not size or (size * lmul >= 1 / 8 and max(size * lmul, 1) * segments <= max(limit, segments))
            for size, segments in sizes
        )
    ]


def multi_register_results(instr_name: str, instr_type: str, sew: int) -> list[tuple[float, int]]:
    """The LMULs at which an IUT's result has several registers, each with the number of them."""
    whole_registers = parse_vector_instruction_info(instr_name, instr_type).whole_registers
    if whole_registers:
        return [(get_base_lmul(instr_name, instr_type, sew), whole_registers)] if whole_registers > 1 else []
    size, segments = _operand_size("vd", instr_name, instr_type, sew)
    # Without vector sources there is room for a result of 8 registers. Wide indices need a group of 8 before the data
    # has two registers.
    sources = {"vs1", "vs2"} & (get_instruction_type_config(instr_type).required_params or set())
    for max_group in (MAX_GROUP, 8) if sources or segments > 1 else (8,):
        lmuls = iut_lmuls(instr_name, instr_type, sew, max_group)
        if results := [
            (lmul, int(max(size * lmul, 1)) * segments) for lmul in lmuls if size * lmul > 1 or segments > 1
        ]:
            return results
    return []


def is_maskable(instr_type: str) -> bool:
    """Whether an instruction has an optional v0.t operand."""
    config = get_instruction_type_config(instr_type)
    return (
        config.vector_data is not None
        and config.vector_data.maskable
        and "maskval" not in (config.required_params or set())
    )


def pair_lmul(instr_name: str, instr_type: str, operand: str, sew: int) -> float:
    """A random LMUL for a vector IUT, at least the length suite's. The shared operand's group is no smaller than
    LMUL, so partners at the same LMUL can use it."""
    base = get_base_lmul(instr_name, instr_type, sew)
    if instr_type == "VMVR" or (operand == "v0" and instr_type == "MM"):
        return base
    lmuls = [lmul for lmul in iut_lmuls(instr_name, instr_type, sew) if lmul >= base]
    if operand in ("vs1", "vs2", "vs3", "vd") and _operand_size(operand, instr_name, instr_type, sew)[0] < 1:
        lmuls = [lmul for lmul in lmuls if lmul <= 1]
    if instr_name.startswith("vsux"):  # unordered, so no two offsets, which are below 2 * VLMAX elements, may wrap
        info = parse_vector_instruction_info(instr_name, instr_type)
        assert info.index_eew is not None
        element_bytes = sew // 8 * 2 ** (info.segments - 1).bit_length()
        lmuls = [lmul for lmul in lmuls if 2 * VLEN_MAX * lmul / sew * element_bytes <= 2**info.index_eew]
    return choice(lmuls or [base])


def vector_iut_params(
    instr_name: str,
    instr_type: str,
    sew: int,
    test_data: TestData,
    *,
    lmul: float,
    masked: bool,
    vl: int | Literal["vlmax"] = "vlmax",
    separate_vd: Literal["eew", "all"] | None = None,
    no_overlap: Collection[tuple[str, str]] = (),
    **fixed: Any,  # noqa: ANN401
) -> InstructionParams:
    """Random parameters for a vector IUT with full-register checks (the length suite). separate_vd keeps vd from
    overlapping sources with another EEW ("eew") or any ("all")."""
    separate = set(no_overlap)
    if "indexed" in instr_classes(instr_type):
        # A partner writing the shared register must not change the indices of an indexed access.
        separate |= {("vs2", reg) for reg in ("vs3", "vd")}
    if masked:
        separate |= {("v0", reg) for reg in ("vs1", "vs2", "vs3", "vd")}
        if MASK_LABEL not in test_data.vector_labels:
            words = [randint(0, 2**64 - 1) for _ in range(VLEN_MAX // 64)]
            words[0] = words[0] & ~3 | 1  # the mask and its complement each have an active element among the first two
            test_data.register_vector_data(MASK_LABEL, 64, elements=words)
        fixed["maskval"] = MASK_LABEL
    if writes_mask(instr_type) or separate_vd == "all":  # a mask written over a source would reach both checks
        separate |= {("vd", reg) for reg in ("vs1", "vs2")}
    elif separate_vd:
        info = parse_vector_instruction_info(instr_name, instr_type)
        config = get_instruction_type_config(instr_type).vector_data
        assert config is not None
        vd_size, *sizes = (info.get_size_multiplier(reg, sew, config) for reg in ("vd", "vs1", "vs2"))
        separate |= {("vd", reg) for reg, size in zip(("vs1", "vs2"), sizes, strict=True) if size != vd_size}
    return generate_random_vector_params(
        test_data,
        instr_name,
        instr_type,
        lmul,
        sew,
        suite="length",
        vl=vl,
        masked=masked,
        additional_no_overlap=separate or None,
        **fixed,
    )


@dataclass
class Reservation:
    """Vector registers kept from the partner until the vector IUT is formatted."""

    held: list[int]
    iut_operands: dict[str, tuple[int, int]]


def reserve_for_iut(instr_name: str, instr_type: str, test_data: TestData, *, check_group: bool = True) -> Reservation:
    """Take the vector registers that the IUT's formatter will claim, so the partner's registers avoid them:

    - v0, for its mask or carry; a partner uses v0 only as the shared register
    - the read-back group of a store, with as many registers as vs3
    - the temporary of a vl8re<eew>.v check, unless the partner's check may use it first (check_group is False)

    Also pin the IUT's operands under other names: a partner formatter releases its sources by name, and a name that the
    partner doesn't randomize still refers to the IUT's group."""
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
    if (
        check_group
        and "load" in config.instruction_class
        and parse_vector_instruction_info(instr_name, instr_type).whole_registers == 8
    ):
        held.append(vec_regs.get_register(lmul=8))  # its check needs another group of 8
    iut_operands = dict(vec_regs.operand_map)
    vec_regs.operand_map |= {f"iut_{name}": group for name, group in iut_operands.items()}
    return Reservation(held, iut_operands)


def release_for_iut(reservation: Reservation, test_data: TestData) -> None:
    """Undo reserve_for_iut before formatting the IUT, whose formatter then releases its own sources by name. The
    partner's groups leave the operand map but stay allocated, so the IUT's check temporaries avoid them."""
    vec_regs = test_data.vec_regs
    vec_regs.return_registers(reservation.held)
    for name in reservation.iut_operands:
        del vec_regs.operand_map[f"iut_{name}"]
    vec_regs.operand_map |= reservation.iut_operands
