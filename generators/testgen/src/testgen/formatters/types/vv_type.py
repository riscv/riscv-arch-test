##################################
# vv_type.py
#
# rwolk@hmc.edu June 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from testgen.asm.vector_helpers import (
    VectorLoad,
    compute_egs_vlen,
    handle_parameter_exclusions,
    load_test_vtype,
    load_vec_regs,
    prep_mask_v,
    write_sigupd_v,
    write_sigupd_v_len,
)
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.formatters.registry import InstructionTypeConfig, VectorTypeConfig, add_instruction_formatter
from testgen.instructions.vector import parse_vector_instruction_info

vmvr_config = InstructionTypeConfig(required_params={"vd", "vs2"}, vector_data=VectorTypeConfig(maskable=False))
vext_config = InstructionTypeConfig(
    required_params={"vd", "vs2"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd_bottom", "vs2")}),
)
vm_config = InstructionTypeConfig(
    required_params={"vd", "vs2"},
    vector_data=VectorTypeConfig(
        mask_regs={"vs2"},
        overlap_constraints={("vd", "vs2")},
        masked_constraints={("vd", "v0")},
        require_zero_vstart=True,
    ),
)
vv_config = InstructionTypeConfig(required_params={"vd", "vs2"}, vector_data=VectorTypeConfig())
vv_egs4_config = InstructionTypeConfig(
    required_params={"vd", "vs2"}, vector_data=VectorTypeConfig(egs=4, maskable=False)
)
vs_egs4_config = InstructionTypeConfig(
    required_params={"vd", "vs2"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd", "vs2")}, egs=4, maskable=False),
)


@add_instruction_formatter("VMVR", vmvr_config)
def format_vmvr_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    n_registers = int(instr_str[3])
    return format_vv_like_type(instr_str, test_data, params, "VMVR", lmul_override=n_registers, preload_vs2=True)


@add_instruction_formatter("VEXT", vext_config)
def format_vext_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    info = parse_vector_instruction_info(instr_str, "VEXT")
    assert info.vext_multiplier is not None, f"Unable to extract multiplier for VEXT-type instruction {instr_str}"
    return format_vv_like_type(instr_str, test_data, params, "VEXT", vs2_lmul_multiplier=info.vext_multiplier)


@add_instruction_formatter("VM", vm_config)
def format_vm_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vv_like_type(instr_str, test_data, params, "VM", vs2_mask=True)


@add_instruction_formatter("VV", vv_config)
def format_vv_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vv_like_type(instr_str, test_data, params, "VV")


@add_instruction_formatter("VV_EGS4", vv_egs4_config)
def format_vv_egs4_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vv_like_type(instr_str, test_data, params, "VV_EGS4", egs=4)


@add_instruction_formatter("VS_EGS4", vs_egs4_config)
def format_vs_egs4_type(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vv_like_type(instr_str, test_data, params, "VS_EGS4", egs=4)


def format_vv_like_type(
    instr_str: str,
    test_data: TestData,
    params: InstructionParams,
    type_name: str,
    *,
    lmul_override: float | None = None,
    vs2_lmul_multiplier: float = 1,
    vs2_mask: bool = False,
    preload_vs2: bool = False,
    egs: int = 1,
    widened_regs: set[str] | None = None,
) -> tuple[list[str], list[str], list[str]]:
    data_start = test_data.data_count
    assert params.vs2 is not None and params.vs2_val_pointer is not None, (
        f"vs2 and vs2_val_pointer must be provided for {type_name}-type instructions"
    )
    assert params.vd is not None and params.vd_val_pointer is not None, (
        f"vd and vd_val_pointer must be provided for {type_name}-type instructions"
    )
    assert params.temp_reg is not None, f"temp_reg must be provided for {type_name}-type instructions"
    assert params.sew is not None, f"sew must be provided for {type_name}-type instructions"
    assert params.lmul is not None, f"lmul must be provided for {type_name}-type instructions"
    assert not isinstance(params.vl, int) or params.vl % egs == 0, (
        f"params.vl must be a multiple of {egs} for EGS={egs} instruction, got: {params.vl}"
    )
    assert test_data.test_chunk is not None, f"format_{type_name.lower()}_type must be used with an active TestChunk"

    if widened_regs is None:
        widened_regs = set()

    test_data.test_chunk.vector_labels.extend(
        [
            (params.vs2_val_pointer, *test_data.vector_labels[params.vs2_val_pointer]),
            (params.vd_val_pointer, *test_data.vector_labels[params.vd_val_pointer]),
        ]
    )

    # Set up the instructions: Mask, vd (potentially preloaded), vs2 (at correct lmul)
    setup = []

    # Setup Mask
    if params.maskval:
        setup.extend(prep_mask_v(params.maskval, test_data, params))

    # The register group size: for VMVR it is the register count encoded in the instruction,
    # otherwise it is the LMUL in vtype
    lmul = lmul_override if lmul_override is not None else params.lmul

    vd_vl = params.vl if params.vector_suite == "base" else "vlmax"
    vd_lmul = lmul if "vd" not in widened_regs else lmul * 2
    vs2_vl = params.vl if params.vector_suite == "base" or not preload_vs2 else "vlmax"
    if "vs2" in widened_regs:
        assert vs2_lmul_multiplier == 1, "Conflicting values for widened_regs and vs2_lmul_multiplier"
        vs2_lmul_multiplier = 2
    vs2_lmul = max(lmul * vs2_lmul_multiplier, 1) if not vs2_mask else 1
    vs2_sew = int(params.sew * vs2_lmul_multiplier)

    to_load = [
        VectorLoad(reg="vd", vl=vd_vl, lmul=vd_lmul, no_fractional_load=True, egs=egs),
        VectorLoad(reg="vs2", vl=vs2_vl, lmul=vs2_lmul, sew=vs2_sew, egs=egs),
    ]

    load_code, random_vl_reg = load_vec_regs(to_load, params, test_data, base_tail_fill=type_name == "VMVR")
    setup.extend(load_code)
    setup.append(load_test_vtype(params, random_vl_reg))

    # We don't need random_vl_reg anymore
    if random_vl_reg.startswith("x"):
        test_data.int_regs.return_register(int(random_vl_reg[1:]))

    if params.maskval:
        test = [f"{instr_str} v{params.vd}, v{params.vs2}, v0.t"]
    else:
        test = [f"{instr_str} v{params.vd}, v{params.vs2}"]

    if params.vector_suite == "length":
        check = [*write_sigupd_v_len(test_data, params, vd_lmul, widen_vd="vd" in widened_regs)]
    else:
        check = [*write_sigupd_v(test_data, params, widen_vd="vd" in widened_regs, egs=egs)]

    # This can only be released after sigupd
    if params.maskval:
        test_data.vec_regs.return_register(0)

    min_vlen = compute_egs_vlen(params.sew, lmul, egs)
    # Guard on the LMUL in vtype, which differs from the lmul variable for VMVR
    handle_parameter_exclusions(params.lmul, params.sew, setup, check, test_data, data_start, min_vlen=min_vlen)

    return (setup, test, check)
