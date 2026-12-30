##################################
# vvi_type.py
#
# rwolk@hmc.edu June 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from testgen.asm.helpers import write_sigupd
from testgen.asm.vector_helpers import (
    VectorLoad,
    compute_egs_vlen,
    handle_parameter_exclusions,
    load_test_vtype,
    load_vec_regs,
    load_vxrm,
    prep_mask_v,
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
from testgen.instructions.vector_data import clip_elements

vvi_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"}, imm_bits=5, imm_signed=True, vector_data=VectorTypeConfig()
)
vviu_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"}, imm_bits=5, imm_signed=False, vector_data=VectorTypeConfig()
)
vviu6_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"}, imm_bits=6, imm_signed=False, vector_data=VectorTypeConfig()
)
vwi_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"},
    imm_bits=5,
    imm_signed=False,
    vector_data=VectorTypeConfig(
        overlap_constraints={("vd", "vs2_top")}, widened_regs={"vs2"}, random_element_generator=clip_elements
    ),
)
wvi_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"},
    imm_bits=5,
    imm_signed=False,
    vector_data=VectorTypeConfig(overlap_constraints={("vd_bottom", "vs2")}, widened_regs={"vd"}),
)
vvim_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2", "maskval"},
    imm_bits=5,
    vector_data=VectorTypeConfig(overlap_constraints={("vd", "v0"), ("vs2", "v0")}),
)
vvi_sat_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"}, imm_bits=5, vector_data=VectorTypeConfig()
)
vvip_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"},
    imm_bits=5,
    imm_signed=False,
    vector_data=VectorTypeConfig(
        overlap_constraints={("vd", "vs2")}, vlmax_regs={"vs2"}, observed_at_vlmax={"immval"}, imm_log_random=True
    ),
)
vvip_down_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"},
    imm_bits=5,
    imm_signed=False,
    vector_data=VectorTypeConfig(vlmax_regs={"vs2"}, observed_at_vlmax={"immval"}, imm_log_random=True),
)
vvi_egs4_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"},
    imm_bits=5,
    imm_signed=False,
    vector_data=VectorTypeConfig(egs=4, maskable=False),
)
vvi_sm_egs8_config = InstructionTypeConfig(
    required_params={"vd", "immval", "vs2"},
    imm_bits=5,
    imm_signed=False,
    vector_data=VectorTypeConfig(overlap_constraints={("vd", "vs2")}, egs=8, maskable=False),
)


@add_instruction_formatter("VVI", vvi_config)
def format_vvi(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvi_like_type(instr_str, test_data, params, "VVI")


@add_instruction_formatter("VVIU", vviu_config)
def format_vviu(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvi_like_type(instr_str, test_data, params, "VVIU")


@add_instruction_formatter("VVIU6", vviu6_config)
def format_vviu6(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvi_like_type(instr_str, test_data, params, "VVIU6")


@add_instruction_formatter("VWI", vwi_config)
def format_vwi(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvi_like_type(instr_str, test_data, params, "VWI", widen={"vs2"})


@add_instruction_formatter("WVI", wvi_config)
def format_wvi(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvi_like_type(instr_str, test_data, params, "WVI", widen={"vd"})


@add_instruction_formatter("VVIM", vvim_config)
def format_vvim(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    assert params.maskval is not None, "Masks are required for VVIM-Type Instructions"
    setup, test, check = format_vvi_like_type(instr_str, test_data, params, "VVIM")
    test[0] = test[0][:-2]  # Remove the .t from v0
    return setup, test, check


@add_instruction_formatter("VVI_SAT", vvi_sat_config)
def format_vvi_sat(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    setup, test, check = format_vvi_like_type(instr_str, test_data, params, "VVI_SAT")
    setup = ["csrwi vxsat, 0"] + setup
    check = [write_sigupd(None, test_data, "vxsat")] + check
    return setup, test, check


@add_instruction_formatter("VVIP", vvip_config)
def format_vvip(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvi_like_type(instr_str, test_data, params, "VVIP")


@add_instruction_formatter("VVIP_DOWN", vvip_down_config)
def format_vvip_down(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvi_like_type(instr_str, test_data, params, "VVIP_DOWN")


@add_instruction_formatter("VVI_EGS4", vvi_egs4_config)
def format_vvi_egs4(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvi_like_type(instr_str, test_data, params, "VVI_EGS4", egs=4)


@add_instruction_formatter("VVI_SM_EGS8", vvi_sm_egs8_config)
def format_vvi_sm_egs8(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvi_like_type(instr_str, test_data, params, "VVI_SM_EGS8", egs=8)


def format_vvi_like_type(
    instr_str: str,
    test_data: TestData,
    params: InstructionParams,
    type_name: str,
    *,
    widen: set[str] | None = None,
    egs: int = 1,
) -> tuple[list[str], list[str], list[str]]:
    data_start = test_data.data_count
    assert params.immval is not None, f"immval must be provided for {type_name}-type instructions"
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
        VectorLoad(
            reg="vd", widen="vd" in widen, vl=vd_vl, no_fractional_load=True, only_setup_tail=vd_shares_vs2, egs=egs
        ),
        VectorLoad(reg="vs2", widen="vs2" in widen, vl=vs2_vl, egs=egs),
    ]

    load_code, random_vl_reg = load_vec_regs(to_load, params, test_data)
    setup.extend(load_code)
    setup.append(load_test_vtype(params, random_vl_reg))

    # We don't need random_vl_reg anymore
    if random_vl_reg.startswith("x"):
        test_data.int_regs.return_register(int(random_vl_reg[1:]))

    if params.maskval:
        test = [f"{instr_str} v{params.vd}, v{params.vs2}, {params.immval}, v0.t"]
    else:
        test = [f"{instr_str} v{params.vd}, v{params.vs2}, {params.immval}"]

    # Return non-vd registers, so that we have enough for length-suite sigupd
    test_data.vec_regs.deallocate_operand("vs2")
    test_data.vec_regs.deallocate_operand("vs1")

    if params.vector_suite == "length":
        sig_lmul = params.lmul * (2 if "vd" in widen else 1)
        check = [*write_sigupd_v_len(test_data, params, sig_lmul, widen_vd="vd" in widen)]
    else:
        check = [*write_sigupd_v(test_data, params, widen_vd="vd" in widen, egs=egs)]

    # This can only be released after sigupd
    if params.maskval:
        test_data.vec_regs.return_register(0)

    min_vlen = compute_egs_vlen(params.sew, params.lmul, egs)
    handle_parameter_exclusions(params.lmul, params.sew, setup, check, test_data, data_start, min_vlen=min_vlen)

    return (setup, test, check)
