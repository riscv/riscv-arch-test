##################################
# cp_vd_overlap.py
#
# Copyright (c) 2026 Harvey Mudd College
# SPDX-License-Identifier: Apache-2.0
##################################

"""Tests of the legal overlaps between vd and a source register group of a different EEW."""

import itertools
from typing import Any, Literal

from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase, get_instruction_type_config
from testgen.instructions.vector import get_legal_lmuls, parse_vector_instruction_info
from testgen.instructions.vector_params import generate_random_vector_params


@add_coverpoint_generator("cp_vd_vs1_overlap")
@add_coverpoint_generator("cp_vd_vs2_overlap")
def make_vd_overlap(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """
    Overlap vd with a source of a different EEW, for every legal LMUL and every legal pair of registers.

    A wider vd overlaps the source at its highest-numbered part, and only if the source EMUL is at least 1. A narrower
    vd overlaps the lowest-numbered part of the source. Reductions are exempt from these rules, so the scalar vd of a
    widening reduction can be any register of vs2, at any LMUL. Each pair runs with vl that fits in one register of the
    larger group and, if that group has several registers, with vl that ends within its last register.
    """
    sews, coverpoint = extract_coverpoint_sews(coverpoint)
    source = coverpoint.split("_")[2]
    config = get_instruction_type_config(instr_type)
    assert config.vector_data is not None, "vector_data must be set for vector instruction types"
    info = parse_vector_instruction_info(instr_name, instr_type)
    vd_is_mask = "vd" in config.vector_data.mask_regs
    vd_is_scalar = "vd" in config.vector_data.scalar_regs
    reads_v0 = config.required_params is not None and "maskval" in config.required_params

    chunks: list[TestChunk] = []
    for sew, lmul in ((s, 2.0**log2) for s in sews for log2 in sorted(get_legal_lmuls(s))):
        vd_emul = 1 if vd_is_mask or vd_is_scalar else lmul * info.get_size_multiplier("vd", sew, config.vector_data)
        source_emul = lmul * info.get_size_multiplier(source, sew, config.vector_data)
        widening = not (vd_is_mask or vd_is_scalar) and vd_emul > source_emul
        if max(vd_emul, source_emul) > 8 or (widening and source_emul < 1):
            continue

        vd_regs, source_regs = int(max(vd_emul, 1)), int(max(source_emul, 1))
        wide_regs = max(vd_regs, source_regs)
        vl_ends: list[Literal["first_reg", "last_reg"]] = ["first_reg", "last_reg"] if wide_regs > 1 else ["first_reg"]

        vd_step = 1 if vd_is_scalar else wide_regs
        for vd, vl_end in itertools.product(range(0, test_data.vec_regs.reg_count, vd_step), vl_ends):
            if vd == 0 and reads_v0:
                continue
            source_reg = vd + vd_regs - source_regs if widening else vd - vd % source_regs
            registers: dict[str, Any] = {"vd": vd, source: source_reg}
            test_data.vec_regs.allocate_operand("vd", vd, vd_regs)
            test_data.vec_regs.allocate_operand(source, source_reg, source_regs, suppress_overlap=True)
            params = generate_random_vector_params(
                test_data,
                instr_name,
                instr_type,
                lmul,
                sew,
                suite="length",
                vl="random",
                random_vl_in=(vl_end, lmul / wide_regs),
                **registers,
            )
            desc = f"{coverpoint} (vd=v{vd}, {source}=v{source_reg}, lmul={lmul:g}, vl ends in {vl_end}, sew={sew})"
            bin_name = f"vd_v{vd}_{source}_v{source_reg}_lmul{lmul:g}_{vl_end}_sew{sew}".replace(".", "p")
            chunks.append(format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint))
            return_testcase_registers(test_data, params)

    return chunks
