##################################
# ac_type.py
#
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: Apache-2.0
##################################

from testgen.asm.helpers import load_int_reg, write_sigupd
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.formatters.registry import InstructionTypeConfig, add_instruction_formatter

# rs1val is the value in memory. If it is not set, memory matches the compare value so the swap occurs.
ac_config = InstructionTypeConfig(
    required_params={"rd", "rdval", "rs1", "rs2", "rs2val", "temp_reg"}, instruction_class=["load", "store"]
)


@add_instruction_formatter("AC", ac_config)
def format_ac_type(
    instr_name: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    """Format scalar AMO compare-and-swap instruction."""
    assert params.rs1 is not None
    assert params.rs2 is not None and params.rs2val is not None
    assert params.rd is not None and params.rdval is not None
    assert params.temp_reg is not None

    # Ensure rs1 is not x0 (base address)
    if params.rs1 == 0:
        test_data.int_regs.return_register(params.rs1)
        params.rs1 = test_data.int_regs.get_register(exclude_regs=[0])

    # rd=x0 compares against zero. If rd == rs2, a swap stores the value already in memory and is not visible.
    # In that case, rd holds rs2val, so rdval does not match.
    if params.rs1val is None:
        params.rs1val = 0 if params.rd == 0 and params.rs2 != 0 else params.rdval

    setup = [
        load_int_reg("rd compare value", params.rd, params.rdval, test_data),
        load_int_reg("value in memory", params.temp_reg, params.rs1val, test_data),
        load_int_reg("rs2", params.rs2, params.rs2val, test_data),
        f"LA(x{params.rs1}, scratch) # load base address into rs1",
        f"SREG x{params.temp_reg}, 0(x{params.rs1}) # store value into memory at address in rs1",
    ]
    test = [
        f"{instr_name} x{params.rd}, x{params.rs2}, (x{params.rs1}) # perform operation",
    ]
    check = [write_sigupd(params.rd, test_data, "int")]
    if params.rs1 == params.rd:
        check.append(f"LA(x{params.rs1}, scratch) # reload base address into rs1")
    check.extend(
        [
            f"LREG x{params.rs1}, 0(x{params.rs1}) # Load the updated value from memory",
            write_sigupd(params.rs1, test_data, "int"),
        ]
    )
    return (setup, test, check)
