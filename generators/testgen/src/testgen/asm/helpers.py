##################################
# asm/helpers.py
#
# Assembly generation helpers for test code.
# jcarlin@hmc.edu 5 Oct 2025
# SPDX-License-Identifier: Apache-2.0
##################################

"""Assembly generation helpers for test code."""

from functools import lru_cache
from typing import Literal

from testgen.constants import INDENT
from testgen.data.state import TestData


def comment_banner(title: str, description: str | None = None) -> str:
    """
    Generate a comment banner for a test section.

    Args:
        title: The title of the section (e.g., coverpoint name)
        description: Optional multi-line description

    Returns:
        Formatted comment banner string
    """
    lines = [
        "",
        "",
        "/////////////////////////////////",
        f"// {title}",
    ]
    if description:
        lines.extend(f"//   {line}" for line in description.strip().split("\n"))
    lines.append("/////////////////////////////////")
    return "\n".join(lines)


def load_constant(reg: str, value: str) -> str:
    """Load a constant into reg. Use LI_FIXED_LEN if the value depends on an RVMODEL_* macro.

    Code that loads a DUT-dependent value must be the same length for every DUT.
    """
    macro = "LI_FIXED_LEN" if "RVMODEL_" in value else "LI"
    return f"{macro}({reg}, {value})"


def arch_block(lines: list[str], *extensions: str) -> list[str]:
    """Enable *extensions* around *lines*, or return *lines* unchanged if none are given."""
    if not extensions:
        return lines
    adds = ", ".join(f"+{e.lower()}" for e in extensions)
    return [".option push", f".option arch, {adds}", *lines, ".option pop"]


def gated(lines: list[str], gate: str | None) -> list[str]:
    """Wrap *lines* in ``#if gate``, or return *lines* unchanged if gate is None."""
    if gate is None:
        return lines
    return [f"#if {gate}", *lines, f"#endif // {gate}"]


def tvec_alignment(tvec: str) -> list[str]:
    """Align a trap handler label for ``tvec`` ("mtvec" or "stvec") in either MODE the DUT supports.

    VS-mode uses the stvec alignment for vstvec, as the framework's trap handlers do.
    """
    lines = []
    for mode in ("VECTORED", "DIRECT"):
        align = f"UDB_{tvec.upper()}_BASE_ALIGNMENT_{mode}"
        lines += [f"#ifdef {align}", f".balign {align}", "#endif"]
    return [*lines, ".balign 4"]


def point_tvec(tvec: str, handler: str, save_reg: int, temp_reg: int, mode_reg: int) -> list[str]:
    """Save ``tvec`` in ``save_reg`` and point it at ``handler``, keeping the MODE the DUT uses.

    Align ``handler`` with ``tvec_alignment()``.
    """
    return [
        f"csrr x{save_reg}, {tvec}",
        f"andi x{mode_reg}, x{save_reg}, 3   # keep the MODE the DUT uses",
        f"LA(x{temp_reg}, {handler})",
        f"or x{temp_reg}, x{temp_reg}, x{mode_reg}",
        f"csrw {tvec}, x{temp_reg}",
    ]


def write64_csr(csr: str, value: int, reg: int) -> list[str]:
    """Write a 64-bit value to a CSR, and to its upper-half CSR first on RV32."""
    value &= (1 << 64) - 1
    return [
        "#if __riscv_xlen == 64",
        f"LI(x{reg}, {value:#x})",
        f"csrw {csr}, x{reg}",
        "#else",
        f"LI(x{reg}, {value >> 32:#x})",
        f"csrw {csr}h, x{reg}",
        f"LI(x{reg}, {value & 0xFFFFFFFF:#x})",
        f"csrw {csr}, x{reg}",
        "#endif",
    ]


def lrsc_retry_loop(label: str, counter_reg: int, sc_rd: int) -> tuple[list[str], list[str]]:
    """Return the lines that open and close a constrained LR/SC loop.

    A single LR/SC pair may fail spuriously; only a constrained LR/SC loop is guaranteed to succeed eventually.
    Put the opening lines directly before the LR and the closing lines directly after the SC. The loop retries
    the pair up to 100 times until the SC writes 0 to ``sc_rd``. ``label`` must be unique, such as the testcase label.
    Code between the LR and the SC must be base I instructions other than loads, stores, backward jumps and taken
    backward branches, JALR, FENCE, and SYSTEM.
    """
    retry_label = f"{label}_retry"
    success_label = f"{label}_success"
    opening = [
        f"LI(x{counter_reg}, 100) # retry counter for constrained LR/SC loop",
        f"{retry_label}:",
    ]
    closing = [
        f"beqz x{sc_rd}, {success_label} # SC succeeded, skip retry",
        f"addi x{counter_reg}, x{counter_reg}, -1 # decrement retry count",
        f"bnez x{counter_reg}, {retry_label} # retry LR/SC if not exhausted",
        f"{success_label}:",
    ]
    return opening, closing


@lru_cache(maxsize=4096)
def to_hex(value: int, bits: int) -> str:
    """
    Convert an integer to a hex string for assembly output.

    Args:
        value: The integer value (should already be in correct range)
        bits: Number of bits (used to handle negative values)
    """
    # For negative values, convert to unsigned representation
    if value < 0:
        value = value + (2**bits)
    return f"0x{value:0{bits // 4}x}"


def load_int_reg(name: str, reg: int, val: int, test_data: TestData) -> str:
    """Generate assembly to load an integer register with a specific value."""
    assert test_data.test_chunk is not None, "No active test chunk — call begin_test_chunk() first"
    test_data.test_chunk.data_values.append(val)
    return f"{INDENT}RVTEST_TESTDATA_LOAD_INT(x{test_data.int_regs.data_reg}, x{reg}) # load {name}: x{reg} = {to_hex(val, test_data.xlen)}"


def load_float_reg(
    name: str,
    reg: int,
    val: int,
    test_data: TestData,
    fp_load_type: Literal["single", "double", "half", "quad"] | None = None,
) -> str:
    """Generate assembly to load a floating point register with a specific value."""
    if fp_load_type is None:
        fp_load_type = test_data.fp_load_size

    assert test_data.test_chunk is not None, "No active test chunk — call begin_test_chunk() first"
    test_data.test_chunk.data_values.append(val)
    fp_load_bits = {"half": 16, "single": 32, "double": 64, "quad": 128}.get(fp_load_type, test_data.flen)
    return f"{INDENT}RVTEST_TESTDATA_LOAD_FLOAT_{fp_load_type.upper()}(x{test_data.int_regs.data_reg}, f{reg}) # load {name}: f{reg} = {to_hex(val & ((1 << fp_load_bits) - 1), fp_load_bits)}"


def write_sigupd(
    check_reg: int | None,
    test_data: TestData,
    sig_type: Literal["int", "fflags", "float", "vstart", "vxsat"] = "int",
    *,
    label: str | None = None,
) -> str:
    """
    Generate assembly for SIGUPD and increment sigupd_count.
    """
    assert test_data.test_chunk is not None, "No active test chunk — call begin_test_chunk() first"
    sig_reg = test_data.int_regs.sig_reg
    link_reg = test_data.int_regs.link_reg
    temp_reg = test_data.int_regs.temp_reg
    fp_temp_reg = test_data.float_regs.temp_reg
    label = label or test_data.current_testcase_label
    if sig_type == "int":
        if check_reg is None:
            raise ValueError("check_reg must be provided for int sig_type")
        test_data.test_chunk.sigupd_count += 1
        return (
            f"{INDENT}# Check if x{check_reg} contains the expected result. x{sig_reg} is the signature ptr, "
            f"x{link_reg} is the link ptr, x{temp_reg} is a temp reg.\n"
            f"{INDENT}RVTEST_SIGUPD(x{sig_reg}, x{link_reg}, x{temp_reg}, x{check_reg}, {label}, {label}_str)"
        )
    elif sig_type == "fflags":
        test_data.test_chunk.sigupd_count += 1
        return (
            f"{INDENT}# Check fflags. x{sig_reg} is the signature ptr, "
            f"x{link_reg} is the link ptr, x{temp_reg} is a temp reg.\n"
            f"{INDENT}RVTEST_SIGUPD_FFLAGS(x{sig_reg}, x{link_reg}, x{temp_reg}, {label}, {label}_str)"
        )
    elif sig_type == "float":
        if check_reg is None:
            raise ValueError("check_reg must be provided for float sig_type")
        if test_data.flen > test_data.xlen:
            test_data.test_chunk.sigupd_count += 3
        else:
            test_data.test_chunk.sigupd_count += 2
        return (
            f"{INDENT}# Check if f{check_reg} contains the expected result. Also checks fflags. "
            f"x{sig_reg} is the signature ptr, x{link_reg} is the link ptr, x{temp_reg} "
            f"is a temp reg, f{fp_temp_reg} is a floating point temp reg.\n"
            f"{INDENT}RVTEST_SIGUPD_F(x{sig_reg}, x{link_reg}, x{temp_reg}, f{fp_temp_reg}, f{check_reg}, {label}, {label}_str)"
        )
    elif sig_type == "vstart":
        test_data.test_chunk.sigupd_count += 1
        return (
            f"# Run SIGUPD to see if vstart was correctly set. x{sig_reg} is the signature ptr, x{link_reg}\n"
            f"# is the link ptr, and x{temp_reg} is a temp reg.\n"
            f"RVTEST_SIGUPD_VSTART(x{sig_reg}, x{link_reg}, x{temp_reg}, {label}, {label}_str)"
        )
    elif sig_type == "vxsat":
        test_data.test_chunk.sigupd_count += 1
        return (
            f"# Run SIGUPD to see if vxsat was correctly set. x{sig_reg} is the signature ptr, x{link_reg}\n"
            f"# is the link ptr, and x{temp_reg} is a temp reg.\n"
            f"RVTEST_SIGUPD_VXSAT(x{sig_reg}, x{link_reg}, x{temp_reg}, {label}, {label}_str)"
        )
    else:
        raise ValueError(f"Unknown sig_type: {sig_type}")


# Bytes written by each S/FS-type store
STORE_BYTES = {"sb": 1, "sh": 2, "sw": 4, "sd": 8, "fsh": 2, "fsw": 4, "fsd": 8, "fsq": 16}

# Background pattern for store targets.
# Its bytes differ from each other and from common edge-value bytes.
STORE_CANARY = 0xD2691EA74DB836E5


def store_area_offsets(area_bytes: int, test_data: TestData) -> range:
    """Byte offsets of the XLEN words that cover area_bytes."""
    xlen_bytes = test_data.xlen // 8
    words = max(1, -(-area_bytes // xlen_bytes))
    return range(0, words * xlen_bytes, xlen_bytes)


def fill_store_target(base_reg: int, temp_reg: int, test_data: TestData, *, area_bytes: int) -> list[str]:
    """Fill the XLEN words that cover area_bytes at base_reg with STORE_CANARY.

    A store that is dropped, goes to another address, or writes too many bytes then changes the readback.
    """
    canary = STORE_CANARY & ((1 << test_data.xlen) - 1)
    return [
        load_int_reg("store canary", temp_reg, canary, test_data),
        *(
            f"SREG x{temp_reg}, {offset}(x{base_reg}) # fill store target with canary"
            for offset in store_area_offsets(area_bytes, test_data)
        ),
    ]


def check_store_target(base_reg: int, temp_reg: int, test_data: TestData, *, area_bytes: int) -> list[str]:
    """Load the XLEN words that cover area_bytes at base_reg and add each to the signature."""
    lines: list[str] = []
    for offset in store_area_offsets(area_bytes, test_data):
        lines.extend(
            [
                f"LREG x{temp_reg}, {offset}(x{base_reg}) # load store target for checking",
                write_sigupd(temp_reg, test_data),
            ]
        )
    return lines


def reproducible_hash(s: str) -> int:
    """Return a simple hash of a string for use as a random seed.

    Python randomizes hashes by default, but we need a repeatable hash for repeatable test cases.
    """
    h = 0
    for c in s:
        h = (h * 31 + ord(c)) & 0xFFFFFFFF
    return h


def indexed_load(mnemonic: str, dest: int, base: int, index: int, offset: int = 0) -> tuple[list[str], str, list[str]]:
    """Load at base + offset using a nonzero index, then restore the base."""
    size = {"b": 1, "h": 2, "w": 4, "d": 8}[mnemonic.removesuffix("u")[-1]]
    scale = size.bit_length() - 1 if mnemonic.startswith("lxs") else 0
    index_value = 0x100000001 if mnemonic.startswith("lxsuw") else 1
    adjustment = offset - (1 << scale)
    setup = [f"LI(x{index}, {index_value:#x})", f"addi x{base}, x{base}, {adjustment}"]
    load = f"{mnemonic} x{dest}, (x{base}), x{index}"
    cleanup = [f"addi x{base}, x{base}, {-adjustment}"]
    return setup, load, cleanup
