##################################
# priv/extensions/sv/Svpbmt.py
#
# Svpbmt page-based memory-type tests.
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: Apache-2.0
##################################

"""Generate Svpbmt leaf and non-leaf PTE tests."""

from testgen.asm.tsbi import tsbi_call
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.sv.access import Crosses, add_rwx_test, cross_names
from testgen.priv.extensions.sv.generate import SvRegs, begin_sv_test, end_sv_test, sv_data
from testgen.priv.extensions.sv.page_tables import SV39, SV48, SV57, PteFlags, SvMode, create_page_mapping
from testgen.priv.registry import add_priv_test_generator

# The PBMT encodings of a leaf: (bits, description, reserved)
PBMT_ENCODINGS = (("(1 << 61)", "PBMT=1", False), ("(2 << 61)", "PBMT=2", False), ("(3 << 61)", "PBMT=3", True))


def svpbmt_flush(reg: int, label: str) -> list[str]:
    """Separate accesses to ``label`` with different cacheability attributes, using x``reg`` for its address.

    fence iorw, iorw; cbo.flush; fence iorw, iorw prevents loss of coherence and of memory ordering. Without
    Zicbom there is no cbo.flush, and only the fence is emitted.
    """
    return [
        "fence iorw, iorw",
        "#ifdef ZICBOM_SUPPORTED",
        f"LA(x{reg}, {label})",
        ".option push",
        ".option arch, +zicbom",
        f"cbo.flush (x{reg})",
        ".option pop",
        "fence iorw, iorw",
        "#endif",
    ]


def _crosses(prefix: str, mode: str) -> Crosses:
    m = mode[0].lower()
    return Crosses("Svpbmt_cg", f"{prefix}_write_{m}", f"{prefix}_read_{m}", f"{prefix}_exec_{m}")


def _begin_test(test_data: TestData, regs: SvRegs, sv: SvMode, mode: str, topic: str, banner: str) -> TestChunk:
    return begin_sv_test(
        test_data,
        regs,
        sv,
        mode,
        f"{sv.name}_{topic}_{mode}",
        coverpoint=banner,
        setup_asm=(f"LI(x{regs.scratch}, MENVCFG_PBMTE)", tsbi_call(f"csrs menvcfg, x{regs.scratch}")),
    )


def _finish_test(test_data: TestData, sv: SvMode, regs: SvRegs) -> TestChunk:
    assert test_data.test_chunk is not None
    test_data.test_chunk.raw_data.extend(sv_data(sv, regs))
    return end_sv_test(test_data, regs)


def _make_leaf_tests(test_data: TestData, sv: SvMode, mode: str) -> TestChunk:
    regs = SvRegs.allocate(test_data)
    legal, reserved = _crosses("leaf_PTE_pbmt", mode), _crosses("leaf_PTE_pbmt_reserved_enc", mode)
    chunk = _begin_test(test_data, regs, sv, mode, "Svpbmt", cross_names(legal, reserved))
    umode = mode == "Umode"
    number = 0
    for level in sv.levels_desc:
        for bits, description, guarded in PBMT_ENCODINGS:
            number += 1
            permissions = PteFlags(user=umode, extra=(bits,))
            if guarded:
                chunk.code.append("#ifdef S1P12P0_OR_LATER_SUPPORTED")
            chunk.code.extend(
                [
                    f"// Test case {number}: {description} leaf PTE",
                    *svpbmt_flush(regs.scratch, "rvtest_data_1"),
                    *create_page_mapping(sv, leaf_level=level, leaf_flags=permissions),
                    "sfence.vma",
                    "",
                    *add_rwx_test(
                        test_data,
                        sv,
                        regs,
                        mode,
                        "va_data",
                        level,
                        f"test{number}",
                        driver_mode="Smode",
                        # The guarded encoding, PBMT = 3, is reserved.
                        crosses=reserved if guarded else legal,
                    ),
                ]
            )
            if guarded:
                chunk.code.append("#endif")
            chunk.code.append("")
    return _finish_test(test_data, sv, regs)


def _make_nonleaf_tests(test_data: TestData, sv: SvMode, mode: str) -> TestChunk:
    regs = SvRegs.allocate(test_data)
    crosses = _crosses("nonleaf_PTE_pbmt", mode)
    chunk = _begin_test(test_data, regs, sv, mode, "Svpbmt_nonleaf", cross_names(crosses))
    chunk.code.append("#ifdef S1P12P0_OR_LATER_SUPPORTED")
    umode = mode == "Umode"
    number = 0
    for level in (level for level in sv.levels_desc if level < sv.levels - 1):
        for bits, description, _guarded in PBMT_ENCODINGS:
            number += 1
            permissions = PteFlags(user=umode)
            chunk.code.extend(
                [
                    f"// Test case {number}: {description} in the non-leaf PTE at level {level + 1}",
                    *create_page_mapping(
                        sv,
                        leaf_level=level,
                        leaf_flags=permissions,
                        walk_overrides={level + 1: f"{bits} | PTE_V"},
                    ),
                    "sfence.vma",
                    "",
                    *add_rwx_test(
                        test_data,
                        sv,
                        regs,
                        mode,
                        "va_data",
                        level,
                        f"test{number}",
                        driver_mode="Smode",
                        crosses=crosses,
                    ),
                    "",
                ]
            )
    chunk.code.append("#endif")
    return _finish_test(test_data, sv, regs)


def _make_svpbmt(test_data: TestData, sv: SvMode) -> list[TestChunk]:
    tests = []
    for mode in ("Smode", "Umode"):
        tests.extend((_make_leaf_tests(test_data, sv, mode), _make_nonleaf_tests(test_data, sv, mode)))
    return tests


@add_priv_test_generator(
    "Svpbmt",
    required_extensions=["Sv39", "Svpbmt"],
    march_extensions=["Svpbmt"],
    extra_defines=["#define BOOT_TO_SMODE"],
)
def make_svpbmt_sv39(test_data: TestData) -> list[TestChunk]:
    return _make_svpbmt(test_data, SV39)


@add_priv_test_generator(
    "Svpbmt",
    required_extensions=["Sv48", "Svpbmt"],
    march_extensions=["Svpbmt"],
    extra_defines=["#define BOOT_TO_SMODE"],
)
def make_svpbmt_sv48(test_data: TestData) -> list[TestChunk]:
    return _make_svpbmt(test_data, SV48)


@add_priv_test_generator(
    "Svpbmt",
    required_extensions=["Sv57", "Svpbmt"],
    march_extensions=["Svpbmt"],
    extra_defines=["#define BOOT_TO_SMODE"],
)
def make_svpbmt_sv57(test_data: TestData) -> list[TestChunk]:
    return _make_svpbmt(test_data, SV57)
