##################################
# cp_reg_edges.py
#
# jcarlin@hmc.edu Oct 2025
# SPDX-License-Identifier: Apache-2.0
##################################

"""Register edge value coverpoint generators (cp_rs1_edges, cp_rs2_edges)."""

import itertools
import re

from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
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
    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        sews, coverpoint = extract_coverpoint_sews(coverpoint)
    else:
        sews = [None]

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

    test_chunks: list[TestChunk] = []
    for edge_val, sew in itertools.product(edges, sews):
        if is_vector:
            assert sew is not None
            lmul = get_base_lmul(instr_name, instr_type, sew)
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, rs1val=edge_val)
        else:
            params = generate_random_params(test_data, instr_type, exclude_regs=[0], rs1val=edge_val)
        sew_desc = f", sew={sew}" if sew is not None else ""
        sew_bin = f"_sew{sew}" if sew is not None else ""
        desc = f"{coverpoint} (Test source rs1 value = {test_data.xlen_format_str.format(edge_val)}{sew_desc})"
        tc = format_single_testcase(
            instr_name, instr_type, test_data, params, desc, f"{edge_val:#x}{sew_bin}", coverpoint
        )
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_rs2_edges")
def make_rs2_edges(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate tests for rs2 edge values."""
    is_vector = instr_name.lower().startswith("v")
    if is_vector:
        sews, coverpoint = extract_coverpoint_sews(coverpoint)
    else:
        sews = [None]

    if coverpoint == "cp_rs2_edges":
        edges = get_general_edges(test_data.xlen)
    elif match := re.search(r"ls_e(\d+)", coverpoint):
        eew = int(match.group(1))
        edges = VECTOR_EDGES.load_store_edges(eew)
    else:
        raise ValueError(f"Unknown cp_rs2_edges coverpoint variant: {coverpoint} for {instr_name}")

    is_pair = "rs2" in get_instruction_type_config(instr_type).pair_regs
    mask = (1 << test_data.xlen) - 1

    test_chunks: list[TestChunk] = []
    for edge_val, sew in itertools.product(edges, sews):
        if is_vector:
            assert sew is not None
            lmul = get_base_lmul(instr_name, instr_type, sew)
            vl = _stride_edge_vl(instr_name, instr_type, edge_val)
            params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, rs2val=edge_val, vl=vl)
        else:
            rs2val = edge_val | ((~edge_val & mask) << test_data.xlen) if is_pair else edge_val
            params = generate_random_params(test_data, instr_type, exclude_regs=[0], rs2val=rs2val)
        sew_desc = f", sew={sew}" if sew is not None else ""
        sew_bin = f"_sew{sew}" if sew is not None else ""
        desc = f"{coverpoint} (Test source rs2 value = {test_data.xlen_format_str.format(edge_val)}{sew_desc})"
        tc = format_single_testcase(
            instr_name, instr_type, test_data, params, desc, f"{edge_val:#x}{sew_bin}", coverpoint
        )
        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


STRIDE_EDGE_VL = 4


def _stride_edge_vl(instr_name: str, instr_type: str, stride: int) -> int:
    """
    Return the vl for a strided load/store stride edge test. Several elements are accessed so the stride
    determines addresses. LMUL is at most 1, so that every segmented form is legal, and vl is capped at VLMAX: at
    VLEN=128, a SEW or EEW of 64 accesses two elements, which is enough to see a wrong stride or sign. When VLEN
    equals the larger of SEW and EEW, VLMAX is 1 and the stride has no effect, so only the smaller sizes check it.

    Strided stores write elements in no particular order, so a store whose element writes would overlap (a zero
    stride, or a stride smaller than a segment) runs with one element.
    """
    if "store" not in get_instruction_type_config(instr_type).instruction_class:
        return STRIDE_EDGE_VL
    info = parse_vector_instruction_info(instr_name, instr_type)
    assert info.load_store_eew is not None, f"Could not extract an EEW from {instr_name}"
    segment_bytes = info.load_store_eew // 8 * info.segments
    return STRIDE_EDGE_VL if stride != 0 and stride % segment_bytes == 0 else 1
