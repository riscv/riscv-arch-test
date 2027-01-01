##################################
# hazards/blocks.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""Setup, test and check blocks of the instructions in a hazard test."""

import re
from dataclasses import dataclass

from testgen.asm.vector_helpers import load_test_vtype
from testgen.coverpoints.hazards.partners import instr_classes
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.formatters import format_instruction

_DATA_PTR_ADVANCE = "SIG_STRIDE # increment data_ptr"
# Labels besides the "1:" of a control transfer's formatter
PARTNER_TARGET = "9:"  # replaces the partner's "1:", so it can't capture the IUT's "1f"
STALE_TARGET = "8:"  # where a jump IUT that reads a stale target goes
# Hazard tests never allocate x0, ra or sp. They share sp and ra only where an instruction names them implicitly (sp,
# the base or source of the sp-relative compressed forms, and ra, the link of c.jalr) and in the return case.
EXCLUDE_REGS = [0, 1, 2]


@dataclass
class Block:
    """Setup, test and check lines of one formatted instruction."""

    setup: list[str]
    test: list[str]
    check: list[str]


def format_block(name: str, instr_type: str, params: InstructionParams, test_data: TestData, *, partner: bool) -> Block:
    """Format one instruction, and adapt its blocks to a test of two instructions:

    - a data-slot load advances the data pointer in its setup instead of its check, so a setup that runs after it reads
      the next slot
    - a partner's "1:" target is renumbered
    - a whole-register store reads its group back in its check, so the store is adjacent to the other instruction
    - a vector store's check fills the tail of its read-back group again, because the other instruction's check may run
      first and use that group as a temporary"""
    setup, test, check = (
        [line for line in s.split("\n") if line] for s in format_instruction(name, instr_type, test_data, params)
    )
    if partner:
        setup, test, check = (
            [PARTNER_TARGET if line == "1:" else re.sub(r"\b1f\b", PARTNER_TARGET[0] + "f", line) for line in lines]
            for lines in (setup, test, check)
        )
    advance = [line for line in check if line.endswith(_DATA_PTR_ADVANCE)]
    check = [line for line in check if line not in advance]
    if "store" in instr_classes(instr_type) and len(test) > 1:
        test, check = test[:1], [*test[1:], *check]
    if "store" in instr_classes(instr_type) and "vd" in test_data.vec_regs.operand_map:
        first, width = test_data.vec_regs.operand_map["vd"]
        fill_lines = {f"vmv.v.i v{reg}, 0xd" for reg in range(first, first + width)}
        fills = [i for i, line in enumerate(setup) if line in fill_lines]
        if fills:
            vsetvli = next(setup[i] for i in range(fills[0], -1, -1) if setup[i].startswith("vsetvli"))
            check = [vsetvli, *(setup[i] for i in fills), load_test_vtype(params, ""), *check]
    return Block([*setup, *advance], test, check)


_EXCLUSION = re.compile(r"#if (\(UDB_ELEN|defined \(ZVL)")


def hoist_exclusion(block: Block) -> str | None:
    """Remove a vector formatter's LMUL/VLEN exclusion (an #if opening its setup, closed by the last #endif of its
    check) and return its condition, so the whole testcase can be wrapped in it."""
    for i, line in enumerate(block.setup):
        if _EXCLUSION.match(line):
            del block.setup[i]
            del block.check[max(j for j, check_line in enumerate(block.check) if check_line == "#endif")]
            # Its #else skips the block's test data, which the whole testcase's #else also does.
            for j, check_line in enumerate(block.check):
                if check_line.endswith("# skip test data"):
                    del block.check[j - 1 : j + 1]
                    break
            return line.removeprefix("#if ")
    return None


def split_at_target(check: list[str], target: str) -> tuple[list[str], list[str]]:
    """Split a control transfer's check after its target label (no split for other instructions)."""
    labels = [line.split("#")[0].strip() for line in check]
    if target not in labels:
        return [], check
    index = labels.index(target) + 1
    return check[:index], check[index:]
