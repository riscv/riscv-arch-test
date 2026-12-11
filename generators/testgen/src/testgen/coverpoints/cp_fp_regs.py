##################################
# cp_fp_regs.py
#
# jcarlin@hmc.edu Dec 2025
# SPDX-License-Identifier: Apache-2.0
##################################

"""Register coverpoint handlers (cp_fd, cp_fs1, cp_fs2, cp_fs3)."""

import itertools

from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase
from testgen.instructions.params import generate_random_test_params
from testgen.instructions.vector import get_base_lmul
from testgen.instructions.vector_params import generate_random_vector_params


@add_coverpoint_generator("cp_fd")
def make_fd(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for destination floating-point register coverpoints."""
    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        sews, coverpoint = extract_coverpoint_sews(coverpoint)
    else:
        sews = [None]

    # Determine which fd registers to test based on coverpoint variant
    if coverpoint == "cp_fd":
        fd_regs = list(range(test_data.float_regs.reg_count))
    elif coverpoint.endswith("fd_p"):
        fd_regs = list(range(8, 16))  # f8-f15 for compressed instructions
    else:
        raise ValueError(f"Unknown cp_fd coverpoint variant: {coverpoint} for {instr_name}")

    test_chunks: list[TestChunk] = []

    # Generate tests
    for fd, sew in itertools.product(fd_regs, sews):
        test_data.float_regs.consume_registers([fd])
        if is_vector:
            assert sew is not None
            lmul = get_base_lmul(instr_name, instr_type, sew)
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, fd=fd)
        else:
            params = generate_random_test_params(test_data, instr_type, fd=fd)
        sew_desc = f", sew={sew}" if sew is not None else ""
        sew_bin = f"_sew{sew}" if sew is not None else ""
        desc = f"{coverpoint} (Test destination fd = f{fd}{sew_desc})"
        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, f"b{fd}{sew_bin}", coverpoint)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_fs1")
def make_fs1(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for source floating-point register 1 coverpoints."""
    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        sews, coverpoint = extract_coverpoint_sews(coverpoint)
    else:
        sews = [None]

    # Determine which fs1 registers to test based on coverpoint variant
    if coverpoint == "cp_fs1":
        fs1_regs = range(test_data.float_regs.reg_count)
    elif coverpoint.endswith("_p"):
        fs1_regs = range(8, 16)  # f8-f15 for compressed instructions
    else:
        raise ValueError(f"Unknown cp_fs1 coverpoint variant: {coverpoint} for {instr_name}")

    test_chunks: list[TestChunk] = []

    # Generate tests
    for fs1, sew in itertools.product(fs1_regs, sews):
        test_data.float_regs.consume_registers([fs1])
        if is_vector:
            assert sew is not None
            lmul = get_base_lmul(instr_name, instr_type, sew)
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, fs1=fs1)
        else:
            params = generate_random_test_params(test_data, instr_type, fs1=fs1)
        sew_desc = f", sew={sew}" if sew is not None else ""
        sew_bin = f"_sew{sew}" if sew is not None else ""
        desc = f"{coverpoint} (Test source fs1 = f{fs1}{sew_desc})"
        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, f"b{fs1}{sew_bin}", coverpoint)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_fs2")
def make_fs2(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for source floating-point register 2 coverpoints."""
    # Determine which fs2 registers to test based on coverpoint variant
    if coverpoint == "cp_fs2":
        fs2_regs = range(test_data.float_regs.reg_count)
    elif coverpoint.endswith("_p"):
        fs2_regs = range(8, 16)  # f8-f15 for compressed instructions
    else:
        raise ValueError(f"Unknown cp_fs2 coverpoint variant: {coverpoint} for {instr_name}")

    test_chunks: list[TestChunk] = []

    # Generate tests
    for fs2 in fs2_regs:
        test_data.float_regs.consume_registers([fs2])
        params = generate_random_test_params(test_data, instr_type, fs2=fs2)
        desc = f"{coverpoint} (Test source fs2 = f{fs2})"
        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, f"b{fs2}", coverpoint)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_fs3")
def make_fs3(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for source floating-point register 3 coverpoints."""
    # Determine which fs3 registers to test based on coverpoint variant
    if coverpoint == "cp_fs3":
        fs3_regs = range(test_data.float_regs.reg_count)
    elif coverpoint.endswith("_p"):
        fs3_regs = range(8, 16)  # f8-f15 for compressed instructions
    else:
        raise ValueError(f"Unknown cp_fs3 coverpoint variant: {coverpoint} for {instr_name}")

    test_chunks: list[TestChunk] = []

    # Generate tests
    for fs3 in fs3_regs:
        test_data.float_regs.consume_registers([fs3])
        params = generate_random_test_params(test_data, instr_type, fs3=fs3)
        desc = f"{coverpoint} (Test source fs3 = f{fs3})"
        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, f"b{fs3}", coverpoint)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks
