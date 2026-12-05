##################################
# cp_reg_edges.py
#
# jcarlin@hmc.edu Oct 2025
# SPDX-License-Identifier: Apache-2.0
##################################

"""Register edge value coverpoint generators (cp_rs1_edges, cp_rs2_edges)."""

import re

from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.data.edges import (
    VECTOR_EDGES,
    get_general_edges,
    get_orcb_edges,
    get_walkmask_edges,
    get_walkone_edges,
)
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase
from testgen.formatters.registry import get_instruction_type_config
from testgen.instructions.params import generate_random_params
from testgen.instructions.vector import get_base_lmul, parse_vector_instruction_info
from testgen.instructions.vector_params import generate_random_vector_params


@add_coverpoint_generator("cp_rs1_edges")
def make_rs1_edges(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for rs1 edge values."""
    if coverpoint == "cp_rs1_edges":
        edges = get_general_edges(test_data.xlen)
    elif coverpoint.endswith("_orcb"):
        edges = get_orcb_edges(test_data.xlen)
    elif coverpoint.endswith(("_walkone", "_walkonew")):
        width = 32 if coverpoint.endswith("w") else test_data.xlen
        edges = get_walkone_edges(test_data.xlen, width)
    elif coverpoint.endswith(("_walkmask", "_walkmaskw")):
        width = 32 if coverpoint.endswith("w") else test_data.xlen
        edges = get_walkmask_edges(test_data.xlen, width)
    else:
        raise ValueError(f"Unknown cp_rs1_edges coverpoint variant: {coverpoint} for {instr_name}")

    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        assert test_data.config.sew is not None, "SEW must be set for vector tests"
        lmul = get_base_lmul(instr_name, instr_type, test_data.config.sew)
    else:
        lmul = 1  # Placeholder to keep the type-checker happy

    test_chunks: list[TestChunk] = []
    for edge_val in edges:
        if is_vector:
            # Keep the edge value exact even where rs1 is an index or offset
            params = generate_random_vector_params(
                test_data, instr_name, instr_type, lmul, rs1val=edge_val, ignore_vector_safety=True
            )
        else:
            params = generate_random_params(test_data, instr_type, exclude_regs=[0], rs1val=edge_val)
        desc = f"{coverpoint} (Test source rs1 value = {test_data.xlen_format_str.format(edge_val)})"
        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, f"{edge_val:#x}", coverpoint)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_rs2_edges")
def make_rs2_edges(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for rs2 edge values."""
    if coverpoint == "cp_rs2_edges":
        edges = get_general_edges(test_data.xlen)
    elif match := re.search(r"ls_e(\d+)", coverpoint):
        eew = int(match.group(1))
        edges = VECTOR_EDGES.load_store_edges(eew)
    else:
        raise ValueError(f"Unknown cp_rs2_edges coverpoint variant: {coverpoint} for {instr_name}")

    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        assert test_data.config.sew is not None, "SEW must be set for vector tests"
        lmul = get_base_lmul(instr_name, instr_type, test_data.config.sew)
    else:
        lmul = 1  # Placeholder to keep the type-checker happy

    is_pair = "rs2" in get_instruction_type_config(instr_type).pair_regs
    mask = (1 << test_data.xlen) - 1

    test_chunks: list[TestChunk] = []
    for edge_val in edges:
        if is_vector:
            vl = _stride_edge_vl(instr_name, instr_type, edge_val) if "ls_e" in coverpoint else 1
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, rs2val=edge_val, vl=vl)
        else:
            # Put the complement in the upper half of a pair, so the two halves always differ
            rs2val = edge_val | ((~edge_val & mask) << test_data.xlen) if is_pair else edge_val
            params = generate_random_params(test_data, instr_type, exclude_regs=[0], rs2val=rs2val)
        desc = f"{coverpoint} (Test source rs2 value = {test_data.xlen_format_str.format(edge_val)})"
        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, f"{edge_val:#x}", coverpoint)
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


STRIDE_EDGE_VL = 4


def _stride_edge_vl(instr_name: str, instr_type: str, stride: int) -> int:
    """
    Return the vl for a strided load/store stride edge test. Several elements are accessed so the stride
    determines addresses. Strided stores write elements in no particular order, so a store whose element
    writes would overlap (a zero stride, or a stride smaller than a segment) runs with one element.
    """
    if "store" not in get_instruction_type_config(instr_type).instruction_class:
        return STRIDE_EDGE_VL
    info = parse_vector_instruction_info(instr_name, instr_type)
    assert info.load_store_eew is not None, f"Could not extract an EEW from {instr_name}"
    segment_bytes = info.load_store_eew // 8 * info.segments
    return STRIDE_EDGE_VL if stride != 0 and stride % segment_bytes == 0 else 1
