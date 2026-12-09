##################################
# Zama16b.py
# Written:  Ammarah Wakeel  email:ammarahwakeel9@gmail.com (UET, MAY 2026)
#
# Zama16b misaligned atomicity granule extension test generator.
# SPDX-License-Identifier: Apache-2.0
##################################

"""Zama16b extension test generator.

Verifies that misaligned loads, stores, and AMOs that do not cross a
naturally aligned 16-byte boundary do NOT raise a misaligned fault.
"""

from testgen.asm.helpers import comment_banner, write_sigupd
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.instructions.zilx import ZILX_INSTRUCTIONS, indexed_load
from testgen.priv.registry import add_priv_test_generator

# Each row: (mnemonic, access_size_bytes, is_fp, guard).
# `guard` is a complete preprocessor directive (e.g. "#ifdef X") or None.
# Contiguous rows sharing the same guard are wrapped in a single #if/#endif block.

_LOAD_OPS: list[tuple[str, int, bool, str | None]] = [
    # Integer loads (always present)
    ("lb", 1, False, None),
    ("lbu", 1, False, None),
    ("lh", 2, False, None),
    ("lhu", 2, False, None),
    ("lw", 4, False, None),
    # RV64-only integer loads
    ("lwu", 4, False, "#if __riscv_xlen == 64"),
    ("ld", 8, False, "#if __riscv_xlen == 64"),
    # Floating-point loads (fld only on RV64: the granule covers F/D/Q loads of at most XLEN bits)
    ("flh", 2, True, "#ifdef ZFH_SUPPORTED"),
    ("flw", 4, True, "#ifdef F_SUPPORTED"),
    ("fld", 8, True, "#if defined(D_SUPPORTED) && __riscv_xlen == 64"),
    ("lxh", 2, False, "#ifdef ZILX_SUPPORTED"),
    ("lxw", 4, False, "#ifdef ZILX_SUPPORTED"),
    ("lxhu", 2, False, "#ifdef ZILX_SUPPORTED"),
    ("lxsb", 1, False, "#ifdef ZILX_SUPPORTED"),
    ("lxsh", 2, False, "#ifdef ZILX_SUPPORTED"),
    ("lxsw", 4, False, "#ifdef ZILX_SUPPORTED"),
    ("lxsbu", 1, False, "#ifdef ZILX_SUPPORTED"),
    ("lxshu", 2, False, "#ifdef ZILX_SUPPORTED"),
    ("lxd", 8, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxwu", 4, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxsd", 8, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxswu", 4, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxsuwb", 1, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxsuwh", 2, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxsuww", 4, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxsuwd", 8, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxsuwbu", 1, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxsuwhu", 2, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
    ("lxsuwwu", 4, False, "#if defined(ZILX_SUPPORTED) && __riscv_xlen == 64"),
]

_STORE_OPS: list[tuple[str, int, bool, str | None]] = [
    # Integer stores (always present)
    ("sb", 1, False, None),
    ("sh", 2, False, None),
    ("sw", 4, False, None),
    # RV64-only integer store
    ("sd", 8, False, "#if __riscv_xlen == 64"),
    # Floating-point stores (fsd only on RV64: the granule covers F/D/Q stores of at most XLEN bits)
    ("fsh", 2, True, "#ifdef ZFH_SUPPORTED"),
    ("fsw", 4, True, "#ifdef F_SUPPORTED"),
    ("fsd", 8, True, "#if defined(D_SUPPORTED) && __riscv_xlen == 64"),
]

_AMO_OPS: list[tuple[str, int, str]] = [
    # Word AMOs (Zaamo)
    ("amoswap.w", 4, "#ifdef ZAAMO_SUPPORTED"),
    ("amoadd.w", 4, "#ifdef ZAAMO_SUPPORTED"),
    ("amoand.w", 4, "#ifdef ZAAMO_SUPPORTED"),
    ("amoor.w", 4, "#ifdef ZAAMO_SUPPORTED"),
    ("amoxor.w", 4, "#ifdef ZAAMO_SUPPORTED"),
    ("amomax.w", 4, "#ifdef ZAAMO_SUPPORTED"),
    ("amomaxu.w", 4, "#ifdef ZAAMO_SUPPORTED"),
    ("amomin.w", 4, "#ifdef ZAAMO_SUPPORTED"),
    ("amominu.w", 4, "#ifdef ZAAMO_SUPPORTED"),
    # Doubleword AMOs (Zaamo + RV64)
    ("amoswap.d", 8, "#if defined(ZAAMO_SUPPORTED) && __riscv_xlen == 64"),
    ("amoadd.d", 8, "#if defined(ZAAMO_SUPPORTED) && __riscv_xlen == 64"),
    ("amoand.d", 8, "#if defined(ZAAMO_SUPPORTED) && __riscv_xlen == 64"),
    ("amoor.d", 8, "#if defined(ZAAMO_SUPPORTED) && __riscv_xlen == 64"),
    ("amoxor.d", 8, "#if defined(ZAAMO_SUPPORTED) && __riscv_xlen == 64"),
    ("amomax.d", 8, "#if defined(ZAAMO_SUPPORTED) && __riscv_xlen == 64"),
    ("amomaxu.d", 8, "#if defined(ZAAMO_SUPPORTED) && __riscv_xlen == 64"),
    ("amomin.d", 8, "#if defined(ZAAMO_SUPPORTED) && __riscv_xlen == 64"),
    ("amominu.d", 8, "#if defined(ZAAMO_SUPPORTED) && __riscv_xlen == 64"),
    # Byte AMOs (Zaamo + Zabha)
    ("amoswap.b", 1, "#ifdef ZABHA_SUPPORTED"),
    ("amoadd.b", 1, "#ifdef ZABHA_SUPPORTED"),
    ("amoand.b", 1, "#ifdef ZABHA_SUPPORTED"),
    ("amoor.b", 1, "#ifdef ZABHA_SUPPORTED"),
    ("amoxor.b", 1, "#ifdef ZABHA_SUPPORTED"),
    ("amomax.b", 1, "#ifdef ZABHA_SUPPORTED"),
    ("amomaxu.b", 1, "#ifdef ZABHA_SUPPORTED"),
    ("amomin.b", 1, "#ifdef ZABHA_SUPPORTED"),
    ("amominu.b", 1, "#ifdef ZABHA_SUPPORTED"),
    # Halfword AMOs (Zaamo + Zabha)
    ("amoswap.h", 2, "#ifdef ZABHA_SUPPORTED"),
    ("amoadd.h", 2, "#ifdef ZABHA_SUPPORTED"),
    ("amoand.h", 2, "#ifdef ZABHA_SUPPORTED"),
    ("amoor.h", 2, "#ifdef ZABHA_SUPPORTED"),
    ("amoxor.h", 2, "#ifdef ZABHA_SUPPORTED"),
    ("amomax.h", 2, "#ifdef ZABHA_SUPPORTED"),
    ("amomaxu.h", 2, "#ifdef ZABHA_SUPPORTED"),
    ("amomin.h", 2, "#ifdef ZABHA_SUPPORTED"),
    ("amominu.h", 2, "#ifdef ZABHA_SUPPORTED"),
    # Compare-and-swap (Zaamo + Zacas)
    ("amocas.w", 4, "#ifdef ZACAS_SUPPORTED"),
    ("amocas.d", 8, "#ifdef ZACAS_SUPPORTED"),
    ("amocas.q", 16, "#if defined(ZACAS_SUPPORTED) && __riscv_xlen == 64"),
]


_SCRATCH_INIT_WORDS = [0x44556677, 0x00112233, 0x89ABCDEF, 0x01234567]
_SCRATCH_BYTES = b"".join(w.to_bytes(4, "little") for w in _SCRATCH_INIT_WORDS)


def _scratch_operand(offset: int, size: int) -> list[int]:
    """Value the scratch pattern holds at [offset, offset+size), low register first."""
    raw = int.from_bytes(_SCRATCH_BYTES[offset : offset + size], "little")
    if size == 16:
        return [raw & ((1 << 64) - 1), raw >> 64]
    if size == 4 and raw >> 31:
        raw -= 1 << 32  # amocas.w compares a sign-extended word
    return [raw]


def _emit_scratch_init(base_reg: int, data_reg: int) -> list[str]:
    """Re-initialize the 16-byte scratch region with a known distinct pattern."""
    out = [f"LA(x{base_reg}, scratch)   # reload base — init 16-byte region"]
    for i, word in enumerate(_SCRATCH_INIT_WORDS):
        out += [
            f"LI(x{data_reg}, 0x{word:08X})",
            f"sw x{data_reg}, {i * 4}(x{base_reg})",
        ]
    return out


def _size_coverpoint(size: int) -> str:
    return f"cp_zama16b_{size}byte"


def _emit_sig_dump(base_reg: int, check_reg: int, test_data: TestData) -> list[str]:
    """Dump all 16 bytes of scratch to the signature so modified bytes are visible."""
    out = []
    for i in range(0, 16, 4):
        out += [
            f"lw x{check_reg}, {i}(x{base_reg})   # read back bytes [{i}:{i + 3}]",
            write_sigupd(check_reg, test_data),
        ]
    return out


def _generate_load_tests(test_data: TestData) -> list[str]:
    """Generate per-instruction load tests."""
    covergroup = "Zama16b_cg"
    addr_reg, dest_reg, sentinel_reg, base_reg = test_data.int_regs.get_registers(4)
    index = test_data.int_regs.get_register()
    fp_reg = test_data.float_regs.get_register()  # allocate one FP reg for load result

    lines = [
        comment_banner(
            "cp_<mnemonic>_load",
            "Misaligned loads that stay within a 16-byte aligned window must not fault.\n"
            "Base address is 16-byte aligned; offsets sweep [0, 16 - access_size].",
        ),
        "",
        "# Align base address to 16 bytes",
        f"LA(x{base_reg}, scratch)          # load address of scratch region",
        f"LI(x{sentinel_reg}, 0xDEADBEEF)   # sentinel — overwritten by a successful load",
    ]

    prev_guard: str | None = None
    for mnemonic, size, is_fp, guard in _LOAD_OPS:
        if guard != prev_guard:
            if prev_guard is not None:
                lines.append("#endif")
            if guard is not None:
                lines.append(guard)
            prev_guard = guard

        bin_name = mnemonic.replace(".", "_")
        coverpoint = _size_coverpoint(size)

        for offset in range(16 - size + 1):
            lines.extend(
                [
                    "",
                    f"# {mnemonic} at offset {offset} (access [{offset}, {offset + size - 1}] within 16-byte window)",
                    f"addi x{addr_reg}, x{base_reg}, {offset}   # effective address = base + {offset}",
                    f"mv x{dest_reg}, x{sentinel_reg}       # preset dest with sentinel",
                    test_data.add_testcase(f"{bin_name}_off{offset}", coverpoint, covergroup),
                ]
            )
            if is_fp:
                storeback = mnemonic.replace("fl", "fs", 1)  # fp store instruction
                lines.extend(
                    [
                        f"{mnemonic} f{fp_reg}, 0(x{addr_reg})",
                        f"{storeback} f{fp_reg}, 0(x{base_reg})        # store FP result back to scratch",
                        f"lw x{dest_reg}, 0(x{base_reg})        # read back lower word as evidence",
                        write_sigupd(dest_reg, test_data),
                    ]
                )
            else:
                if mnemonic.startswith("lx"):
                    setup, load, cleanup = indexed_load(mnemonic, dest_reg, addr_reg, index)
                    # Set the index before the label so the testcase identifies the load.
                    label = lines.pop()
                    lines.extend([*setup, label, load, *cleanup, write_sigupd(dest_reg, test_data)])
                else:
                    lines.extend([f"{mnemonic} x{dest_reg}, 0(x{addr_reg})", write_sigupd(dest_reg, test_data)])

    if prev_guard is not None:
        lines.append("#endif")

    test_data.int_regs.return_registers([addr_reg, dest_reg, sentinel_reg, base_reg, index])
    test_data.float_regs.return_register(fp_reg)
    return lines


def _generate_store_tests(test_data: TestData) -> list[str]:
    """For each store instruction, sweep offsets [0, 16 - size]. The scratch region
    is re-initialized before each store; after each store all 16 bytes are written
    to the signature so the exact bytes modified by the store are visible.
    """
    covergroup = "Zama16b_cg"
    addr_reg, data_reg, check_reg, base_reg = test_data.int_regs.get_registers(4)
    fp_reg = test_data.float_regs.get_register()

    lines = [
        comment_banner(
            "cp_<mnemonic>_store",
            "Misaligned stores that stay within a 16-byte aligned window must not fault.\n"
            "Base address is 16-byte aligned; offsets sweep [0, 16 - access_size].\n"
            "Scratch is re-initialized before each store; all 16 bytes are signed out\n"
            "so the exact modified bytes are visible in the signature.",
        ),
        "",
    ]

    prev_guard: str | None = None
    last_fp_preload_guard: str | None = None
    for mnemonic, size, is_fp, guard in _STORE_OPS:
        if guard != prev_guard:
            if prev_guard is not None:
                lines.append("#endif")
            if guard is not None:
                lines.append(guard)
            prev_guard = guard

        bin_name = mnemonic.replace(".", "_")
        coverpoint = _size_coverpoint(size)

        # FP needs a value preloaded into f{fp_reg} once per guard block (matches the FP store width).
        if is_fp and guard != last_fp_preload_guard:
            preload = mnemonic.replace("fs", "fl", 1)
            lines += [
                f"LA(x{base_reg}, scratch)",
                f"LI(x{data_reg}, 0xA5A5A5A5)",
                f"sw x{data_reg}, 0(x{base_reg})",
                f"{preload} f{fp_reg}, 0(x{base_reg})  # f{fp_reg} holds store pattern",
            ]
            last_fp_preload_guard = guard

        for offset in range(16 - size + 1):
            lines.append(
                f"# {mnemonic} at offset {offset} (access [{offset}, {offset + size - 1}] within 16-byte window)"
            )

            # Re-initialize scratch so each testcase starts from a known state
            lines.extend(_emit_scratch_init(base_reg, data_reg))

            # Compute effective address after re-init (base_reg is reloaded inside _emit_scratch_init)
            lines.append(f"addi x{addr_reg}, x{base_reg}, {offset}   # effective address = base + {offset}")

            if is_fp:
                lines.extend(
                    [
                        test_data.add_testcase(f"{bin_name}_off{offset}", coverpoint, covergroup),
                        f"{mnemonic} f{fp_reg}, 0(x{addr_reg})",
                    ]
                )
            else:
                lines.extend(
                    [
                        f"LI(x{data_reg}, 0xA5A5A5A5)   # value to store",
                        test_data.add_testcase(f"{bin_name}_off{offset}", coverpoint, covergroup),
                        f"{mnemonic} x{data_reg}, 0(x{addr_reg})",
                    ]
                )

            # Dump all 16 bytes to signature — shows exactly which bytes the store touched
            lines.extend(_emit_sig_dump(base_reg, check_reg, test_data))

    if prev_guard is not None:
        lines.append("#endif")

    test_data.int_regs.return_registers([addr_reg, data_reg, check_reg, base_reg])
    test_data.float_regs.return_register(fp_reg)
    return lines


def _generate_amo_tests(test_data: TestData) -> list[str]:
    """
    AMOs have no immediate offset — the address is in rs1 directly.
    Base address is 16-byte aligned; rs1 is set to base + offset for
    each offset in [0, 16 - size]. Scratch is re-initialized before each
    AMO testcase; all 16 bytes are written to the signature afterward so
    the exact bytes modified are visible.
    Note: atomicity under concurrent masters is NOT verified here.
    """
    covergroup = "Zama16b_cg"

    # amocas.q operates on register pairs: its rd and rs2 must be EVEN-numbered
    # registers (each names the pair reg, reg+1), otherwise the assembler
    # rejects the operands. Allocate pairs before scalar registers so both pairs
    # remain available in the limited privileged register set.
    src_reg = test_data.int_regs.get_register_pair()
    dest_reg = test_data.int_regs.get_register_pair()
    addr_reg, base_reg = test_data.int_regs.get_registers(2)

    lines = [
        comment_banner(
            "cp_<mnemonic>_amo",
            "Misaligned AMOs that stay within a 16-byte aligned window must not fault.\n"
            "Base address is 16-byte aligned; offsets sweep [0, 16 - access_size].\n"
            "Scratch is re-initialized before each AMO; all 16 bytes are signed out\n"
            "so the exact bytes modified by the AMO are visible in the signature.\n"
            "Note: atomicity under concurrent masters is NOT verified here.",
        ),
        "",
    ]

    prev_guard: str | None = None
    for mnemonic, size, guard in _AMO_OPS:
        if guard != prev_guard:
            if prev_guard is not None:
                lines.append("#endif")
            if guard is not None:
                lines.append(guard)
            prev_guard = guard

        bin_name = mnemonic.replace(".", "_")
        coverpoint = _size_coverpoint(size)

        for offset in range(16 - size + 1):
            lines.append(
                f"# {mnemonic} at offset {offset} (access [{offset}, {offset + size - 1}] within 16-byte window)"
            )

            # Re-initialize scratch with known distinct pattern before each AMO
            lines.extend(_emit_scratch_init(base_reg, src_reg))

            # Compute effective address after re-init
            setup = [
                f"addi x{addr_reg}, x{base_reg}, {offset}   # effective address = base + {offset}",
                f"LI(x{src_reg}, 0xABC)                      # value AMO will write into memory",
            ]
            # amocas.d on RV32 and amocas.q on RV64 take register pairs
            pair = "#if __riscv_xlen == 32" if mnemonic == "amocas.d" else None
            if size == 16:
                setup.append(f"LI(x{src_reg + 1}, 0xDEF)                  # upper half of the 128-bit source")
            elif pair:
                setup += [
                    pair,
                    f"LI(x{src_reg + 1}, 0xDEF)                  # upper half of the 64-bit source",
                    "#else",
                    f"LI(x{src_reg}, 0xDEF00000ABC)              # same 64-bit source as the RV32 pair",
                    "#endif",
                ]
            if mnemonic.startswith("amocas"):
                # amocas compares rd against memory, so preload it with the scratch
                # pattern; otherwise the compare fails and nothing is written
                compare = _scratch_operand(offset, size)
                if pair:
                    value = compare[0]
                    setup += [
                        pair,
                        f"LI(x{dest_reg}, {value & 0xFFFFFFFF:#x})   # amocas compare operand, low word",
                        f"LI(x{dest_reg + 1}, {value >> 32:#x})   # amocas compare operand, high word",
                        "#else",
                        f"LI(x{dest_reg}, {value:#x})   # amocas compare operand",
                        "#endif",
                    ]
                else:
                    for k, value in enumerate(compare):
                        setup.append(f"LI(x{dest_reg + k}, {value:#x})   # amocas compare operand")
            setup.extend(
                [
                    test_data.add_testcase(f"{bin_name}_off{offset}", coverpoint, covergroup),
                    f"{mnemonic} x{dest_reg}, x{src_reg}, (x{addr_reg})",
                ]
            )
            lines.extend(setup)

            # Dump all 16 bytes to signature — shows exactly which bytes the AMO touched
            lines.append(write_sigupd(dest_reg, test_data))
            if size == 16:
                lines.append(write_sigupd(dest_reg + 1, test_data))
            elif pair:
                lines += [pair, write_sigupd(dest_reg + 1, test_data), "#endif"]
            lines.extend(_emit_sig_dump(base_reg, dest_reg, test_data))

    if prev_guard is not None:
        lines.append("#endif")

    test_data.int_regs.return_registers([addr_reg, base_reg])
    test_data.int_regs.return_register_pair(src_reg)
    test_data.int_regs.return_register_pair(dest_reg)
    return lines


@add_priv_test_generator(
    "Zama16b",
    required_extensions=["Zama16b"],
    march_extensions=["Zaamo", "Zabha", "Zacas", "F", "D", "Zfh"],
)
def make_zama16b(test_data: TestData) -> list[TestChunk]:
    """Generate tests for Zama16b misaligned atomicity granule extension."""
    test_chunks: list[TestChunk] = []
    tc = test_data.begin_test_chunk()
    tc.code.extend(_generate_load_tests(test_data))
    tc.code.extend(_generate_store_tests(test_data))
    tc.code.extend(_generate_amo_tests(test_data))
    test_chunks.append(test_data.end_test_chunk())
    return test_chunks
