##################################
# priv/extensions/pmp/F.py
#
# PMP F: PMP enforcement of floating-point loads and stores.
# SPDX-License-Identifier: Apache-2.0
##################################

"""PMP F group: WR bits control every width of floating-point load and store."""

from testgen.asm.helpers import comment_banner
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.pmp.helpers import (
    LOCKED_LXWR_CASES,
    NAPOT_REGION_BYTES,
    REGION_BLOBS,
    lxwr_parts,
    lxwr_walk_body,
)
from testgen.priv.extensions.pmp.probes import (
    cross_by_access,
    gen_float,
)
from testgen.priv.registry import add_priv_test_generator


def _make_cfg_wr_chunks(test_data: TestData, amode: str) -> list[TestChunk]:
    tor = "_tor" if amode == "tor" else ""
    crosses = cross_by_access(load=f"cp_cfg_R{tor}", store=f"cp_cfg_W{tor}")
    chunks = []
    for name, cases, first in lxwr_parts(f"F_cfg_wr{tor}", LOCKED_LXWR_CASES, amode):
        chunk = test_data.begin_test_chunk(name)
        chunk.section_header = comment_banner(
            f"cp_cfg_R{tor} and cp_cfg_W{tor}",
            f"Every floating-point load and store width against a locked {amode.upper()} region with each legal XWR.",
        )
        chunk.code.extend(
            lxwr_walk_body(test_data, cases, amode, gen_float, crosses, first=first, tor_bytes=NAPOT_REGION_BYTES)
        )
        # The NAPOT pad keeps the region 8-byte aligned at every grain, so fld and fsd stay naturally aligned.
        chunk.raw_data.extend(REGION_BLOBS["napot_pad"])
        chunks.append(test_data.end_test_chunk())
    return chunks


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["F", "Sm"],
    march_extensions=["F", "D", "Zfhmin"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_NAPOT_SUPPORTED: true"],
)
def make_pmpf(test_data: TestData) -> list[TestChunk]:
    return _make_cfg_wr_chunks(test_data, "napot")


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["F", "Sm"],
    march_extensions=["F", "D", "Zfhmin"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_TOR_SUPPORTED: true"],
)
def make_pmpf_tor(test_data: TestData) -> list[TestChunk]:
    return _make_cfg_wr_chunks(test_data, "tor")
