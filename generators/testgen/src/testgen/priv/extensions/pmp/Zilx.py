# SPDX-License-Identifier: Apache-2.0

"""PMP enforcement for Zilx indexed loads."""

from testgen.asm.helpers import comment_banner, indexed_load, write_sigupd
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.pmp.helpers import LOCKED_LXWR_CASES, REGION_BLOBS, lxwr_walk_body
from testgen.priv.extensions.pmp.probes import Cross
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


def _gen_zilx(test_data: TestData, case: str, coverpoint: Cross, region: str) -> list[str]:
    lines: list[str] = []
    addr, result, index = test_data.int_regs.get_registers(3)
    lines.append("#ifdef ZILX_SUPPORTED")
    for instruction in ZILX_LOAD_OPS:
        if instruction.endswith(("d", "wu")) or instruction.startswith("lxsuw"):
            lines.append("#if __riscv_xlen == 64")
        setup, load, cleanup = indexed_load(instruction, result, addr, index)
        lines.extend(
            [
                f"LA(x{addr}, {region})",
                f"LI(x{result}, 0xB0BACAFE)",
                *setup,
                test_data.add_testcase(f"{case}_{instruction}", "cp_cfg_R", "PMP_Zilx_cg"),
                load,
                *cleanup,
                write_sigupd(result, test_data),
            ]
        )
        if instruction.endswith(("d", "wu")) or instruction.startswith("lxsuw"):
            lines.append("#endif")
    lines.append("#endif")
    test_data.int_regs.return_registers([addr, result, index])
    return lines


@add_priv_test_generator(
    "PMP",
    required_extensions=["Zilx", "Sm"],
    extra_defines=["#define BOOT_TO_MMODE"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_NAPOT_SUPPORTED: true"],
)
def make_pmp_zilx(test_data: TestData) -> list[TestChunk]:
    chunk = test_data.begin_test_chunk("Zilx_cfg_r")
    chunk.section_header = comment_banner("cp_cfg_R", "Locked NAPOT permissions govern indexed loads")
    chunk.code.extend(lxwr_walk_body(test_data, LOCKED_LXWR_CASES, "napot", _gen_zilx, "cp_cfg_R"))
    chunk.raw_data.extend(REGION_BLOBS["napot_pad"])
    return [test_data.end_test_chunk()]
