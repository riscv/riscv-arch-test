##################################
# f_type.py
#
# rwolk@hmc.edu Dec 2026
#
# Dummy formatter for F-type instructions
#
# SPDX-License-Identifier: Apache-2.0
##################################

from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.formatters.registry import InstructionTypeConfig, add_instruction_formatter

f_config = InstructionTypeConfig()


@add_instruction_formatter("F", f_config)
def format_f_type(
    instr_name: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    raise NotImplementedError()
