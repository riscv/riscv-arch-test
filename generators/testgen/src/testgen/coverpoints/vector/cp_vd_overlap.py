##################################
# cp_vd_overlap.py
#
# Copyright (c) 2026 Harvey Mudd College
# SPDX-License-Identifier: Apache-2.0
##################################

"""Tests of the legal overlaps between vd and source register groups."""

import itertools
import random
from typing import Any, Literal

from testgen.constants import VLEN_MAX
from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.random import random_int
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_single_testcase, get_instruction_type_config
from testgen.instructions.vector import get_legal_lmuls, parse_vector_instruction_info
from testgen.instructions.vector_params import generate_random_vector_params


@add_coverpoint_generator("cp_vd_vs1_overlap")
@add_coverpoint_generator("cp_vd_vs2_overlap")
@add_coverpoint_generator("cp_vd_vs1_vs2_overlap")
@add_coverpoint_generator("cp_vd_overlap_masked")
def make_vd_overlap(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """
    Overlap vd with the sources named in the coverpoint, for every legal LMUL.

    A wider vd overlaps the source at its highest-numbered part, and only if the source EMUL is at least 1. A narrower
    vd overlaps the lowest-numbered part of the source. With equal EEWs, vd is the source group. Reductions are exempt
    from these rules, so their scalar vd can be any register of vs2, at any LMUL.

    Unmasked tests use every legal pair of registers, except that reductions use every position of vd within vs2, each
    in a random group. Each pair runs with vl that fits in one register of the larger group and, if that group has
    several registers, with vl that ends within its last register. Masked tests use one random pair that avoids v0,
    with the longer vl.
    """
    sews, coverpoint = extract_coverpoint_sews(coverpoint)
    fields = coverpoint.split("_")
    sources = [field for field in fields if field in ("vs1", "vs2")]
    masked = "masked" in fields
    config = get_instruction_type_config(instr_type)
    assert config.vector_data is not None, "vector_data must be set for vector instruction types"
    info = parse_vector_instruction_info(instr_name, instr_type)
    vd_is_mask = "vd" in config.vector_data.mask_regs
    vd_is_scalar = "vd" in config.vector_data.scalar_regs
    reads_v0 = config.required_params is not None and "maskval" in config.required_params

    if masked:
        mask = [random_int(64, signed=False) for _ in range(VLEN_MAX // 64)]
        mask[0] = (mask[0] & ~0b11) | 0b01  # element 0 is active and element 1 is inactive
        test_data.register_vector_data("vd_overlap_mask_random", 64, elements=mask)

    # An offset of 1 reads a later element of vs2 at any VLMAX > 1
    slide_offset = {"vslidedown.vx": {"rs1val": 1}, "vslidedown.vi": {"immval": 1}}.get(instr_name, {})

    chunks: list[TestChunk] = []
    for sew, lmul in ((s, 2.0**log2) for s in sews for log2 in sorted(get_legal_lmuls(s))):
        vd_emul = 1 if vd_is_mask or vd_is_scalar else lmul * info.get_size_multiplier("vd", sew, config.vector_data)
        source_emul = lmul * info.get_size_multiplier(sources[0], sew, config.vector_data)
        widening = not (vd_is_mask or vd_is_scalar) and vd_emul > source_emul
        if max(vd_emul, source_emul) > 8 or (widening and source_emul < 1):
            continue

        vd_regs, source_regs = int(max(vd_emul, 1)), int(max(source_emul, 1))
        wide_regs = max(vd_regs, source_regs)
        vl_ends: list[Literal["first_reg", "last_reg"]] = ["first_reg", "last_reg"] if wide_regs > 1 else ["first_reg"]
        reg_count = test_data.vec_regs.reg_count
        vds = list(range(0, reg_count, wide_regs))
        if masked:
            vl_ends = vl_ends[-1:]
            vds = [random.randrange(wide_regs, reg_count, 1 if vd_is_scalar else wide_regs)]
        elif vd_is_scalar:
            vds = [random.choice(vds) + offset for offset in range(source_regs)]

        for vd, vl_end in itertools.product(vds, vl_ends):
            if vd == 0 and reads_v0:
                continue
            source_reg = vd + vd_regs - source_regs if widening else vd - vd % source_regs
            fixed: dict[str, Any] = {"vd": vd, **dict.fromkeys(sources, source_reg), **slide_offset}
            test_data.vec_regs.allocate_operand("vd", vd, vd_regs)
            for source in sources:
                test_data.vec_regs.allocate_operand(source, source_reg, source_regs, suppress_overlap=True)
            params = generate_random_vector_params(
                test_data,
                instr_name,
                instr_type,
                lmul,
                sew,
                masked=masked,
                maskval="vd_overlap_mask_random" if masked else None,
                suite="length",
                vl="random",
                random_vl_in=(vl_end, lmul / wide_regs),
                **fixed,
            )
            registers = ", ".join(f"{source}=v{source_reg}" for source in sources)
            desc = f"{coverpoint} (vd=v{vd}, {registers}, lmul={lmul:g}, vl ends in {vl_end}, sew={sew})"
            bin_name = f"vd_v{vd}_{'_'.join(sources)}_v{source_reg}_lmul{lmul:g}_{vl_end}_sew{sew}".replace(".", "p")
            chunks.append(format_single_testcase(instr_name, instr_type, test_data, params, desc, bin_name, coverpoint))
            return_testcase_registers(test_data, params)

    return chunks
