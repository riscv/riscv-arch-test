##################################
# cp_regs.py
#
# jcarlin@hmc.edu Oct 2025
# SPDX-License-Identifier: Apache-2.0
##################################

"""Register coverpoint handlers (cp_rd, cp_rs1, cp_rs2)"""

import itertools

from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase
from testgen.instructions.params import generate_random_test_params
from testgen.instructions.vector import get_base_lmul
from testgen.instructions.vector_params import generate_random_vector_params, observable_suite_vl


@add_coverpoint_generator("cp_rd")
def make_rd(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        sews, coverpoint = extract_coverpoint_sews(coverpoint)
    else:
        sews = [None]

    reg_is_pair = False
    if coverpoint == "cp_rd":
        rd_regs = list(range(test_data.int_regs.reg_count))
    elif coverpoint == "cp_rd_nx0":
        rd_regs = list(range(1, test_data.int_regs.reg_count))  # Exclude x0
    elif coverpoint == "cp_rd_p":
        rd_regs = list(range(8, 16))  # x8-x15 for compressed instructions
    elif coverpoint == "cp_rd_pair":
        rd_regs = list(range(0, test_data.int_regs.reg_count, 2))  # Only even registers
        reg_is_pair = True
    else:
        raise ValueError(f"Unknown cp_rd coverpoint variant: {coverpoint} for {instr_name}")

    test_chunks: list[TestChunk] = []

    for rd, sew in itertools.product(rd_regs, sews):
        if reg_is_pair:
            asm_setup = test_data.int_regs.consume_register_pair(rd)
        else:
            asm_setup = test_data.int_regs.consume_registers([rd])

        if is_vector:
            assert sew is not None
            lmul = get_base_lmul(instr_name, instr_type, sew)
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, rd=rd)
        else:
            params = generate_random_test_params(test_data, instr_type, rd=rd)

        sew_desc = f", sew={sew}" if sew is not None else ""
        sew_bin = f"_sew{sew}" if sew is not None else ""
        desc = f"{coverpoint} (Test destination rd = x{rd}{sew_desc})"
        bin_name = f"b{rd}{sew_bin}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

        if asm_setup:
            tc.code.insert(0, asm_setup)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_rs1")
def make_rs1(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for source register 1 coverpoints."""
    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        sews, coverpoint = extract_coverpoint_sews(coverpoint)
    else:
        sews = [None]

    if coverpoint == "cp_rs1":
        rs1_regs = list(range(test_data.int_regs.reg_count))
    elif coverpoint == "cp_rs1_nx0":
        rs1_regs = list(range(1, test_data.int_regs.reg_count))  # Exclude x0
    elif coverpoint == "cp_rs1_nx2":
        rs1_regs = list(range(1, test_data.int_regs.reg_count))  # Exclude x0
        rs1_regs.remove(2)  # Exclude x2
    elif coverpoint == "cp_rs1_p":
        rs1_regs = list(range(8, 16))  # x8-x15 for compressed instructions
    else:
        raise ValueError(f"Unknown cp_rs1 coverpoint variant: {coverpoint} for {instr_name}")

    test_chunks: list[TestChunk] = []

    for rs1, sew in itertools.product(rs1_regs, sews):
        asm_setup = test_data.int_regs.consume_registers([rs1])

        if is_vector:
            assert sew is not None
            lmul = get_base_lmul(instr_name, instr_type, sew)
            suite, vl = observable_suite_vl(instr_type, "rs1", base_vl=None)
            params = generate_random_vector_params(
                test_data, instr_name, instr_type, lmul, sew, rs1=rs1, suite=suite, vl=vl
            )
        else:
            params = generate_random_test_params(test_data, instr_type, rs1=rs1)
        sew_desc = f", sew={sew}" if sew is not None else ""
        sew_bin = f"_sew{sew}" if sew is not None else ""
        desc = f"{coverpoint} (Test source rs1 = x{rs1}{sew_desc})"
        bin_name = f"b{rs1}{sew_bin}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)
        if asm_setup:
            tc.code.insert(0, asm_setup)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_rs2")
def make_rs2(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for source register 2 coverpoints."""
    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        sews, coverpoint = extract_coverpoint_sews(coverpoint)
    else:
        sews = [None]

    reg_is_pair = False
    if coverpoint == "cp_rs2":
        rs2_regs = list(range(test_data.int_regs.reg_count))
    elif coverpoint == "cp_rs2_nx0":
        rs2_regs = list(range(1, test_data.int_regs.reg_count))  # Exclude x0
    elif coverpoint == "cp_rs2_p":
        rs2_regs = list(range(8, 16))  # x8-x15 for compressed instructions
    elif coverpoint == "cp_rs2_pair":
        rs2_regs = list(range(0, test_data.int_regs.reg_count, 2))  # Only even registers
        reg_is_pair = True
    else:
        raise ValueError(f"Unknown cp_rs2 coverpoint variant: {coverpoint} for {instr_name}")

    test_chunks: list[TestChunk] = []

    for rs2, sew in itertools.product(rs2_regs, sews):
        if reg_is_pair:
            asm_setup = test_data.int_regs.consume_register_pair(rs2)
        else:
            asm_setup = test_data.int_regs.consume_registers([rs2])

        if is_vector:
            assert sew is not None
            lmul = get_base_lmul(instr_name, instr_type, sew)
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, rs2=rs2)
        else:
            params = generate_random_test_params(test_data, instr_type, rs2=rs2)
        sew_desc = f", sew={sew}" if sew is not None else ""
        sew_bin = f"_sew{sew}" if sew is not None else ""
        desc = f"{coverpoint} (Test source rs2 = x{rs2}{sew_desc})"
        bin_name = f"b{rs2}{sew_bin}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

        if asm_setup:
            tc.code.insert(0, asm_setup)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks
