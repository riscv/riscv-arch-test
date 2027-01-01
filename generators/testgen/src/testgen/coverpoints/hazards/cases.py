##################################
# hazards/cases.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""The hazard scenarios of one IUT operand."""

from dataclasses import dataclass, replace
from random import choice
from typing import Literal

from testgen.coverpoints.hazards.partners import (
    MASK_CONSUMERS,
    MASK_OVERWRITTEN,
    OPERANDS,
    POINTER_PRODUCERS,
    V0_WHOLE_PRODUCERS,
    VECTOR_FP,
    Partner,
    fp_precision,
    instr_classes,
    is_pointer,
    writes_mask,
)
from testgen.data.state import TestData
from testgen.formatters import get_instruction_type_config


@dataclass(frozen=True)
class Case:
    """One hazard scenario: kind, which instruction runs first, and the partner."""

    kind: Literal["raw", "war", "waw"]
    iut_first: bool
    partner: Partner
    # slow: a divide produces the store's address and data just before it (memory RAW)
    # hi: the partner shares the second register of a pair
    # ra: a jump IUT's base is ra, which return-address prediction treats specially
    # repeat: the IUT runs again after the partner, where its coverage bin is sampled
    variant: Literal["", "slow", "hi", "ra", "repeat"] = ""
    lmul: float | None = None  # a vector IUT's LMUL, or None for a random one

    def label_suffix(self, delay: int, sew: int | None) -> str:
        """Label suffix; bins exist only where the IUT follows the partner at delay 0."""
        order = "_iut_first" if self.iut_first else ""
        variant = f"_{self.variant}" if self.variant else ""
        return f"{self.kind}_{self.partner.category}{variant}{order}_d{delay}" + (f"_sew{sew}" if sew else "")


def _available(partners: list[Partner], sew: int | None, test_data: TestData) -> list[Partner]:
    """Partners usable with an IUT: vector partners other than VSET only with vector IUTs, vector FP only at an FP
    SEW. A cbo.zero could clear vector test data outside the block-aligned scratch region, so it doesn't pair with
    vector IUTs."""
    vector_iut = sew is not None
    return [
        p
        for p in partners
        if p.xlen in (None, test_data.xlen)
        and (vector_iut or p.instr_type == "VSET" or not p.category.startswith("v"))
        and (sew in VECTOR_FP or "{vf}" not in (p.ext or ""))
        and not (vector_iut and p.instr_type == "CBO")
    ]


def _one_per_category(partners: list[Partner]) -> list[Partner]:
    categories = dict.fromkeys(p.category for p in partners)
    return [choice([p for p in partners if p.category == category]) for category in categories]


def hazard_cases(operand: str, instr_type: str, sew: int | None, test_data: TestData) -> list[Case]:
    """List the hazard scenarios for one IUT operand."""
    op = OPERANDS[operand]
    reads, writes = op.reads, op.writes
    if operand == "mem":
        reads, writes = "load" in instr_classes(instr_type), "store" in instr_classes(instr_type)
        assert reads or writes, f"{instr_type} has a memory operand: add it to SCALAR_CLASSES"
    pointer = is_pointer(operand, instr_type)
    producers = _available(POINTER_PRODUCERS if pointer else op.producers, sew, test_data)
    if operand == "v0" and instr_type == "MM":
        producers = V0_WHOLE_PRODUCERS
    if instr_type == "CBO":  # two cbo.zero writes are indistinguishable
        producers = [p for p in producers if p.instr_type != "CBO"]
    if pointer and operand == "rs1" and sew != test_data.xlen:  # vmv.x.s can't produce an address
        producers = [p for p in producers if p.instr_type != "VMVXS"]
    mask_dest = writes_mask(instr_type)
    consumers = _available(MASK_CONSUMERS if mask_dest and operand == "vd" else op.consumers, sew, test_data)
    # fsd shows the NaN-box of a single or half result. Its setup loads a double, which needs the 8-byte data slots of
    # RV64: an F or Zfh test on RV32 has 4-byte slots.
    if fp_precision(test_data.instr_name, operand, sew) not in ("s", "h") or test_data.xlen != 64:
        consumers = [p for p in consumers if p.category != "nanbox"]
    ordered = producers  # producers for the WAR and WAW cases
    if operand == "fflags":  # flags accumulate, so only a CSR write's order relative to the IUT is visible
        ordered = [p for p in producers if p.instr_type == "CSR_SET"]
    if operand == "frm":  # an fcsr write after the IUT would also clear the flags that the IUT's check reads
        ordered = [p for p in producers if p.name != "fcsr"]
    cases: list[Case] = []
    if reads:
        cases += [Case("raw", False, p) for p in _one_per_category(producers)]
        # A mask-producing IUT's check runs it again at VLMAX, so it can't follow a partner that overwrote the source.
        # The check also reads v0, but v0 is restored before it.
        if operand == "v0" or (operand not in ("pc", "vtype", "vl") and not pointer and not mask_dest):
            cases.append(Case("war", True, choice(ordered)))
        if operand == "mem" and sew is None:  # a store whose address and data arrive after the load's address
            cases.append(Case("raw", False, choice([p for p in producers if p.instr_type in ("S", "A")]), "slow"))
        if pointer and "jump" in instr_classes(instr_type):  # a return through a just-written ra
            cases.append(Case("raw", False, choice(producers), "ra"))
    if writes:
        if consumers:
            cases += [Case("raw", True, p) for p in _one_per_category(consumers)]
            cases.append(Case("war", False, choice(consumers)))
        overwritten = MASK_OVERWRITTEN if mask_dest and operand == "vd" else choice(ordered)
        cases += [Case("waw", True, choice(ordered)), Case("waw", False, overwritten)]
    if operand in get_instruction_type_config(instr_type).pair_regs:  # through each register of the pair
        cases += [replace(case, variant="hi") for case in cases]
    return cases
