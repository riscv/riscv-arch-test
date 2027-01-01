##################################
# vvx_type.py
#
# rwolk@hmc.edu June 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from testgen.asm.helpers import write_sigupd
from testgen.asm.vector_helpers import (
    VectorLoad,
    handle_parameter_exclusions,
    load_test_vtype,
    load_vec_regs,
    load_vxrm,
    prep_mask_v,
    scalar_from_vlmax,
    scalar_index_safety,
    write_sigupd_v,
    write_sigupd_v_len,
)
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.formatters.registry import (
    InstructionTypeConfig,
    VectorTypeConfig,
    add_instruction_formatter,
    get_instruction_type_config,
)
from testgen.instructions.vector_data import clip_elements, divide_elements

vvx_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2"}, vector_data=VectorTypeConfig(random_element_generator=divide_elements)
)
wvx_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd_bottom", "vs2")}, widened_regs={"vd"}),
)
vwx_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2"},
    vector_data=VectorTypeConfig(
        overlap_constraints={("vd", "vs2_top")}, widened_regs={"vs2"}, random_element_generator=clip_elements
    ),
)
wwx_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2"}, vector_data=VectorTypeConfig(widened_regs={"vd", "vs2"})
)
vvxm_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2", "maskval"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd", "v0"), ("vs2", "v0")}),
)
vvx_acc_config = InstructionTypeConfig(required_params={"vd", "rs1", "vs2"}, vector_data=VectorTypeConfig())
wvx_acc_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd", "vs2")}, widened_regs={"vd"}),
)
vvx_sat_config = InstructionTypeConfig(required_params={"vd", "rs1", "vs2"}, vector_data=VectorTypeConfig())
# vrgather.vx, vslideup.vx and vslidedown.vx: rs1 is an element index or slide offset
vvxp_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2"},
    vector_data=VectorTypeConfig(
        overlap_constraints={("vd", "vs2")}, index_register="rs1", vlmax_regs={"vs2"}, observed_at_vlmax={"rs1"}
    ),
)
vvxp_down_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2"},
    vector_data=VectorTypeConfig(index_register="rs1", vlmax_regs={"vs2"}, observed_at_vlmax={"rs1"}),
)
# vslide1up.vx and vslide1down.vx: rs1 is data, and vs2 is read only below vl
vvxp_slide1_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd", "vs2")}, observed_at_vlmax={"vs2"}),
)
vvxp_slide1_down_config = InstructionTypeConfig(
    required_params={"vd", "rs1", "vs2"}, vector_data=VectorTypeConfig(observed_at_vlmax={"vs2"})
)


@add_instruction_formatter("VVX", vvx_config)
def format_vvx(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvx_like_type(instr_str, test_data, params, "VVX")


@add_instruction_formatter("WVX", wvx_config)
def format_wvx(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvx_like_type(instr_str, test_data, params, "WVX", widen={"vd"})


@add_instruction_formatter("VWX", vwx_config)
def format_vwx(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvx_like_type(instr_str, test_data, params, "VWX", widen={"vs2"})


@add_instruction_formatter("WWX", wwx_config)
def format_wwx(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvx_like_type(instr_str, test_data, params, "WWX", widen={"vd", "vs2"})


@add_instruction_formatter("VVXM", vvxm_config)
def format_vvxm(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    assert params.maskval is not None, "Masks are required for VVXM-Type Instructions"
    setup, test, check = format_vvx_like_type(instr_str, test_data, params, "VVXM")
    # Overwrite the test, as otherwise it generates with v0.t
    test = [f"{instr_str} v{params.vd}, v{params.vs2}, x{params.rs1}, v0"]
    return setup, test, check


@add_instruction_formatter("VVX_ACC", vvx_acc_config)
def format_vvx_acc(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    setup, test, check = format_vvx_like_type(instr_str, test_data, params, "VVX_ACC")
    # Overwrite the test, as otherwise it generates in the wrong order
    if params.maskval:
        test = [f"{instr_str} v{params.vd}, x{params.rs1}, v{params.vs2}, v0.t"]
    else:
        test = [f"{instr_str} v{params.vd}, x{params.rs1}, v{params.vs2}"]
    return setup, test, check


@add_instruction_formatter("WVX_ACC", wvx_acc_config)
def format_wvx_acc(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    setup, test, check = format_vvx_like_type(instr_str, test_data, params, "WVX_ACC", widen={"vd"})
    # Overwrite the test, as otherwise it generates in the wrong order
    if params.maskval:
        test = [f"{instr_str} v{params.vd}, x{params.rs1}, v{params.vs2}, v0.t"]
    else:
        test = [f"{instr_str} v{params.vd}, x{params.rs1}, v{params.vs2}"]
    return setup, test, check


@add_instruction_formatter("WVX_ACC_STD", wvx_acc_config)
def format_wvx_acc_std(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    # Widening accumulate in the standard vd, vs2, rs1 order; WVX_ACC prints vd, rs1, vs2 for vwmacc.
    return format_vvx_like_type(instr_str, test_data, params, "WVX_ACC_STD", widen={"vd"})


@add_instruction_formatter("VVX_SAT", vvx_sat_config)
def format_vvx_sat(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    setup, test, check = format_vvx_like_type(instr_str, test_data, params, "VVX_SAT")
    setup = ["csrwi vxsat, 0"] + setup
    check = [write_sigupd(None, test_data, "vxsat")] + check
    return setup, test, check


@add_instruction_formatter("VVXP", vvxp_config)
def format_vvxp(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvx_like_type(instr_str, test_data, params, "VVXP")


@add_instruction_formatter("VVXP_DOWN", vvxp_down_config)
def format_vvxp_down(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvx_like_type(instr_str, test_data, params, "VVXP_DOWN")


@add_instruction_formatter("VVXP_SLIDE1", vvxp_slide1_config)
def format_vvxp_slide1(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvx_like_type(instr_str, test_data, params, "VVXP_SLIDE1")


@add_instruction_formatter("VVXP_SLIDE1_DOWN", vvxp_slide1_down_config)
def format_vvxp_slide1_down(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvx_like_type(instr_str, test_data, params, "VVXP_SLIDE1_DOWN")


def format_vvx_like_type(
    instr_str: str,
    test_data: TestData,
    params: InstructionParams,
    type_name: str,
    *,
    widen: set[str] | None = None,
) -> tuple[list[str], list[str], list[str]]:
    data_start = test_data.data_count
    assert params.rs1 is not None and params.rs1val is not None, (
        f"rs1 and rs1val must be provided for {type_name}-type instructions"
    )
    assert params.vs2 is not None and params.vs2_val_pointer is not None, (
        f"vs2 and vs2_val_pointer must be provided for {type_name}-type instructions"
    )
    assert params.vd is not None and params.vd_val_pointer is not None, (
        f"vd and vd_val_pointer must be provided for {type_name}-type instructions"
    )
    assert params.temp_reg is not None, f"temp_reg must be provided for {type_name}-type instructions"
    assert params.sew is not None, f"sew must be provided for {type_name}-type instructions"
    assert params.lmul is not None, f"lmul must be provided for {type_name}-type instructions"
    assert test_data.test_chunk is not None, f"format_{type_name.lower()}_type must be used with an active TestChunk"

    if widen is None:
        widen = set()

    test_data.test_chunk.vector_labels.extend(
        [
            (params.vs2_val_pointer, *test_data.vector_labels[params.vs2_val_pointer]),
            (params.vd_val_pointer, *test_data.vector_labels[params.vd_val_pointer]),
        ]
    )

    setup = []

    # Setup Mask
    if params.maskval:
        setup.extend(prep_mask_v(params.maskval, test_data, params, clobber_reg=params.vd))

    # Setup VXRM (if necessary)
    if params.vxrm is not None:
        setup.extend(load_vxrm(params.vxrm))

    vd_vl = params.vl if params.vector_suite == "base" else "vlmax"
    vector_data = get_instruction_type_config(type_name).vector_data
    assert vector_data is not None, f"{type_name}-type instructions must have vector data"
    vs2_at_vlmax = "vs2" in vector_data.vlmax_regs
    vs2_vl = "vlmax" if vs2_at_vlmax else params.vl

    # A vd that shares a register with a vs2 loaded at VLMAX takes vs2's data: loading vd's own data would overwrite it,
    # so only fill the whole register with 0xd first, as the tail check needs where vs2's load covers part of it
    vd_shares_vs2 = params.vd == params.vs2 and vs2_at_vlmax
    to_load = [
        VectorLoad(reg="vd", widen="vd" in widen, vl=vd_vl, no_fractional_load=True, only_setup_tail=vd_shares_vs2),
        VectorLoad(reg="vs2", widen="vs2" in widen, vl=vs2_vl),
    ]

    load_code, random_vl_reg = load_vec_regs(to_load, params, test_data)
    setup.extend(load_code)
    if params.rs1val_vlmax is not None:
        setup.extend(scalar_from_vlmax(params.rs1, params.rs1val_vlmax, params))
    else:
        setup.append(f"LI (x{params.rs1}, {params.rs1val})")
        if vector_data.index_register == "rs1" and not params.ignore_vector_safety:
            setup.extend(scalar_index_safety(params.rs1, params))

    setup.append(load_test_vtype(params, random_vl_reg))

    # We don't need random_vl_reg anymore
    if random_vl_reg.startswith("x"):
        test_data.int_regs.return_register(int(random_vl_reg[1:]))

    if params.maskval:
        test = [f"{instr_str} v{params.vd}, v{params.vs2}, x{params.rs1}, v0.t"]
    else:
        test = [f"{instr_str} v{params.vd}, v{params.vs2}, x{params.rs1}"]

    # Return non-vd registers, so that we have enough for length-suite sigupd
    test_data.vec_regs.deallocate_operand("vs2")
    test_data.vec_regs.deallocate_operand("vs1")

    if params.vector_suite == "length":
        sig_lmul = params.lmul * (2 if "vd" in widen else 1)
        check = [*write_sigupd_v_len(test_data, params, sig_lmul, widen_vd="vd" in widen)]
    else:
        check = [*write_sigupd_v(test_data, params, widen_vd="vd" in widen)]

    # This can only be released after sigupd
    if params.maskval:
        test_data.vec_regs.return_register(0)

    handle_parameter_exclusions(params.lmul, params.sew, setup, check, test_data, data_start)

    return (setup, test, check)
