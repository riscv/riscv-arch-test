##################################
# instructions/vector_data.py
#
# Random source elements for vector instruction types where uniformly random bits make most results uninformative
# (always "not equal", always saturated, always zero). Each *_elements function is a random_element_generator.
#
# SPDX-License-Identifier: Apache-2.0
##################################

import random
import re

from testgen.data.edges import VECTOR_EDGES
from testgen.data.params import InstructionParams
from testgen.data.random import random_int
from testgen.data.shaped import fp_to_int_source, mask
from testgen.data.state import TestData

# Fraction of compare elements whose vs2 equals the other operand
EQUAL_FRACTION = 0.4

# Fraction of saturating clip elements and of FP-to-int convert elements that stay uniformly random
UNIFORM_FRACTION = 0.2

# FP format of each EEW
FP_FORMAT_OF_EEW = {16: "h", 32: "s", 64: "d"}


def _other_operand(count: int, params: InstructionParams, test_data: TestData) -> list[int] | None:
    """The operand that each vs2 element is combined with: vs1's element, rs1, fs1 or the immediate. None if not set."""
    if params.vs1_val_pointer is not None:
        return test_data.vector_labels[params.vs1_val_pointer][0]
    rs1val = params.rs1val
    if rs1val is not None and rs1val >> (test_data.xlen - 1) == 1:
        rs1val -= 1 << test_data.xlen  # rs1 edges are unsigned, but the instruction sign-extends rs1 to SEW
    for scalar in (rs1val, params.fs1val, params.immval):
        if scalar is not None:
            return [scalar] * count
    return None


def compare_elements(
    count: int, eew: int, register: str, _instruction: str, params: InstructionParams, test_data: TestData
) -> list[int] | None:
    """Random vs2 elements for a compare, each equal to the other operand with probability EQUAL_FRACTION."""
    if register != "vs2" or (other := _other_operand(count, params, test_data)) is None:
        return None
    assert len(other) == count
    return [value & mask(eew) if random.random() < EQUAL_FRACTION else random_int(eew, signed=False) for value in other]


def _clip_source(instruction: str, eew: int, shift: int, *, saturate: bool) -> int:
    """
    An EEW-bit source that vnclip or vnclipu shifts right to a value in the destination range or, to saturate, 1-2 bits
    outside it or uniformly random. The bits shifted out are random. If the shift amount is too large to saturate, the
    high bits are lost.
    """
    if saturate and random.random() < UNIFORM_FRACTION:
        return random_int(eew, signed=False)
    signed = not instruction.startswith("vnclipu")
    sew = eew // 2
    shift &= eew - 1
    if saturate:
        extra = random.randint(1, 2)
        if signed:
            magnitude = random.randint(1 << (sew - 1), (1 << (sew - 1 + extra)) - 1)
            shifted = -magnitude - 1 if random.random() < 0.5 else magnitude
        else:
            shifted = random.randint(1 << sew, (1 << (sew + extra)) - 1)
    else:
        shifted = random_int(sew, signed=signed)
    return ((shifted << shift) | random.getrandbits(shift)) & mask(eew)


def clip_elements(
    count: int, eew: int, register: str, instruction: str, params: InstructionParams, test_data: TestData
) -> list[int] | None:
    """
    Random vs2 elements for vnclip and vnclipu, fitted to each element's shift amount. Every other element whose shift
    amount allows it saturates, starting with the first if there are several, so a test at vl > 1 checks both cases.
    """
    if register != "vs2" or not instruction.startswith("vnclip"):
        return None
    shifts = _other_operand(count, params, test_data)
    if shifts is None:
        return None
    assert len(shifts) == count
    saturate = count > 1 or random.random() < 0.5
    values: list[int] = []
    for shift in shifts:
        values.append(_clip_source(instruction, eew, shift, saturate=saturate))
        if shift & (eew - 1) < eew // 2:  # A larger shift cannot saturate
            saturate = not saturate
    return values


def fit_random_edge(label: str, edge: str, instruction: str, shift: int, sew: int, test_data: TestData) -> str:
    """
    Return the vs2 label for a vxrm cross, whose tests set vs2 themselves rather than through clip_elements. For the
    'random' edge of vnclip and vnclipu, this is a new label whose value is fitted to the shift amount; otherwise it is
    the given label.
    """
    if edge != "random" or not instruction.startswith("vnclip"):
        return label
    eew = 2 * sew
    saturate = random.random() < 0.5
    value = _clip_source(instruction, eew, shift, saturate=saturate)
    while not VECTOR_EDGES.is_random_edge(value, eew):
        value = _clip_source(instruction, eew, shift, saturate=saturate)
    label = f"vs2_edge_random_clip_{test_data.test_count:03d}"
    test_data.register_vector_data(label, eew, elements=[value])
    return label


def fp_to_int_elements(
    count: int, eew: int, register: str, instruction: str, _params: InstructionParams, _test_data: TestData
) -> list[int] | None:
    """Random vs2 elements for an FP-to-int convert, with magnitudes up to a little past the integer range."""
    convert = re.match(r"vf([wn]?)cvt\.(?:rtz\.)?(xu?)\.f\.", instruction)
    if register != "vs2" or convert is None:
        return None
    int_width = {"": eew, "w": 2 * eew, "n": eew // 2}[convert.group(1)]
    signed = convert.group(2) == "x"
    return [
        random_int(eew, signed=False)
        if random.random() < UNIFORM_FRACTION
        else fp_to_int_source(FP_FORMAT_OF_EEW[eew], int_width, signed=signed)
        for _ in range(count)
    ]


def compress_mask_elements(
    count: int, eew: int, register: str, _instruction: str, params: InstructionParams, _test_data: TestData
) -> list[int] | None:
    """Random vs1 elements for vcompress. Mask bit 0 is set in the base suite, so a vl=1 test moves element 0 to vd."""
    if register != "vs1" or params.vector_suite != "base":
        return None
    first, *rest = [random_int(eew) for _ in range(count)]
    return [first | 1, *rest]
