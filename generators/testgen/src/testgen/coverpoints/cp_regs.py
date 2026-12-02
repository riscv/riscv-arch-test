##################################
# cp_regs.py
#
# jcarlin@hmc.edu Oct 2025
# SPDX-License-Identifier: Apache-2.0
##################################

"""Register coverpoint handlers (cp_rd, cp_rs1, cp_rs2)"""

from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase
from testgen.instructions.params import generate_random_test_params
from testgen.instructions.vector import get_base_lmul
from testgen.instructions.vector_params import generate_random_vector_params


@add_coverpoint_generator("cp_rd")
def make_rd(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for destination register coverpoints."""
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

    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        assert test_data.config.sew is not None, "SEW must be set for vector tests"
        lmul = get_base_lmul(instr_name, instr_type, test_data.config.sew)
    else:
        lmul = 1  # Placeholder to keep the type-checker happy

    for rd in rd_regs:
        if reg_is_pair:
            asm_setup = test_data.int_regs.consume_register_pair(rd)
        else:
            asm_setup = test_data.int_regs.consume_registers([rd])

        if is_vector:
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul=lmul, rd=rd)
        else:
            params = generate_random_test_params(test_data, instr_type, rd=rd)
        desc = f"{coverpoint} (Test destination rd = x{rd})"
        bin_name = f"b{rd}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

        if asm_setup:
            tc.code.insert(0, asm_setup)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_rs1")
def make_rs1(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for source register 1 coverpoints."""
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

    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        assert test_data.config.sew is not None, "SEW must be set for vector tests"
        lmul = get_base_lmul(instr_name, instr_type, test_data.config.sew)
    else:
        lmul = 1  # Placeholder to keep the type-checker happy

    for rs1 in rs1_regs:
        asm_setup = test_data.int_regs.consume_registers([rs1])

        if is_vector:
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul=lmul, rs1=rs1)
        else:
            params = generate_random_test_params(test_data, instr_type, rs1=rs1)
        desc = f"{coverpoint} (Test source rs1 = x{rs1})"
        bin_name = f"b{rs1}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)
        if asm_setup:
            tc.code.insert(0, asm_setup)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_rs2")
def make_rs2(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for source register 2 coverpoints."""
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

    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        assert test_data.config.sew is not None, "SEW must be set for vector tests"
        lmul = get_base_lmul(instr_name, instr_type, test_data.config.sew)
    else:
        lmul = 1  # Placeholder to keep the type-checker happy

    for rs2 in rs2_regs:
        if reg_is_pair:
            asm_setup = test_data.int_regs.consume_register_pair(rs2)
        else:
            asm_setup = test_data.int_regs.consume_registers([rs2])

        if is_vector:
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul=lmul, rs2=rs2)
        else:
            params = generate_random_test_params(test_data, instr_type, rs2=rs2)
        desc = f"{coverpoint} (Test source rs2 = x{rs2})"
        bin_name = f"b{rs2}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

        if asm_setup:
            tc.code.insert(0, asm_setup)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks
