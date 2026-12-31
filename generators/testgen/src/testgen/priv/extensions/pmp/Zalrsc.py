##################################
# priv/extensions/pmp/Zalrsc.py
#
# PMP Zalrsc: PMP enforcement of load-reserved / store-conditional.
# SPDX-License-Identifier: Apache-2.0
##################################

"""PMP Zalrsc group: WR bits control LR/SC at every supported width."""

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
    gen_lrsc,
    gen_lrsc_success,
)
from testgen.priv.registry import add_priv_test_generator


def _make_cfg_wr_chunks(test_data: TestData, amode: str) -> list[TestChunk]:
    tor = "_tor" if amode == "tor" else ""
    cross = f"cp_cfg_RW{tor}"
    generators = {lxwr: gen_lrsc_success if lxwr in ("1011", "1111") else gen_lrsc for lxwr, _ in LOCKED_LXWR_CASES}
    chunks = []
    for name, cases, first in lxwr_parts(f"Zalrsc_cfg_wr{tor}", LOCKED_LXWR_CASES, amode):
        chunk = test_data.begin_test_chunk(name)
        chunk.section_header = comment_banner(
            cross, f"LR/SC pairs against a locked {amode.upper()} region with each legal XWR."
        )
        chunk.code.extend(
            lxwr_walk_body(test_data, cases, amode, generators, cross, first=first, tor_bytes=NAPOT_REGION_BYTES)
        )
        chunk.raw_data.extend(make_exec_region(pad=None))
        chunks.append(test_data.end_test_chunk())
    return chunks


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Zalrsc", "Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_NAPOT_SUPPORTED: true"],
)
def make_pmpzalrsc(test_data: TestData) -> list[TestChunk]:
    return _make_cfg_wr_chunks(test_data, "napot")


@add_priv_test_generator(
    "PMP",
    extra_defines=["#define BOOT_TO_MMODE"],
    required_extensions=["Zalrsc", "Sm"],
    params=["NUM_PMP_ENTRIES: '>0'", "PMP_TOR_SUPPORTED: true"],
)
def make_pmpzalrsc_tor(test_data: TestData) -> list[TestChunk]:
    return _make_cfg_wr_chunks(test_data, "tor")
