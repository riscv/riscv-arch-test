##################################
# cp_vector_regs.py
#
# rwolk@hmc.edu June 2026
# SPDX-License-Identifier: Apache-2.0
##################################

import itertools
from typing import Literal

from testgen.asm.vector_helpers import get_egs_lmul_for_register
from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase
from testgen.instructions.vector import get_base_lmul, runs_at_vlmax
from testgen.instructions.vector_params import generate_random_vector_params


@add_coverpoint_generator("cp_vs2")
def make_vs2(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """
    Generate tests for all valid registers for vs2.
    """

    sews, coverpoint = extract_coverpoint_sews(coverpoint)

    lower_limit, upper_limit = 0, test_data.vec_regs.reg_count
    emul = 1
    egs = 1
    if coverpoint.startswith("cp_vs2_"):
        suffix = coverpoint[len("cp_vs2_") :]

        if suffix == "nv0":
            lower_limit = 1
        elif suffix.startswith("emul"):
            emul = int(suffix[len("emul") :])
        elif suffix.startswith("egs"):
            egs = int(suffix[len("egs") :])

    suite: Literal["base", "length"] = "length" if runs_at_vlmax(instr_name, coverpoint) else "base"
    vl: Literal["vlmax"] | None = "vlmax" if suite == "length" else None

    test_chunks = []
    for v, sew in itertools.product(range(lower_limit, upper_limit, emul), sews):
        lmul = get_egs_lmul_for_register(v, egs) if egs > 1 else get_base_lmul(instr_name, instr_type, sew)

        test_data.vec_regs.allocate_operand("vs2", v, int(max(lmul, 1)))
        params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, vs2=v, suite=suite, vl=vl)

        desc = f"cp_vs2 (Test source vs2 = v{v}, sew={sew})"
        bin_name = f"cp_vs2_b{v}_sew{sew}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_vs1")
def make_vs1(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """
    Generate tests for all valid registers for vs1.
    """

    sews, coverpoint = extract_coverpoint_sews(coverpoint)

    lower_limit, upper_limit = 0, test_data.vec_regs.reg_count
    emul = 1
    egs = 1
    if coverpoint.startswith("cp_vs1_"):
        suffix = coverpoint[len("cp_vs1_") :]

        if suffix == "nv0":
            lower_limit = 1
        elif suffix.startswith("emul"):
            emul = int(suffix[len("emul") :])
        elif suffix.startswith("egs"):
            egs = int(suffix[len("egs") :])

    test_chunks = []
    for v, sew in itertools.product(range(lower_limit, upper_limit, emul), sews):
        lmul = get_egs_lmul_for_register(v, egs) if egs > 1 else get_base_lmul(instr_name, instr_type, sew)

        test_data.vec_regs.allocate_operand("vs1", v, int(max(lmul, 1)))
        params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, vs1=v)

        desc = f"cp_vs1 (Test source vs1 = v{v}, sew={sew})"
        bin_name = f"cp_vs1_b{v}_sew{sew}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_vs3")
def make_vs3(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """
    Generate tests for all valid registers for vs3.
    """

    sews, coverpoint = extract_coverpoint_sews(coverpoint)

    lower_limit, upper_limit = 0, test_data.vec_regs.reg_count
    emul = 1
    if coverpoint.startswith("cp_vs3_"):
        suffix = coverpoint[len("cp_vs3_") :]

        if suffix.startswith("lte"):
            upper_limit = int(suffix[len("lte") :]) + 1
        elif suffix == "nv0":
            lower_limit = 1
        elif suffix.startswith("emul"):
            emul = int(suffix[len("emul") :])

    test_chunks = []
    for v, sew in itertools.product(range(lower_limit, upper_limit, emul), sews):
        lmul = get_base_lmul(instr_name, instr_type, sew)
        test_data.vec_regs.allocate_operand("vs3", v, int(max(lmul, 1)))
        params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, vs3=v)

        desc = f"cp_vd (Test destination vs3 = v{v}, sew={sew})"
        bin_name = f"cp_vd_b{v}_sew{sew}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks


@add_coverpoint_generator("cp_vd")
def make_vd(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """
    Generate tests for all valid registers for vd.
    """

    sews, coverpoint = extract_coverpoint_sews(coverpoint)

    lower_limit, upper_limit = 0, test_data.vec_regs.reg_count
    emul = 1
    egs = 1
    if coverpoint.startswith("cp_vd_"):
        suffix = coverpoint[len("cp_vd_") :]

        if suffix.startswith("lte"):
            upper_limit = int(suffix[len("lte") :]) + 1
        elif suffix == "nv0":
            lower_limit = 1
        elif suffix.startswith("emul"):
            emul = int(suffix[len("emul") :])
        elif suffix.startswith("egs"):
            egs = int(suffix[len("egs") :])

    test_chunks = []
    for v, sew in itertools.product(range(lower_limit, upper_limit, emul), sews):
        lmul = get_egs_lmul_for_register(v, egs) if egs > 1 else get_base_lmul(instr_name, instr_type, sew)

        test_data.vec_regs.allocate_operand("vd", v, int(max(lmul, 1)))
        params = generate_random_vector_params(test_data, instr_name, instr_type, lmul, sew, vd=v)

        desc = f"cp_vd (Test destination vd = v{v}, sew={sew})"
        bin_name = f"cp_vd_b{v}_sew{sew}"

        tc = format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint)

        test_chunks.append(tc)
        return_testcase_registers(test_data, params)

    return test_chunks
