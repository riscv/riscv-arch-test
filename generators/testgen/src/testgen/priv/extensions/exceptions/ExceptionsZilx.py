# SPDX-License-Identifier: Apache-2.0

"""Zilx load faults and destination preservation."""

from testgen.asm.helpers import comment_banner, indexed_load, write_sigupd
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk, trap_sigupd_count
from testgen.priv.registry import add_priv_test_generator

ZILX_LOAD_OPS = (
    "lxh",
    "lxw",
    "lxd",
    "lxhu",
    "lxwu",
    "lxsb",
    "lxsh",
    "lxsw",
    "lxsd",
    "lxsbu",
    "lxshu",
    "lxswu",
    "lxsuwb",
    "lxsuwh",
    "lxsuww",
    "lxsuwd",
    "lxsuwbu",
    "lxsuwhu",
    "lxsuwwu",
)


@add_priv_test_generator("Exceptions", required_extensions=["Zilx", ["Sm", "U"]])
def make_exceptions_zilx(test_data: TestData) -> list[TestChunk]:
    chunk = test_data.begin_test_chunk("Zilx")
    chunk.section_header = comment_banner(
        "cp_load_fault, cp_rd_not_updated", "Indexed loads retain destinations on faults"
    )
    addr, index, result = test_data.int_regs.get_registers(3)
    for mnemonic in ZILX_LOAD_OPS:
        if mnemonic.endswith(("d", "wu")) or mnemonic.startswith("lxsuw"):
            chunk.code.append("#if __riscv_xlen == 64")
        for dest in (0, result):
            for fault in ("access_fault", "misaligned"):
                if fault == "misaligned" and mnemonic.removesuffix("u").endswith("b"):
                    continue
                if fault == "access_fault":
                    chunk.code.extend(
                        [
                            "#ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD",
                            f"LI_FIXED_LEN(x{addr}, RVMODEL_ACCESS_FAULT_ADDRESS_LOAD)",
                        ]
                    )
                    offset = 0
                else:
                    chunk.code.append(f"LA(x{addr}, scratch)")
                    offset = 1
                if dest:
                    chunk.code.append(f"LI(x{dest}, 0xB0BACAFE)")
                setup, load, cleanup = indexed_load(mnemonic, dest, addr, index, offset)
                name = f"{mnemonic}_{fault}_{'nonzero' if dest else 'x0'}"
                chunk.code.extend(
                    [*setup, test_data.add_testcase(name, "cp_load_fault", "Exceptions_Zilx_cg"), load, *cleanup]
                )
                if dest:
                    chunk.code.append(write_sigupd(dest, test_data))
                if fault == "access_fault":
                    chunk.code.append("#endif")
        if mnemonic.endswith(("d", "wu")) or mnemonic.startswith("lxsuw"):
            chunk.code.append("#endif")
    chunk.trap_sigupd_count = trap_sigupd_count(4 * len(ZILX_LOAD_OPS))
    test_data.int_regs.return_registers([addr, index, result])
    return [test_data.end_test_chunk()]
