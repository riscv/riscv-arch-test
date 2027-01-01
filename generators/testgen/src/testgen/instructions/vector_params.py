##################################
# instructions/vector_params.py
#
# Random parameter generation for vector instructions.
# rwolk@hmc.edu June 2026
#
# Refactored From vector_testgen_common.py: James Kaden Cassidy kacassidy@hmc.edu 25 Jun 2025
#
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: Apache-2.0
##################################

import math
import random
from copy import copy
from typing import Any, Literal

from testgen.constants import VLEN_MAX
from testgen.data.params import InstructionParams
from testgen.data.random import random_int, random_log_int, random_range
from testgen.data.state import TestData
from testgen.formatters import get_instruction_type_config
from testgen.formatters.registry import InstructionTypeConfig, VectorTypeConfig
from testgen.instructions.vector import VectorInstructionInfo, parse_vector_instruction_info


def get_register_emul(
    register_name: str, lmul: float, sew: int, vector_type_config: VectorTypeConfig, info: VectorInstructionInfo
) -> int | float:
    """
    Helper function to calculate the emul of a specific register, given the register_name, lmul, sew,
    type info and instruction info
    """

    if register_name in vector_type_config.mask_regs or register_name in vector_type_config.scalar_regs:
        return 1

    if info.whole_registers is not None:
        return info.whole_registers

    return max(lmul * info.get_size_multiplier(register_name, sew, vector_type_config), 1)


def get_register_eew(
    register_name: str, sew: int, vector_type_config: VectorTypeConfig, info: VectorInstructionInfo
) -> int:
    """
    Helper function to calculate the EEW of a specific register, given its name, the sew, and the type
    and instruction info
    """

    if register_name in vector_type_config.mask_regs:
        return 1

    return int(sew * info.get_size_multiplier(register_name, sew, vector_type_config))


def randomize_register(
    register_name: str,
    test_data: TestData,
    instr_type_config: InstructionTypeConfig,
    lmul: float,
    sew: int,
    info: VectorInstructionInfo,
    preset: int | None = None,
) -> int:
    """
    Sets a register to a random number (aligned to its emul), or validates a preset vector register.

    Args:
        register_name: Name of the register (vs2, rs1, etc.)
        test_data: TestData object. Gives information like sew, and access to the register files.
        instr_type_config: Type config used to derive emul
        lmul: lmul value used to derive emul
        sew: SEW for the instruction under test
        info: InstructionInfo object used to derive emul

    Optional Args:
        preset: If a preset was passed for this register to generate_random_vector_params, it is validated here.
    """

    assert instr_type_config.vector_data is not None, "Vector Data must be provided for vector instruction types"

    if register_name.startswith("v"):
        segments = info.segments if register_name in instr_type_config.vector_data.segmented_regs else 1

        emul = int(get_register_emul(register_name, lmul, sew, instr_type_config.vector_data, info))

        # If the assignment was already set, validate it
        if preset is not None:
            if preset + emul * segments > test_data.vec_regs.reg_count:
                raise ValueError(
                    f"Preset {register_name}=v{preset} with NF={segments} "
                    f"EMUL_field={emul} overflows past v{test_data.vec_regs.reg_count - 1}"
                )

            if emul > 1 and preset % emul != 0:
                raise ValueError(f"preset {register_name}=v{preset} not aligned to EMUL={emul}")
            return preset

        # We can't take the registers from the register file yet because we want to randomly generate valid overlaps
        return random.choice(test_data.vec_regs.free_registers(emul, segments))

    if preset is not None:
        return preset  # No need to validate r and f registers

    if register_name.startswith("r"):
        return test_data.int_regs.get_register(exclude_regs=[0])
    elif register_name.startswith("f"):
        return test_data.float_regs.get_register()

    raise ValueError(f"Invalid Register Name Given: {register_name}")


def randomize_registers(
    instruction: str,
    preset_params: InstructionParams,
    test_data: TestData,
    instr_type_config: InstructionTypeConfig,
    info: VectorInstructionInfo,
    lmul: float,
) -> InstructionParams:
    """
    Randomize all registers used in an operation, and give the non-vector register random values.

    Args:
        instruction: Name of the instruction
        preset_params: InstructionParams object containing the values that must be in the final params object.
        test_data: TestData object needed for register files
        instr_type_config: InstructionTypeConfig objecting giving information like the required registers
        info: InstructionInfo object that will aid emul calculation when picking a random registers
        lmul: lmul value for the test. Passed to ensure proper alignment of all registers
    """
    assert preset_params.sew is not None, "SEW must be set for vector register randomization"

    new_params = copy(preset_params)
    assert instr_type_config.vector_data is not None, "Vector Data must be provided for vector instructions"
    generator = instr_type_config.vector_data.random_element_generator

    if instr_type_config.required_params is None:
        return new_params

    registers = {"vs1", "vs2", "vs3", "vd", "rs1", "rs2", "rd", "fs1", "fd"}
    registers &= instr_type_config.required_params

    if "vs3" in registers:
        new_params.vs3 = randomize_register(
            "vs3", test_data, instr_type_config, lmul, preset_params.sew, info, new_params.vs3
        )
    if "vs2" in registers:
        new_params.vs2 = randomize_register(
            "vs2", test_data, instr_type_config, lmul, preset_params.sew, info, new_params.vs2
        )
    if "vs1" in registers:
        new_params.vs1 = randomize_register(
            "vs1", test_data, instr_type_config, lmul, preset_params.sew, info, new_params.vs1
        )
    if "vd" in registers:
        new_params.vd = randomize_register(
            "vd", test_data, instr_type_config, lmul, preset_params.sew, info, new_params.vd
        )

    if "rs2" in registers:
        new_params.rs2 = randomize_register(
            "rs2", test_data, instr_type_config, lmul, preset_params.sew, info, new_params.rs2
        )
        if new_params.rs2val is None:
            if "strided" in instr_type_config.instruction_class:
                assert info.load_store_eew is not None
                if "store" in instr_type_config.instruction_class:
                    new_params.rs2val = (
                        random_range(-2, 2 + 1, nonzero=True) * int(info.load_store_eew / 8) * info.segments
                    )
                else:
                    # Less strict requirements for loads as they do not write memory so ordering does not matter
                    new_params.rs2val = random_range(-2, 2 + 1) * int(info.load_store_eew / 8)
            else:
                new_params.rs2val = random_int(test_data.config.xlen or 32)
    if "rs1" in registers:
        new_params.rs1 = randomize_register(
            "rs1", test_data, instr_type_config, lmul, preset_params.sew, info, new_params.rs1
        )
        if new_params.rs1val_pointer is None and (
            "load" in instr_type_config.instruction_class or "store" in instr_type_config.instruction_class
        ):
            random_ptr = "vector_ls_random_base"
            new_params.rs1val_pointer = random_ptr

            if random_ptr not in test_data.vector_labels:
                test_data.register_vector_data(
                    "vector_ls_random_base",
                    preset_params.sew,
                    random_elements=VLEN_MAX // preset_params.sew,
                )
        elif new_params.rs1val is None:
            xlen = test_data.config.xlen or 32
            elements = generator(1, preset_params.sew, "rs1", instruction, new_params, test_data) if generator else None
            new_params.rs1val = elements[0] if elements else random_int(xlen)
    if "rd" in registers:
        new_params.rd = randomize_register(
            "rd", test_data, instr_type_config, lmul, preset_params.sew, info, new_params.rd
        )

    if "fs1" in registers:
        new_params.fs1 = randomize_register(
            "fs1", test_data, instr_type_config, lmul, preset_params.sew, info, new_params.fs1
        )
        if new_params.fs1val is None:
            elements = generator(1, preset_params.sew, "fs1", instruction, new_params, test_data) if generator else None
            new_params.fs1val = elements[0] if elements else random_int(preset_params.sew, signed=False)
    if "fd" in registers:
        new_params.fd = randomize_register(
            "fd", test_data, instr_type_config, lmul, preset_params.sew, info, new_params.fd
        )

    return new_params


def get_overlap_constraints(
    info: VectorInstructionInfo, instr_type_config: InstructionTypeConfig, masked: bool, sew: int
) -> set[tuple[str, str]]:
    """
    This helper function extracts the overlap constraints from InstructionInfo and an InstructionTypeConfig pair, given
    whether or not the operation is masked and what the SEW is.
    """
    no_overlap: set[tuple[str, str]] = set()

    # Normal constrains
    assert instr_type_config.vector_data is not None, "vector_data must be provided for vector instruction types"
    no_overlap |= instr_type_config.vector_data.overlap_constraints

    # Specific Masked Constraints
    if masked:
        # Either use the overrides, or assume that there is no overlap with v0 in the masked case
        if instr_type_config.vector_data.masked_constraints is not None:
            no_overlap |= instr_type_config.vector_data.masked_constraints
        elif instr_type_config.required_params is not None:
            # Unless otherwise specified, do not overlap v0
            for reg in instr_type_config.required_params:
                if reg.startswith("v"):
                    no_overlap.add(("v0", reg))

    if info.index_eew is not None and info.index_eew != sew and instr_type_config.required_params:
        # vs2 is the index register
        # Any source overlap with this index register is illegal
        for source_reg in ["vs1", "vs3"]:
            if source_reg in instr_type_config.required_params:
                no_overlap.add(("vs2", source_reg))

        if ("vd", "vs2") not in no_overlap and ("vs2", "vd") not in no_overlap:
            # If we don't already have an overlap, apply the following rules (b and c)
            # V-spec §5.2 register-overlap rules between dest and source register groups:
            #   (a) EEW_dest == EEW_src                -> any overlap legal
            #   (b) EEW_dest <  EEW_src                -> overlap only at LOWEST part of source group
            #   (c) EEW_dest >  EEW_src, EMUL_src >= 1 -> overlap only at HIGHEST part of dest group
            if info.index_eew > sew:
                no_overlap.add(("vd", "vs2_top"))
            else:
                no_overlap.add(("vd_bottom", "vs2"))

    return no_overlap


def get_occupied_v_registers(
    register: str,
    info: VectorInstructionInfo,
    lmul: float,
    sew: int,
    params_dict: dict[str, Any],
    single_register: bool,
    vector_type_config: VectorTypeConfig,
) -> list[int]:
    """
    Given a register of the form v0, vd, vd_suffix, vsX, or vsX_suffix, determine the registers that it cannot overlap with.

    Args:
        register: A register of the form v0, vd, vd_suffix, vsX, or vsX_suffix
        info: InstructionInfo object for the instruction with overlap constraints
        lmul: LMUL of the instruction. With the InstructionInfo object, we determine the emul for the specific register
        sew: SEW of the instruction. Aids EMUL calculation
        params_dict: InstructionParams object as a dict. Used to easily find the assigned register number.
        single_register: Boolean determining if the instruction takes up only one register.
        vector_type_config: Configuration for this vector type
    """
    if register == "v0":
        return [0]

    top_no_overlap = register.endswith("_top")
    if top_no_overlap:  # if specifying no overlap with the top of a register
        register = register.removesuffix("_top")

    bottom_no_overlap = register.endswith("_bottom")
    if bottom_no_overlap:  # If specifying no overlap with the bottom of a register
        register = register.removesuffix("_bottom")

    start_no_overlap = register.endswith("_start")
    if start_no_overlap:
        # if specifying no overlap with the initial register of a group (single register v)
        register = register.removesuffix("_start")

    not_one_no_overlap = register.endswith("_not_one")
    if not_one_no_overlap:  # Specify no overlap with all but the first register
        register = register.removesuffix("_not_one")

    # We can check that the register that can't overlap is even assigned now that the suffixes have been removed
    if params_dict[register] is None:
        return []

    smallest_emul = lmul
    if info.vext_multiplier is not None:
        smallest_emul = min(smallest_emul, lmul * info.vext_multiplier)
    if info.load_store_eew is not None:
        smallest_emul = min(smallest_emul, lmul * info.load_store_eew / sew)
    if info.index_eew is not None:
        smallest_emul = min(smallest_emul, lmul * info.index_eew / sew)
    smallest_emul = int(smallest_emul)

    # segment instructions take up consecutive registers even when lmul < 1
    segments = info.segments if register in vector_type_config.segmented_regs else 1
    emul = math.ceil(info.get_size_multiplier(register, sew, vector_type_config) * lmul) * segments
    if info.whole_registers:
        emul = info.whole_registers

    if start_no_overlap or single_register or emul < 1:
        start_no_register_overlap = 0
        end_register_no_overlap = 1
    elif not_one_no_overlap:
        start_no_register_overlap = 1
        end_register_no_overlap = emul
    else:
        start_no_register_overlap = smallest_emul if top_no_overlap and smallest_emul >= 1 else 0
        # need to include nfields (there is no bottom or top overlap allowed)
        end_register_no_overlap = emul - smallest_emul if bottom_no_overlap and smallest_emul >= 1 else emul

    occupied = []
    for i in range(start_no_register_overlap, end_register_no_overlap):
        occupied.append(params_dict[register] + i)

    return occupied


def has_invalid_overlap(
    params: InstructionParams,
    info: VectorInstructionInfo,
    no_overlap: set[tuple[str, str]],
    lmul: float,
    sew: int,
    vector_type_config: VectorTypeConfig,
) -> bool:
    """
    Determine if a given InstructionParams object has an invalid overlap, according to a no_overlap set.

    Args:
        params: The InstructionParams object to be tested for overlap
        info: InstructionInfo object used to aid EMUL calculations for registers
        no_overlap: Set of pairs of registers that cannot overlap
        lmul: LMUL of the test
        sew: SEW of the test
        scalar_vector_regs: Set of registers to be interpreted as single element scalar vector registers
        mask_vector_regs: Set of registers to be interpreted as one register wide vector mask registers
        vector_type_config: Configuration for this vector type
    """

    register_overlap = False
    params_dict = vars(params)
    for no_overlap_set in no_overlap:
        register_type = no_overlap_set[0][0]  # grab either "v" "r" or "f" to get the register type
        registers_occupied = []

        for register in no_overlap_set:
            if not register_type == register[0]:
                # Ensure all registers are of the same type
                raise TypeError(f"Register type mismatch from {register_type}: '{register}'")
            elif register_type in ["r", "f"]:
                registers_occupied.append(params_dict[register])  # add register value to list to check for overlap
            elif register_type == "v":
                single_register = register in vector_type_config.scalar_regs or register in vector_type_config.mask_regs
                registers_occupied.extend(
                    get_occupied_v_registers(
                        register, info, lmul, sew, params_dict, single_register, vector_type_config
                    )
                )

        if len(registers_occupied) != len(set(registers_occupied)):  # checks for duplicates
            register_overlap = True

    return register_overlap


def get_vector_data(instr_type: str) -> VectorTypeConfig:
    """Return the vector settings of an instruction type."""
    vector_data = get_instruction_type_config(instr_type).vector_data
    assert vector_data is not None, f"Vector Data must be provided for vector instruction type {instr_type}"
    return vector_data


def vlmax_label_length(
    instr_type: str, register: str, lmul: float, sew: int, suite: Literal["length", "base"] = "base"
) -> int | None:
    """Return the elements a data label for register must hold if the test loads it at VLMAX, else None."""
    at_vlmax = suite == "length" or register in get_vector_data(instr_type).vlmax_regs
    return math.ceil(VLEN_MAX * lmul / sew) if at_vlmax else None


def observable_suite_vl(
    instr_type: str, operand: str, base_vl: int | None
) -> tuple[Literal["length", "base"], int | Literal["vlmax"] | None]:
    """Return the suite and vl for tests that vary operand: base_vl, or VLMAX if the operand is only observed there."""
    if operand in get_vector_data(instr_type).observed_at_vlmax:
        return "length", "vlmax"
    return "base", base_vl


def generate_random_vector_params(
    test_data: TestData,
    instruction: str,
    instr_type: str,
    lmul: float,
    sew: int,
    *,
    additional_no_overlap: set[tuple[str, str]] | None = None,
    masked: bool = False,
    suite: Literal["length", "base"] = "base",
    **fixed_params: Any,  # noqa: ANN401
) -> InstructionParams:
    """
    Randomize an InstructionParams object, respecting the instruction type's overlap constraints and
    register alignment constraints.

    Args:
        test_data: TestData object containing register files and global sew
        instruction: Instruction under test, required as some EEW and EMUL information is stored in the
            name of instruction (e.g. index EEWs like in vloxei32)
        instr_type: Instruction type string that gives overlap requirements, and required registers
        lmul: The lmul that the test will be run at. Required for proper alignment
        sew: The SEW that the tst will be run at

    Optional Args:
        additional_no_overlap: Set of pairs of registers that cannot overlap. Used in case where the tests
            need to be stricter than the spec, like when multiple edge values are needed at the same time.
        masked: Boolean that tells the generate whether or not to generate a mask value and to use mask constraints.
        suite: Sets whether the test is base suite or length suite. Base by default.
        fixed_params: kwargs argument that sets any default value for the resulting InstructionParams object
    """

    test_count = test_data.test_count

    if suite == "base" and instruction.startswith("vslideup."):
        # vslideup writes only elements at or above its offset, so a vl=1 test moves data only at offset 0
        fixed_params = {"rs1val": 0, "immval": 0, **fixed_params}

    preset_params = InstructionParams(**fixed_params)
    preset_params.sew = sew
    preset_params.vector_suite = suite

    instr_type_config = get_instruction_type_config(instr_type)
    assert instr_type_config.vector_data is not None, (
        f"Vector Data must be provided for vector instruction type {instr_type}"
    )
    # Any gather index or slide offset is legal, so one the caller fixes (an edge value) stays exact. Load and store
    # indexes (vs2) keep their safety, which keeps the addresses in range.
    preset_index = {"vs1": preset_params.vs1_val_pointer, "rs1": preset_params.rs1val}
    if preset_index.get(instr_type_config.vector_data.index_register or "") is not None:
        preset_params.ignore_vector_safety = True
    if masked and not instr_type_config.vector_data.maskable:
        raise ValueError(f"vector instruction type {instr_type} is not maskable")
    info = parse_vector_instruction_info(instruction, instr_type)

    no_overlap = get_overlap_constraints(info, instr_type_config, masked, sew)
    if additional_no_overlap is not None:
        no_overlap |= additional_no_overlap

    preset_params.lmul = lmul
    # These are effective lmuls for the operation, but we still must respect the callers choice of lmul
    if instr_type in ["VLR", "VSR"]:
        # whole register load stores ignore lmul and instead use nfields as emul
        lmul = max(1, info.segments)
    elif instr_type == "VMVR":
        lmul = int(instruction[3])

    ####################################################################################
    # check and resolve and register overlap
    ####################################################################################

    invalid_overlap = True
    randomization_count = 0
    params = InstructionParams()
    preset_params_dict = vars(preset_params)
    params_dict = vars(params)

    while invalid_overlap:
        params = randomize_registers(instruction, preset_params, test_data, instr_type_config, info, lmul)
        params_dict = vars(params)

        invalid_overlap = has_invalid_overlap(params, info, no_overlap, lmul, sew, instr_type_config.vector_data)

        if invalid_overlap:
            # Return the registers that we use
            registers = {"vs1", "vs2", "vs3", "vd", "rs1", "rs2", "rd", "fs1", "fd"}
            if instr_type_config.required_params is not None:
                registers &= instr_type_config.required_params

            for register in sorted(registers):
                if params_dict[register] != preset_params_dict[register]:
                    if register.startswith("v"):
                        pass  # We haven't taken these from the register file yet
                    elif register.startswith("r"):
                        test_data.int_regs.return_register(params_dict[register])
                    elif register.startswith("f"):
                        test_data.float_regs.return_register(params_dict[register])

        max_randomization_count = 1000
        if randomization_count >= max_randomization_count:
            raise ValueError(
                f'No Overlap constraint "{no_overlap}" cannot be met for instruction "{instruction}" with sew "{sew}" and lmul "{lmul}" after {max_randomization_count} attempts'
            )
        randomization_count = randomization_count + 1

    # "When source and destination registers overlap and have different EEW, the instruction is mask- and tail-agnostic,
    #  regardless of the setting of the vta and vma bits in vtype."
    if instr_type_config.required_params is not None and "vd" in instr_type_config.required_params:
        vd_eew = get_register_eew("vd", sew, instr_type_config.vector_data, info)
        source_dest_different_eew = {
            ("vd", reg)
            for reg in ["vs1", "vs2"]
            if vd_eew != get_register_eew(reg, sew, instr_type_config.vector_data, info)
        }
        params.vd_different_eew_overlap = has_invalid_overlap(
            params, info, source_dest_different_eew, lmul, sew, instr_type_config.vector_data
        )

    # Immediate handling, before the data, which can depend on the immediate
    if instr_type_config.required_params and params.immval is None and "immval" in instr_type_config.required_params:
        if instr_type_config.imm_range is not None:
            min_val, max_val = instr_type_config.imm_range
            params.immval = random_range(min_val, max_val, nonzero=instr_type_config.imm_nonzero)
        elif instr_type_config.imm_bits is not None:
            imm_bits = instr_type_config.imm_bits
            if not isinstance(imm_bits, int):
                raise NotImplementedError("Vector random parameter generation only supports integer values of imm_bits")
            if instr_type_config.vector_data.imm_log_random:
                params.immval = random_log_int(imm_bits)
            else:
                params.immval = random_int(
                    imm_bits, signed=instr_type_config.imm_signed, nonzero=instr_type_config.imm_nonzero
                )
        else:
            raise ValueError(
                f"Instruction type '{instr_type}' requires immval but has no imm_bits or imm_range configured"
            )

    ####################################################################################
    # Randomize the instruction data & take vector registers from the register file
    ####################################################################################
    registers = {"vs1", "vs2", "vs3", "vd", "rs1", "rs2", "rd", "fs1", "fd"}
    if instr_type_config.required_params is not None:
        registers &= instr_type_config.required_params

    for register in sorted(registers):
        if params_dict[register] != preset_params_dict[register] and register.startswith("v"):
            segments = info.segments if register in instr_type_config.vector_data.segmented_regs else 1
            width = math.ceil(get_register_emul(register, lmul, sew, instr_type_config.vector_data, info)) * segments
            test_data.vec_regs.allocate_operand(register, params_dict[register], width, suppress_overlap=True)

        if not register.startswith("v"):
            continue

        # A source loaded at VLMAX reads a whole register group in every suite, so its label holds one, as in the
        # length suite.  Other base-suite labels hold the elements below vl (at least one element group).
        vlmax_count = vlmax_label_length(instr_type, register, lmul, sew)
        preset_label = params_dict[f"{register}_val_pointer"]

        if preset_label is not None:
            preset_elements, preset_eew = test_data.vector_labels[preset_label]
            if vlmax_count is not None and len(preset_elements) * preset_eew < vlmax_count * sew:
                raise ValueError(
                    f"{instruction} loads {register} at VLMAX, so label {preset_label} must hold "
                    f"{vlmax_count} {sew}-bit elements"
                )
            continue

        eew = int(sew * info.get_size_multiplier(register, sew, instr_type_config.vector_data))
        label = f"{register}_random_{suite}_{test_count:03d}"
        setattr(params, f"{register}_val_pointer", label)  # params.register_val_pointer = label

        egs = instr_type_config.vector_data.egs
        if suite != "base" or vlmax_count is not None:
            element_count = math.ceil(VLEN_MAX * lmul / sew)
        else:
            element_count = max(params.vl, egs) if isinstance(params.vl, int) else egs
        generator = instr_type_config.vector_data.random_element_generator
        elements = generator(element_count, eew, register, instruction, params, test_data) if generator else None
        if elements is not None:
            test_data.register_vector_data(label, eew, elements=elements)
        else:
            test_data.register_vector_data(label, eew, random_elements=element_count)

    # All vector floating point instructions use the dyn rounding mode
    if "vector_fp" in instr_type_config.instruction_class and params.csr_frm_val is None:
        params.csr_frm_val = random_range(0, 4)

    if (
        instr_type_config.required_params is not None
        and "maskval" in instr_type_config.required_params
        and params.maskval is None
    ):
        # Generate a whole mask worth of data
        element_count = math.ceil(VLEN_MAX / sew)
        params.maskval = f"maskval_random_{suite}_{test_count:03d}"
        test_data.register_vector_data(
            f"maskval_random_{suite}_{test_count:03d}",
            sew,
            random_elements=element_count,
        )

    params.temp_reg = test_data.int_regs.get_register(exclude_regs=[0])
    params.sew = sew
    if params.vl is None:
        params.vl = instr_type_config.vector_data.egs

    return params
