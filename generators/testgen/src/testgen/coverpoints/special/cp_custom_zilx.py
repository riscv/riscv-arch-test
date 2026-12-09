# SPDX-License-Identifier: Apache-2.0

"""Indexed-load register overlaps and zero bases."""

from testgen.asm.helpers import write_sigupd
from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk


def _shared_index(instr_type: str, size: int, target: int, index: int, xlen: int) -> list[str]:
    """Solve index + scaled-index = target using modular arithmetic."""
    scale = 0 if instr_type == "XL" else size.bit_length() - 1
    if scale == 0:
        lines = [f"srli x{index}, x{target}, 1"]
    else:
        bits = 32 if instr_type == "XLUW" else xlen
        inverse = pow(1 + size, -1, 1 << bits)
        lines = [f"addi x{index}, x{target}, 0"]
        for bit in bin(inverse)[3:]:
            lines.append(f"slli x{index}, x{index}, 1")
            if bit == "1":
                lines.append(f"add x{index}, x{index}, x{target}")
    if instr_type == "XLUW":
        lines.extend([f"slli x{index}, x{index}, 32", f"srli x{index}, x{index}, 32"])
        if scale:
            lines.append(f"slli x{index}, x{index}, {scale}")
        lines.append(f"sub x{index}, x{target}, x{index}")
    return lines


@add_coverpoint_generator("cp_custom_zilx")
def make_custom_zilx(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Use known addresses when indexed-load source registers overlap."""
    size = {"b": 1, "h": 2, "w": 4, "d": 8}[instr_name.removesuffix("u")[-1]]
    scale = 0 if instr_type == "XL" else size.bit_length() - 1
    target, index, dest, temp = test_data.int_regs.get_registers(4, exclude_regs=[0])
    chunk = test_data.begin_test_chunk()
    chunk.code.extend(
        [
            f"LA(x{target}, scratch)",
            f"LI(x{temp}, {0xFEDCBA9889ABCDEF & ((1 << test_data.xlen) - 1):#x})",
            f"SREG x{temp}, 0(x{target})",
        ]
    )
    for name, rd in (("shared_sources", dest), ("shared_all", index)):
        chunk.code.extend(
            [
                *_shared_index(instr_type, size, target, index, test_data.xlen),
                test_data.add_testcase(name, coverpoint),
                f"{instr_name} x{rd}, (x{index}), x{index}",
                write_sigupd(rd, test_data),
            ]
        )
    skip = f"zilx_zero_base_skip_{test_data.test_count}"
    if instr_type == "XLUW":
        # A zero base can address only the range reachable from a 32-bit index.
        chunk.code.extend([f"srli x{temp}, x{target}, {32 + scale}", f"bnez x{temp}, {skip}"])
    chunk.code.append(f"srli x{index}, x{target}, {scale}")
    if instr_type == "XLUW":
        chunk.code.extend([f"LI(x{temp}, 0xa5a5a5a500000000)", f"or x{index}, x{index}, x{temp}"])
    chunk.code.extend(
        [
            test_data.add_testcase("zero_base", coverpoint),
            f"{instr_name} x{dest}, (x0), x{index}",
            write_sigupd(dest, test_data),
        ]
    )
    if instr_type == "XLUW":
        chunk.code.append(f"{skip}:")
    test_data.int_regs.return_registers([target, index, dest, temp])
    return [test_data.end_test_chunk()]
