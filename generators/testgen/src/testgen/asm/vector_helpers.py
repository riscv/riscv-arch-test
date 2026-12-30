##################################
# asm/vector_helpers.py
#
# Assembly generation helpers for vector tests
# rwolk@hmc.edu 17 July 2026
# SPDX-License-Identifier: Apache-2.0
##################################

import math
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass, replace
from typing import Literal

from testgen.asm.helpers import write_sigupd
from testgen.constants import INDENT, VLEN_MAX
from testgen.data.params import InstructionParams, PresetMask
from testgen.data.random import random_int, random_range
from testgen.data.state import TestData


def get_lmul_flag(lmul: float) -> str:
    """
    Simple Helper to Make an LMUL flag for a vset(i)vl(i) instruction.
    """
    if lmul < 1:
        return f"f{int(1 / lmul)}"
    else:
        return str(int(lmul))


def vector_sigupd_bytes(max_bytes: int, test_data: TestData, vdsew: int) -> int:
    sig_stride = max(test_data.xlen, test_data.flen, vdsew) // 8
    offset_bytes = (max_bytes + 4 + 7) & ~7
    return max(1, (offset_bytes + sig_stride - 1) // sig_stride)


def write_sigupd_v(
    test_data: TestData,
    params: InstructionParams,
    *,
    mask_producing: bool = False,
    widen_vd: bool = False,
    sew_override: int | None = None,
    check_reg: int | None = None,
) -> list[str]:
    """
    Write a base suite SIGUPD macro, correctly handling the use of a different check instruction for mask producing
    instructions, handles the widening of vd in base suite, and handles preset sews.
    """
    assert params.sew is not None
    assert test_data.test_chunk is not None, "No active test chunk — call begin_test_chunk() first"

    if check_reg is None:
        assert params.vd is not None, "Either check_reg or params.vd must be provided for vector sigupd"
        check_reg = params.vd

    sig_reg = test_data.int_regs.sig_reg
    link_reg = test_data.int_regs.link_reg
    temp_reg = test_data.int_regs.temp_reg
    label = test_data.current_testcase_label
    vdsew = params.sew * (2 if widen_vd else 1) if sew_override is None else sew_override
    # Check every element below vl, which covers a whole element group for the element-group instructions
    check_count = max(1, params.vl) if isinstance(params.vl, int) else 1

    # Count the number of bytes the sigupd macro will consume. This is going to be the size of the element
    # group that we are checking in the first index, plus 4 bytes for padding, and then rounded to the nearest
    # multiple of 8 (+7 & ~8) achieves this. This computation is mirrored in RVTEST_SIGUPD_V_ADVANCE
    max_bytes = vdsew * check_count // 8
    test_data.test_chunk.sigupd_count += vector_sigupd_bytes(max_bytes, test_data, vdsew)

    if check_count == 1:
        lines = [
            f"# set SEW={vdsew}, LMUL=1, VL=1 before signature check",
            f"vsetivli x0, 1, e{vdsew}, m1, tu, mu",
        ]
        vtmp, mtmp = test_data.vec_regs.get_registers(2, lmul=1, exclude_regs=[0])
    else:
        sig_lmul = int(max(params.lmul or 1, 1))
        lines = [
            f"# set SEW={vdsew}, LMUL={sig_lmul}, VL={check_count} before signature check",
            f"vsetivli x0, {check_count}, e{vdsew}, m{sig_lmul}, tu, mu",
        ]
        vtmp = test_data.vec_regs.get_register(lmul=sig_lmul, exclude_regs=[0])
        mtmp = test_data.vec_regs.get_register(lmul=1, exclude_regs=[0])

    if mask_producing:
        lines.extend(
            [
                f"# Check if v{params.vd} contains the expected result. x{sig_reg} is the signature ptr, x{link_reg} is the link ptr, x{temp_reg} is a temp reg.",
                f"# v{mtmp} is a temporary register holding the mask of the comparison result and v{vtmp} will hold the signature result, and {vdsew} is the SEW",
                f"RVTEST_SIGUPD_V(vmxor.mm, x{sig_reg}, x{link_reg}, x{temp_reg}, v{vtmp}, v{mtmp}, {vdsew}, v{check_reg}, {label}, {label}_str)",
            ]
        )
    else:
        lines.extend(
            [
                f"# Check if v{params.vd} contains the expected result. x{sig_reg} is the signature ptr, x{link_reg} is the link ptr, x{temp_reg} is a temp reg.",
                f"# v{mtmp} is a temporary register holding the mask of the comparison result and v{vtmp} will hold the signature result, and {vdsew} is the SEW",
                f"RVTEST_SIGUPD_V(vmsne.vv, x{sig_reg}, x{link_reg}, x{temp_reg}, v{vtmp}, v{mtmp}, {vdsew}, v{check_reg}, {label}, {label}_str)",
            ]
        )

    test_data.vec_regs.return_registers([vtmp, mtmp])
    return lines


def write_sigupd_v_len(
    test_data: TestData,
    params: InstructionParams,
    lmul: float,
    *,
    widen_vd: bool = False,
    vcompress: bool = False,
    mask_producing: bool = False,
    scalar_dest: bool = False,
    mask_reg: int = 0,
    segments: int = 1,
    sew_override: int | None = None,
    check_reg: int | None = None,
) -> list[str]:
    """
    Write a length-suite vector SIGUPD macro.

    Args:
        test_data: TestData for the instruction under test
        params: Parameters for the instruction under test (used to extract SEW)
        lmul: The lmul that this sigupd should check. Note that this can be different from the test lmul

    Optional Args:
        widen_vd: When active, SIGUPD will run with 2*SEW as the element width
        vcompress: Active when the instruction under test is vcompress because vcompress needs special handling
        mask_producing: Active when the instruction under test has a mask as an optional argument
        scalar_dest: Active when vd only contains one element and needs different handling.
        mask_reg: Set to the value where the mask register lies (0 by default). Used when the mask is overwritten
            by the instruction under test.
        segments: The number of segments used in the instruction. When there are multiple, the sigupd
            macro may have to be emitted multiple times.
        sew_override: Set to a non-null value to override params.sew (used for instructions like vle16.v)
        check_reg: Register that SIGUPD checks against. Defaults to params.vd
    """
    assert params.sew is not None
    assert test_data.test_chunk is not None, "No active test chunk — call begin_test_chunk() first"

    if check_reg is None:
        assert params.vd is not None, "Either check_reg or params.vd must be set for vector sigupd"
        check_reg = params.vd

    vdsew = params.sew * (2 if widen_vd else 1) if sew_override is None else sew_override

    # Count the number of bytes the sigupd macro will consume. This is going to be the size of the largest supported
    # VLEN * EMUL, plus 4 bytes for padding, and then rounded to the nearest multiple of 8 (+7 & ~8 achieves this).
    # This computation is mirrored in RVTEST_SIGUPD_V_ADVANCE
    emul_for_bytes = int(max(1, lmul)) if not mask_producing else 8
    max_bytes = VLEN_MAX * emul_for_bytes // 8
    sig_sew = vdsew if not mask_producing else 8
    test_data.test_chunk.sigupd_count += vector_sigupd_bytes(max_bytes, test_data, sig_sew) * segments

    sig_reg = test_data.int_regs.sig_reg
    link_reg = test_data.int_regs.link_reg
    temp_reg = test_data.int_regs.temp_reg

    temp_reg2, temp_reg3 = test_data.int_regs.get_registers(2, exclude_regs=[0])

    # We need vtmp (lmul-aligned), mtmp, mtmp2, mtmp3 (mask registers, no overlap, not v0)
    vtmp = test_data.vec_regs.get_register(lmul=int(max(lmul, 1)))
    mtmp, mtmp2, mtmp3 = test_data.vec_regs.get_registers(3, lmul=1, exclude_regs=[0])

    vs1 = params.vs1 if params.vs1 is not None else 0
    label = test_data.current_testcase_label
    masked_flag = 0 if params.maskval is None or scalar_dest else 1
    maskprod_flag = 1 if mask_producing else 0
    vcompress_flag = 1 if vcompress else 0
    scalar_dst_flag = 1 if scalar_dest else 0
    force_ta_ma_flag = 1 if params.vd_different_eew_overlap else 0

    lines = [
        f"# Check if v{params.vd} contains the expected result. x{sig_reg} is the signature ptr, x{link_reg} is the link ptr, x{temp_reg}, x{temp_reg2}, and x{temp_reg3} are a temp regs.",
        f"# v{vtmp} will hold the signature result, v{mtmp3}, v{mtmp2}, and v{mtmp} are temporary mask registers holding the masks to aid error detection. v{vs1} was VS1 in the instruction",
        f"# under test and is used to compute the evl for vcompress, v{mask_reg} is the register holding the mask for the instruction under test. In order the flags are: mask_producing,",
        f"# masked and vcompress. VDSEW={vdsew}, signature lmul = {max(1, lmul)}, a flag for if the destination register is used as a scalar vector register, and a flag to force the",
        "# instruction to be tail and mask agnostic.",
    ]

    if segments != 1:
        lines.append(
            f"# Do this for each segment of the result, incrementing by {int(max(lmul, 1))} register(s) each time"
        )

    for i in range(segments):
        register_to_check = check_reg + i * int(max(lmul, 1))
        lines.append(
            f"RVTEST_SIGUPD_V_LEN(x{sig_reg}, x{link_reg}, x{temp_reg}, x{temp_reg2}, x{temp_reg3}, v{vtmp}, v{mtmp3}, v{mtmp2}, v{mtmp}, v{register_to_check}, v{vs1}, v{mask_reg}, {maskprod_flag}, {masked_flag}, {vcompress_flag}, {vdsew}, {int(max(lmul, 1))}, {scalar_dst_flag}, {force_ta_ma_flag}, {label}, {label}_str)",
        )

    test_data.int_regs.return_registers([temp_reg2, temp_reg3])
    test_data.vec_regs.return_registers([vtmp, mtmp, mtmp2, mtmp3])

    return lines


def write_sigupd_v_mask_prod(
    test_data: TestData,
    params: InstructionParams,
) -> list[str]:
    """
    Variant of SIGUPD for mask producing operations that nops in self-check and puts an additional value
    in the signature in non-self checking mode. This ensures that we can test both the behavior at vlmax
    and at the test vl, as a valid implementation can do either.
    """
    assert test_data.test_chunk is not None, "No active test chunk — call begin_test_chunk() first"

    # We cannot consider only taking an eew=1 worth of bytes here due to the way RVTEST_SIGUPD_V_ADVANCE works
    emul_for_bytes = 8
    worst_bytes = VLEN_MAX * emul_for_bytes // 8
    sig_stride = max(test_data.xlen, test_data.flen, 8) // 8
    offset_bytes = (worst_bytes + 4 + 7) & ~7
    test_data.test_chunk.sigupd_count += max(1, (offset_bytes + sig_stride - 1) // sig_stride)

    sig_reg = test_data.int_regs.sig_reg
    link_reg = test_data.int_regs.link_reg
    temp_reg = test_data.int_regs.temp_reg

    return [
        f"# Special SIGUPD variant that stores a mask in SIGRUN mode and no-ops in SELFCHECK mode. x{sig_reg} is the",
        f"# signature pointer, x{link_reg} is the link register, x{temp_reg} is a temp register, and v{params.vd} is the result of the operation",
        f"RVTEST_SIGUPD_VLMAX_MASK_PROD(x{sig_reg}, x{link_reg}, x{temp_reg}, v{params.vd})",
    ]


def ls_base_address(params: InstructionParams) -> list[str]:
    """Load rs1 with the address of its data label plus its byte offset, if any."""
    offset = params.rs1val_pointer_offset
    if abs(offset) < 2**31:
        return [f"LA (x{params.rs1}, {params.rs1val_pointer}{f'{offset:+d}' if offset else ''})"]
    # LA is PC-relative and can't reach this far
    return [
        f"LA (x{params.rs1}, {params.rs1val_pointer})",
        f"LI (x{params.temp_reg}, {offset})",
        f"add x{params.rs1}, x{params.rs1}, x{params.temp_reg}",
    ]


def reload_vtype(params: InstructionParams, vl_register_or_imm: str | int) -> str:
    """
    Resets the vtype to the state that prep_base_v left it.
    """
    assert params.lmul is not None, "lmul must be set for vector instructions"
    lmul_flag = "m" + get_lmul_flag(params.lmul)

    mask_flags = ""
    mask_flags += ", ta" if params.ta else ", tu"
    mask_flags += ", ma" if params.ma else ", mu"
    flags = lmul_flag + mask_flags

    if isinstance(vl_register_or_imm, str):
        return f"vsetvli x{params.temp_reg}, {vl_register_or_imm}, e{params.sew}, {flags}"
    else:
        return f"vsetivli x{params.temp_reg}, {vl_register_or_imm}, e{params.sew}, {flags}"


def prep_base_v(
    test_data: TestData, params: InstructionParams, registers: list[int], lmul_override: float | None = None
) -> tuple[list[str], str | int]:
    """
    Prepares the vector registers for the test by setting vl appropriately, setting up vtype, and when necessary
    places deterministic values in the tails of vector registers.
    """
    assert (params.ma is None) == (params.ta is None), "ta and ma must either both be present or absent"
    assert params.lmul is not None or lmul_override is not None, "lmul must be set for vector instructions"

    lines = []

    if lmul_override is None:
        assert params.lmul is not None
        lmul_flag = "m" + get_lmul_flag(params.lmul)
    else:
        lmul_flag = "m" + get_lmul_flag(lmul_override)

    mask_flags = ""
    mask_flags += ", ta" if params.ta else ", tu"
    mask_flags += ", ma" if params.ma else ", mu"

    flags = lmul_flag + mask_flags
    vl_register_or_imm: str | int = 0

    if params.vl == "random":
        temp_reg, vlmax_reg = test_data.int_regs.get_registers(2, exclude_regs=[0])

        randomVl = random_int(32, signed=False)
        lines.extend(
            [
                "# Load Vl=Random",
                f"LI(x{temp_reg}, {randomVl})",
                f"vsetvli x{vlmax_reg}, x0, e{params.sew}, {flags}",
                "# VLMAX should be a power of 2, so taking a remainder is simple",
                f"addi x{vlmax_reg}, x{vlmax_reg}, -1",
                f"and x{temp_reg}, x{temp_reg}, x{vlmax_reg}",
            ]
        )

        if params.egs != 1 and params.egs is not None:
            raise NotImplementedError("Handle egs != 1 vl=random")
        else:
            lines.append(f"ori x{temp_reg}, x{temp_reg}, 0x2")

        lines.append(f"vsetvli x0, x{temp_reg}, e{params.sew}, {flags}")

        test_data.int_regs.return_registers([vlmax_reg])
        vl_register_or_imm = f"x{temp_reg}"
    elif params.vl == "vlmax":
        lines.extend(
            [
                "# Load Vl=VLMAX",
                f"vsetvli x{params.temp_reg}, x0, e{params.sew}, {flags}",
            ]
        )
        vl_register_or_imm = "x0"
    else:
        vl = params.vl if params.vl is not None else 1

        lines.extend(
            [
                "# Set Registers to Deterministic Values (0xD)",
                f"vsetvli x{params.temp_reg}, x0, e{params.sew}, m1, tu, mu",
            ]
        )

        for register in registers:
            lines.append(f"vmv.v.i v{register}, 13")

        lines.extend(
            [
                "# Load Desired VL",
                f"LI (x{params.temp_reg}, {vl})",
                f"vsetvli x0, x{params.temp_reg}, e{params.sew}, {flags}",
            ]
        )

        vl_register_or_imm = vl

    if params.vstart is not None:
        lines.extend(
            [
                "# Load Desired vstart",
                f"LI (x{params.temp_reg}, {params.vstart})",
                f"csrw vstart, x{params.temp_reg}",
            ]
        )

    return lines, vl_register_or_imm


def set_lower_xreg_bits(num_bits_reg: int, test_data: TestData) -> list[str]:
    """
    Builds a mask register with the lowest n bits set, where n is held in num_bits_reg.

    Uses the same calculation as the length suite sigupd macro building the tail mask.
    """

    temp_reg, temp_reg2 = test_data.int_regs.get_registers(2, exclude_regs=[0])
    temp_v = test_data.vec_regs.get_register()

    code = [
        "# Calculate the mask value by hand: start with a single whole register zeroed out",
        f"vsetvli x{temp_reg}, x0, e8, m1, ta, ma",
        f"vmv.v.i v{temp_v}, 0",
        "vsetivli x0, 1, e8, m1, tu, ma",
        "# Calculate which bit is the barrier between the ones and zeros",
        f"andi x{temp_reg}, x{num_bits_reg}, 0x7",
        f"addi x{temp_reg2}, x0, 1",
        f"sll x{temp_reg}, x{temp_reg2}, x{temp_reg}",
        "# Get something of the form 0b0011111 to prepare for a slideup",
        f"addi x{temp_reg}, x{temp_reg}, -1",
        f"vmv.v.x v{temp_v}, x{temp_reg}",
        f"vsetvli x{temp_reg}, x0, e8, m1, ta, ma",
        "# Prepare and execute a slide up, filling 0xff",
        f"LI (x{temp_reg}, 0xff)",
        f"vmv.v.x v0, x{temp_reg}",
        f"srli x{temp_reg}, x{num_bits_reg}, 3",
        f"vslideup.vx v0, v{temp_v}, x{temp_reg}",
    ]

    test_data.int_regs.return_registers([temp_reg, temp_reg2])
    test_data.vec_regs.return_register(temp_v)

    return code


def prep_mask_v(
    mask_val: str | PresetMask,
    test_data: TestData,
    params: InstructionParams,
    *,
    clobber_reg: int | None = None,
    vd_v0: bool = False,
) -> list[str]:
    """
    Prepares the mask value for an instruction under test.

    Args:
        mask_val: Either a label that has the value for the mask, or value from the PresetMasks enum these values are computed at
          run time, and this generates code for it.
        test_data: Relevant test data, and contains the register files so that we have access to temporary registers.
        params: Gives access to lmul for VLMAX calculation

    Optional Args:
        clobber_reg: When there are not enough registers, clobber this LMUL-aligned register group
        vd_v0: When vd = v0, v0 is already taken from the register file, so when this flag is active, we overwrite the value in
            v0 and do not claim it from the register file.
    """
    assert params.lmul is not None, "LMUL is Required When Setting a Mask Value"
    lmul_flag = get_lmul_flag(params.lmul)

    if not vd_v0:
        test_data.vec_regs.consume_registers([0])  # Ensure that we can actually use the mask register

    # We need an lmul aligned register for vid.v
    did_clobber = False
    try:
        vtmp = test_data.vec_regs.get_register(lmul=int(max(params.lmul, 1)))
    except ValueError:
        if clobber_reg is not None:
            alignment = int(max(params.lmul, 1))
            if clobber_reg % alignment == 0:
                vtmp = clobber_reg
                did_clobber = True
            else:
                raise ValueError("Not Enough Free Registers to Allocate LMUL-Aligned vtmp For Mask Calculation")
        else:
            raise ValueError(
                "Not Enough Free Registers to Allocate LMUL-Aligned vtmp For Mask Calculation. Try passing a register to clobber_reg"
            )

    lines: list[str] = []
    if mask_val == PresetMask.ZEROS:
        lines = [
            f"# Set mask value to zero, x{params.temp_reg} = VLMAX",
            f"vsetvli x{params.temp_reg}, x0, e{params.sew}, m1, tu, mu",
            "vmv.v.i v0, 0",
        ]
    elif mask_val == PresetMask.ONES:
        # Note that an approach using temp_reg is flawed because vmsltu can be tail agnostic regardless of vtype
        lines = [
            f"# Set mask value to one, x{params.temp_reg} = VLMAX",
            f"vsetvli x{params.temp_reg}, x0, e{params.sew}, m1, tu, mu",
            "# Sign extension makes the vector all ones",
            "vmv.v.i v0, -1",
        ]
    elif mask_val == PresetMask.VLMAX_M1_ONES:
        assert params.temp_reg is not None
        lines = [
            f"# x{params.temp_reg} = VLMAX",
            f"vsetvli x{params.temp_reg}, x0, e{params.sew}, m{lmul_flag}, tu, mu",
            f"# x{params.temp_reg} = VLMAX - 1",
            f"addi x{params.temp_reg}, x{params.temp_reg}, -1",
            *set_lower_xreg_bits(params.temp_reg, test_data),
        ]
    elif mask_val == PresetMask.VLMAX_D2_P1_ONES:
        assert params.temp_reg is not None
        lines = [
            f"# x{params.temp_reg} = VLMAX",
            f"vsetvli x{params.temp_reg}, x0, e{params.sew}, m{lmul_flag}, tu, mu",
            f"# x{params.temp_reg} = VLMAX / 2",
            f"srli x{params.temp_reg}, x{params.temp_reg}, 1",
            f"# x{params.temp_reg} = VLMAX / 2 + 1",
            f"addi x{params.temp_reg}, x{params.temp_reg}, 1",
            *set_lower_xreg_bits(params.temp_reg, test_data),
        ]
    else:  # random mask
        lines = [
            f"# x{params.temp_reg} = VLEN",
            f"vsetvli x{params.temp_reg}, x0, e8, m8, tu, mu",
            f"LA(x{params.temp_reg}, {mask_val})",
            "# Load mask value into v0",
            f"vlm.v v0, (x{params.temp_reg})",
        ]

        assert test_data.test_chunk is not None, "Test chunk must be set to prepare mask asm"
        test_data.test_chunk.vector_labels.append((mask_val, *test_data.vector_labels[mask_val]))

    if not did_clobber:
        test_data.vec_regs.return_register(vtmp)

    return lines


def load_vxrm(vxrm: str) -> list[str]:
    """
    Generates the instructions to load an individual vxrm.
    """
    vxrm_set_map = {"rod": "0x6", "rdn": "0x4", "rne": "0x2", "rnu": "0x0"}
    return [
        f"# Clear vxrm and vcsr, then set vxrm = {vxrm}",
        "csrci vcsr, 0x6",
        f"csrsi vcsr, {vxrm_set_map[vxrm]}",
    ]


@dataclass
class VectorLoad:
    """
    Dataclass holding data about a vector load:

    Required:
        reg: Register name for the load

    Optional:
        widen: If true, SEW and LMUL are doubled for the load
        vl: Provides an override value for params.vl
        lmul: Provides an override value for params.lmul
        sew: Provides an override value for params.sew
        no_fractional_load: If true, all loads must be at integer lmuls
        segments: Number of segments to be loaded
        only_setup_tail: If true, do not load the label associated with reg. Instead, fill register with 0xd
    """

    reg: Literal["vd", "vs1", "vs2", "vs3"]
    widen: bool = False
    vl: int | Literal["vlmax", "random"] | None = None
    lmul: int | float | None = None
    sew: int | float | None = None
    no_fractional_load: bool = False
    segments: int = 1
    only_setup_tail: bool = False
    egs: int = 1


def unpack_register(reg: Literal["vd", "vs1", "vs2", "vs3"], params: InstructionParams) -> tuple[int, str]:
    match reg:
        case "vd":
            assert params.vd is not None and params.vd_val_pointer is not None, "vd and vd_val_pointer must be provided"
            return (params.vd, params.vd_val_pointer)
        case "vs1":
            assert params.vs1 is not None and params.vs1_val_pointer is not None, (
                "vs1 and vs1_val_pointer must be provided"
            )
            return (params.vs1, params.vs1_val_pointer)
        case "vs2":
            assert params.vs2 is not None and params.vs2_val_pointer is not None, (
                "vs2 and vs2_val_pointer must be provided"
            )
            return (params.vs2, params.vs2_val_pointer)
        case "vs3":
            assert params.vs3 is not None and params.vs3_val_pointer is not None, (
                "vs3 and vs3_val_pointer must be provided"
            )
            return (params.vs3, params.vs3_val_pointer)


def generate_random_vl(params: InstructionParams, test_data: TestData, egs: int) -> tuple[list[str], str]:
    assert params.lmul is not None, "LMUL must be set for vector operations"
    assert params.sew is not None, "SEW must be set for vector operations"

    code = []

    temp_reg = test_data.int_regs.get_register(exclude_regs=[0])

    randomVl = random_int(32, signed=False)
    code.extend(
        [
            "# Load vl=random",
            f"LI(x{temp_reg}, {randomVl})",
            f"vsetvli x{params.temp_reg}, x0, e{params.sew}, m{get_lmul_flag(params.lmul)}, tu, mu",
            "# VLMAX should be a power of 2, so taking a remainder is simple",
            f"addi x{params.temp_reg}, x{params.temp_reg}, -1",
            f"and x{temp_reg}, x{temp_reg}, x{params.temp_reg}",
        ]
    )
    if egs != 1:
        min_safe_vlen = math.ceil(4 * (params.sew * egs / params.lmul))
        code.extend(
            [
                f"# Ensure vl plays nicely with EGS={egs}",
                f"andi x{temp_reg}, x{temp_reg}, -{egs}     # Ensure divisibility by EGS={egs}",
                "# The ori can exceed vlmax if vlen is too small",
                f"#ifdef ZVL{min_safe_vlen}B_SUPPORTED",
                f"{INDENT}ori x{temp_reg}, x{temp_reg}, {2 * egs}     # ensure that 2*egs <= vl < VLMAX",
                "#else",
                f"{INDENT}ori x{temp_reg}, x{temp_reg}, {egs}       # In this case, it sets egs <= vl <= VLMAX",
                "#endif",
            ]
        )
    else:
        code.append(f"ori x{temp_reg}, x{temp_reg}, 0x2")

    return code, f"x{temp_reg}"


def load_test_vtype(params: InstructionParams, random_vl_reg: str, *, force_vlmax: bool = False) -> str:
    assert params.lmul is not None, "params.lmul must be set for a vector test"
    lmul_flag = "m" + get_lmul_flag(params.lmul)

    mask_flags = ""
    mask_flags += ", ta" if params.ta else ", tu"
    mask_flags += ", ma" if params.ma else ", mu"

    flags = lmul_flag + mask_flags

    if params.vl == "vlmax" or force_vlmax:
        return f"vsetvli x{params.temp_reg}, x0, e{params.sew}, {flags}"
    elif params.vl == "random":
        return f"vsetvli x{params.temp_reg}, {random_vl_reg}, e{params.sew}, {flags}"
    else:
        return f"vsetivli x{params.temp_reg}, {params.vl}, e{params.sew}, {flags}"


# Fills a store's VLMAX footprint before a length-suite store; vmv.v.i writes it, sign-extended, to every element
STORE_CANARY = -6


def store_target_checks(
    params: InstructionParams, instr_str: str, operands: str, eew: int, segments: int, field_regs: int
) -> tuple[list[str], list[str], list[str], InstructionParams]:
    """Prepare a store's target so the check sees a store that writes the wrong memory or doesn't happen.

    The length suite fills the store's whole VLMAX footprint with a canary, using the test's addressing, and reads it
    back unmasked at VLMAX, so the signature also holds the memory of mask-inactive and tail elements: a store that
    writes them, or writes anything at vl = 0, changes the signature.  The canary (STORE_CANARY in every element)
    differs from the 0xd that fills registers past vl.

    The base suite checks the vl elements the store writes, and the target otherwise holds whatever an earlier test
    stored there, which can match (index data in vs3/vs2 overlaps, or the one mask bit vsm.v checks at vl = 1). The
    first vl elements of each field of vd become the complement of vs3's, and the same store, unmasked, writes vd to
    the target, so a store that doesn't happen changes every checked bit. The tests of offsets that misalign the
    elements move rs1 after this fill, so it can miss part or all of their target. The access-fault tests skip it,
    because only the store under test should trap.

    Returns the lines to run before and after the test's vtype is set, the read back, and the params for the check.
    """
    assert params.vd is not None and params.vs3 is not None, "vd and vs3 must be allocated before the store target"
    load = "vl" + instr_str[2:]
    if params.vector_suite == "length":
        assert params.temp_reg is not None, "temp_reg must be set for vector stores"
        vlmax = load_test_vtype(params, "", force_vlmax=True)
        # Write the canary at the stored data's EEW and EMUL, which can differ from the test's SEW and LMUL
        canary = [f"vsetvli x{params.temp_reg}, x0, e{eew}, m{field_regs}, ta, ma  # canary in every element of vd"]
        canary += [f"vmv.v.i v{params.vd + i * field_regs}, {STORE_CANARY}" for i in range(segments)]
        fill = [*canary, vlmax, f"{instr_str} v{params.vd}, {operands} # fill the VLMAX footprint with the canary"]
        read_back = [vlmax, f"{load} v{params.vd}, {operands} # read back the whole VLMAX footprint, unmasked"]
        return fill, [], read_back, replace(params, maskval=None)

    read_back = [f"{load} v{params.vd}, {operands}"]
    if params.rs1val_pointer == "RVMODEL_ACCESS_FAULT_ADDRESS_STORE":
        return [], [], read_back, params
    assert isinstance(params.vl, int), "base-suite stores run at a fixed vl"
    complement = [f"vsetivli x0, {params.vl}, e{eew}, m{field_regs}, tu, mu  # complement the stored data into vd"]
    complement += [f"vnot.v v{params.vd + i * field_regs}, v{params.vs3 + i * field_regs}" for i in range(segments)]
    fill = [f"{instr_str} v{params.vd}, {operands}  # fill the target with the complement"]
    return complement, fill, read_back, params


def load_vec_regs(
    regs: list[VectorLoad],
    params: InstructionParams,
    test_data: TestData,
    *,
    vlmax_regs: Collection[str] = (),
) -> tuple[list[str], str]:
    """
    Loads the vector registers in regs according to their configuration, given default values from
    params.

    Operands in vlmax_regs are loaded at VLMAX. Another operand that shares a register with one of them takes its data:
    loading both would overwrite it, so the other operand only gets its tail fill, which comes before the loads.
    """
    vlmax_reg_nums = {unpack_register(reg.reg, params)[0] for reg in regs if reg.reg in vlmax_regs}

    def takes_vlmax_data(reg: VectorLoad) -> bool:
        return reg.reg not in vlmax_regs and unpack_register(reg.reg, params)[0] in vlmax_reg_nums

    vtype_code: defaultdict[tuple[Literal["vlmax", "random"] | int, int | float, int | float], list[str]] = defaultdict(
        list
    )
    max_egs = 1

    for reg in sorted(regs, key=lambda reg: not takes_vlmax_data(reg)):
        # What needs to happen for a load: Either the tail needs to be deterministically loaded, then the register needs to be loaded at vl
        # or it needs to be loaded at vlmax

        reg_num, val_pointer = unpack_register(reg.reg, params)

        vl = "vlmax" if reg.reg in vlmax_regs else params.vl if reg.vl is None else reg.vl
        assert vl is not None, "vl must be provided either through VectorLoad.vl or params.vl for load_vec_regs"

        sew = params.sew if reg.sew is None else reg.sew
        assert sew is not None, "sew must be provided either through VectorLoad.sew or params.sew for load_vec_regs"

        lmul = params.lmul if reg.lmul is None else reg.lmul
        assert lmul is not None, "lmul must be provided either through VectorLoad.lmul or params.lmul for load_vec_regs"

        max_egs = max(reg.egs, max_egs)

        if reg.widen:
            sew *= 2
            lmul *= 2

        if reg.no_fractional_load:
            lmul = max(lmul, 1)

        only_setup_tail = reg.only_setup_tail or takes_vlmax_data(reg)
        if not only_setup_tail:
            # Load what is required at the right vl
            vtype_code[(vl, sew, lmul)].append(
                f"LA (x{params.temp_reg}, {val_pointer})",
            )
            for i in range(reg.segments):
                reg_to_load = reg_num + int(max(1, lmul)) * i
                vtype_code[(vl, sew, lmul)].append(
                    f"vle{sew}.v v{reg_to_load}, (x{params.temp_reg})",
                )

        if vl != "vlmax" or only_setup_tail:
            # Create a deterministic tail at vlmax
            for i in range(reg.segments):
                reg_to_load = reg_num + int(max(1, lmul)) * i
                vtype_code[("vlmax", sew, max(lmul, 1))].append(
                    f"vmv.v.i v{reg_to_load}, 0xd",
                )

    code: list[str] = []
    # First handle everything at vlmax
    vlmax_vtypes = [vtype for vtype in vtype_code if vtype[0] == "vlmax"]
    for vl, sew, lmul in vlmax_vtypes:
        code.append(
            f"vsetvli x{params.temp_reg}, x0, e{sew}, m{get_lmul_flag(lmul)}, tu, mu",
        )
        code.extend(vtype_code[(vl, sew, lmul)])

    # Then handle a random vl
    random_vtypes = [vtype for vtype in vtype_code if vtype[0] == "random"]

    random_vl_reg = ""
    if len(random_vtypes) != 0 or params.vl == "random":
        random_code, random_vl_reg = generate_random_vl(params, test_data, max_egs)
        code.extend(random_code)

    for vl, sew, lmul in random_vtypes:
        code.append(
            f"vsetvli x{params.temp_reg}, {random_vl_reg}, e{sew}, m{get_lmul_flag(lmul)}, tu, mu",
        )
        code.extend(vtype_code[(vl, sew, lmul)])

    # Now integer vls
    integer_vtypes = [vtype for vtype in vtype_code if isinstance(vtype[0], int)]
    for vl, sew, lmul in integer_vtypes:
        code.append(
            f"vsetivli x{params.temp_reg}, {vl}, e{sew}, m{get_lmul_flag(lmul)}, tu, mu",
        )
        code.extend(vtype_code[(vl, sew, lmul)])

    return code, random_vl_reg


def handle_parameter_exclusions(
    lmul: float,
    sew: int,
    setup: list[str],
    check: list[str],
    test_data: TestData,
    data_start: int,
    *,
    min_vlen: int | None = None,
) -> None:
    """
    Modifies setup and check in place to ensure that the test is only run if the test is supported by the core. This
    includes parameters defining support of fractional LMUL and minimum required VLEN.
    """

    parameters_needed: list[str] = []

    if lmul < 1:
        required_sew = int(sew / lmul)
        parameters_needed.append(f"(UDB_ELEN >= {required_sew})")

    if min_vlen is not None and min_vlen > 32:
        parameters_needed.append(f"defined (ZVL{min_vlen}B_SUPPORTED)")

    if parameters_needed:
        setup.insert(0, "#if " + " && ".join(parameters_needed))
        # A skipped test must still advance the data pointer past the values it would have loaded, so that later
        # tests in the file load the values generated for them.
        skipped = test_data.data_count - data_start
        if skipped:
            reg = test_data.int_regs.data_reg
            check.extend(["#else", f"addi x{reg}, x{reg}, {skipped}*SIG_STRIDE # skip test data"])
        check.append("#endif")


def compute_egs_vlen(sew: int, lmul: float, egs: int) -> int:
    """
    Determine the minimum VLEN required to execute an instruction at this egs.

    Returns 0 for anything with egs=1
    """

    if egs == 1:
        return 0

    return int(egs / lmul * sew)


def get_egs_lmul_for_register(reg_num: int, egs: int) -> int:
    """
    On implementations with smaller vector registers, LMUL can be required to run EGS instruction. This
    function fetches the minimum required LMUL to run on all implementations.
    """

    highest_reasonable_lmul = egs

    for possible_lmul in [highest_reasonable_lmul, 4, 2, 1]:
        if reg_num % possible_lmul == 0:
            return possible_lmul

    assert False, "Unreachable"


def handle_vector_fp(setup: list[str], check: list[str], frm_val: int, test_data: TestData) -> None:
    """Modifies Setup, Test, Check in place to ensure that vector-fp tests are run with the correct rounding mode"""
    setup.append(f"fsrmi {frm_val}")
    setup.append("fsflagsi 0b00000 # clear all fflags")
    check.insert(0, write_sigupd(None, test_data, "fflags"))

    # Insert a rounding mode reset inside the test body, (i.e before any #endifs)
    for i in range(len(check) - 1, -1, -1):
        if check[i] != "#endif":
            check.insert(i + 1, "fsrmi 0x0")
            break
    else:
        check.insert(0, "fsrmi 0x0")


def prep_vstart(
    test_data: TestData,
    params: InstructionParams,
    vstart_val: Literal["one", "vlmaxm1", "vlmaxd2", "random", "vstart_gt_vl"],
    is_mask_ls: bool,
    eew_override: int | None,
    lmul_override: float | None,
) -> list[str]:
    """
    Prepares vl and vstart for the given value. For vstart_val in {one, vlmaxm1, vlmaxd2, random}, vstart
    will be less than the resulting vl. For vstart_val = vstart_gt_vl, it generates vstart and vl such that
    0 < vl < vstart < vlmax.

    Optional Args:
        is_mask_ls: Flag for mask load/stores. These use units of bytes for vstart while vl is in bits
        eew_override: Used when vstart and vl are calculated using a different EEW
    """

    assert params.lmul is not None, "LMUL must be provided for vector tests"
    assert params.sew is not None, "SEW must be provided for vector tests"

    eew = eew_override if eew_override is not None else params.sew
    lmul = lmul_override if lmul_override is not None else params.lmul

    vstart_reg, vlmax_reg = test_data.int_regs.get_registers(2, exclude_regs=[0])
    lines = [
        f"# Load vstart={vstart_val}",
        f"vsetvli x{vlmax_reg}, x0, e{eew}, m{get_lmul_flag(lmul)}, ta, ma",
    ]

    if is_mask_ls:
        temp_reg = test_data.int_regs.get_register(exclude_regs=[0])
        lines.extend(
            [
                "# Perform Ceiling Division By 8 because mask load/store has vstart in units of bytes",
                f"andi x{temp_reg}, x{vlmax_reg}, 0x7",
                f"snez x{temp_reg}, x{temp_reg}",
                f"srli x{vlmax_reg}, x{vlmax_reg}, 3",
                f"or x{vlmax_reg}, x{vlmax_reg}, x{temp_reg}",
            ]
        )
        test_data.int_regs.return_register(temp_reg)

    match vstart_val:
        case "one":
            lines.append(f"LI (x{vstart_reg}, 1)")
        case "vlmaxm1":
            lines.extend(
                [
                    f"addi x{vstart_reg}, x{vlmax_reg}, -1",
                ]
            )
        case "vlmaxd2":
            lines.extend(
                [
                    f"srli x{vstart_reg}, x{vlmax_reg}, 1",
                ]
            )
        case "random":
            temp_reg = test_data.int_regs.get_register(exclude_regs=[0])

            lines.extend(
                [
                    f"LI (x{vstart_reg}, {random_range(0, VLEN_MAX - 3)})",
                    "#ifdef M_SUPPORTED",
                    f"{INDENT}# On cores with M, using remu to give legal vstart values is more uniformly random",
                    f"{INDENT}.option push",
                    f"{INDENT}.option arch, +m",
                    f"{INDENT}addi x{vlmax_reg}, x{vlmax_reg}, -4",
                    f"{INDENT}bgt x{vlmax_reg}, x0, 1f",
                    f"{INDENT}addi x{vstart_reg}, x{vlmax_reg}, 3  # if vlmax is too low, default to vlmax-1",
                    f"{INDENT}j 2f",
                    "1:",
                    f"{INDENT}remu x{vstart_reg}, x{vstart_reg}, x{vlmax_reg}",
                    f"{INDENT}addi x{vstart_reg}, x{vstart_reg}, 2",
                    f"{INDENT}# Check if the generated vstart is equal to vlmax/2",
                    f"{INDENT}addi x{vlmax_reg}, x{vlmax_reg}, 4",
                    f"{INDENT}srli x{vlmax_reg}, x{vlmax_reg}, 1",
                    f"{INDENT}blt x{vstart_reg}, x{vlmax_reg}, 2f",
                    f"{INDENT}addi x{vstart_reg}, x{vstart_reg}, 1",
                    "2:",
                    f"{INDENT}.option pop",
                    "#else",
                    f"{INDENT}addi x{vlmax_reg}, x{vlmax_reg}, -1",
                    f"{INDENT}and x{vstart_reg}, x{vstart_reg}, x{vlmax_reg}",
                    f"{INDENT}# Ensure that we have an interesting value for vstart",
                    f"{INDENT}LI (x{temp_reg}, 2)",
                    f"{INDENT}bge x{vstart_reg}, x{temp_reg}, 1f",
                    f"{INDENT}addi x{vstart_reg}, x{vstart_reg}, 2",
                    "1:",
                    f"{INDENT}# Avoid vlmax/2",
                    f"{INDENT}addi x{temp_reg}, x{vlmax_reg}, 1",
                    f"{INDENT}srli x{temp_reg}, x{temp_reg}, 1",
                    f"{INDENT}bne x{temp_reg}, x{vstart_reg}, 2f",
                    f"{INDENT}addi x{vstart_reg}, x{vstart_reg}, 1",
                    "2:",
                    f"{INDENT}# Clamp to vlmax-2 and zero",
                    f"{INDENT}addi x{temp_reg}, x{vlmax_reg}, -1",
                    f"{INDENT}ble x{vstart_reg}, x{temp_reg}, 3f",
                    f"{INDENT}add x{vstart_reg}, x{temp_reg}, x0",
                    "3:",
                    f"{INDENT}and x{vstart_reg}, x{vstart_reg}, x{vlmax_reg}",
                    "#endif",
                ]
            )

            test_data.int_regs.return_register(temp_reg)
        case "vstart_gt_vl":
            # Prepare a vstart and vl such that 0 < vl < vstart < vlmax
            vl_reg = test_data.int_regs.get_register(exclude_regs=[0])
            # Ensure that these differ in the last bit and are at least 1. Also, ensure that rand_vl will be
            # non-zero mod vlmax (provided vlmax > 2, which is a requirement for the bounds we want)
            rand_vstart = random_range(1, VLEN_MAX - 1) | 1
            rand_vl = (random_range(2, VLEN_MAX - 1) & ~1) | 2
            lines.extend(
                [
                    "# Load random values for vl and vstart, and get their remainder mod vlmax",
                    f"addi x{vlmax_reg}, x{vlmax_reg}, -1",
                    f"LI (x{vstart_reg}, {rand_vstart})",
                    f"and x{vstart_reg}, x{vstart_reg}, x{vlmax_reg}",
                    f"LI (x{vl_reg}, {rand_vl})",
                    f"and x{vl_reg}, x{vl_reg}, x{vlmax_reg}",
                    "# Set vl < vstart",
                    f"bgt x{vstart_reg}, x{vl_reg}, 1f",
                    f"add x{vlmax_reg}, x{vstart_reg}, x0",
                    f"add x{vstart_reg}, x{vl_reg}, x0",
                    f"add x{vl_reg}, x{vlmax_reg}, x0",
                    "1:",
                    reload_vtype(params, f"x{vl_reg}"),
                ]
            )
            test_data.int_regs.return_register(vl_reg)

    if (eew_override or lmul_override) and vstart_val != "vstart_gt_vl":
        lines.append(reload_vtype(params, "x0"))

    lines.append(f"csrw vstart, x{vstart_reg}")
    test_data.int_regs.return_registers([vstart_reg, vlmax_reg])

    return lines


def scalar_index_safety(index_reg: int, params: InstructionParams) -> list[str]:
    """Reduce a scalar index or offset in x{index_reg} to [0, 2*VLMAX), so about half the values are in range.

    Clobbers vtype, vl and x{temp_reg}: the caller must set the test vtype afterward.
    """
    assert params.lmul is not None, "LMUL must be set for vector instructions"
    assert params.sew is not None, "SEW must be set for vector instructions"
    assert params.temp_reg is not None, "temp_reg must be set for vector instructions"

    # VLMAX is a power of 2, so masking with 2*VLMAX-1 is the remainder mod 2*VLMAX
    return [
        f"# x{index_reg} = x{index_reg} mod 2*VLMAX",
        f"vsetvli x{params.temp_reg}, x0, e{params.sew}, m{get_lmul_flag(params.lmul)}, ta, ma",
        f"add x{params.temp_reg}, x{params.temp_reg}, x{params.temp_reg}",
        f"addi x{params.temp_reg}, x{params.temp_reg}, -1",
        f"and x{index_reg}, x{index_reg}, x{params.temp_reg}",
    ]


def index_register_safety(
    index_reg: int,
    index_eew: int,
    segments: int,
    random_vl_reg: str,
    test_data: TestData,
    params: InstructionParams,
    align_indices: bool = True,
) -> list[str]:
    assert params.lmul is not None, "LMUL must be set for vector instructions"
    assert params.sew is not None, "SEW must be set for vector instructions"

    lines = [
        "# Ensure that the data in vs2 is within the range [0, 2*vlmax) and sew-aligned",
        f"vsetvli x{params.temp_reg}, x0, e{params.sew}, m{get_lmul_flag(params.lmul)}, ta, ma",
        f"add x{params.temp_reg}, x{params.temp_reg}, x{params.temp_reg}",
    ]

    index_emul = params.lmul * index_eew / params.sew
    if params.vl == "vlmax":
        temp_reg2 = test_data.int_regs.get_register(exclude_regs=[0])
        lines.append(f"vsetvli x{temp_reg2}, x0, e{index_eew}, m{get_lmul_flag(index_emul)}, tu, mu")
        test_data.int_regs.return_register(temp_reg2)
    elif params.vl == "random":
        lines.append(f"vsetvli x0, {random_vl_reg}, e{index_eew}, m{get_lmul_flag(index_emul)}, tu, mu")
    else:
        assert isinstance(params.vl, int)
        lines.append(f"vsetivli x0, {params.vl}, e{index_eew}, m{get_lmul_flag(index_emul)}, tu, mu")

    # Construct a factor that shifts an index so that the correct alignment is read
    # This will not overflow the specified space as the vlmax calculation implicitly
    # takes into account SEW
    index_alignment_factor = params.sew // 8 * segments
    # Turn this into a bit shift for the nearest power of 2
    index_alignment_shift = index_alignment_factor.bit_length() - 1
    if 2**index_alignment_shift < index_alignment_factor:
        index_alignment_shift += 1

    lines.append(f"vremu.vx v{index_reg}, v{index_reg}, x{params.temp_reg}")
    if align_indices:
        lines.append(f"vsll.vi v{index_reg}, v{index_reg}, {index_alignment_shift}")

    return lines
