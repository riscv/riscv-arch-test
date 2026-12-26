##################################
# cp_align.py
#
# jcarlin@hmc.edu Oct 2025
# SPDX-License-Identifier: Apache-2.0
##################################

"""cp_align coverpoint generator."""

from testgen.asm.helpers import (
    check_store_target,
    fill_store_target,
    indexed_load,
    load_int_reg,
    write_sigupd,
)
from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.data.random import random_int
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.instructions.params import generate_random_params


@add_coverpoint_generator("cp_align")
def make_align(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for alignment coverpoints."""
    if coverpoint == "cp_align_byte":
        alignments = [0, 1, 2, 3, 4, 5, 6, 7]
    elif coverpoint == "cp_align_hword":
        alignments = [0, 2, 4, 6]
    elif coverpoint == "cp_align_word":
        alignments = [0, 4]
    else:
        raise ValueError(f"Unknown cp_align coverpoint variant: {coverpoint} for {instr_name}")

    tc = test_data.begin_test_chunk()
    for alignment in alignments:
        if instr_type == "L":
            params = generate_random_params(test_data, instr_type, exclude_regs=[0], immval=alignment)
            params.temp_reg = test_data.int_regs.get_register(exclude_regs=[0, 2])
            assert params.rs1 is not None, "rs1 must be provided for L-type instruction"
            assert params.rd is not None, "rd must be provided for L-type instruction"
            assert params.immval is not None and params.temp_val is not None and params.temp_reg is not None, (
                "immval, temp_val, and temp_reg must be provided for L-type instruction"
            )

            tc.code.extend(
                [
                    f"# Testcase: {coverpoint} (imm[2:0] = {params.immval:03b})",
                    f"LA(x{params.rs1}, scratch) # load base address",
                    load_int_reg("temp_reg", params.temp_reg, params.temp_val, test_data),
                    f"SREG x{params.temp_reg}, 0(x{params.rs1}) # store test value to memory",
                    f"SREG x{params.temp_reg}, REGWIDTH(x{params.rs1}) # store test value to memory",
                    test_data.add_testcase(f"b{alignment}", coverpoint),
                    f"{instr_name} x{params.rd}, {params.immval}(x{params.rs1}) # perform load",
                    write_sigupd(params.rd, test_data, "int"),
                    "",
                ]
            )

        elif instr_type in ("XL", "XLS", "XLUW"):
            rd, base, index, value = test_data.int_regs.get_registers(4, exclude_regs=[0])
            setup, load, _ = indexed_load(instr_name, rd, base, index, alignment)
            tc.code.extend(
                [
                    f"# Testcase: {coverpoint} (address[2:0] = {alignment:03b})",
                    f"LA(x{base}, scratch)",
                    load_int_reg("value in memory", value, random_int(bits=test_data.xlen), test_data),
                    f"SREG x{value}, 0(x{base})",
                    f"SREG x{value}, REGWIDTH(x{base})",
                    *setup,
                    test_data.add_testcase(f"b{alignment}", coverpoint),
                    load,
                    write_sigupd(rd, test_data),
                    "",
                ]
            )
            test_data.int_regs.return_registers([rd, base, index, value])
            continue

        elif instr_type == "S":
            params = generate_random_params(test_data, instr_type, exclude_regs=[0], immval=alignment)
            assert params.rs1 is not None, "rs1 must be provided for S-type instructions"
            assert params.rs2 is not None and params.rs2val is not None, (
                "rs2 and rs2val must be provided for S-type instructions"
            )
            assert params.temp_reg is not None, "temp_reg must be provided for S-type instructions"
            assert params.immval is not None, "immval must be provided for S-type instructions"

            # Stores reach byte 7 of scratch, so fill and check 8 bytes
            tc.code.extend(
                [
                    f"# Testcase: {coverpoint} (imm[2:0] = {params.immval:03b})",
                    load_int_reg("rs2", params.rs2, params.rs2val, test_data),
                    f"LA(x{params.rs1}, scratch) # point base at scratch",
                    *fill_store_target(params.rs1, params.temp_reg, test_data, area_bytes=8),
                    test_data.add_testcase(f"b{alignment}", coverpoint),
                    f"{instr_name} x{params.rs2}, {params.immval}(x{params.rs1}) # perform store",
                    *check_store_target(params.rs1, params.temp_reg, test_data, area_bytes=8),
                    "",
                ]
            )

        elif instr_type in ("A", "AC"):
            # AC does not generate a memory value, so set one explicitly.
            mem_val = random_int(bits=test_data.xlen) if instr_type == "AC" else None
            params = generate_random_params(test_data, instr_type, exclude_regs=[0], rs1val=mem_val)
            assert params.rs1 is not None and params.rs1val is not None
            assert params.rs2 is not None and params.rs2val is not None
            assert params.rd is not None and params.temp_reg is not None

            # Need to use the appropriate store instruction to avoid misaligned access
            if instr_name.endswith(".b"):
                store_instr = "sb"
                load_instr = "lb"
            elif instr_name.endswith(".h"):
                store_instr = "sh"
                load_instr = "lh"
            elif instr_name.endswith(".w"):
                store_instr = "sw"
                load_instr = "lw"
            elif instr_name.endswith(".d"):
                store_instr = "sd"
                load_instr = "ld"
            else:
                raise ValueError(f"Unknown amo ending for {instr_name} in cp_align.")

            tc.code.extend(
                [
                    f"# Testcase: {coverpoint} (address[2:0] = {alignment:03b})",
                    load_int_reg("value in memory", params.temp_reg, params.rs1val, test_data),
                    load_int_reg("rs2", params.rs2, params.rs2val, test_data),
                    f"LA(x{params.rs1}, scratch) # load base address into rs1",
                    f"addi x{params.rs1}, x{params.rs1}, {alignment} # adjust for alignment",
                    f"{store_instr} x{params.temp_reg}, 0(x{params.rs1}) # store value into memory at address in rs1",
                    test_data.add_testcase(f"b{alignment}", coverpoint),
                    f"{instr_name} x{params.rd}, x{params.rs2}, (x{params.rs1}) # perform operation",
                    write_sigupd(params.rd, test_data, "int"),
                    f"{load_instr} x{params.rs1}, 0(x{params.rs1}) # Load the updated value from memory",
                    write_sigupd(params.rs1, test_data, "int"),
                    "",
                ]
            )

        else:
            raise ValueError(f"Unknown instruction type: {instr_type} for cp_align.")

        return_testcase_registers(test_data, params)

    return [test_data.end_test_chunk()]
