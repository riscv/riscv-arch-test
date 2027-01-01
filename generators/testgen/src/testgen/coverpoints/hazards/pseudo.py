##################################
# hazards/pseudo.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""Partners of the hazard tests that have no registered formatter (PSEUDO_TYPES): CSR accesses, vset{i}vl{i} that sets
what the IUT needs, and plain assembly."""

from random import randint
from typing import Any

from testgen.asm.helpers import write_sigupd
from testgen.asm.vector_helpers import vtype_operand
from testgen.coverpoints.hazards.blocks import EXCLUDE_REGS, Block
from testgen.coverpoints.hazards.partners import Partner
from testgen.coverpoints.hazards.values import csr_value
from testgen.data.params import InstructionParams
from testgen.data.state import TestData


def pseudo_params(
    partner: Partner, name: str, fixed: dict[str, Any], operand: str, iut: InstructionParams, test_data: TestData
) -> InstructionParams:
    """Choose the parameters of a pseudo partner."""
    if partner.instr_type == "CSR_SET":
        reg = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        return InstructionParams(rs1=reg, rs1val=csr_value(partner.name, operand, iut))
    if partner.instr_type.startswith("CSR_"):
        params = InstructionParams(**fixed)
        if params.rd is None:
            params.rd = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        if partner.instr_type == "CSR_READ" and partner.roles == "rd":  # fcsr produces an integer
            params.immval = randint(1, 31)
        return params
    if partner.instr_type == "VSET":
        temp_reg = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        params = InstructionParams(sew=iut.sew, lmul=iut.lmul, ta=iut.ta, ma=iut.ma, vl="vlmax", temp_reg=temp_reg)
        if name == "vsetvl":
            params.rs2 = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        if operand == "vl":  # another SEW with the IUT's VLMAX
            assert iut.sew is not None
            params.sew = 24 - iut.sew
            params.lmul, params.vl = params.sew // 2, randint(2, 15)
            if name != "vsetivli":
                params.rs1 = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        return params
    return InstructionParams()  # ASM


def format_pseudo(name: str, instr_type: str, params: InstructionParams, test_data: TestData) -> Block:
    """Format a pseudo partner."""
    if instr_type == "CSR_READ":
        seed = [f"fsflagsi {params.immval} # nonzero flags for the producer to read"] if params.immval else []
        return Block(seed, [f"csrr x{params.rd}, {name} # read {name}"], [write_sigupd(params.rd, test_data)])
    if instr_type == "CSR_WRITE":
        return Block(
            [],
            [f"csrw {name}, x{params.rs1} # write {name}"],
            [f"csrr x{params.rd}, {name} # read back {name}", write_sigupd(params.rd, test_data)],
        )
    if instr_type == "CSR_SET":
        return Block([f"LI(x{params.rs1}, {params.rs1val}) # new {name} value"], [f"csrw {name}, x{params.rs1}"], [])
    if instr_type == "VSET":
        other_sew = 16 if params.sew == 8 else 8
        setup, vtype = vtype_operand(params)
        avl = str(params.vl) if name == "vsetivli" else f"x{params.rs1 or 0}"
        if params.rs1 is not None:
            setup.append(f"LI(x{params.rs1}, {params.vl}) # AVL")
        return Block(
            setup,
            [
                f"vsetivli x{params.temp_reg}, 1, e{other_sew}, m1, ta, ma # another SEW and vl",
                f"{name} x{params.temp_reg}, {avl}, {vtype} # the vtype and vl that the IUT needs",
            ],
            [],
        )
    return Block([], [name], [])  # ASM
