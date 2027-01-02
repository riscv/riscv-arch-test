##################################
# priv/extensions/pmp/V.py
#
# PMP V: PMP enforcement of S-mode vector stores in Bare mode.
# SPDX-License-Identifier: Apache-2.0
##################################

"""PMP enforcement of S-mode vector stores in Bare mode."""

from testgen.asm.helpers import comment_banner
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk, trap_sigupd_count
from testgen.priv.extensions.pmp import helpers as pmp
from testgen.priv.registry import add_priv_test_generator
from testgen.priv.vector_store_fault import STORE_FAULT, VECTOR_DEFINES, multi_fault_stores

_PARAMS = ["NUM_PMP_ENTRIES: '>1'", "PMP_NAPOT_SUPPORTED: true"]
_DEFINES = ["#define BOOT_TO_MMODE", *VECTOR_DEFINES]


def _vector_store(test_data: TestData, vl: int) -> TestChunk:
    chunk = test_data.begin_test_chunk(f"V_store_vl{vl}")
    chunk.section_header = comment_banner(STORE_FAULT, "S-mode strided stores into a read-only NAPOT region.")
    addr, stride, temp = test_data.int_regs.get_registers(3)
    chunk.code.extend(
        [
            *pmp.napot_mask_defines(min_granularity=12),
            "csrw pmpcfg0, zero",
            f"RVTEST_PMP_SET_BACKGROUND x{temp}",
            *pmp.set_pmpaddr("napot", 0, "readonly"),
            *pmp.set_pmpcfg(0, "(PMP_R | PMP_NAPOT)"),
            "RVTEST_SFENCE_VMA_IF_SUPPORTED",
            "RVTEST_TSBI_GOTO_SMODE",
            f"LA(x{addr}, readonly)",
            *multi_fault_stores(test_data, "PMP_V_cg", vl, addr, stride, temp),
            "RVTEST_TSBI_GOTO_MMODE",
        ]
    )
    # Keep both the writable prefix and the entire NAPOT region inside the image.
    chunk.raw_data.extend([".word 0", ".p2align PMP_REGION_SHIFT", "readonly:", ".zero (1 << PMP_REGION_SHIFT)"])
    chunk.trap_sigupd_count = trap_sigupd_count(2)
    test_data.int_regs.return_registers([addr, stride, temp])
    return test_data.end_test_chunk()


@add_priv_test_generator("PMP", required_extensions=["S", "Sm", "Zve32x"], extra_defines=_DEFINES, params=_PARAMS)
def make_pmp_v(test_data: TestData) -> list[TestChunk]:
    return [_vector_store(test_data, 4)]


@add_priv_test_generator(
    "PMP",
    required_extensions=["S", "Sm", "Zve32x"],
    extra_defines=_DEFINES,
    params=[*_PARAMS, "VLEN: '>=128'"],
)
def make_pmp_v_long(test_data: TestData) -> list[TestChunk]:
    return [_vector_store(test_data, 25)]
