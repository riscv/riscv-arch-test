##################################
# cr_vl_lmul.py
#
# rwolk@hmc.edu June 2026
# SPDX-License-Identifier: Apache-2.0
##################################

import math

from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.params import PresetMask
from testgen.data.random import random_range
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase, get_instruction_type_config
from testgen.instructions.vector import get_legal_lmuls, get_max_lmul
from testgen.instructions.vector_params import generate_random_vector_params

_NO_OVERLAP_MASKED = {("vs1", "v0"), ("vs2", "v0"), ("vd", "v0"), ("vs3", "v0")}


@add_coverpoint_generator("cr_vl_lmul")
def make_vl_lmul(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """
    Generate tests crossing all valid lmuls with vls chosen from VLMAX, 1 (or EGS), and a random vl.
    """
    sews, coverpoint = extract_coverpoint_sews(coverpoint)

    config = get_instruction_type_config(instr_type)
    assert config.vector_data is not None
    can_mask = config.vector_data.maskable

    vl_options = ["vlmax", config.vector_data.egs, "random"]

    test_chunks = []
    for sew in sews:
        max_lmul = int(math.log2(get_max_lmul(instr_name, instr_type, sew, config.vector_data)))
        min_lmul = min(get_legal_lmuls(sew))

        lmul_exponents = list(range(min_lmul, max_lmul + 1))

        for l in lmul_exponents:
            lmul = 2.0**l
            for vl in vl_options:
                vta = random_range(0, 1)
                vma = random_range(0, 1)
                masked = random_range(0, 1) == 1 if can_mask else False
                maskval = PresetMask.VLMAX_M1_ONES if masked else None
                no_overlap = _NO_OVERLAP_MASKED if masked else None

                params = generate_random_vector_params(
                    test_data,
                    instr_name,
                    instr_type,
                    lmul,
                    sew,
                    suite="length",
                    masked=masked,
                    additional_no_overlap=no_overlap,
                    maskval=maskval,
                    vl=vl,
                    ta=vta,
                    ma=vma,
                )

                desc = f"cr_vl_lmul (Test lmul = {lmul}, vl = {vl}, sew={sew})"
                bin_name = f"cp_vl_lmul_vl_{vl}_lmul_{lmul}_sew{sew}"

                tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

                test_chunks.append(tc)
                return_testcase_registers(test_data, params)

    return test_chunks
