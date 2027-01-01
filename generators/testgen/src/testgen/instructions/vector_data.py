##################################
# instructions/vector_data.py
#
# Random source elements for vector instruction types where uniformly random bits make most results uninformative
# (always "not equal", always saturated, always zero, or the same whatever one operand is). Each *_elements function
# is a random_element_generator. Operands are generated in the order rs1 or fs1, vd, vs1, vs2, so vs2 is fitted to the
# others, which can be edge values. Where the test sets vs2 itself, the others are not fitted to it.
#
# SPDX-License-Identifier: Apache-2.0
##################################

import random
import re

from testgen.data.edges import VECTOR_EDGES
from testgen.data.params import InstructionParams
from testgen.data.random import random_int
from testgen.data.shaped import FP_FORMATS, exponent_range, fp_to_int_source, mask
from testgen.data.state import TestData
from testgen.instructions.scalar_data import (
    fp_narrowing_source,
    fp_sqrt_source,
    int_to_fp_source,
    log_distance,
    random_fp,
    random_upper,
    value_of_width,
)

# Fraction of compare elements whose vs2 equals the other operand, and of carry-out elements where the carry-in decides
EQUAL_FRACTION = 0.4

# Fraction of saturating clip, FP-to-int convert, FP add and FMA elements that stay uniformly random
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
    count: int, eew: int, register: str, instruction: str, params: InstructionParams, test_data: TestData
) -> list[int] | None:
    """
    Random vs2 elements for a compare, vmadc or vmsbc. With probability EQUAL_FRACTION, vs2 equals the other operand or,
    for vmadc, its complement, so that the carry-in or borrow-in decides the result.
    """
    if register != "vs2" or (other := _other_operand(count, params, test_data)) is None:
        return None
    assert len(other) == count
    flip = mask(eew) if instruction.startswith("vmadc") else 0
    return [
        (value & mask(eew)) ^ flip if random.random() < EQUAL_FRACTION else random_int(eew, signed=False)
        for value in other
    ]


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


def fp_unary_elements(
    count: int, eew: int, register: str, instruction: str, _params: InstructionParams, _test_data: TestData
) -> list[int] | None:
    """
    Random vs2 elements for an FP convert or square root: FP-to-int magnitudes up to a little past the integer range,
    int-to-FP and narrowing sources mostly in the destination range, and few negative square roots.
    """
    if register != "vs2":
        return None
    if instruction.startswith(("vfsqrt.", "vfrsqrt7.")):
        return [fp_sqrt_source(FP_FORMAT_OF_EEW[eew]) for _ in range(count)]
    convert = re.match(r"vf([wn]?)cvt\.(?:rtz\.|rod\.)?(xu?|f)\.(xu?|f)\.", instruction)
    if convert is None:
        return None
    width, dest, source = convert.groups()
    dest_eew = {"": eew, "w": 2 * eew, "n": eew // 2}[width]
    if source != "f":
        return [int_to_fp_source(FP_FORMAT_OF_EEW[dest_eew], eew, signed=source == "x") for _ in range(count)]
    if dest == "f":
        if width == "w":
            return None
        return [fp_narrowing_source(FP_FORMAT_OF_EEW[eew], FP_FORMAT_OF_EEW[dest_eew]) for _ in range(count)]
    return [
        random_int(eew, signed=False)
        if random.random() < UNIFORM_FRACTION
        else fp_to_int_source(FP_FORMAT_OF_EEW[eew], dest_eew, signed=dest == "x")
        for _ in range(count)
    ]


def _exponent(value: int, fmt: str) -> int:
    """Unbiased exponent of an FP value. Zeros and subnormals give the smallest normal exponent."""
    ebits, mbits = FP_FORMATS[fmt]
    return max(1, (value >> mbits) & mask(ebits)) - ((1 << (ebits - 1)) - 1)


def fp_add_elements(
    count: int, eew: int, register: str, instruction: str, params: InstructionParams, test_data: TestData
) -> list[int] | None:
    """Random vs2 elements for an FP add or subtract, with exponents close enough to the other operand's to overlap."""
    if register != "vs2" or re.match(r"vf[wr]?(add|sub)\.", instruction) is None:
        return None
    if (other := _other_operand(count, params, test_data)) is None:
        return None
    assert params.sew is not None
    fmt = FP_FORMAT_OF_EEW[eew]
    return [_fitted_fp(fmt, _exponent(value, FP_FORMAT_OF_EEW[params.sew]), FP_FORMATS[fmt][1] + 4) for value in other]


def _fitted_fp(fmt: str, exponent: int, max_distance: int) -> int:
    """A random FP value whose exponent is a log-distributed distance from the given one, or uniformly random bits."""
    if random.random() < UNIFORM_FRACTION:
        return random_int(sum(FP_FORMATS[fmt]) + 1, signed=False)
    emin, emax = exponent_range(fmt)
    exponent += random.choice((-1, 1)) * log_distance(max_distance)
    return random_fp(fmt, max(emin, min(emax, exponent)))


def fp_ordered_sum_elements(
    count: int, eew: int, register: str, instruction: str, params: InstructionParams, test_data: TestData
) -> list[int] | None:
    """Random elements for an ordered FP sum, all with exponents close enough to that of the start value to overlap."""
    if "redosum" not in instruction or params.sew is None:
        return None
    fmt = FP_FORMAT_OF_EEW[eew]
    if register == "vs1":  # The start value's exponent is in range for vs2, which is narrower in vfwredosum
        return [random_fp(fmt, random.randint(*exponent_range(FP_FORMAT_OF_EEW[params.sew]))) for _ in range(count)]
    if register != "vs2" or params.vs1_val_pointer is None:
        return None
    start, start_eew = test_data.vector_labels[params.vs1_val_pointer]
    exponent = _exponent(start[0], FP_FORMAT_OF_EEW[start_eew])
    return [_fitted_fp(fmt, exponent, FP_FORMATS[fmt][1] + 4) for _ in range(count)]


def fp_fma_elements(
    count: int, eew: int, register: str, instruction: str, params: InstructionParams, test_data: TestData
) -> list[int] | None:
    """
    Random elements for an FP multiply-add, whose vs2 puts the product and the addend close enough to overlap. The other
    operands have exponents in the middle half of the range, so that vs2 can.
    """
    if params.sew is None:
        return None
    source = "bf16" if "bf16" in instruction else FP_FORMAT_OF_EEW[params.sew]
    fmt = source if eew == params.sew else FP_FORMAT_OF_EEW[eew]
    if register != "vs2":
        emin, emax = exponent_range(source)
        return [
            random_int(eew, signed=False)
            if random.random() < UNIFORM_FRACTION
            else random_fp(fmt, random.randint(emin // 2, emax // 2))
            for _ in range(count)
        ]
    other = _other_operand(count, params, test_data)
    if other is None or params.vd_val_pointer is None:
        return None
    vd, vd_eew = test_data.vector_labels[params.vd_val_pointer]
    vd_fmt = source if vd_eew == params.sew else FP_FORMAT_OF_EEW[vd_eew]
    adds_vs2 = re.match(r"vfn?m(add|sub)\.", instruction) is not None  # vd * vs1 + vs2, not vs1 * vs2 + vd
    return [
        _fitted_fp(
            source,
            _exponent(vd_value, vd_fmt) + (1 if adds_vs2 else -1) * _exponent(value, source),
            2 * FP_FORMATS[source][1] + 5,
        )
        for vd_value, value in zip(vd, other, strict=True)
    ]


def divide_elements(
    count: int, eew: int, register: str, instruction: str, params: InstructionParams, test_data: TestData
) -> list[int] | None:
    """
    Random elements for a divide or remainder. Divisors have a uniformly random width, and dividends are at most one bit
    narrower than the divisor, so quotients of every length occur.
    """
    if not instruction.startswith(("vdiv", "vrem")) or register == "vd":
        return None
    signed = "u." not in instruction
    if register != "vs2":
        width = min(eew, test_data.xlen) if register == "rs1" else eew
        values = [value_of_width(random.randint(1, width - 1 if signed else width)) for _ in range(count)]
        values = [-value if signed and random.random() < 0.5 else value for value in values]
        return [random_upper(value, width, test_data.xlen if register == "rs1" else eew) for value in values]
    divisors = _other_operand(count, params, test_data)
    if divisors is None:
        return None
    magnitude_bits = eew - 1 if signed else eew
    elements: list[int] = []
    for divisor in divisors:
        divisor &= mask(eew)
        if signed and divisor >> (eew - 1):
            divisor = (1 << eew) - divisor
        dividend = value_of_width(random.randint(max(0, divisor.bit_length() - 1), magnitude_bits))
        elements.append((-dividend if signed and random.random() < 0.5 else dividend) & mask(eew))
    return elements


def compress_mask_elements(
    count: int, eew: int, register: str, _instruction: str, params: InstructionParams, _test_data: TestData
) -> list[int] | None:
    """Random vs1 elements for vcompress. Mask bit 0 is set in the base suite, so a vl=1 test moves element 0 to vd."""
    if register != "vs1" or params.vector_suite != "base":
        return None
    first, *rest = [random_int(eew) for _ in range(count)]
    return [first | 1, *rest]
