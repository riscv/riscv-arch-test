##################################
# cp_masking_edges.py
#
# rwolk@hmc.edu June 2026
# SPDX-License-Identifier: Apache-2.0
##################################

import itertools

from testgen.constants import VLEN_MAX
from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.params import PresetMask
from testgen.data.random import random_int, random_range
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase, get_instruction_type_config
from testgen.instructions.vector import get_base_lmul, get_max_lmul
from testgen.instructions.vector_params import generate_random_vector_params


@add_coverpoint_generator("cp_masking_edges")
def make_mask_edges(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """
    Generate length suite tests with edge values in the mask register. Edges include zeros, ones, VLMAX-1 Ones,
    VLMAX/2 + 1 Ones, and a random mask
    """
    sews, coverpoint = extract_coverpoint_sews(coverpoint)

    config = get_instruction_type_config(instr_type)
    assert config.vector_data is not None
    if not config.vector_data.maskable:
        raise ValueError(f"{coverpoint} requires a maskable instruction, got {instr_name} ({instr_type})")

    cp_masking_edges_data = [
        PresetMask.ONES,
        PresetMask.ZEROS,
        PresetMask.VLMAX_M1_ONES,
        PresetMask.VLMAX_D2_P1_ONES,
        "cp_mask_random",
    ]

    # Element 0 inactive and element 1 active, so the random mask is never zero, all ones, VLMAX-1 ones or
    # VLMAX/2+1 ones, whatever VLMAX is
    random_mask = [random_int(64, signed=False) for _ in range(VLEN_MAX // 64)]
    random_mask[0] = (random_mask[0] & ~0b11) | 0b10
    test_data.register_vector_data("cp_mask_random", 64, elements=random_mask)

    test_chunks = []

    for m, sew in itertools.product(cp_masking_edges_data, sews):
        vma = random_range(0, 1)
        vta = random_range(0, 1)

        desc = f"cp_masking_edges (Test v0 = {m}, sew={sew})"
        bin_name = f"cp_masking_edges_maskval_{m}_sew{sew}"

        # VLMAX-1 ones and the random mask need VLMAX >= 2 and VLMAX/2+1 ones needs VLMAX >= 8 to differ from
        # zero, all ones and each other, so run them at the largest legal LMUL to reach them at the smallest VLEN.
        if m in (PresetMask.ONES, PresetMask.ZEROS):
            lmul = get_base_lmul(instr_name, instr_type, sew)
        else:
            lmul = get_max_lmul(instr_name, instr_type, sew, config.vector_data)
        params = generate_random_vector_params(
            test_data,
            instr_name,
            instr_type,
            lmul,
            sew,
            suite="length",
            masked=True,
            additional_no_overlap={("vs1", "v0"), ("vs2", "v0"), ("vd", "v0"), ("vs3", "v0")},
            maskval=m,
            vl="vlmax",
            ma=vma,
            ta=vta,
        )
        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks
