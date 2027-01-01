##################################
# vvv_type.py
#
# rwolk@hmc.edu June 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from testgen.asm.helpers import write_sigupd
from testgen.asm.vector_helpers import (
    VectorLoad,
    compute_egs_vlen,
    handle_parameter_exclusions,
    index_register_safety,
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
from testgen.instructions.vector_data import clip_elements, compress_mask_elements, divide_elements

vvv_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"}, vector_data=VectorTypeConfig(random_element_generator=divide_elements)
)
wvv_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd_bottom", "vs1"), ("vd_bottom", "vs2")}, widened_regs={"vd"}),
)
vwv_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"},
    vector_data=VectorTypeConfig(
        overlap_constraints={("vd", "vs2_top"), ("vs1", "vs2")},
        widened_regs={"vs2"},
        random_element_generator=clip_elements,
    ),
)
wwv_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"},
    vector_data=VectorTypeConfig(
        overlap_constraints={("vd_bottom", "vs1"), ("vs1", "vs2")},
        widened_regs={"vd", "vs2"},
    ),
)
vvvm_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2", "maskval"},
    vector_data=VectorTypeConfig(
        overlap_constraints={("vd", "v0"), ("vs1", "v0"), ("vs2", "v0")},
    ),
)
vvv_acc_config = InstructionTypeConfig(required_params={"vd", "vs1", "vs2"}, vector_data=VectorTypeConfig())
wvv_acc_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd", "vs2"), ("vd", "vs1")}, widened_regs={"vd"}),
)
vvv_sat_config = InstructionTypeConfig(required_params={"vd", "vs1", "vs2"}, vector_data=VectorTypeConfig())
vvvp_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"},
    vector_data=VectorTypeConfig(
        overlap_constraints={("vd", "vs1"), ("vd", "vs2")}, index_register="vs1", vlmax_regs={"vs2"}
    ),
)
vcompress_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"},
    vector_data=VectorTypeConfig(
        overlap_constraints={("vd", "vs1"), ("vd", "vs2"), ("vs1", "vs2")},
        maskable=False,
        random_element_generator=compress_mask_elements,
        observed_at_vlmax={"vs1"},
        require_zero_vstart=True,
    ),
)
vvv_egs4_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"},
    vector_data=VectorTypeConfig(
        egs=4,
        maskable=False,
    ),
)
vvv_sha_egs4_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd", "vs1"), ("vd", "vs2")}, egs=4, maskable=False),
)
vvv_sm_egs8_config = InstructionTypeConfig(
    required_params={"vd", "vs1", "vs2"},
    vector_data=VectorTypeConfig(overlap_constraints={("vd", "vs2")}, egs=8, maskable=False),
)


@add_instruction_formatter("VVV", vvv_config)
def format_vvv(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvv_like_type(instr_str, test_data, params, "VVV")


@add_instruction_formatter("WWV", wwv_config)
def format_wwv(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvv_like_type(instr_str, test_data, params, "WWV", widen={"vd", "vs2"})


@add_instruction_formatter("WVV", wvv_config)
def format_wvv(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvv_like_type(instr_str, test_data, params, "WVV", widen={"vd"})


@add_instruction_formatter("VWV", vwv_config)
def format_vwv(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvv_like_type(instr_str, test_data, params, "VWV", widen={"vs2"})


@add_instruction_formatter("VVVM", vvvm_config)
def format_vvvm(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    assert params.maskval is not None, "Masks are required for VVVM-Type Instructions"
    setup, test, check = format_vvv_like_type(instr_str, test_data, params, "VVVM")
    # Overwrite the test, as otherwise it generates with v0.t
    test = [f"{instr_str} v{params.vd}, v{params.vs2}, v{params.vs1}, v0"]
    return setup, test, check


@add_instruction_formatter("VVV_ACC", vvv_acc_config)
def format_vvv_acc(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    setup, test, check = format_vvv_like_type(instr_str, test_data, params, "VVV_ACC")
    # Overwrite the test, as otherwise it generates in the wrong order
    if params.maskval:
        test = [f"{instr_str} v{params.vd}, v{params.vs1}, v{params.vs2}, v0.t"]
    else:
        test = [f"{instr_str} v{params.vd}, v{params.vs1}, v{params.vs2}"]
    return setup, test, check


@add_instruction_formatter("WVV_ACC", wvv_acc_config)
def format_wvv_acc(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    setup, test, check = format_vvv_like_type(instr_str, test_data, params, "WVV_ACC", widen={"vd"})
    # Overwrite the test, as otherwise it generates in the wrong order
    if params.maskval:
        test = [f"{instr_str} v{params.vd}, v{params.vs1}, v{params.vs2}, v0.t"]
    else:
        test = [f"{instr_str} v{params.vd}, v{params.vs1}, v{params.vs2}"]
    return setup, test, check


@add_instruction_formatter("WVV_ACC_STD", wvv_acc_config)
def format_wvv_acc_std(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    # Widening accumulate in the standard vd, vs2, vs1 order; WVV_ACC prints vd, vs1, vs2 for vwmacc.
    return format_vvv_like_type(instr_str, test_data, params, "WVV_ACC_STD", widen={"vd"})


@add_instruction_formatter("VVV_SAT", vvv_sat_config)
def format_vvv_sat(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    setup, test, check = format_vvv_like_type(instr_str, test_data, params, "VVV_SAT")
    setup = ["csrwi vxsat, 0"] + setup

    check = [write_sigupd(None, test_data, "vxsat")] + check

    return setup, test, check


@add_instruction_formatter("VVVP", vvvp_config)
def format_vvvp(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvv_like_type(instr_str, test_data, params, "VVVP")


@add_instruction_formatter("VCOMPRESS", vcompress_config)
def format_vcompress(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    assert params.maskval is None, "vcompress cannot be masked"
    return format_vvv_like_type(instr_str, test_data, params, "VCOMPRESS")


@add_instruction_formatter("VVV_EGS4", vvv_egs4_config)
def format_vvv_egs4(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvv_like_type(instr_str, test_data, params, "VVV_EGS4", egs=4)


@add_instruction_formatter("VVV_SHA_EGS4", vvv_sha_egs4_config)
def format_vvv_sha_egs4(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvv_like_type(instr_str, test_data, params, "VVV_SHA_EGS4", egs=4)


@add_instruction_formatter("VVV_SM_EGS8", vvv_sm_egs8_config)
def format_vvv_sm_egs8(
    instr_str: str, test_data: TestData, params: InstructionParams
) -> tuple[list[str], list[str], list[str]]:
    return format_vvv_like_type(instr_str, test_data, params, "VVV_SM_EGS8", egs=8)


def format_vvv_like_type(
    instr_str: str,
    test_data: TestData,
    params: InstructionParams,
    type_name: str,
    *,
    widen: set[str] | None = None,
    egs: int = 1,
) -> tuple[list[str], list[str], list[str]]:
    data_start = test_data.data_count
    assert params.vs1 is not None and params.vs1_val_pointer is not None, (
        f"vs1 and vs1_val_pointer must be provided for {type_name}-type instructions"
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
    assert not isinstance(params.vl, int) or params.vl % egs == 0, (
        f"params.vl must be a multiple of {egs} for EGS={egs} instruction, got: {params.vl}"
    )
    assert test_data.test_chunk is not None, f"format_{type_name.lower()}_type must be used with an active TestChunk"

    if widen is None:
        widen = set()

    test_data.test_chunk.vector_labels.extend(
        [
            (params.vs1_val_pointer, *test_data.vector_labels[params.vs1_val_pointer]),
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

    to_load = [
        VectorLoad(reg="vd", widen="vd" in widen, vl=vd_vl, no_fractional_load=True, egs=egs),
        VectorLoad(reg="vs2", widen="vs2" in widen, vl=vs2_vl, egs=egs),
    ]

    # A vs1 that shares a register with a vs2 loaded at VLMAX takes vs2's data; loading vs1 would overwrite it
    if not (params.vs1 == params.vs2 and vs2_at_vlmax):
        to_load.append(VectorLoad(reg="vs1", widen="vs1" in widen, egs=egs))

    load_code, random_vl_reg = load_vec_regs(to_load, params, test_data)
    setup.extend(load_code)

    if vector_data.index_register == "vs1" and not params.ignore_vector_safety:
        setup.extend(
            index_register_safety(params.vs1, params.sew, 1, random_vl_reg, test_data, params, align_indices=False)
        )
    setup.append(load_test_vtype(params, random_vl_reg))

    # We don't need random_vl_reg anymore
    if random_vl_reg.startswith("x"):
        test_data.int_regs.return_register(int(random_vl_reg[1:]))

    if params.maskval:
        test = [f"{instr_str} v{params.vd}, v{params.vs2}, v{params.vs1}, v0.t"]
    else:
        test = [f"{instr_str} v{params.vd}, v{params.vs2}, v{params.vs1}"]

    # Return non-vd registers, so that we have enough for length-suite sigupd
    test_data.vec_regs.deallocate_operand("vs2")
    test_data.vec_regs.deallocate_operand("vs1")

    if params.vector_suite == "length":
        vcompress = type_name == "VCOMPRESS"
        sig_lmul = params.lmul * (2 if "vd" in widen else 1)
        check = [*write_sigupd_v_len(test_data, params, sig_lmul, widen_vd="vd" in widen, vcompress=vcompress)]
    else:
        check = [*write_sigupd_v(test_data, params, widen_vd="vd" in widen, egs=egs)]

    # This can only be released after sigupd
    if params.maskval:
        test_data.vec_regs.return_register(0)

    min_vlen = compute_egs_vlen(params.sew, params.lmul, egs)
    handle_parameter_exclusions(params.lmul, params.sew, setup, check, test_data, data_start, min_vlen=min_vlen)

    return (setup, test, check)
