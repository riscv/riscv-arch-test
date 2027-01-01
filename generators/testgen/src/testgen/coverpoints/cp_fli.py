##################################
# cp_fli.py
#
# jcarlin@hmc.edu Dec 2025
# SPDX-License-Identifier: Apache-2.0
##################################

"""FLI coverpoint handler (cp_rs1_fli)."""

from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase
from testgen.instructions.params import generate_random_params


@add_coverpoint_generator("cp_rs1_fli")
def make_fs1(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for source floating-point register 1 coverpoints."""
    # Determine which fs1 registers to test based on coverpoint variant
    if coverpoint != "cp_rs1_fli":
        raise ValueError(f"Unknown cp_rs1_fli coverpoint variant: {coverpoint} for {instr_name}")

    test_chunks: list[TestChunk] = []

    # Generate tests
    for val in range(32):
        params = generate_random_params(test_data, instr_type, rs1=val)
        desc = f"{coverpoint} (val 'rs1' = {val})"
        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, f"b{val}", coverpoint)
        test_chunks.append(tc)
        params.rs1 = None  # rs1 is the immediate index here, not a register taken from the pool
        return_testcase_registers(test_data, params)

    return test_chunks
