# SPDX-License-Identifier: Apache-2.0

"""Shadow-stack recovery through ACT4's M-mode exception dispatch table."""

from typing import Literal

from testgen.asm.helpers import gated, write_sigupd
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.priv.extensions.Zicfiss import (
    POP_FORMS,
    PUSH_FORMS,
    SsForm,
    _page_table_defines,
    _page_table_storage,
    _seed_stack_slot,
    _slot_pte_address,
    enable_translation,
    map_zicfiss_pages,
    set_envcfg_sse,
    ss_instr,
    zcmop_only,
)
from testgen.priv.extensions.ZicfissPmp import _PMP_ENABLED, _begin_pmp, _pmp_region, _restore_pmp
from testgen.priv.registry import add_priv_test_generator

Mode = Literal["S", "U"]
# Descriptor fields followed by immutable input, controller, fault, repair and completion images.
_INPUT, _DRIVER, _FAULT, _RETRY, _REPAIRED, _FINAL = 16, 48, 80, 123, 155, 198
_WORDS = 241
_CAUSES = (3, 7, 15, 18, 23)
_SAVED = {2: 7, 6: 1, 7: 2, 8: 3, 9: 4, 14: 5, 15: 6}


def _load_current() -> list[str]:
    return ["LA(T1, zrec_current)", "LREG T1, 0(T1)"]


def _copy_words(source: int, destination: int, count: int) -> list[str]:
    return [
        line
        for i in range(count)
        for line in (
            f"LREG T2, ({source + i})*REGWIDTH(T1)",
            f"SREG T2, ({destination + i})*REGWIDTH(T1)",
        )
    ]


def _snapshot(offset: int) -> list[str]:
    # ACT4 has saved x6-x9/x14/x15 and the original sp; all other GPRs remain live.
    lines = _load_current()
    for reg in range(32):
        if reg not in _SAVED:
            lines.append(f"SREG x{reg}, ({offset + reg})*REGWIDTH(T1)")
    for reg, saved in _SAVED.items():
        lines.extend([f"LREG T2, trap_sv_off+{saved}*REGWIDTH(sp)", f"SREG T2, ({offset + reg})*REGWIDTH(T1)"])
    return [*lines, *_snapshot_csrs(offset)]


def _snapshot_csrs(offset: int) -> list[str]:
    # ACT saves the entry EPC before adjusting mepc. The repair snapshot reads back our write.
    lines = ["csrr T2, mepc"] if offset == _REPAIRED else ["LA(T2, saved_xepc)", "LREG T2, 0(T2)"]
    lines.append(f"SREG T2, ({offset + 32})*REGWIDTH(T1)")
    for index, csr in ((33, "mcause"), (34, "mtval"), (35, "mstatus"), (36, "ssp")):
        lines.extend([f"csrr T2, {csr}", f"SREG T2, ({offset + index})*REGWIDTH(T1)"])
    for index, csr in ((37, "mtval2"), (38, "mtinst"), (39, "hstatus")):
        lines.extend(
            [
                "#ifdef H_SUPPORTED",
                f"csrr T2, {csr}",
                "#else",
                "mv T2, zero",
                "#endif",
                f"SREG T2, ({offset + index})*REGWIDTH(T1)",
            ]
        )
    lines.append("LREG T3, 4*REGWIDTH(T1)")
    for index, displacement in enumerate((-1, 0, 1), 40):
        lines.extend([f"LREG T2, {displacement}*REGWIDTH(T3)", f"SREG T2, ({offset + index})*REGWIDTH(T1)"])
    return lines


def _check(left: int, right: int) -> list[str]:
    return [f"LREG T2, {left}*REGWIDTH(T1)", f"LREG T3, {right}*REGWIDTH(T1)", "bne T2, T3, zrec_failed"]


def _restore_frame() -> list[str]:
    # T1 is x6, the base pointer; restore it last. No test register is scratch after mret.
    return [
        *[f"LREG x{reg}, {reg}*REGWIDTH(T1)" for reg in range(1, 32) if reg != 6],
        "LREG T1, 6*REGWIDTH(T1)",
        "mret",
    ]


def _handler() -> list[str]:
    lines = [
        "j zrec_handlers_end",
        ".p2align 2",
        "zrec_handler:",
        *_load_current(),
        "LREG T2, 9*REGWIDTH(T1)",
        "LI(T3, 1)",
        "beq T2, T3, zrec_fault",
        "LI(T3, 2)",
        "beq T2, T3, zrec_final",
        "j zrec_failed",
        "zrec_fault:",
        *_snapshot(_FAULT),
        *_check(_FAULT + 32, 0),
        *_check(_FAULT + 33, 1),
        *_check(_FAULT + 36, 3),
    ]
    # Zero denotes no information, including for software-check exceptions.
    lines.extend(
        [
            f"LREG T2, ({_FAULT + 34})*REGWIDTH(T1)",
            "beqz T2, zrec_tval_ok",
            "LREG T3, 2*REGWIDTH(T1)",
            "bne T2, T3, zrec_failed",
            "zrec_tval_ok:",
        ]
    )
    for reg in range(32):
        lines.extend(_check(_FAULT + reg, _INPUT + reg))
    lines.extend(
        [
            f"LREG T2, ({_FAULT + 35})*REGWIDTH(T1)",
            "LI(T3, MSTATUS_MPP | MSTATUS_MPRV)",
            "and T2, T2, T3",
            "LREG T3, 14*REGWIDTH(T1)",
            "LI(T4, MSTATUS_MPP)",
            "and T3, T3, T4",
            "bne T2, T3, zrec_failed",
            "#if __riscv_xlen == 64",
            f"LREG T2, ({_FAULT + 35})*REGWIDTH(T1)",
            "srli T2, T2, 39",
            "andi T2, T2, 1",
            "LREG T3, 14*REGWIDTH(T1)",
            "srli T3, T3, 39",
            "andi T3, T3, 1",
            "bne T2, T3, zrec_failed",
            "#endif",
            *_check(_FAULT + 41, 5),
            f"LREG T2, ({_FAULT + 40})*REGWIDTH(T1)",
            "LI(T3, 0x2468)",
            "bne T2, T3, zrec_failed",
            f"LREG T2, ({_FAULT + 42})*REGWIDTH(T1)",
            "LI(T3, 0x369C)",
            "bne T2, T3, zrec_failed",
            *_copy_words(_INPUT, _RETRY, 32),
            "LREG T2, 7*REGWIDTH(T1)",
            "jr T2",
            "zrec_after_repair:",
            *_load_current(),
        ]
    )
    # Validate the entire restore image. Only an explicitly selected source register may change.
    for reg in range(32):
        lines.extend(
            [
                "LREG T2, 12*REGWIDTH(T1)",
                f"LI(T3, {reg})",
                "bne T2, T3, 1f",
                "LREG T3, 13*REGWIDTH(T1)",
                "j 2f",
                "1:",
                f"LREG T3, ({_INPUT + reg})*REGWIDTH(T1)",
                "2:",
                f"LREG T2, ({_RETRY + reg})*REGWIDTH(T1)",
                "bne T2, T3, zrec_failed",
            ]
        )
    lines.extend(
        [
            "csrr T2, ssp",
            "LREG T3, 3*REGWIDTH(T1)",
            "bne T2, T3, zrec_failed",
            *_copy_words(_RETRY, _REPAIRED, 32),
            "LREG T2, 0*REGWIDTH(T1)",
            "csrw mepc, T2",
            *_snapshot_csrs(_REPAIRED),
            *_check(_REPAIRED + 32, 0),
            *_check(_REPAIRED + 34, _FAULT + 34),
            *_check(_REPAIRED + 41, 6),
            "LI(T2, 2)",
            "SREG T2, 9*REGWIDTH(T1)",
            f"addi T1, T1, {_RETRY}*REGWIDTH",
            *_restore_frame(),
            "zrec_final:",
            *_snapshot(_FINAL),
            "LREG T2, 0*REGWIDTH(T1)",
            "LREG T3, 15*REGWIDTH(T1)",
            "add T3, T3, T2",
            f"LREG T2, ({_FINAL + 32})*REGWIDTH(T1)",
            "bne T2, T3, zrec_failed",
            f"LREG T2, ({_FINAL + 33})*REGWIDTH(T1)",
            "LI(T3, 3)",
            "bne T2, T3, zrec_failed",
            f"LREG T2, ({_FINAL + 34})*REGWIDTH(T1)",
            "beqz T2, zrec_final_tval_ok",
            *_check(_FINAL + 34, _FINAL + 32),
            "zrec_final_tval_ok:",
            *_check(_FINAL + 36, 10),
            *_check(_FINAL + 41, 11),
        ]
    )
    for reg in range(32):
        lines.extend(_check(_FINAL + reg, _RETRY + reg))
    for offset in (_FAULT, _REPAIRED, _FINAL):
        for index, value in ((40, "0x2468"), (42, "0x369C")):
            lines.extend([f"LREG T2, ({offset + index})*REGWIDTH(T1)", f"LI(T3, {value})", "bne T2, T3, zrec_failed"])
    lines.extend(
        [
            "LI(T2, 3)",
            "SREG T2, 9*REGWIDTH(T1)",
            "LREG T2, 8*REGWIDTH(T1)",
            "csrw mepc, T2",
            "csrr T2, mstatus",
            "LI(T3, MSTATUS_MPP | MSTATUS_MPRV | MSTATUS_MPIE)",
            "not T3, T3",
            "and T2, T2, T3",
            "LI(T3, MSTATUS_MPP)",
            "or T2, T2, T3",
            "#if __riscv_xlen == 64",
            "LI(T3, 1 << 39)",
            "not T3, T3",
            "and T2, T2, T3",
            "#endif",
            "csrw mstatus, T2",
            f"addi T1, T1, {_DRIVER}*REGWIDTH",
            *_restore_frame(),
            "zrec_failed:",
            "LA(T4, zrec_failure)",
            "SREG T2, 0(T4)",
            "SREG T3, REGWIDTH(T4)",
            "LA(T2, rvtest_fail_summary_mmode)",
            "jr T2",
            "zrec_handlers_end:",
        ]
    )
    return lines


def _install() -> list[str]:
    lines = ["csrw medeleg, zero", "#ifdef H_SUPPORTED", "csrw hedeleg, zero", "#endif"]
    for i, cause in enumerate(_CAUSES):
        lines.extend(
            [
                "LA(T1, excpt_Mhndlr_tbl)",
                f"LREG T2, {cause}*8(T1)",
                "LA(T3, zrec_saved_handlers)",
                f"SREG T2, {i}*REGWIDTH(T3)",
                "LA(T2, zrec_handler)",
                f"SREG T2, {cause}*8(T1)",
            ]
        )
    return lines


def _uninstall() -> list[str]:
    return [
        line
        for i, cause in enumerate(_CAUSES)
        for line in (
            "LA(T1, excpt_Mhndlr_tbl)",
            "LA(T3, zrec_saved_handlers)",
            f"LREG T2, {i}*REGWIDTH(T3)",
            f"SREG T2, {cause}*8(T1)",
        )
    ]


def _case(
    test_data: TestData,
    mode: Mode,
    form: SsForm,
    tag: str,
    alias: int,
    va: str,
    *,
    cause: int,
    setup: tuple[str, ...] = (),
    repair: tuple[str, ...] = (),
    source: str = "0x5A5A5A5A",
    seed: str | None = None,
    fix_register: bool = False,
    fix_memory: bool = False,
    repair_registers: tuple[int, ...] = (),
) -> list[str]:
    assert form.link_reg is not None
    descriptor, tmp, value = test_data.int_regs.get_registers(3)
    cp = "cp_ss_trap_recovery"
    label = test_data.add_testcase(f"{mode.lower()}_{form.name}_{tag}", cp, "Zicfiss_Sm_cg")
    target = test_data.current_testcase_label
    prefix = f"{target}_record"
    push = form in PUSH_FORMS
    seed = seed or ("0x1234567" if push else "0x5A5A5A5A")
    ssp = f"({va})" + (" + REGWIDTH" if push else "")
    final_ssp = f"({va})" + ("" if push else " + REGWIDTH")
    slot_final = source if push or fix_memory else seed
    allowed = int(form.link_reg[1:]) if fix_register else 0
    priv = "MSTATUS_MPP & (1 << MPP_LSB)" if mode == "S" else "0"
    lines = [
        *_seed_stack_slot(alias, tmp, seed),
        *setup,
        # The signature checker changes this reserved register before the first testcase.
        # Seed it explicitly so both builds check the same complete GPR image.
        f"mv x{test_data.int_regs.temp_reg}, zero",
        f"LA(x{descriptor}, {prefix})",
    ]
    for reg in range(32):
        lines.append(f"SREG x{reg}, ({_DRIVER + reg})*REGWIDTH(x{descriptor})")
    fields = {
        0: f"LA(x{tmp}, {target})",
        1: f"LI(x{tmp}, {cause})",
        2: f"LI(x{tmp}, {'3' if cause == 18 else va})",
        3: f"LI(x{tmp}, {ssp})",
        4: f"mv x{tmp}, x{alias}",
        5: f"LI(x{tmp}, {seed})",
        6: f"LI(x{tmp}, {source if fix_memory else seed})",
        7: f"LA(x{tmp}, {target}_repair)",
        8: f"LA(x{tmp}, {target}_resume)",
        9: f"LI(x{tmp}, 1)",
        10: f"LI(x{tmp}, {final_ssp})",
        11: f"LI(x{tmp}, {slot_final})",
        12: f"LI(x{tmp}, {allowed})",
        13: f"LI(x{tmp}, {seed if fix_register else '0'})",
        14: f"LI(x{tmp}, {priv})",
        15: f"LI(x{tmp}, {2 if form.compressed else 4})",
    }
    for index, instruction in fields.items():
        lines.append(instruction)
        lines.append(f"SREG x{tmp}, {index}*REGWIDTH(x{descriptor})")
    for reg in range(32):
        lines.extend(
            [
                f"LREG x{tmp}, ({_DRIVER + reg})*REGWIDTH(x{descriptor})",
                f"SREG x{tmp}, ({_INPUT + reg})*REGWIDTH(x{descriptor})",
            ]
        )
    for reg, pattern in ((1, "0x1234"), (5, "0x5678"), (int(form.link_reg[1:]), source)):
        lines.extend([f"LI(x{tmp}, {pattern})", f"SREG x{tmp}, ({_INPUT + reg})*REGWIDTH(x{descriptor})"])
    lines.extend(
        [
            f"LA(x{tmp}, zrec_current)",
            f"SREG x{descriptor}, 0(x{tmp})",
            f"LI(x{tmp}, {ssp})",
            f"csrw ssp, x{tmp}",
            f"csrr x{tmp}, mstatus",
            f"LI(x{value}, MSTATUS_MPP | MSTATUS_MPRV | MSTATUS_MPIE)",
            f"not x{value}, x{value}",
            f"and x{tmp}, x{tmp}, x{value}",
            "#if __riscv_xlen == 64",
            f"LI(x{value}, 1 << 39)",
            f"not x{value}, x{value}",
            f"and x{tmp}, x{tmp}, x{value}",
            "#endif",
            f"LI(x{value}, {priv})",
            f"or x{tmp}, x{tmp}, x{value}",
            f"csrw mstatus, x{tmp}",
            f"LREG x{tmp}, 0*REGWIDTH(x{descriptor})",
            f"csrw mepc, x{tmp}",
            f"addi T1, x{descriptor}, {_INPUT}*REGWIDTH",
            *_restore_frame(),
            label,
            *ss_instr(form),
            "ebreak",
            "j zrec_failed",
            f"{target}_repair:",
            *_load_current(),
        ]
    )
    if fix_register:
        lines.extend([f"LI(T2, {seed})", f"SREG T2, ({_RETRY + allowed})*REGWIDTH(T1)"])
    if fix_memory:
        lines.extend(["LREG T2, 4*REGWIDTH(T1)", f"LI(T3, {source})", "SREG T3, 0(T2)"])
    for reg in sorted(repair_registers, key=lambda reg: reg == 6):
        lines.append(f"LREG x{reg}, ({_INPUT + reg})*REGWIDTH(T1)")
    lines.extend([*repair, "fence rw, rw", "LA(T2, zrec_after_repair)", "jr T2", f"{target}_resume:"])
    # Retain every GPR and architectural CSR from the real trap, repaired image and completion trap.
    for offset in (_FAULT, _REPAIRED, _FINAL):
        for index in range(43):
            lines.append(f"LREG x{tmp}, ({offset + index})*REGWIDTH(x{descriptor})")
            if index == 34:
                # The handler validates the reported value. Normalize only its optional zero form.
                # All three unmodified tval values remain in the persistent raw snapshots.
                expected = offset + 32 if offset == _FINAL else 2
                lines.append(f"LREG x{tmp}, {expected}*REGWIDTH(x{descriptor})")
            elif index == 35:
                # Preserve the raw status in the record. MDT depends on the DUT's Smdbltrp support.
                lines.extend(
                    ["#if __riscv_xlen == 64", f"LI(x{value}, ~(1 << 42))", f"and x{tmp}, x{tmp}, x{value}", "#endif"]
                )
            lines.append(write_sigupd(tmp, test_data))
    lines.extend([f"LREG x{tmp}, 9*REGWIDTH(x{descriptor})", write_sigupd(tmp, test_data)])
    assert test_data.test_chunk is not None
    test_data.test_chunk.raw_data.extend([".p2align 3", f"{prefix}:", f".zero {_WORDS}*REGWIDTH"])
    test_data.int_regs.return_registers([descriptor, tmp, value])
    return zcmop_only(form.compressed, lines)


def _s_access_recovery(test_data: TestData, mode: Mode, alias: int, entry: int, original: int, va: str) -> list[str]:
    lines: list[str] = []
    for table, shift, tag in (
        ("rvtest_Sroot_pg_tbl", "ZICFISS_ROOT_SHIFT", "root"),
        ("rvtest_slvl1_pg_tbl", "ZICFISS_LEAF_SPAN", "middle"),
        ("rvtest_slvl0_pg_tbl", "12", "leaf"),
    ):
        if tag == "middle":
            lines.append("#ifdef SV39_SUPPORTED")
        lines.extend(
            [
                f"LA(x{entry}, {table})",
                f"LI(x{original}, (((({va}) >> {shift}) & ZICFISS_VPN_MASK) << ZICFISS_PTE_LOG2))",
                f"add x{entry}, x{entry}, x{original}",
                f"LREG x{original}, 0(x{entry})",
            ]
        )
        for form in PUSH_FORMS + POP_FORMS:
            lines.extend(
                _case(
                    test_data,
                    mode,
                    form,
                    f"{tag}_invalid",
                    alias,
                    va,
                    cause=15,
                    setup=(f"SREG zero, 0(x{entry})", "sfence.vma"),
                    repair=(f"SREG x{original}, 0(x{entry})", "sfence.vma"),
                    repair_registers=(entry, original),
                )
            )
        if tag == "middle":
            lines.append("#endif")
    # Original now holds the valid leaf PTE.
    for form in PUSH_FORMS + POP_FORMS:
        denied = "ori" if mode == "S" else "andi"
        bit = "PTE_U" if mode == "S" else "~PTE_U"
        lines.extend(
            _case(
                test_data,
                mode,
                form,
                "permission",
                alias,
                va,
                cause=15,
                setup=(f"{denied} a0, x{original}, {bit}", f"SREG a0, 0(x{entry})", "sfence.vma"),
                repair=(f"SREG x{original}, 0(x{entry})", "sfence.vma"),
                repair_registers=(entry, original),
            )
        )
    lines.extend([f"csrr x{original}, satp"])
    for form in PUSH_FORMS + POP_FORMS:
        lines.extend(
            _case(
                test_data,
                mode,
                form,
                "bare",
                alias,
                va,
                cause=7,
                setup=("csrw satp, zero", "sfence.vma"),
                repair=(f"csrw satp, x{original}", "sfence.vma"),
                repair_registers=(original,),
            )
        )
    lines.extend(
        [
            *_slot_pte_address("rvtest_slvl0_pg_tbl", va, entry, original),
            f"LREG x{original}, 0(x{entry})",
            "#if defined(SVADE_SUPPORTED) || defined(SVADU_SUPPORTED)",
            "#ifdef SVADU_SUPPORTED",
            "#if __riscv_xlen == 64",
            "LI(a0, MENVCFG_ADUE)",
            "csrc menvcfg, a0",
            "#else",
            "LI(a0, MENVCFGH_ADUE)",
            "csrc menvcfgh, a0",
            "#endif",
            "#endif",
        ]
    )
    for bit, forms in (("A", PUSH_FORMS + POP_FORMS), ("D", PUSH_FORMS)):
        for form in forms:
            lines.extend(
                _case(
                    test_data,
                    mode,
                    form,
                    f"software_{bit.lower()}",
                    alias,
                    va,
                    cause=15,
                    setup=(f"andi a0, x{original}, ~PTE_{bit}", f"SREG a0, 0(x{entry})", "sfence.vma"),
                    repair=(f"SREG x{original}, 0(x{entry})", "sfence.vma"),
                    repair_registers=(entry, original),
                )
            )
    lines.append("#endif")
    return lines


def _finish(test_data: TestData, lines: list[str], data: list[str], guard: str | None = None) -> TestChunk:
    assert test_data.test_chunk is not None
    body = [*lines, *_uninstall()]
    test_data.test_chunk.code.extend([*(gated(body, guard) if guard else body), *_handler()])
    test_data.test_chunk.raw_data.extend(
        [
            *data,
            ".p2align 3",
            "zrec_current: .zero REGWIDTH",
            "zrec_failure: .zero 2*REGWIDTH",
            "zrec_saved_handlers: .zero 5*REGWIDTH",
        ]
    )
    return test_data.end_test_chunk()


def _comparisons(test_data: TestData, mode: Mode, alias: int, va: str) -> list[str]:
    lines: list[str] = []
    for form in POP_FORMS:
        for tag, source in (("bit0", "0x13579BDF"), ("msb", "(0x13579BDE | (1 << (__riscv_xlen - 1)))")):
            for fix in ("register", "memory"):
                lines.extend(
                    _case(
                        test_data,
                        mode,
                        form,
                        f"{tag}_{fix}",
                        alias,
                        va,
                        cause=18,
                        seed="0x13579BDE",
                        source=source,
                        fix_register=fix == "register",
                        fix_memory=fix == "memory",
                    )
                )
    return lines


@add_priv_test_generator(
    "Zicfiss",
    required_extensions=["Sm", "S", "Zicfiss"],
    march_extensions=["Zicfiss", "Zimop", "Zaamo"],
    extra_defines=["#define BOOT_TO_MMODE"],
)
def make_zicfiss_full_recovery(test_data: TestData) -> list[TestChunk]:
    """Check the complete restore image before retrying the original instruction."""
    chunks = []
    for mode in ("S", "U"):
        test_data.begin_test_chunk(f"{mode}_trap_restore")
        va = "ZICFISS_VA_SS + 0x800"
        lines = [
            *_page_table_defines(),
            *set_envcfg_sse("menvcfg", 1, test_data, mode="M"),
            *set_envcfg_sse("senvcfg", int(mode == "U"), test_data, mode="M"),
            *map_zicfiss_pages(test_data, user=mode == "U"),
            *enable_translation(test_data, mode="M"),
        ]
        alias, entry, original = test_data.int_regs.get_registers(3)
        lines.extend(
            [
                *_install(),
                f"LA(x{alias}, rvtest_zicfiss_ss_page + 0x800)",
                *_comparisons(test_data, mode, alias, va),
                *_s_access_recovery(test_data, mode, alias, entry, original, va),
            ]
        )
        lines.extend(["csrw satp, zero", "sfence.vma"])
        test_data.int_regs.return_registers([alias, entry, original])
        chunks.append(
            _finish(test_data, lines, _page_table_storage(), "defined(SV32_SUPPORTED) || defined(SV39_SUPPORTED)")
        )
    return chunks


def _pmp_recovery(test_data: TestData, mode: Mode) -> TestChunk:
    test_data.begin_test_chunk(f"{mode}_trap_pmp")
    lines = [
        *_page_table_defines(),
        *set_envcfg_sse("menvcfg", 1, test_data, mode="M"),
        *set_envcfg_sse("senvcfg", int(mode == "U"), test_data, mode="M"),
        *_begin_pmp(test_data),
        *map_zicfiss_pages(test_data, user=mode == "U"),
        *enable_translation(test_data, mode="M"),
    ]
    page, va = "rvtest_zicfiss_ss_page", "ZICFISS_VA_SS + 0x800"
    tables = ("rvtest_slvl0_pg_tbl",)
    data, fences = _page_table_storage(), ("sfence.vma",)
    alias, scratch = test_data.int_regs.get_registers(2)
    lines.extend([*_install(), f"LA(x{alias}, {page} + 0x800)"])
    ranges = [("data_none", page, "0000"), ("data_r", page, "0001")]
    ranges.extend((f"table{index}_none", table, "0000") for index, table in enumerate(tables))
    for tag, region, permissions in ranges:
        for form in PUSH_FORMS + POP_FORMS:
            lines.extend(
                _case(
                    test_data,
                    mode,
                    form,
                    tag,
                    alias,
                    va,
                    cause=7,
                    setup=(*_pmp_region(scratch, region, permissions, "0x1FF"), *fences),
                    repair=("LI(T2, 0x1F1B)", "csrw pmpcfg0, T2", *fences),
                )
            )
    test_data.int_regs.return_registers([alias, scratch])
    lines.extend(["csrw satp, zero", "sfence.vma"])
    lines.extend(_restore_pmp(test_data))
    gate = f"({_PMP_ENABLED}) && (defined(SV32_SUPPORTED) || defined(SV39_SUPPORTED))"
    return _finish(test_data, lines, data, gate)


@add_priv_test_generator(
    "Zicfiss",
    required_extensions=["Sm", "S", "Zicfiss"],
    march_extensions=["Zicfiss", "Zimop", "Zaamo"],
    params=["NUM_PMP_ENTRIES: '>0'"],
    extra_defines=["#define BOOT_TO_MMODE"],
)
def make_zicfiss_pmp_full_recovery(test_data: TestData) -> list[TestChunk]:
    return [_pmp_recovery(test_data, mode) for mode in ("S", "U")]
