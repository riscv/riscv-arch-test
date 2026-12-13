# SPDX-License-Identifier: Apache-2.0

"""PMP interactions with shadow stack data and page-table accesses."""

from typing import Literal

from testgen.asm.helpers import gated, write_sigupd
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.pmp.helpers import cfg_byte
from testgen.priv.extensions.sv.generate import guest_translation_setup, guest_translation_teardown
from testgen.priv.extensions.sv.page_tables import PteFlags, guest_table_data
from testgen.priv.extensions.sv.SvH import map_leaf_table
from testgen.priv.extensions.Zicfiss import (
    _CG_SM,
    POP_FORMS,
    PUSH_FORMS,
    SATP_OFF,
    _page_table_defines,
    _page_table_storage,
    _record_stack_state,
    _seed_stack_slot,
    _slot_pte_address,
    enable_translation,
    map_zicfiss_pages,
    set_envcfg_sse,
    ss_instr,
    zcmop_only,
)
from testgen.priv.extensions.ZicfissGuestVm import _G, _VS
from testgen.priv.registry import add_priv_test_generator

PmpMode = Literal["S", "U", "VS", "VU"]
_PMP_ENABLED = "defined(UDB_PMP_NAPOT_SUPPORTED) && UDB_NUM_USABLE_PMP_ENTRIES >= 2 && UDB_PMP_GRANULARITY <= 12"
_PMP_4K = "0x1FF"
_PMP_BOUNDARY = "((ZICFISS_PMP_BYTES - 1) >> 3)"
_PMP_ALLOW_BOOT = "(PMP_NAPOT | PMP_R | PMP_W | PMP_X)"
_PMP_FENCES = ("sfence.vma",)
_GUEST_FENCES = ("hfence.gvma", "hfence.vvma")
_S_VA = "ZICFISS_VA_SS + 0x800"
_G_VA = f"{_VS.data_va} + 0x800"


def _pmp_region(reg: int, region: str, permissions: str, mask: str) -> list[str]:
    return [
        f"LA(x{reg}, {region})",
        f"srli x{reg}, x{reg}, 2",
        f"ori x{reg}, x{reg}, {mask}",
        f"csrw pmpaddr0, x{reg}",
        f"LI(x{reg}, {cfg_byte(permissions, 'napot', '0')} | ({_PMP_ALLOW_BOOT} << 8))",
        f"csrw pmpcfg0, x{reg}",
    ]


def _pmp_cases(
    test_data: TestData,
    mode: PmpMode,
    name: str,
    *,
    data: str,
    va: str,
    region: str,
    permissions: str,
    mask: str = _PMP_4K,
    repair: bool = False,
    ad_pte: tuple[str, str] | None = None,
) -> list[str]:
    alias, tmp, resume, address, scratch = test_data.int_regs.get_registers(5)
    guest = mode in ("VS", "VU")
    fences = _GUEST_FENCES if guest else _PMP_FENCES
    cp = "cp_ss_guest_walk_pmp_fault" if guest else "cp_ss_walk_pmp_fault"
    lines = [f"LA(x{alias}, {data})"]
    if ad_pte is not None:
        addr_asm, va_pte = ad_pte
        if guest:
            lines.append(f"LA(x{address}, {addr_asm})")
        else:
            lines.extend(_slot_pte_address(addr_asm, va_pte, address, scratch))
    for forms, offset, seed in ((PUSH_FORMS, " + REGWIDTH", "0x1234567"), (POP_FORMS, "", "0x5A5A5A5A")):
        for form in forms:
            link = form.link_reg
            assert link is not None
            label = test_data.add_testcase(f"{mode.lower()}_{form.name}_{name}", cp, _CG_SM)
            target = test_data.current_testcase_label
            case = [f"j {target}_init", label, *ss_instr(form), f"jalr x0, 0(x{resume})", f"{target}_init:"]
            if ad_pte is not None:
                case.extend(
                    [
                        f"LREG x{scratch}, 0(x{address})",
                        f"andi x{scratch}, x{scratch}, ~PTE_A",
                        f"SREG x{scratch}, 0(x{address})",
                    ]
                )
            case.extend(
                [
                    *_seed_stack_slot(alias, tmp, seed),
                    *_pmp_region(tmp, region, permissions, mask),
                    *fences,
                    f"LI(x{tmp}, ({va}){offset})",
                    f"csrw ssp, x{tmp}",
                    f"RVTEST_TSBI_GOTO_{mode}MODE",
                    f"LI({link}, 0x5A5A5A5A)",
                    f"jal x{resume}, {target}",
                    "RVTEST_TSBI_GOTO_MMODE",
                    *_record_stack_state(test_data, alias, tmp, (link,)),
                ]
            )
            if ad_pte is not None:
                case.extend(
                    [f"LREG x{tmp}, 0(x{address})", f"andi x{tmp}, x{tmp}, PTE_A", write_sigupd(tmp, test_data)]
                )
            if repair:
                case.extend(
                    [
                        f"LI(x{tmp}, {cfg_byte('0011', 'napot', '0')} | ({_PMP_ALLOW_BOOT} << 8))",
                        f"csrw pmpcfg0, x{tmp}",
                        *fences,
                        f"RVTEST_TSBI_GOTO_{mode}MODE",
                        f"jal x{resume}, {target}",
                        "RVTEST_TSBI_GOTO_MMODE",
                        *_record_stack_state(test_data, alias, tmp, (link,)),
                    ]
                )
            if ad_pte is not None:
                case.extend(
                    [f"LREG x{tmp}, 0(x{address})", f"andi x{tmp}, x{tmp}, PTE_A", write_sigupd(tmp, test_data)]
                )
            lines.extend(zcmop_only(form.compressed, case))
    test_data.int_regs.return_registers([alias, tmp, resume, address, scratch])
    return lines


def _begin_pmp(test_data: TestData) -> list[str]:
    tmp = test_data.int_regs.get_register()
    lines = [
        f"LI(x{tmp}, -1)",
        f"csrw pmpaddr1, x{tmp}",
        f"LI(x{tmp}, {_PMP_ALLOW_BOOT} << 8)",
        f"csrw pmpcfg0, x{tmp}",
    ]
    test_data.int_regs.return_register(tmp)
    return lines


def _restore_pmp(test_data: TestData) -> list[str]:
    tmp = test_data.int_regs.get_register()
    lines = [
        f"LI(x{tmp}, -1)",
        f"csrw pmpaddr0, x{tmp}",
        f"LI(x{tmp}, {_PMP_ALLOW_BOOT})",
        f"csrw pmpcfg0, x{tmp}",
    ]
    test_data.int_regs.return_register(tmp)
    return lines


@add_priv_test_generator(
    "Zicfiss",
    required_extensions=["Sm", "S", "Zicfiss"],
    march_extensions=["Zicfiss", "Zimop", "Zaamo"],
    params=["NUM_PMP_ENTRIES: '>0'"],
    extra_defines=["#define BOOT_TO_MMODE"],
)
def make_zicfiss_stack_pmp(test_data: TestData) -> list[TestChunk]:
    chunks = []
    for mode in ("S", "U"):
        chunk = test_data.begin_test_chunk(f"{mode}_stack_pmp")
        page = "rvtest_zicfiss_ss_page"
        table = "rvtest_slvl0_pg_tbl"
        lines = [
            *set_envcfg_sse("menvcfg", 1, test_data, mode="M"),
            *set_envcfg_sse("senvcfg", int(mode == "U"), test_data, mode="M"),
            *_begin_pmp(test_data),
            *map_zicfiss_pages(test_data, user=mode == "U"),
            *enable_translation(test_data, mode="M"),
            "#if UDB_PMP_GRANULARITY < 4",
            "#define ZICFISS_PMP_BYTES 16",
            "#else",
            "#define ZICFISS_PMP_BYTES (1 << UDB_PMP_GRANULARITY)",
            "#endif",
        ]
        for tag, perm in (("none", "0000"), ("r", "0001"), ("rw", "0011"), ("rwx", "0111")):
            lines.extend(
                _pmp_cases(
                    test_data,
                    mode,
                    f"data_{tag}",
                    data=f"{page} + 0x800",
                    va=_S_VA,
                    region=page,
                    permissions=perm,
                    repair=tag in ("none", "r"),
                )
            )
        lines.append("#if UDB_PMP_GRANULARITY <= 10")
        for side, offset in (("before", "-REGWIDTH"), ("inside", "0"), ("after", "ZICFISS_PMP_BYTES")):
            lines.extend(
                _pmp_cases(
                    test_data,
                    mode,
                    f"boundary_{side}",
                    data=f"{page} + 0x800 + ({offset})",
                    va=f"{_S_VA} + ({offset})",
                    region=f"{page} + 0x800",
                    permissions="0001",
                    mask=_PMP_BOUNDARY,
                    repair=side == "inside",
                )
            )
        lines.append("#endif")
        # Positive read-only case with A/D preset; denial belongs to the walk, not the final data.
        for tag, perm in (("pte_read_denied", "0000"), ("pte_read_only", "0001")):
            lines.extend(
                _pmp_cases(
                    test_data,
                    mode,
                    tag,
                    data=f"{page} + 0x800",
                    va=_S_VA,
                    region=table,
                    permissions=perm,
                    repair=tag == "pte_read_denied",
                )
            )
        lines.extend(
            [
                "#ifdef SVADU_SUPPORTED",
                "#if __riscv_xlen == 64",
                "LI(a0, MENVCFG_ADUE)",
                "csrs menvcfg, a0",
                "#else",
                "LI(a0, MENVCFGH_ADUE)",
                "csrs menvcfgh, a0",
                "#endif",
                *_pmp_cases(
                    test_data,
                    mode,
                    "pte_update_denied",
                    data=f"{page} + 0x800",
                    va=_S_VA,
                    region=table,
                    permissions="0001",
                    repair=True,
                    ad_pte=(table, _S_VA),
                ),
                "#endif",
                *SATP_OFF,
                *_restore_pmp(test_data),
            ]
        )
        chunk.code.extend(_page_table_defines())
        chunk.code.extend(gated(lines, f"defined(ZICFISS_VM_SUPPORTED) && {_PMP_ENABLED}"))
        chunk.raw_data.extend(_page_table_storage())
        chunks.append(test_data.end_test_chunk())
    return chunks


@add_priv_test_generator(
    "Zicfiss",
    required_extensions=["H", "Zicfiss"],
    march_extensions=["H", "Zicfiss", "Zimop", "Zaamo"],
    params=["MXLEN: 64", "SV39X4_TRANSLATION: true", "SV39_VSMODE_TRANSLATION: true", "NUM_PMP_ENTRIES: '>0'"],
    extra_defines=["#define BOOT_TO_MMODE"],
)
def make_zicfiss_guest_stack_pmp(test_data: TestData) -> list[TestChunk]:
    chunks = []
    for mode in ("VS", "VU"):
        chunk = test_data.begin_test_chunk(f"{mode}_stack_pmp")
        chunk.raw_data.extend([*guest_table_data(), ".p2align 12", "svh_page:", ".zero 4096"])
        ss = PteFlags(read=False, execute=False, user=mode == "VU")
        rw = PteFlags(user=True)
        pt = _VS.page_table_label(0)
        lines = [
            *set_envcfg_sse("menvcfg", 1, test_data, mode="M"),
            *set_envcfg_sse("henvcfg", 1, test_data, mode="M"),
            *set_envcfg_sse("senvcfg", int(mode == "VU"), test_data, mode="M"),
            "csrw hedeleg, zero",
            *_begin_pmp(test_data),
            *guest_translation_setup(test_data, _G, _VS, f"{mode}mode"),
            *map_leaf_table(test_data, _G, _VS, ss, rw, rw),
        ]
        for tag, region, perm, recover in (
            ("data_none", "svh_page", "0000", True),
            ("data_r", "svh_page", "0001", True),
            ("data_rw", "svh_page", "0011", False),
            ("data_rwx", "svh_page", "0111", False),
            ("implicit_vs_none", pt, "0000", True),
            ("implicit_vs_r", pt, "0001", False),
            ("implicit_g_none", _G.page_table_label(0), "0000", True),
            ("implicit_g_r", _G.page_table_label(0), "0001", False),
        ):
            lines.extend(
                _pmp_cases(
                    test_data,
                    mode,
                    tag,
                    data="svh_page + 0x800",
                    va=_G_VA,
                    region=region,
                    permissions=perm,
                    repair=recover,
                )
            )
        lines.extend(
            [
                "#ifdef SVADU_SUPPORTED",
                "LI(a0, MENVCFG_ADUE)",
                "csrs menvcfg, a0",
                "LI(a0, HENVCFG_ADUE)",
                "csrs henvcfg, a0",
                *_pmp_cases(
                    test_data,
                    mode,
                    "implicit_vs_ad",
                    data="svh_page + 0x800",
                    va=_G_VA,
                    region=pt,
                    permissions="0001",
                    repair=True,
                    ad_pte=(_VS.pte_address(0, _VS.data_va), _G_VA),
                ),
                "#endif",
                *guest_translation_teardown(test_data),
                *_restore_pmp(test_data),
            ]
        )
        chunk.code.extend(gated(lines, _PMP_ENABLED))
        chunks.append(test_data.end_test_chunk())
    return chunks
