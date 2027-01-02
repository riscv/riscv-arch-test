##################################
# priv/extensions/sv/Sv_ExceptionsV.py
#
# Sv_ExceptionsV: vector store page faults on adjacent writable and read-only pages.
# SPDX-License-Identifier: Apache-2.0
##################################

"""Vector store page faults on adjacent writable and read-only pages."""

from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk, trap_sigupd_count
from testgen.priv.extensions.sv.generate import SvRegs, begin_sv_test, end_sv_test
from testgen.priv.extensions.sv.page_tables import SV32, SV39, PteFlags, SvMode, create_page_mapping, lower_table_data
from testgen.priv.registry import add_priv_test_generator
from testgen.priv.vector_store_fault import STORE_FAULT, VECTOR_DEFINES, multi_fault_stores

_DEFINES = ["#define BOOT_TO_SMODE", *VECTOR_DEFINES]


def _vector_store(test_data: TestData, sv: SvMode, vl: int) -> TestChunk:
    regs = SvRegs.allocate(test_data)
    chunk = begin_sv_test(
        test_data,
        regs,
        sv,
        "Smode",
        f"ExceptionsV_{sv.name}_store_vl{vl}",
        coverpoint=STORE_FAULT,
        sig_init=None,
    )
    chunk.code.extend(
        [
            *create_page_mapping(
                sv,
                virtual_address="(va_data - 4096)",
                physical_address="writable",
                leaf_level=0,
                leaf_flags=PteFlags(execute=False),
            ),
            *create_page_mapping(sv, leaf_level=0, leaf_flags=PteFlags(write=False, execute=False)),
            "sfence.vma",
            f"LI(x{regs.addr}, va_data)",
            *multi_fault_stores(test_data, "Sv_ExceptionsV_cg", vl, regs.addr, regs.value, regs.load),
        ]
    )
    chunk.raw_data.extend(
        [".p2align 12", "writable:", ".zero 4096", "rvtest_data_1:", ".zero 4096", *lower_table_data(sv)]
    )
    chunk.trap_sigupd_count = trap_sigupd_count(2)
    return end_sv_test(test_data, regs)


@add_priv_test_generator(
    "Sv", required_extensions=["Sv32", "Zve32x"], march_extensions=["Zve32x"], extra_defines=_DEFINES
)
def make_exceptions_sv32_v(test_data: TestData) -> list[TestChunk]:
    return [_vector_store(test_data, SV32, 4)]


@add_priv_test_generator(
    "Sv", required_extensions=["Sv39", "Zve32x"], march_extensions=["Zve32x"], extra_defines=_DEFINES
)
def make_exceptions_sv39_v(test_data: TestData) -> list[TestChunk]:
    return [_vector_store(test_data, SV39, 4)]


@add_priv_test_generator(
    "Sv",
    required_extensions=["Sv32", "Zve32x"],
    march_extensions=["Zve32x"],
    extra_defines=_DEFINES,
    params=["VLEN: '>=128'"],
)
def make_exceptions_sv32_v_long(test_data: TestData) -> list[TestChunk]:
    return [_vector_store(test_data, SV32, 25)]


@add_priv_test_generator(
    "Sv",
    required_extensions=["Sv39", "Zve32x"],
    march_extensions=["Zve32x"],
    extra_defines=_DEFINES,
    params=["VLEN: '>=128'"],
)
def make_exceptions_sv39_v_long(test_data: TestData) -> list[TestChunk]:
    return [_vector_store(test_data, SV39, 25)]
