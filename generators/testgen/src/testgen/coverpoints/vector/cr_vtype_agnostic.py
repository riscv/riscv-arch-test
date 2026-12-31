##################################
# cr_vtype_agnostic.py
#
# rwolk@hmc.edu June 2026
# SPDX-License-Identifier: Apache-2.0
##################################

import math
import random

from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.params import PresetMask
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase, get_instruction_type_config
from testgen.instructions.vector import get_legal_lmuls, get_max_lmul
from testgen.instructions.vector_params import generate_random_vector_params

_NO_OVERLAP_MASKED = {("vs1", "v0"), ("vs2", "v0"), ("vd", "v0"), ("vs3", "v0")}


@add_coverpoint_generator("cr_vtype_agnostic")
def make_vtype_agnostic(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """
    Generate length-suite tests crossing all tail and mask agnostic/undisturbed policies.
    """
    sews, coverpoint = extract_coverpoint_sews(coverpoint)

    config = get_instruction_type_config(instr_type)
    assert config.vector_data is not None
    masked = config.vector_data.maskable
    egs = config.vector_data.egs

    test_chunks = []
    for sew in sews:
        max_lmul = int(math.log2(get_max_lmul(instr_name, instr_type, sew, config.vector_data)))
        # A fractional-LMUL test is skipped when SEW / LMUL > ELEN, so use LMUL >= 1 when the instruction allows it
        min_lmul = min(max(min(get_legal_lmuls(sew)), 0), max_lmul)

        if egs != 1:
            # The minlmul for a crypto instruction must assume SEW=32, so lmul >= egs
            # We have to do this because it is chosen at random
            min_lmul = max(min_lmul, math.ceil(math.log2(egs)))

        lmul_exponents = list(range(min_lmul, max_lmul + 1))

        for vta in [0, 1]:
            for vma in [0, 1]:
                lmul = 2.0 ** random.choice(lmul_exponents)

                params = generate_random_vector_params(
                    test_data,
                    instr_name,
                    instr_type,
                    lmul,
                    sew,
                    suite="length",
                    masked=masked,
                    additional_no_overlap=_NO_OVERLAP_MASKED,
                    maskval=PresetMask.VLMAX_M1_ONES if masked else None,
                    vl="random",
                    ta=vta,
                    ma=vma,
                    egs=egs,
                )

                desc = f"cr_vtype_agnostic (Test vta = {vta}, vma = {vma}, sew={sew})"
                bin_name = f"cp_vtype_agnostic_vta_{vta}_vma_{vma}_sew{sew}"

                tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

                test_chunks.append(tc)
                return_testcase_registers(test_data, params)

    return test_chunks
