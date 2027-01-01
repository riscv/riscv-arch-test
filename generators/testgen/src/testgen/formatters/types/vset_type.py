##################################
# vset_type.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

from testgen.asm.helpers import load_int_reg, write_sigupd
from testgen.asm.vector_helpers import vtype_operand
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.formatters.registry import InstructionTypeConfig, VectorTypeConfig, add_instruction_formatter

vsetvli_config = InstructionTypeConfig(
    required_params={"rd", "rs1", "rs1val", "temp_reg"}, vector_data=VectorTypeConfig()
)
vsetivli_config = InstructionTypeConfig(
    required_params={"rd", "immval", "temp_reg"}, imm_range=(1, 15), vector_data=VectorTypeConfig()
)
vsetvl_config = InstructionTypeConfig(
    required_params={"rd", "rs1", "rs1val", "rs2", "temp_reg"}, vector_data=VectorTypeConfig()
)


@add_instruction_formatter("VSETVLI", vsetvli_config)
@add_instruction_formatter("VSETIVLI", vsetivli_config)
@add_instruction_formatter("VSETVL", vsetvl_config)
def format_vset_type(
    instr_name: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    """Format vsetvli, vsetivli or vsetvl. Checks vl, and rd unless it is x0."""
    assert params.rd is not None and params.temp_reg is not None
    setup, vtype = vtype_operand(params)
    avl = str(params.immval)
    if params.rs1 is not None:
        avl = f"x{params.rs1}"
        if params.rs1:
            assert params.rs1val is not None
            setup.append(load_int_reg("rs1", params.rs1, params.rs1val, test_data))
    test = [f"{instr_name} x{params.rd}, {avl}, {vtype} # perform operation"]
    check = [f"csrr x{params.temp_reg}, vl", write_sigupd(params.temp_reg, test_data)]
    if params.rd:
        check.append(write_sigupd(params.rd, test_data))
    return (setup, test, check)
