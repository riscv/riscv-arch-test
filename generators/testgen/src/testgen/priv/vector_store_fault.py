##################################
# priv/vector_store_fault.py
#
# Shared strided vector store multi-fault generation for the PMP and Sv tests.
# SPDX-License-Identifier: Apache-2.0
##################################

"""Strided stores to a read-only region shared by the PMP and Sv tests."""

from testgen.asm.helpers import write_sigupd
from testgen.data.state import TestData

VECTOR_DEFINES = ["#define RVTEST_VECTOR", "#define RVTEST_SEW 0", "#define VDSEW 0"]
STORE_FAULT = "cp_vstore_multi_fault"


def multi_fault_stores(test_data: TestData, group: str, vl: int, addr: int, stride: int, temp: int) -> list[str]:
    """Start at or four bytes before the read-only boundary in addr.

    Every element from the boundary onwards targets a distinct forbidden halfword.
    The trap signature checks xepc, xcause and xtval. Read vstart and vl after
    the trap, before the next vector instruction can reset vstart.
    """
    source = test_data.vec_regs.get_register(lmul=4)
    lines = [f"LI(x{stride}, 2)"]
    for first in (0, 2):
        prefix = 2 * first
        if prefix:
            lines.extend([f"addi x{addr}, x{addr}, -{prefix}", f"sw zero, 0(x{addr})"])
        lines.extend(
            [
                f"vsetivli x{temp}, {vl}, e16, m4, tu, mu",
                f"vid.v v{source}",
                f"vadd.vi v{source}, v{source}, 1",
                test_data.add_testcase(f"element{first}_vl{vl}", STORE_FAULT, group),
                f"vsse16.v v{source}, (x{addr}), x{stride}",
                write_sigupd(None, test_data, "vstart"),
                "csrw vstart, zero",
                f"csrr x{temp}, vl",
                write_sigupd(temp, test_data),
            ]
        )
        # Element i stores i + 1, so the writable prefix must contain the
        # stored values in element order. Every halfword in the read-only
        # region must still be zero, including the last element.
        for offset in range(0, 2 * vl, 4):
            load = "lhu" if offset + 2 == 2 * vl else "lw"
            lines.extend([f"{load} x{temp}, {offset}(x{addr})", write_sigupd(temp, test_data)])
    test_data.vec_regs.return_register(source)
    return lines
