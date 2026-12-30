##################################
# priv/extensions/exceptions/ExceptionsZilx.py
#
# Zilx extension exception test generator.
# SPDX-License-Identifier: Apache-2.0
##################################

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
        "cp_load_address_misaligned, cp_load_access_fault",
        "Indexed loads from scratch offsets and inaccessible addresses",
    )
    addr, index, result = test_data.int_regs.get_registers(3)
    for coverpoint, address_setup, offsets in (
        ("cp_load_access_fault", f"LI_FIXED_LEN(x{addr}, RVMODEL_ACCESS_FAULT_ADDRESS_LOAD)", (0,)),
        ("cp_load_address_misaligned", f"LA(x{addr}, scratch)", range(8)),
    ):
        access_fault = coverpoint == "cp_load_access_fault"
        if access_fault:
            chunk.code.append("#ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD")
        for mnemonic in ZILX_LOAD_OPS:
            rv64_only = mnemonic.endswith(("d", "wu")) or mnemonic.startswith("lxsuw")
            if rv64_only:
                chunk.code.append("#if __riscv_xlen == 64")
            for dest in (0, result):
                destination = "nonzero" if dest else "x0"
                for offset in offsets:
                    name = f"{mnemonic}_{destination}" if access_fault else f"{mnemonic}_offset_{offset}_{destination}"
                    chunk.code.append(address_setup)
                    if dest != 0:
                        chunk.code.append(f"LI(x{dest}, 0xB0BACAFE)")
                    setup, load, cleanup = indexed_load(mnemonic, dest, addr, index, offset)
                    chunk.code.extend(
                        [
                            *setup,
                            test_data.add_testcase(name, coverpoint, "Exceptions_Zilx_cg"),
                            load,
                            *cleanup,
                            write_sigupd(dest, test_data),
                        ]
                    )
            if rv64_only:
                chunk.code.append("#endif")
        if access_fault:
            chunk.code.append("#endif")
    chunk.trap_sigupd_count = trap_sigupd_count(chunk.num_testcases)
    test_data.int_regs.return_registers([addr, index, result])
    return [test_data.end_test_chunk()]
