##################################
# hazards/chain.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""Vector chain hazard generator (cp_hazard_chain).

Each testcase runs the instruction under test (IUT) inside a sequence of 3 to 6 adjacent vector instructions at a random
LMUL and a random vl of up to four times the sequence length. The other instructions use random functional units, and
each source is either the latest result or any other register, so a sequence mixes dependent instructions (a chain) with
independent ones (a convoy).
"""

from collections.abc import Collection
from copy import copy
from dataclasses import dataclass, field
from random import choice, randint, random
from typing import Any

from testgen.asm.helpers import arch_block, gated
from testgen.asm.vector_helpers import load_test_vtype, write_sigupd_v_len
from testgen.constants import VLEN_MAX
from testgen.coverpoints.hazards.blocks import EXCLUDE_REGS, format_block, hoist_exclusion
from testgen.coverpoints.hazards.partners import VECTOR_FP, VSET_TYPES, writes_mask
from testgen.coverpoints.hazards.values import use_small_offsets
from testgen.coverpoints.hazards.vector import (
    MAX_GROUP,
    free_group,
    is_maskable,
    iut_lmuls,
    release_for_iut,
    reserve_for_iut,
    vector_iut_params,
)
from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.formatters import get_instruction_type_config
from testgen.instructions.params import generate_random_params

# The instructions around the IUT, by functional unit. {d} is the destination, {a} and {b} the sources, {x} the base
# address, {e} the SEW and {m} an optional mask. The long-latency integer operation is a remainder, because a quotient
# of random values is almost always 0 or 1.
CHAIN_OPS = {
    "int": ("vadd.vv v{d}, v{a}, v{b}{m}", "vxor.vv v{d}, v{a}, v{b}{m}", "vredsum.vs v{d}, v{a}, v{b}{m}"),
    "mult": ("vmul.vv v{d}, v{a}, v{b}{m}", "vmacc.vv v{d}, v{a}, v{b}{m}", "vremu.vv v{d}, v{a}, v{b}{m}"),
    "permute": ("vslidedown.vi v{d}, v{a}, 1{m}", "vmv1r.v v{d}, v{a}"),
    "memory": ("vle{e}.v v{d}, (x{x}){m}", "vse{e}.v v{a}, (x{x}){m}"),
    "float": (
        "vfadd.vv v{d}, v{a}, v{b}{m}",
        "vfmacc.vv v{d}, v{a}, v{b}{m}",
        "vfdiv.vv v{d}, v{a}, v{b}{m}",
        "vfsqrt.v v{d}, v{a}{m}",
    ),
}
COPY = "vmv1r.v v{d}, v{a}"  # reaches registers that are not an aligned group at LMUL
WRITE_MASK = "vmsltu.vv v0, v{a}, v{b}"
MIN_VLEN = 128  # LMUL is chosen so that vl fits at this VLEN; smaller ones skip the testcases that don't fit
MEMORY = "vector_ls_random_base"


def aligned_groups(registers: Collection[int], size: int) -> list[int]:
    """The first register of each aligned group of size registers that lies within the given ones."""
    return [reg for reg in sorted(registers) if reg % size == 0 and set(range(reg, reg + size)) <= set(registers)]


@dataclass
class Chain:
    """The registers that the instructions around the IUT may use, each the first of a group at LMUL."""

    sew: int
    size: int  # registers in a group at LMUL
    base: int  # integer register with the address of the memory that they (and a load or store IUT) access
    work: list[int]
    readable: list[int]
    writable: list[int]
    sources: list[int]  # the IUT's source registers that an earlier instruction may write
    later: list[int]  # the IUT's source groups that a later instruction may write
    result: list[int]  # the registers that hold the IUT's result, if others may read it
    v0_free: bool  # they may write a mask to v0
    v0_valid: bool  # v0 holds a mask
    latest: int | None = None  # the most recent result
    written: set[int] = field(default_factory=set)
    unread: set[int] = field(default_factory=set)  # results that no instruction has read yet
    stored: bool = False

    def pass_iut(self, *, vl_changed: bool) -> None:
        """Update the registers after the IUT: its result can be read, and its sources written."""
        self.latest = None
        self.writable += self.later
        self.readable = [reg for reg in self.readable if reg not in self.result]
        self.readable += aligned_groups(self.result, self.size)
        self.unread -= set(self.sources)
        self.v0_valid &= not vl_changed  # the bits from the old vl up are agnostic

    def source(self, other: int | None = None) -> int:
        """The latest result or a random register, but not the other source, which would often give a constant."""
        if self.latest not in (None, other) and random() < 0.5:
            return self.latest
        return choice([reg for reg in self.readable if reg != other])

    def emit(self, template: str, ext: str | None = None, *, d: int | None = None, a: int | None = None) -> list[str]:
        """Format an instruction with random operands where d and a are not given. A floating-point instruction has an
        integer one in its place where ext is not implemented."""
        mask = ", v0.t" if self.v0_valid and random() < 0.25 else ""
        a = self.source(d if template == COPY else None) if a is None else a
        b = self.source(a)
        self.unread -= {reg - reg % self.size for reg, name in ((a, "{a}"), (b, "{b}")) if name in template}
        if d is None:  # preferably not a result that nothing has read, which would hide an error in it
            free = [reg for reg in self.writable if template != COPY or reg != a]
            d = choice([reg for reg in free if reg not in self.unread] or free)
        operands = {"d": d, "a": a, "b": b, "x": self.base, "e": self.sew, "m": mask}
        if template == WRITE_MASK:
            self.v0_valid = True
        elif template.startswith("vse"):
            self.stored = True
        else:
            group = d - d % self.size
            self.latest = group
            self.written.add(group)
            self.unread.add(group)
        lines = [template.format(**operands)]
        if ext is None:
            return lines
        other = ["vadd.vv v{d}, v{a}, v{b}{m}".format(**operands)]
        return gated(arch_block(lines, ext), f"defined({ext.upper()}_SUPPORTED)", other)

    def random_op(self, testsuite: str, *, d: int | None = None, a: int | None = None) -> list[str]:
        """A random instruction, with the given destination or first source if any."""
        needed = [name for name, reg in (("{d}", d), ("{a}", a)) if reg is not None]
        units = [unit for unit in CHAIN_OPS if unit != "float" or self.sew in VECTOR_FP]
        if self.v0_free and not needed:
            units.append("mask")
        unit = choice(units)
        if unit == "mask":
            return self.emit(WRITE_MASK)
        ops = [op for op in CHAIN_OPS[unit] if all(name in op for name in needed)]
        template = choice(ops)
        if unit == "float":
            ext = VECTOR_FP[self.sew][1]
            return self.emit(template, ext if ext != testsuite else None, d=d, a=a)
        return self.emit(template, d=d, a=a)


def _choose_shape(instr_name: str, instr_type: str, sew: int, length: int) -> tuple[float, int]:
    """A random vl of up to four times the sequence length, and a random LMUL that fits it if there is one."""
    config = get_instruction_type_config(instr_type).vector_data
    assert config is not None
    vl = randint(1, 4 * length)
    vl += -vl % config.egs
    lmuls = iut_lmuls(instr_name, instr_type, sew)
    if instr_type in VSET_TYPES:  # its formatter has no gate for the LMULs that need ELEN = 64
        lmuls = [lmul for lmul in lmuls if sew / lmul <= 32]
    fitting = [lmul for lmul in lmuls if MIN_VLEN * lmul / sew >= vl]
    lmul = choice(fitting or lmuls[-1:])
    return lmul, min(vl, max(int(MIN_VLEN * lmul / sew), config.egs))


def _iut_params(
    instr_name: str, instr_type: str, sew: int, lmul: float, vl: int, test_data: TestData
) -> InstructionParams:
    if instr_type in VSET_TYPES:
        value = {"immval": vl} if instr_type == "VSETIVLI" else {"rs1val": vl}
        iut = generate_random_params(
            test_data, instr_type, exclude_regs=EXCLUDE_REGS, sew=sew, lmul=lmul, ta=False, ma=False, **value
        )
        iut.vl = vl
        return iut
    needs_mask = "maskval" in (get_instruction_type_config(instr_type).required_params or set())
    masked = needs_mask or (is_maskable(instr_type) and random() < 0.5)
    # An unmasked instruction that produces a mask writes v0, and the next instruction uses it.
    fixed: dict[str, Any] = {"vd": 0} if writes_mask(instr_type) and not masked else {}
    no_v0 = {("v0", reg) for reg in ("vs1", "vs2", "vs3", "vd") if reg not in fixed}
    iut = vector_iut_params(
        instr_name, instr_type, sew, test_data, lmul=lmul, vl=vl, masked=masked, no_overlap=no_v0, **fixed
    )
    if fixed:
        test_data.vec_regs.allocate_operand("vd", 0, 1)
    use_small_offsets(instr_name, iut, test_data)
    return iut


def _make_chain(
    iut: InstructionParams,
    instr_type: str,
    size: int,
    operands: dict[str, tuple[int, int]],
    work: list[int],
    base: int,
) -> Chain:
    """Sort the IUT's vector registers by what its neighbours may do with them."""
    config = get_instruction_type_config(instr_type)
    assert config.vector_data is not None and iut.sew is not None
    spans = {name: set(range(first, first + width)) for name, (first, width) in operands.items()}
    vd = spans.pop("vd", set())
    index = (
        spans.get(config.vector_data.index_register or "", set()) if "indexed" in config.instruction_class else set()
    )

    sources: set[int] = set().union(*spans.values())
    mask_dest = writes_mask(instr_type)
    # The check of a mask runs the IUT again and the check of vcompress reads vs1, so a later instruction can't write
    # their sources. The tail of a mask is agnostic, as are the inactive and tail elements of an IUT whose vd overlaps
    # a source with another EEW, so no other instruction reads those.
    later = set() if mask_dest else sources - vd - index - (spans["vs1"] if instr_type == "VCOMPRESS" else set())
    readable = set() if mask_dest or iut.vd_different_eew_overlap else vd
    return Chain(
        sew=iut.sew,
        size=size,
        base=base,
        work=work,
        readable=aligned_groups(sources - (vd - readable), size) + work,
        writable=list(work),
        sources=sorted(sources - index),
        later=aligned_groups(later, size),
        result=sorted(readable),
        v0_free=not (iut.maskval or mask_dest),
        v0_valid=iut.maskval is not None,
    )


def _before_iut(chain: Chain, instr_type: str, testsuite: str) -> list[str]:
    """The instruction just before the IUT: it writes one of the IUT's sources (or its mask or memory) if it can."""
    groups = aligned_groups(chain.sources, chain.size)
    if chain.v0_valid and not writes_mask(instr_type) and (not chain.sources or random() < 0.3):
        return chain.emit(WRITE_MASK)
    if groups:
        return chain.random_op(testsuite, d=choice(groups))
    if chain.sources:  # a mask or scalar operand
        lines = chain.emit(COPY, d=choice(chain.sources))
        chain.latest = None
        return lines
    if "load" in get_instruction_type_config(instr_type).instruction_class:
        return chain.emit("vse{e}.v v{a}, (x{x}){m}")
    return chain.random_op(testsuite)


def _after_iut(chain: Chain, iut: InstructionParams, instr_type: str, testsuite: str) -> list[str]:
    """The instruction just after the IUT, which reads the IUT's result."""
    groups = aligned_groups(chain.result, chain.size)
    if groups:
        return chain.random_op(testsuite, a=choice(groups))
    if chain.result:  # an element 0 result
        return chain.emit(COPY, a=chain.result[0])
    if writes_mask(instr_type) and iut.vd == 0:
        chain.v0_valid = True
        return chain.emit("vmerge.vvm v{d}, v{a}, v{b}, v0")
    if iut.rd and instr_type not in VSET_TYPES:
        return chain.emit(f"vadd.vx v{{d}}, v{{a}}, x{iut.rd}{{m}}")
    if iut.fd is not None:
        return chain.emit(f"vfadd.vf v{{d}}, v{{a}}, f{iut.fd}{{m}}")
    if "store" in get_instruction_type_config(instr_type).instruction_class:
        return chain.emit("vle{e}.v v{d}, (x{x}){m}")
    return chain.random_op(testsuite)


def _load_registers(chain: Chain, iut: InstructionParams, test_data: TestData, tc: TestChunk) -> list[str]:
    """Load the working registers, whole, and the address of the shared memory."""
    sew = chain.sew
    if MEMORY not in test_data.vector_labels:
        test_data.register_vector_data(MEMORY, sew, random_elements=VLEN_MAX // sew)
    tc.vector_labels.append((MEMORY, *test_data.vector_labels[MEMORY]))
    whole = copy(iut)
    whole.lmul, whole.vl = chain.size, "vlmax"
    lines = [load_test_vtype(whole, "")]
    for i, reg in enumerate(chain.work):
        data = f"hazard_chain_{i}_sew{sew}"
        if data not in test_data.vector_labels:
            test_data.register_vector_data(data, sew, random_elements=VLEN_MAX * MAX_GROUP // sew)
        tc.vector_labels.append((data, *test_data.vector_labels[data]))
        lines += [f"LA(x{iut.temp_reg}, {data})", f"vle{sew}.v v{reg}, (x{iut.temp_reg})"]
    if (iut.lmul or 1) < 1:  # the IUT's setup may load only part of a source, and vmv1r.v copies all of it
        lines += [f"vmv.v.i v{reg}, 0xd" for reg in chain.readable if reg not in chain.work]
    return [*lines, f"LA(x{chain.base}, {MEMORY})"]


def _make_sequence(
    chain: Chain,
    iut: InstructionParams,
    iut_test: list[str],
    instr_type: str,
    length: int,
    position: int,
    testsuite: str,
) -> list[str]:
    """The IUT, after at least two instructions and before one if the sequence is long enough, among random ones."""
    sequence: list[str] = []
    for i in range(length):
        if i == position:
            sequence += iut_test
            chain.pass_iut(vl_changed=instr_type in VSET_TYPES)
        elif i == position - 1:
            sequence += _before_iut(chain, instr_type, testsuite)
        elif i == position + 1:
            sequence += _after_iut(chain, iut, instr_type, testsuite)
        else:
            sequence += chain.random_op(testsuite)
    return sequence


def _check_neighbors(chain: Chain, iut: InstructionParams, test_data: TestData) -> list[str]:
    """Check every result that the IUT's check doesn't cover. Memory is loaded back last."""
    check = copy(iut)
    check.maskval, check.vs1, check.vd_different_eew_overlap = None, None, False
    lines: list[str] = []
    for reg in chain.work:
        if reg in chain.written:
            check.vd = reg
            lines += write_sigupd_v_len(test_data, check, chain.size)
    if chain.stored:
        check.vd = chain.work[0]
        lines += [f"vle{chain.sew}.v v{check.vd}, (x{chain.base}) # read back the stores"]
        lines += write_sigupd_v_len(test_data, check, chain.size)
    return lines


def _chain_testcase(instr_name: str, instr_type: str, coverpoint: str, sew: int, test_data: TestData) -> TestChunk:
    length = randint(3, 6)
    position = randint(2, max(2, length - 2))
    lmul, vl = _choose_shape(instr_name, instr_type, sew, length)
    max_vl = vl

    tc = test_data.begin_test_chunk()
    vec_regs = test_data.vec_regs.copy()
    iut = _iut_params(instr_name, instr_type, sew, lmul, vl, test_data)
    reservation = reserve_for_iut(instr_name, instr_type, test_data)
    work = [free_group(test_data, lmul) for _ in range(2)]
    base = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
    chain = _make_chain(iut, instr_type, int(max(lmul, 1)), reservation.iut_operands, work, base)
    release_for_iut(reservation, test_data)

    tc.code.append(
        f"# Testcase {coverpoint}: {length} instructions, IUT {instr_name} is number {position + 1}, SEW {sew}"
    )
    label = test_data.add_testcase(f"chain_sew{sew}", coverpoint)
    body = _load_registers(chain, iut, test_data, tc)
    iut_block = format_block(instr_name, instr_type, iut, test_data, partner=False)
    exclusion = hoist_exclusion(iut_block)
    body += iut_block.setup
    if instr_type in VSET_TYPES:  # the instructions before it run at another vl
        before = copy(iut)
        before.vl = choice([n for n in range(1, min(4 * length, int(MIN_VLEN * lmul / sew)) + 1) if n != vl])
        max_vl = max(vl, before.vl)
        body.append(load_test_vtype(before, ""))
    sequence = _make_sequence(chain, iut, iut_block.test, instr_type, length, position, test_data.testsuite)
    body += ["nop # vary the sequence's fetch alignment"] * randint(0, 1)
    body += [label, *sequence, *iut_block.check, load_test_vtype(iut, ""), *_check_neighbors(chain, iut, test_data)]

    vlen = max(32, 1 << (int(max_vl * sew / lmul) - 1).bit_length())
    needs_vlen = vlen > 32 and f"ZVL{vlen}B" not in (exclusion or "")
    conditions = [c for c in (exclusion, f"defined (ZVL{vlen}B_SUPPORTED)" if needs_vlen else None) if c]
    data_reg = test_data.int_regs.data_reg
    skip = [f"addi x{data_reg}, x{data_reg}, {len(tc.data_values)}*SIG_STRIDE # skip test data"]
    tc.code.extend(gated(body, " && ".join(conditions) or None, skip if tc.data_values else None))

    chunk = test_data.end_test_chunk()
    test_data.int_regs.return_registers(sorted({*iut.used_int_regs, base}))
    test_data.float_regs.return_registers(sorted(iut.used_float_regs))
    test_data.vec_regs.restore(vec_regs)
    return chunk


@add_coverpoint_generator("cp_hazard_chain")
def make_hazard_chain(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate one sequence around the IUT at each SEW (a random one for vset{i}vl{i})."""
    sews, coverpoint = extract_coverpoint_sews(coverpoint)
    return [
        _chain_testcase(instr_name, instr_type, coverpoint, sew, test_data) for sew in sews or [choice((8, 16, 32))]
    ]
