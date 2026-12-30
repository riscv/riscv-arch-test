##################################
# priv/extensions/pmp/Zaamo.py
#
# PMP Zaamo: PMP enforcement of atomic memory operations.
# SPDX-License-Identifier: Apache-2.0
##################################

"""PMP Zaamo group: WR bits control every Zaamo atomic memory operation."""

from testgen.asm.helpers import comment_banner
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.pmp.helpers import (
    LOCKED_LXWR_CASES,
    NAPOT_REGION_BYTES,
    lxwr_parts,
    lxwr_walk_body,
    make_exec_region,
)
from testgen.priv.extensions.pmp.probes import (
    gen_amo,
)
from testgen.priv.registry import add_priv_test_generator


def _make_cfg_wr_chunks(test_data: TestData, amode: str) -> list[TestChunk]:
    tor = "_tor" if amode == "tor" else ""
    cross = f"cp_cfg_RW{tor}"
    chunks = []
    for name, cases, first in lxwr_parts(f"Zaamo_cfg_wr{tor}", LOCKED_LXWR_CASES, amode):
        chunk = test_data.begin_test_chunk(name)
        chunk.section_header = comment_banner(
            cross, f"Every AMO against a locked {amode.upper()} region with each legal XWR."
        )
        chunk.code.extend(
            lxwr_walk_body(test_data, cases, amode, gen_amo, cross, first=first, tor_bytes=NAPOT_REGION_BYTES)
        )
        chunk.raw_data.extend(make_exec_region(pad=None))
        chunks.append(test_data.end_test_chunk())
    return chunks


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Zaamo", "Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_NAPOT_SUPPORTED: true"],
)
def make_pmpzaamo(test_data: TestData) -> list[TestChunk]:
    return _make_cfg_wr_chunks(test_data, "napot")


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Zaamo", "Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_TOR_SUPPORTED: true"],
)
def make_pmpzaamo_tor(test_data: TestData) -> list[TestChunk]:
    return _make_cfg_wr_chunks(test_data, "tor")
