##################################
# unit_stride_load__vector_type.py
#
#
#
# rwolk@hmc.edu June 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from testgen.asm.vector_helpers import (
    VectorLoad,
    handle_parameter_exclusions,
    load_test_vtype,
    load_vec_regs,
    ls_base_address,
    prep_mask_v,
    write_sigupd_v,
    write_sigupd_v_len,
    write_sigupd_v_mask_prod,
)
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.formatters.registry import InstructionTypeConfig, VectorTypeConfig, add_instruction_formatter
from testgen.instructions.vector import parse_vector_instruction_info

vlus_config = InstructionTypeConfig(
    required_params={"vd", "rs1"}, instruction_class=["load"], vector_data=VectorTypeConfig()
)
vlseg_config = InstructionTypeConfig(
    required_params={"vd", "rs1"},
    instruction_class=["load"],
    vector_data=VectorTypeConfig(segmented_regs={"vd"}),
)
vlusff_config = InstructionTypeConfig(
    required_params={"vd", "rs1"}, instruction_class=["load"], vector_data=VectorTypeConfig()
)
vlsegff_config = InstructionTypeConfig(
    required_params={"vd", "rs1"},
    instruction_class=["load"],
    vector_data=VectorTypeConfig(segmented_regs={"vd"}),
)
vlm_config = InstructionTypeConfig(
    required_params={"vd", "rs1"},
    instruction_class=["load"],
    vector_data=VectorTypeConfig(
        mask_regs={"vd"},
        maskable=False,
    ),
)


@add_instruction_formatter("VLUS", vlus_config)
def format_vlus_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vlseg_like_type(instr_str, test_data, params, "VLUS")


@add_instruction_formatter("VLSEG", vlseg_config)
def format_vlseg_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vlseg_like_type(instr_str, test_data, params, "VLSEG")


@add_instruction_formatter("VLSFF", vlusff_config)
def format_vlsff_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vlseg_like_type(instr_str, test_data, params, "VLSFF")


@add_instruction_formatter("VLSEGFF", vlsegff_config)
def format_vlsegff_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vlseg_like_type(instr_str, test_data, params, "VLSEGFF")


@add_instruction_formatter("VLM", vlm_config)
def format_vlm_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    assert params.maskval is None, "VLM-Type instructions cannot be masked"
    return format_vlseg_like_type(instr_str, test_data, params, "VLM", vd_mask=True)


def format_vlseg_like_type(
    instr_str: str,
    test_data: TestData,
    params: InstructionParams,
    instr_type: str,
    *,
    vd_mask: bool = False,
) -> tuple[list[str], list[str], list[str]]:
    data_start = test_data.data_count
    assert params.rs1 is not None and params.rs1val_pointer is not None, (
        f"rs1 and rs1val_pointer must be provided for {instr_type}-type instructions"
    )
    assert params.vd is not None and params.vd_val_pointer is not None, (
        f"vd and vd_val_pointer must be provided for {instr_type}-type instructions"
    )
    assert params.temp_reg is not None, f"temp_reg must be provided for {instr_type}-type instructions"
    assert params.sew is not None, "SEW must be provided for Vector instructions"
    assert params.lmul is not None, f"lmul must be provided for {instr_type}-type instructions"
    assert test_data.test_chunk is not None, f"format_{instr_type.lower()}_type must be used with an active TestChunk"

    if params.rs1val_pointer != "RVMODEL_ACCESS_FAULT_ADDRESS_LOAD":
        test_data.test_chunk.vector_labels.append(
            (params.rs1val_pointer, *test_data.vector_labels[params.rs1val_pointer])
        )
    test_data.test_chunk.vector_labels.append((params.vd_val_pointer, *test_data.vector_labels[params.vd_val_pointer]))

    # Extract General Instruction Info
    info = parse_vector_instruction_info(instr_str, "VLUS")
    eew = info.load_store_eew
    assert eew is not None, f"Could not extract an EEW from {instr_type}-type instruction {instr_str}"
    emul = params.lmul * eew / params.sew if not vd_mask else 1
    segments = info.segments

    setup = []

    # Setup Mask
    if params.maskval:
        setup.extend(prep_mask_v(params.maskval, test_data, params))

    # Preload vd at vlmax
    vd_vl = params.vl if params.vector_suite == "base" else "vlmax"
    to_load = [VectorLoad(reg="vd", vl=vd_vl, no_fractional_load=True, segments=segments, lmul=emul, sew=eew)]
    load_code, random_vl_reg = load_vec_regs(to_load, params, test_data)
    setup.extend(load_code)
    setup.append(f"LA (x{params.rs1}, {ls_base_address(params)})")
    setup.append(load_test_vtype(params, random_vl_reg))

    # We don't need random_vl_reg anymore
    if random_vl_reg.startswith("x"):
        test_data.int_regs.return_register(int(random_vl_reg[1:]))

    if params.maskval:
        test = [f"{instr_str} v{params.vd}, (x{params.rs1}), v0.t"]
    else:
        test = [f"{instr_str} v{params.vd}, (x{params.rs1})"]

    if params.vector_suite == "length":
        check = [
            *write_sigupd_v_len(
                test_data, params, emul, segments=segments, sew_override=info.load_store_eew, mask_producing=vd_mask
            )
        ]

        if vd_mask:
            check.extend(
                [
                    "# Mask-producing SIGUPD Requires a VLMAX variant of the instruction. But, for vlm.v specifically, the",
                    "# spec does not allow the vlm.v variant. So, we fill the VLMAX sigupd with the same value",
                    *write_sigupd_v_mask_prod(test_data, params),
                ]
            )
    else:
        check = [*write_sigupd_v(test_data, params, sew_override=info.load_store_eew, mask_producing=vd_mask)]

    # This can only be released after sigupd
    if params.maskval:
        test_data.vec_regs.return_register(0)

    handle_parameter_exclusions(params.lmul, params.sew, setup, check, test_data, data_start)

    return (setup, test, check)
