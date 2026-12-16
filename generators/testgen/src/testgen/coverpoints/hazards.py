##################################
# hazards.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""Hazard coverpoint generator (cp_hazard_<operand>).

Each testcase pairs the instruction under test (IUT) with a partner instruction that writes or reads
one IUT operand, either adjacent to the IUT or separated by 1-3 nops. Both instructions are formatted
by their registered instruction formatters; this module only chooses the shared operand and orders
the two (setup, test, check) blocks: setups, label, first test, nops, second test, second check,
first check. Only scenarios where the IUT is second at delay 0 have coverage bins.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from random import choice, randint
from typing import Any

from testgen.asm.helpers import arch_block, gated, write_sigupd
from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.formatters import format_instruction, get_instruction_type_config
from testgen.instructions.params import generate_random_params


@dataclass(frozen=True)
class Partner:
    """A secondary producer or consumer instruction (SPI/SCI in the CTP).

    name: mnemonic, or the CSR for CSR_READ/CSR_WRITE/CSR_SET partners. Templates: {x} is w or d for XLEN,
        {p} the IUT operand's FP precision (s, d, h, q) and {m} its load/store letter (w, d, h, q).
    instr_type: formatter type, or CSR_READ (csrr rd), CSR_WRITE (csrw rs1) or CSR_SET (csrw of a chosen value).
    roles: partner operands that may carry the shared register (one is chosen at random); "" for none.
    category: functional-unit category from the CTP hazard tables.
    ext: comma-separated extensions enabled with .option arch around the partner and required by its gate.
        {fp} and {fpmem} are the precision's arithmetic and load/store extensions.
    gate: preprocessor condition for running the partner (defaults to all of ext being supported).
    fixed: fixed partner parameters.
    xlen: only use the partner at this XLEN.
    """

    name: str
    instr_type: str
    roles: tuple[str, ...]
    category: str
    ext: str | None = None
    gate: str | None = None
    fixed: tuple[tuple[str, Any], ...] = ()
    xlen: int | None = None


def _p(name: str, instr_type: str, roles: str, category: str, ext: str | None = None, **kw: Any) -> Partner:  # noqa: ANN401
    fixed = tuple(sorted(kw.pop("fixed", {}).items()))
    return Partner(name, instr_type, tuple(roles.split("/")), category, ext, fixed=fixed, **kw)


MUL_GATE = "defined(M_SUPPORTED) || defined(ZMMUL_SUPPORTED)"

# Instructions that write an integer register, by category.
INT_PRODUCERS = [
    _p("addi", "I", "rd", "alu"),
    _p("auipc", "U", "rd", "alu"),
    _p("sll", "R", "rd", "complex"),
    _p("cpop", "I1", "rd", "complex", "Zbb"),
    _p("clmul", "R", "rd", "complex", "Zbc"),
    _p("sha256sig0", "I1", "rd", "complex", "Zknh"),
    _p("lw", "L", "rd", "memory"),
    _p("amoswap.w", "A", "rd", "memory", "Zaamo"),
    _p("jal", "J", "rd", "control"),
    _p("fcsr", "CSR_READ", "rd", "csr", "F"),
    _p("mul", "R", "rd", "mult", "Zmmul", gate=MUL_GATE),
    _p("div", "R", "rd", "mult", "M"),
    _p("fcvt.w.s", "F2X", "rd", "float", "F"),
    _p("fmv.x.w", "F2X", "rd", "float", "F"),
    _p("fclass.s", "FIX", "rd", "float", "F"),
    _p("feq.s", "FC", "rd", "float", "F"),
]

# Producers of a pointer: each copies its rs1, which holds the pointer, into rd (see _hazard_testcase).
POINTER_PRODUCERS = [
    _p("addi", "I", "rd", "alu", fixed={"immval": 0}),
    _p("sll", "R", "rd", "complex", fixed={"rs2": 0, "rs2val": 0}),
    _p("mul", "R", "rd", "mult", "Zmmul", gate=MUL_GATE, fixed={"rs2val": 1}),
    _p("div", "R", "rd", "mult", "M", fixed={"rs2val": 1}),
    _p("l{x}", "L", "rd", "memory", fixed={"immval": 0}),
]

# Instructions that read an integer register, by category.
INT_CONSUMERS = [
    _p("add", "R", "rs1/rs2", "alu"),
    _p("addi", "I", "rs1", "alu"),
    _p("srl", "R", "rs1/rs2", "complex"),
    _p("sh1add", "R", "rs1/rs2", "complex", "Zba"),
    _p("binv", "R", "rs1/rs2", "complex", "Zbs"),
    _p("aes32dsmi", "RB", "rs1/rs2", "complex", "Zknd", xlen=32),
    _p("aes64dsm", "R", "rs1/rs2", "complex", "Zknd", xlen=64),
    _p("sw", "S", "rs2", "memory"),
    _p("amoswap.w", "A", "rs2", "memory", "Zaamo"),
    _p("beq", "B", "rs1/rs2", "control"),
    _p("fflags", "CSR_WRITE", "rs1", "csr", "F"),
    _p("mul", "R", "rs1/rs2", "mult", "Zmmul", gate=MUL_GATE),
    _p("div", "R", "rs1/rs2", "mult", "M"),
    _p("fcvt.s.w", "X2F", "rs1", "float", "F"),
    _p("fmv.w.x", "X2F", "rs1", "float", "F"),
]

# Instructions that write and read a floating-point register, at the precision of the shared IUT operand.
FP_PRODUCERS = [
    _p("fl{m}", "FL", "fd", "memory", "{fpmem}"),
    _p("fmadd.{p}", "FR4", "fd", "float", "{fp}"),
    _p("fdiv.{p}", "FR", "fd", "float", "{fp}"),
    _p("fsqrt.{p}", "FI", "fd", "float", "{fp}"),
    _p("fli.{p}", "FLI", "fd", "float", "Zfa,{fp}"),
]
FP_CONSUMERS = [
    _p("fs{m}", "FS", "fs2", "memory", "{fpmem}"),
    _p("fmadd.{p}", "FR4", "fs1/fs2/fs3", "float", "{fp}"),
    _p("fdiv.{p}", "FR", "fs1/fs2", "float", "{fp}"),
    _p("fsqrt.{p}", "FI", "fs1", "float", "{fp}"),
    _p("fclass.{p}", "FIX", "fs1", "float", "{fp}"),
    _p("feq.{p}", "FC", "fs1/fs2", "float", "{fp}"),
]

# Instructions that write memory and that read memory; rs1 is the shared base address.
MEM_PRODUCERS = [
    _p("s{x}", "S", "rs1", "memory"),
    _p("amoswap.{x}", "A", "rs1", "memory", "Zaamo"),
    _p("cbo.zero", "CBO", "rs1", "memory", "Zicboz", fixed={"immval": 0}),
    _p("fsw", "FS", "rs1", "float", "F"),
]
MEM_CONSUMERS = [
    _p("l{x}", "L", "rs1", "memory"),
    _p("amoswap.{x}", "A", "rs1", "memory", "Zaamo"),
    _p("flw", "FL", "rs1", "float", "F"),
]

# Taken control transfers whose target is the IUT.
PC_PRODUCERS = [
    _p("jal", "J", "rd", "control"),
    _p("jalr", "JR", "rd", "control"),
    _p("beq", "B", "rs1", "control"),
]

# Writers and readers of the accumulated FP exception flags and of the dynamic rounding mode.
# CSR partners reach the field through either alias CSR.
FFLAGS_PRODUCERS = [
    _p("fflags", "CSR_SET", "", "csr", "F"),
    _p("fcsr", "CSR_SET", "", "csr", "F"),
    _p("fdiv.{p}", "FR", "", "float", "{fp}"),
]
FFLAGS_CONSUMERS = [
    _p("fflags", "CSR_READ", "", "csr", "F"),
    _p("fcsr", "CSR_READ", "", "csr", "F"),
]
FRM_PRODUCERS = [
    _p("frm", "CSR_SET", "", "csr", "F"),
    _p("fcsr", "CSR_SET", "", "csr", "F"),
]


@dataclass(frozen=True)
class Operand:
    """An IUT operand that can carry a hazard: its producers and consumers, and whether the IUT reads or writes it.

    shared: the IUT parameter holding the shared register, or None for implicit operands (pc, CSR fields).
    """

    producers: list[Partner]
    consumers: list[Partner]
    reads: bool
    writes: bool
    shared: str | None


OPERANDS: dict[str, Operand] = {
    **{op: Operand(INT_PRODUCERS, INT_CONSUMERS, True, False, op) for op in ("rs1", "rs2")},
    "rd": Operand(INT_PRODUCERS, INT_CONSUMERS, False, True, "rd"),
    **{op: Operand(FP_PRODUCERS, FP_CONSUMERS, True, False, op) for op in ("fs1", "fs2", "fs3")},
    "fd": Operand(FP_PRODUCERS, FP_CONSUMERS, False, True, "fd"),
    "mem": Operand(MEM_PRODUCERS, MEM_CONSUMERS, True, True, "rs1"),  # reads/writes refined by the IUT's class
    "pc": Operand(PC_PRODUCERS, [], True, False, None),
    "fflags": Operand(FFLAGS_PRODUCERS, FFLAGS_CONSUMERS, True, True, None),  # flags accumulate
    "frm": Operand(FRM_PRODUCERS, [], True, False, None),
}

# FP precision -> (arithmetic extension, load/store extension, load/store letter)
FP_PRECISIONS = {"s": ("F", "F", "w"), "d": ("D", "D", "d"), "h": ("Zfh", "Zfhmin", "h"), "q": ("Q", "Q", "q")}

_POINTER_CLASSES = {"load", "store", "jump"}
_DATA_PTR_ADVANCE = "SIG_STRIDE # increment data_ptr"
_BYTES = {"b": 1, "h": 2, "w": 4, "d": 8, "q": 16}
# Hazard tests never use x0, ra or sp: formatters for c.jalr, c.lwsp etc. use ra or sp implicitly.
EXCLUDE_REGS = [0, 1, 2]
_PARTNER_TARGET = "9:"  # the partner's "1:" target label is renumbered so it can't capture the IUT's "1f"


@dataclass(frozen=True)
class Case:
    """One hazard scenario: kind, which instruction runs first, and the partner."""

    kind: str  # raw, war, waw
    iut_first: bool
    partner: Partner

    def bin_name(self, delay: int) -> str:
        """Label suffix; bins exist only for the IUT-second, delay-0 cases."""
        return f"{self.kind}_{self.partner.category}{'_iut_first' if self.iut_first else ''}_d{delay}"


@dataclass(frozen=True)
class Resolved:
    """A partner with its templates filled in for one testcase."""

    name: str
    exts: tuple[str, ...]
    gate: str | None


@dataclass
class Block:
    """Setup, test and check lines of one formatted instruction."""

    setup: list[str]
    test: list[str]
    check: list[str]


def _classes(instr_type: str) -> set[str]:
    if instr_type.startswith("CSR_"):
        return set()
    return set(get_instruction_type_config(instr_type).instruction_class)


def _fp_precision(instr_name: str, operand: str) -> str:
    """FP precision (s, d, h, q) of an IUT operand; bf16 values use the half-precision partners."""
    parts = instr_name.removeprefix("c.").split(".")
    if parts[0][:2] in ("fl", "fs") and len(parts) == 1:  # flw, fsd, flwsp, ...
        letter = parts[0][2]
    elif len(parts) == 3 and parts[0] in ("fcvt", "fcvtmod", "fmv", "fmvh", "fmvp"):
        dest, source = parts[1:]
        letter = dest if operand == "fd" or source == "x" else source
    else:
        letter = parts[-1]
    return {"d": "d", "h": "h", "bf16": "h", "q": "q"}.get(letter, "s")


def _resolve(partner: Partner, instr_name: str, operand: str, test_data: TestData) -> Resolved:
    precision = _fp_precision(instr_name, operand)
    fp_ext, fpmem_ext, letter = FP_PRECISIONS[precision]
    fill = {"x": "w" if test_data.xlen == 32 else "d", "p": precision, "m": letter, "fp": fp_ext, "fpmem": fpmem_ext}
    exts = tuple(e.format(**fill) for e in partner.ext.split(",")) if partner.ext else ()
    gate = partner.gate or (" && ".join(f"defined({e.upper()}_SUPPORTED)" for e in exts) if exts else None)
    return Resolved(partner.name.format(**fill), exts, gate)


def _available(partners: list[Partner], test_data: TestData) -> list[Partner]:
    return [p for p in partners if p.xlen in (None, test_data.xlen)]


def _one_per_category(partners: list[Partner]) -> list[Partner]:
    categories = dict.fromkeys(p.category for p in partners)
    return [choice([p for p in partners if p.category == category]) for category in categories]


def _is_pointer(operand: str, instr_type: str) -> bool:
    return operand == "rs1" and bool(_POINTER_CLASSES & _classes(instr_type))


def _cases(operand: str, instr_type: str, test_data: TestData) -> list[Case]:
    """List the hazard scenarios for one IUT operand."""
    op = OPERANDS[operand]
    reads, writes = op.reads, op.writes
    if operand == "mem":
        reads, writes = "load" in _classes(instr_type), "store" in _classes(instr_type)
    pointer = _is_pointer(operand, instr_type)
    producers = _available(POINTER_PRODUCERS if pointer else op.producers, test_data)
    consumers = _available(op.consumers, test_data)
    cases: list[Case] = []
    if reads:
        cases += [Case("raw", False, p) for p in _one_per_category(producers)]
        if operand != "pc" and not pointer:
            cases.append(Case("war", True, choice(producers)))
    if writes:
        if consumers:
            cases += [Case("raw", True, p) for p in _one_per_category(consumers)]
            cases.append(Case("war", False, choice(consumers)))
        cases += [Case("waw", True, choice(producers)), Case("waw", False, choice(producers))]
    return cases


def _access_bytes(name: str) -> int:
    """Bytes accessed by a scalar memory instruction."""
    if name.startswith("cbo."):
        return 64
    if name.startswith(("amo", "lr.", "sc.")):
        return _BYTES[name.split(".")[1][0]]
    base = name.removeprefix("c.").removeprefix("f")
    return _BYTES[base[1]]


def _load_offset(load_name: str, load_type: str, *, store_name: str) -> int:
    """Random naturally aligned load offset inside the store's bytes, within the load's immediate range."""
    config = get_instruction_type_config(load_type)
    if not isinstance(config.imm_bits, int):
        return 0
    limit = 2 ** (config.imm_bits - 1) if config.imm_signed else 2**config.imm_bits
    size = _access_bytes(load_name)
    return choice([k for k in range(0, max(_access_bytes(store_name), size), size) if k < limit])


def _fp_load_type(name: str) -> str | None:
    """Precision of a partner's FP source registers, from its mnemonic."""
    if not name.startswith("f"):
        return None
    return {"d": "double", "h": "half", "q": "quad"}.get(name.split(".")[-1][-1], "single")


def _csr_value(csr: str, operand: str, iut: InstructionParams) -> int:
    """A legal value for a CSR_SET partner that changes the IUT's implicit operand."""
    frm = iut.csr_frm_val or 0
    if operand == "frm":
        new_frm = choice([m for m in range(5) if m != frm])
        return new_frm if csr == "frm" else new_frm << 5
    flags = randint(1, 31)
    return flags if csr == "fflags" else frm << 5 | flags


def _lines(code: str) -> list[str]:
    return [line for line in code.split("\n") if line]


def _format(name: str, instr_type: str, params: InstructionParams, test_data: TestData, *, partner: bool) -> Block:
    """Format one instruction. A data-slot load advances the data pointer in its setup instead of its check,
    so a setup that runs after it reads the next slot."""
    if instr_type == "CSR_READ":
        return Block([], [f"csrr x{params.rd}, {name} # read {name}"], [write_sigupd(params.rd, test_data)])
    if instr_type == "CSR_WRITE":
        return Block(
            [],
            [f"csrw {name}, x{params.rs1} # write {name}"],
            [f"csrr x{params.rd}, {name} # read back {name}", write_sigupd(params.rd, test_data)],
        )
    if instr_type == "CSR_SET":
        return Block([f"LI(x{params.rs1}, {params.rs1val}) # new {name} value"], [f"csrw {name}, x{params.rs1}"], [])
    setup, test, check = (_lines(s) for s in format_instruction(name, instr_type, test_data, params))
    if partner:
        setup, test, check = ([_relabel(line) for line in lines] for lines in (setup, test, check))
    advance = [line for line in check if line.endswith(_DATA_PTR_ADVANCE)]
    return Block([*setup, *advance], test, [line for line in check if line not in advance])


def _relabel(line: str) -> str:
    return _PARTNER_TARGET if line == "1:" else re.sub(r"\b1f\b", _PARTNER_TARGET[0] + "f", line)


def _gate(lines: list[str], partner: Resolved, data_values: int, test_data: TestData) -> list[str]:
    """Run *lines* only when the partner's extensions are implemented, keeping the data pointer aligned."""
    if partner.gate is None or not lines:
        return lines
    data_reg = test_data.int_regs.data_reg
    skip = (
        [f"addi x{data_reg}, x{data_reg}, {data_values}*SIG_STRIDE # skip partner test data"] if data_values else None
    )
    return gated(arch_block(lines, *partner.exts), partner.gate, skip)


def _split_at_target(check: list[str], target: str) -> tuple[list[str], list[str]]:
    """Split a control transfer's check after its target label (no split for other instructions)."""
    if target not in check:
        return [], check
    index = check.index(target) + 1
    return check[:index], check[index:]


def _iut_params(instr_type: str, operand: str, test_data: TestData) -> InstructionParams:
    fixed: dict[str, Any] = {"frm": "dyn"} if operand == "frm" else {}
    return generate_random_params(test_data, instr_type, exclude_regs=EXCLUDE_REGS, **fixed)


def _partner_params(
    partner: Partner, name: str, fixed: dict[str, Any], operand: str, iut: InstructionParams, test_data: TestData
) -> InstructionParams:
    if partner.instr_type == "CSR_SET":
        reg = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        return InstructionParams(rs1=reg, rs1val=_csr_value(partner.name, operand, iut))
    if partner.instr_type.startswith("CSR_"):
        params = InstructionParams(**fixed)
        if params.rd is None:
            params.rd = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        return params
    params = generate_random_params(test_data, partner.instr_type, exclude_regs=EXCLUDE_REGS, **fixed)
    params.fp_load_type = _fp_load_type(name)  # type: ignore[assignment]
    return params


def _hazard_testcase(
    instr_name: str, instr_type: str, operand: str, coverpoint: str, case: Case, delay: int, test_data: TestData
) -> TestChunk:
    partner = case.partner
    resolved = _resolve(partner, instr_name, operand, test_data)
    memory = operand == "mem"
    pointer = _is_pointer(operand, instr_type)
    role = choice(partner.roles)

    tc = test_data.begin_test_chunk()
    iut = _iut_params(instr_type, operand, test_data)
    fixed: dict[str, Any] = dict(partner.fixed)
    shared_param = OPERANDS[operand].shared
    shared = getattr(iut, shared_param) if shared_param else None
    if shared_param:
        assert shared is not None, f"{instr_name} has no {operand}"
        fixed[role] = shared
    if partner.instr_type == "B" and not case.iut_first:
        fixed["rs2val"] = fixed["rs1val"] = randint(0, 2**test_data.xlen - 1)  # taken, so the IUT follows the branch
    if memory:
        # Stores use offset 0 from the shared base; a load reads a naturally aligned part of the store.
        partner_stores = "store" in _classes(partner.instr_type)
        load_name, load_type = (instr_name, instr_type) if partner_stores else (resolved.name, partner.instr_type)
        offset = _load_offset(load_name, load_type, store_name=resolved.name if partner_stores else instr_name)
        if iut.immval is not None:
            iut.immval = 0 if "store" in _classes(instr_type) else offset
        if "immval" in fixed or "immval" in (get_instruction_type_config(partner.instr_type).required_params or ()):
            fixed["immval"] = 0 if partner_stores else offset
    params = _partner_params(partner, resolved.name, fixed, operand, iut, test_data)

    first = "IUT" if case.iut_first else "partner"
    tc.code.append(
        f"# Testcase {coverpoint} {case.kind.upper()}: {first} first; partner {resolved.name} {role}, "
        f"IUT {instr_name} {operand}, delay {delay}"
    )
    label = test_data.add_testcase(case.bin_name(delay), coverpoint)

    # Format in emission order. The setup that defines the shared address (the store's, for memory hazards) goes last.
    partner_last = memory and "store" in _classes(partner.instr_type)
    blocks: dict[str, Block] = {}
    data_count = 0
    for who in ("IUT", "partner") if partner_last else ("partner", "IUT"):
        start = len(tc.data_values)
        if who == "IUT":
            blocks[who] = _format(instr_name, instr_type, iut, test_data, partner=False)
        else:
            blocks[who] = _format(resolved.name, partner.instr_type, params, test_data, partner=True)
            data_count = len(tc.data_values) - start
    iut_block, partner_block = blocks["IUT"], blocks["partner"]

    # A pointer producer copies the pointer from a second register; the IUT's register gets a stale
    # neighbouring address, so a DUT that misses the RAW hazard accesses the wrong location.
    stale: list[str] = []
    if pointer:
        if partner.instr_type == "L":
            stale = [f"SREG x{shared}, 0(x{params.rs1}) # put the pointer in the load's data slot"]
        else:
            stale = [f"mv x{params.rs1}, x{shared} # producer copies the pointer"]
        stale.append(f"xori x{shared}, x{shared}, 8 # stale pointer")

    p_block = Block(
        *(
            _gate(lines, resolved, n, test_data)
            for lines, n in ((partner_block.setup, data_count), (partner_block.test, 0), (partner_block.check, 0))
        )
    )
    setups = [*iut_block.setup, *p_block.setup] if partner_last else [*p_block.setup, *iut_block.setup]
    tc.code.extend([*setups, *_gate(stale, resolved, 0, test_data)])

    # A control transfer that runs first lands on the second instruction.
    if case.iut_first:
        first_test, second_block = iut_block.test, p_block
        target, first_rest = _split_at_target(iut_block.check, "1:")
    else:
        first_test, second_block = p_block.test, iut_block
        target, first_rest = (
            _gate(part, resolved, 0, test_data) for part in _split_at_target(partner_block.check, _PARTNER_TARGET)
        )
    restore = [f"LA(x{shared}, scratch) # restore the shared base address"] if memory else []
    tc.code.extend([label, *first_test, *target, *["nop # delay"] * delay, *second_block.test])
    tc.code.extend([*second_block.check, *restore, *first_rest])

    chunk = test_data.end_test_chunk()
    test_data.int_regs.return_registers(sorted({*iut.used_int_regs, *params.used_int_regs}))
    test_data.float_regs.return_registers(sorted({*iut.used_float_regs, *params.used_float_regs}))
    test_data.vec_regs.deallocate_operands()
    return chunk


@add_coverpoint_generator("cp_hazard")
def make_cp_hazard(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate RAW, WAR and WAW hazard tests for one IUT operand at delay 0 and a random delay of 1-3."""
    operand = coverpoint.removeprefix("cp_hazard_").split("_")[0]  # cp_hazard_mem_<load|store|amo> -> mem
    if operand not in OPERANDS:
        raise ValueError(f"Unknown hazard operand {operand!r} in {coverpoint} for {instr_name}")
    return [
        _hazard_testcase(instr_name, instr_type, operand, coverpoint, case, delay, test_data)
        for case in _cases(operand, instr_type, test_data)
        for delay in (0, randint(1, 3))
    ]
