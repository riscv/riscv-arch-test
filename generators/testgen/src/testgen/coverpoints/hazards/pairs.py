##################################
# hazards/pairs.py
#
# SPDX-License-Identifier: Apache-2.0
##################################

"""Hazard coverpoint generator (cp_hazard_<operand>).

Each testcase pairs the instruction under test (IUT) with a partner instruction that writes or reads one IUT operand.
The CTP describes the cases (docs/ctp/src/hazards.adoc)."""

from dataclasses import dataclass, field, replace
from random import choice, randint
from typing import Any

from testgen.asm.helpers import arch_block, gated
from testgen.asm.vector_helpers import load_test_vtype
from testgen.constants import VLEN_MAX
from testgen.coverpoints.hazards.blocks import (
    EXCLUDE_REGS,
    PARTNER_TARGET,
    STALE_TARGET,
    Block,
    format_block,
    hoist_exclusion,
    split_at_target,
)
from testgen.coverpoints.hazards.cases import Case, hazard_cases
from testgen.coverpoints.hazards.partners import (
    MASK_OVERWRITTEN,
    OPERANDS,
    PSEUDO_TYPES,
    VSET_TYPES,
    WHOLE_REGISTER_TYPES,
    ZILX_TYPES,
    Partner,
    instr_classes,
    is_pointer,
    resolve,
)
from testgen.coverpoints.hazards.pseudo import format_pseudo, pseudo_params
from testgen.coverpoints.hazards.values import (
    RDN,
    RUP,
    VXRM_MODES,
    access_bytes,
    choose_iut_values,
    invert_mask,
    load_offset,
    set_elements,
)
from testgen.coverpoints.hazards.vector import (
    MAX_GROUP,
    Reservation,
    free_group,
    is_maskable,
    multi_register_results,
    pair_lmul,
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
from testgen.instructions.vector import parse_vector_instruction_info
from testgen.instructions.vector_params import generate_random_vector_params

_SP_FORMS = (
    "c.lwsp",
    "c.ldsp",
    "c.swsp",
    "c.sdsp",
    "c.flwsp",
    "c.fldsp",
    "c.fswsp",
    "c.fsdsp",
    "c.addi4spn",
    "c.addi16sp",
)
IMPLICIT_REGS = {**dict.fromkeys(_SP_FORMS, ("rs1", 2)), "c.jalr": ("rd", 1)}
# The shared parameter where it isn't the operand's usual one: Zilx has its base in rs2, and the formatters of c.li and
# c.lui call rd rs1.
SHARED_PARAMS = {**{(t, "mem"): "rs2" for t in ZILX_TYPES}, **{(t, "rd"): "rs1" for t in ("CI", "CIU")}}
SPILL_OFFSET = 128  # in the scratch region, above the bytes that memory hazards access


def _iut_params(
    instr_name: str,
    instr_type: str,
    operand: str,
    sew: int | None,
    test_data: TestData,
    *,
    masked: bool,
    lmul: float | None = None,
) -> InstructionParams:
    modes: dict[str, Any] = {"csr_frm_val": choice((RDN, RUP))} if operand == "frm" else {}
    if sew is None:
        fixed: dict[str, Any] = {"frm": "dyn", **modes} if modes else {}
        if instr_name == "c.addi16sp":  # the formatter takes the immediate as given: a nonzero multiple of 16
            fixed["immval"] = 16 * choice([i for i in range(-32, 32) if i])
        if instr_type in VSET_TYPES:
            # VLMAX is at least 16 and the AVL at most 15, so vl = AVL. With an rs2 hazard the AVL is the largest, so
            # vl = VLMAX, which differs between the vtypes of the fresh and the stale rs2.
            sew = choice((8, 16))
            fixed |= {"sew": sew, "lmul": sew // 2, "ta": True, "ma": True, "rs1val": randint(1, 7)}
            if operand == "rs2":
                fixed["rs1val"] = 2**test_data.xlen - 1
            if operand == "vl":
                fixed |= {"rd": 0, "rs1": 0}
        return generate_random_params(test_data, instr_type, exclude_regs=EXCLUDE_REGS, **fixed)
    if operand in ("vxrm", "vxsat"):  # a vxsat test sets vxrm too, so a vcsr partner can keep it
        modes["vxrm"] = choice(VXRM_MODES)
    lmul = lmul or pair_lmul(instr_name, instr_type, operand, sew)
    # The inactive and tail elements of a vd that overlaps a source with another EEW are agnostic, and the partner or
    # its check may read them. With a vd hazard, a vd that is also a source could get the value it already has.
    separate_vd = "all" if operand == "vd" else "eew"
    return vector_iut_params(
        instr_name, instr_type, sew, test_data, lmul=lmul, masked=masked, separate_vd=separate_vd, **modes
    )


def _partner_params(
    partner: Partner, name: str, fixed: dict[str, Any], operand: str, iut: InstructionParams, test_data: TestData
) -> InstructionParams:
    if partner.instr_type in PSEUDO_TYPES:
        return pseudo_params(partner, name, fixed, operand, iut, test_data)
    if partner.category.startswith("v"):
        assert iut.sew is not None and iut.lmul is not None, f"vector partner {name} needs a vector IUT"
        return generate_random_vector_params(
            test_data,
            name,
            partner.instr_type,
            iut.lmul,
            iut.sew,
            suite="length",
            vl="vlmax",
            label_tag="_partner",
            **fixed,
        )
    params = generate_random_params(test_data, partner.instr_type, exclude_regs=EXCLUDE_REGS, **fixed)
    if name.startswith("f"):  # precision of the partner's FP sources, from its mnemonic
        precision = {"d": "double", "h": "half", "q": "quad"}.get(name.split(".")[-1][-1], "single")
        params.fp_load_type = precision  # type: ignore[assignment]
    return params


def _shared_offset(case: Case, delay: int, width: int, iut: InstructionParams) -> int:
    """Which register of the IUT operand's group a vector partner shares: a random one, aligned to the partner's own
    group. Coverage bins look at the first register, so a case that fills a bin shares that one. Of the producers, only
    the vmem one must fill it: the others then also reach the later registers."""
    fills_bin = delay == 0 and not case.iut_first and (case.kind != "raw" or case.partner.category == "vmem")
    size = 1 if case.partner.instr_type in WHOLE_REGISTER_TYPES else int(max(iut.lmul or 1, 1))
    return 0 if fills_bin else choice(range(0, max(width - size, 0) + 1, size))


@dataclass
class Pair:
    """One testcase while it is built: the IUT, its partner, and what they share."""

    instr_name: str
    instr_type: str
    operand: str
    sew: int | None
    case: Case
    delay: int
    test_data: TestData
    partner_name: str  # with its templates filled in
    partner_exts: tuple[str, ...]
    role: str  # the partner's operand that holds the shared register
    fixed: dict[str, Any]  # the partner's fixed parameters
    iut: InstructionParams = field(init=False)
    partner: InstructionParams = field(init=False)
    shared_param: str | None = None  # the IUT's parameter that holds it
    shared: int | None = None
    implicit: tuple[str, int] = ("", 0)  # the IUT's parameter for an implicit register, and that register
    own_base: bool = False  # the partner has its own base register
    extra_regs: list[int] = field(default_factory=list)  # its base, the divisor of the slow case and delay_reg
    delay_reg: int | None = None  # for delay instructions: neither instruction nor any check uses it
    vector_temp: int | None = None
    saved_v0: int | None = None
    reservation: Reservation | None = None  # registers held for a vector IUT until it is formatted
    prelude: list[str] = field(default_factory=list)  # runs before both instructions
    wrong_path: list[str] = field(default_factory=list)  # follows a control transfer to the IUT

    @property
    def memory(self) -> bool:
        return self.operand == "mem"

    @property
    def vector_iut(self) -> bool:
        return self.sew is not None

    @property
    def vector_partner(self) -> bool:
        return self.case.partner.category.startswith("v")

    @property
    def partner_stores(self) -> bool:
        return "store" in instr_classes(self.case.partner.instr_type)

    @property
    def partner_last(self) -> bool:
        """The setup that defines a shared memory address goes last: the store's, or the vector instruction's when a
        vector IUT pairs with a scalar partner."""
        return self.memory and self.partner_stores and (self.vector_partner or not self.vector_iut)


def _choose_iut(pair: Pair) -> list[str]:
    """Choose the IUT's operands and the register that it shares. Returns the lines that free its implicit register."""
    instr_name, instr_type, operand = pair.instr_name, pair.instr_type, pair.operand
    case, test_data = pair.case, pair.test_data
    # In the adjacent WAW case with the partner first, a maskable IUT is masked: vd keeps the partner's inactive
    # elements.
    masked = operand == "v0" or (
        operand == "vd" and case.kind == "waw" and not case.iut_first and pair.delay == 0 and is_maskable(instr_type)
    )
    iut = pair.iut = _iut_params(instr_name, instr_type, operand, pair.sew, test_data, masked=masked, lmul=case.lmul)
    shared_param = pair.shared_param = SHARED_PARAMS.get((instr_type, operand), OPERANDS[operand].shared)
    pair.implicit = ("rs1", 1) if case.variant == "ra" else IMPLICIT_REGS.get(instr_name, ("", 0))
    implicit_param, implicit_reg = pair.implicit
    # Take the implicit register first, so that a signature or data pointer moves off it before any formatter uses
    # it. The IUT's formatter claims it again.
    relocate = test_data.int_regs.consume_registers([implicit_reg]) if implicit_reg else ""
    if shared_param:
        shared = getattr(iut, shared_param)
        if shared_param == implicit_param:
            if shared is not None:
                test_data.int_regs.return_register(shared)
                setattr(iut, shared_param, implicit_reg)
            shared = implicit_reg
        assert shared is not None, f"{instr_name} has no {operand}"
        shared += case.variant == "hi"
        # vrgather.vx and vrgather.vi read only element 1, and .vs crypto instructions only the first element group.
        first_only = instr_name in ("vrgather.vx", "vrgather.vi") or instr_type == "VS_EGS4"
        group = test_data.vec_regs.operand_map.get(shared_param)
        if group:
            if not (first_only or case.variant == "repeat"):
                shared += _shared_offset(case, pair.delay, group[1], iut)
            # Keep the shared group allocated when a formatter releases its own source operand of that name, so no check
            # uses it as a temporary before the other instruction's check reads it.
            test_data.vec_regs.operand_map["hazard_shared"] = group
        pair.shared = pair.fixed[pair.role] = shared
    return [relocate] if relocate else []


def _choose_addresses(pair: Pair) -> None:
    """Choose the offsets of a pair that shares memory."""
    instr_name, instr_type, iut, fixed = pair.instr_name, pair.instr_type, pair.iut, pair.fixed
    partner = pair.case.partner
    has_offset = "immval" in (get_instruction_type_config(partner.instr_type).required_params or ())
    if pair.vector_iut:
        if has_offset:
            fixed["immval"] = 0  # scalar partners access the first bytes of the vector
        return
    # Stores use offset 0 from the shared base; a load reads a naturally aligned part of the store.
    iut_access, partner_access = (instr_name, instr_type), (pair.partner_name, partner.instr_type)
    load, store = (iut_access, partner_access) if pair.partner_stores else (partner_access, iut_access)
    offset = load_offset(*load, store_name=store[0])
    if iut.immval is not None:
        iut.immval = 0 if "store" in instr_classes(instr_type) else offset
    if instr_type in ZILX_TYPES:
        iut.rs1val = offset if instr_type == "XL" else offset // access_bytes(instr_name)
    if has_offset:
        fixed["immval"] = 0 if pair.partner_stores else offset
    if partner.instr_type == "CBO":  # its setup dirties the byte at the offset (see _set_memory_access)
        fixed["immval"] = 16 * randint(1, 3)


def _choose_partner(pair: Pair) -> None:
    """Choose the partner's operands and the registers that only the testcase uses."""
    case, operand, iut, test_data = pair.case, pair.operand, pair.iut, pair.test_data
    slow = case.variant == "slow"
    # The partner gets its own base register where one of the two addresses is produced late: a store's in the slow
    # case, and a scalar reader's in a delayed WAR case.
    late_reader = pair.memory and case.kind == "war" and pair.delay > 0
    vector_reader = pair.vector_iut if case.iut_first else pair.vector_partner
    pair.own_base = slow or (late_reader and not vector_reader)
    pair.extra_regs = test_data.int_regs.get_registers(slow + pair.own_base, exclude_regs=EXCLUDE_REGS)
    if pair.own_base:
        pair.fixed["rs1"] = pair.extra_regs[0]
    if pair.vector_iut:
        pair.reservation = reserve_for_iut(
            pair.instr_name, pair.instr_type, test_data, check_group=case.variant != "repeat"
        )
    params = pair.partner = _partner_params(case.partner, pair.partner_name, pair.fixed, operand, iut, test_data)
    if pair.delay:
        pair.delay_reg = test_data.int_regs.get_register(exclude_regs=EXCLUDE_REGS)
        pair.extra_regs.append(pair.delay_reg)
    if late_reader and vector_reader:
        pair.vector_temp = free_group(test_data, iut.lmul)
    if operand == "v0" and case.iut_first:
        pair.saved_v0 = free_group(test_data, 1)
    if pair.vector_partner and not pair.memory and "load" in instr_classes(case.partner.instr_type):
        # Not the memory of a load IUT, which would then write the same data.
        params.rs1val_pointer = "hazard_partner_data"
        if params.rs1val_pointer not in test_data.vector_labels:
            test_data.register_vector_data(params.rs1val_pointer, 64, random_elements=VLEN_MAX * MAX_GROUP // 64)
    if operand == "v0":
        invert_mask(pair.partner_name, params, test_data)
    if operand == "fflags" and pair.vector_partner:  # every element is the smallest subnormal, divided by zero
        assert params.vs2_val_pointer is not None
        params.vs2_val_pointer = set_elements(test_data, params.vs2_val_pointer, 1, first_only=False)


def _format_pair(pair: Pair, tc: TestChunk) -> tuple[Block, Block]:
    """Format the IUT and the partner. A scalar instruction is formatted in emission order, because its setup reads the
    next data slots. A vector partner is formatted first, so the IUT's check temporaries avoid its registers (a store's
    read-back group is filled in its setup)."""
    test_data, partner = pair.test_data, pair.case.partner

    def format_iut() -> Block:
        if pair.reservation:
            release_for_iut(pair.reservation, test_data)
        if pair.implicit[1]:
            test_data.int_regs.return_register(pair.implicit[1])
        return format_block(pair.instr_name, pair.instr_type, pair.iut, test_data, partner=False)

    def format_partner() -> Block:
        if partner.instr_type in PSEUDO_TYPES:
            return format_pseudo(pair.partner_name, partner.instr_type, pair.partner, test_data)
        return format_block(pair.partner_name, partner.instr_type, pair.partner, test_data, partner=True)

    if pair.partner_last and not pair.vector_partner:
        iut_block = format_iut()
        return iut_block, format_partner()
    start = len(tc.data_values)
    partner_block = format_partner()
    assert not (pair.partner_last and len(tc.data_values) > start), (
        f"{pair.partner_name} setup would read the IUT's data slots"
    )
    return format_iut(), partner_block


def _stale_pointer(pair: Pair) -> tuple[list[str], list[str]]:
    """The producer copies the operand (a pointer, an AVL or a vtype) from a second register, and the IUT's register
    gets a stale but legal value. A DUT that misses the RAW hazard accesses the wrong location (a neighbouring
    doubleword, the next cache block for a cbo, the negated stride, or for a jump the end of the testcase, which skips
    its checks) or sets the wrong vl. Returns the setup and the lines that end the testcase."""
    shared, params, producer = pair.shared, pair.partner, pair.case.partner.instr_type
    if producer == "L":
        lines = [f"SREG x{shared}, 0(x{params.rs1}) # put the value in the load's data slot"]
    elif producer == "F2X":
        move = pair.partner_name.replace("fmv.x.", "fmv.") + ".x"
        lines = [f"{move} f{params.fs1}, x{shared} # the producer's source holds the value"]
    elif producer == "VMVXS":
        lines = [f"vmv.s.x v{params.vs2}, x{shared} # the producer's source holds the value"]
    else:
        lines = [f"mv x{params.rs1}, x{shared} # the producer copies the value"]
    if pair.operand == "rs2" and pair.vector_iut:
        return [*lines, f"neg x{shared}, x{shared} # stale stride"], []
    if "jump" in instr_classes(pair.instr_type):
        offset = f"{-(pair.iut.immval or 0):+d}"
        lines.append(f"LA(x{shared}, {STALE_TARGET[0]}f{offset}) # stale target, less the offset")
        return lines, [STALE_TARGET]
    if pair.instr_type == "CBO":
        return [*lines, f"addi x{shared}, x{shared}, UDB_CACHE_BLOCK_SIZE # stale pointer"], []
    return [*lines, f"xori x{shared}, x{shared}, 8 # stale pointer, AVL or SEW"], []


def _stale_values(pair: Pair) -> tuple[list[str], list[str]]:
    """The lines after both setups that give an operand a stale or late value, and the lines that end the testcase."""
    shared, params, partner = pair.shared, pair.partner, pair.case.partner
    lines, end = _stale_pointer(pair) if is_pointer(pair.operand, pair.instr_type) else ([], [])
    if partner.instr_type == "B" and pair.shared_param:
        # A branch consumer compares the shared register with its stale value, so its direction shows which it read.
        other = getattr(params, "rs2" if pair.role == "rs1" else "rs1")
        lines.append(f"mv x{other}, x{shared} # the branch's other source is the stale value")
    if pair.own_base:  # the later setup defines the address
        source, copy = (params.rs1, shared) if pair.partner_last else (shared, params.rs1)
        lines.append(f"mv x{copy}, x{source} # the two instructions have separate base registers")
    if pair.case.variant == "slow":
        one = pair.extra_regs[1]
        lines += [
            f"LI(x{one}, 1)",
            f"divu x{params.rs1}, x{params.rs1}, x{one} # the store's address arrives late",
            f"divu x{params.rs2}, x{params.rs2}, x{one} # and so does its data",
        ]
    return lines, end


def _restore_lines(pair: Pair, *, load_vtype: bool) -> list[str]:
    """Restore what the second instruction or its check changed and the first instruction's check needs."""
    iut = pair.iut
    lines: list[str] = []
    if pair.memory:
        base = iut.rs1val_pointer if pair.vector_iut else "scratch"
        first_type, first = (
            (pair.instr_type, iut) if pair.case.iut_first else (pair.case.partner.instr_type, pair.partner)
        )
        if first_type == "CBO":  # its check reads the byte that its setup dirtied
            base = f"{base} + {first.immval}"
        lines.append(f"LA(x{pair.shared}, {base}) # restore the shared base address")
    if pair.saved_v0 is not None:
        lines.append(f"vmv1r.v v0, v{pair.saved_v0} # restore the IUT's mask")
    if pair.vector_iut and load_vtype:
        # The second check may change vtype (mask-producing checks use e8, m8); both instructions ran at the IUT's.
        lines.append(f"{load_test_vtype(iut, '')} # restore the vtype for the first instruction's check")
    return lines


def _stall_reader(pair: Pair) -> list[str]:
    """Make the reader of a delayed WAR pair wait, so that the younger write has time to pass it. An instruction just
    before the pair writes a source of the reader with the value already there: not the shared register, which would
    make the younger write wait too, and preferably a vector, because its divide takes longer. A vector reader of memory
    waits for a store of the memory's own contents instead. Returns nothing if there is no such source, or at delay 0,
    which tests the pair alone."""
    if pair.case.kind != "war" or not pair.delay_reg:
        return []
    reader, shared, temp = pair.iut if pair.case.iut_first else pair.partner, pair.shared, pair.delay_reg
    if pair.vector_temp is not None:
        access = f"{reader.sew}.v v{pair.vector_temp}, (x{reader.rs1})"
        return [
            f"vle{access} # the data in memory",
            f"vse{access} # stall the reader: rewrite the memory it reads",
        ]
    if pair.case.iut_first and pair.implicit[0] == "rs1":  # the sp base is a source too
        reader = replace(pair.iut, rs1=pair.implicit[1])
    names = ("vs1", "vs2", "vs3", "fs1", "fs2", "fs3", "rs1", "rs2")
    sources = [(name[0], reg) for name in names if (reg := getattr(reader, name)) is not None]
    size = int(max(reader.lmul or 1, 1))  # the divide needs an aligned group, which can start below a narrower source
    sources = [(kind, reg - reg % size if kind == "v" else reg) for kind, reg in sources]
    sources = [
        (kind, reg)
        for kind, reg in sources
        if (kind, reg) != ("r", 0)
        and not (kind == pair.operand[0] and shared is not None and reg <= shared < reg + (size if kind == "v" else 1))
    ]
    if not sources:
        return []
    kind, reg = choice([source for source in sources if source[0] == "v"] or sources)
    if kind == "v":
        return [
            f"LI(x{temp}, 1)",
            f"vdivu.vx v{reg}, v{reg}, x{temp} # stall the reader: rewrite a source with the same value",
        ]
    load, store, prefix = ("FLREG", "FSREG", "f") if kind == "f" else ("LREG", "SREG", "x")
    return [
        f"LA(x{temp}, scratch + {SPILL_OFFSET})",
        f"{store} {prefix}{reg}, 0(x{temp})",
        f"{load} {prefix}{reg}, 0(x{temp}) # stall the reader: rewrite a source with the same value",
    ]


def _arrange(pair: Pair, iut: Block, partner: Block, label: str) -> list[str]:
    """Put the testcase in order: setups, label, first test, delay, second test, second check, first check."""
    stale, end = _stale_values(pair)
    stale += pair.prelude
    if pair.saved_v0 is not None:
        stale.append(f"vmv1r.v v{pair.saved_v0}, v0 # save the IUT's mask, which its check reads")
    setups = [*iut.setup, *partner.setup] if pair.partner_last else [*partner.setup, *iut.setup]
    # A control transfer that runs first lands on the second instruction.
    if pair.case.iut_first:
        first, second = iut, partner
        target, first_check = split_at_target(iut.check, "1:")
    else:
        first, second = partner, iut
        target, first_check = split_at_target(partner.check, PARTNER_TARGET)
        if target:
            target = [*target[:-1], *pair.wrong_path, target[-1]]
    # A random nop shifts this pair and every later one, so across a suite pairs fall at every offset in a fetch block:
    # some share a block and some straddle two.
    alignment = ["nop # vary the pair's fetch alignment"] * randint(0, 1)
    delays = [
        f"addi x{pair.delay_reg}, x0, {i + 1} # delay: independent of both instructions" for i in range(pair.delay)
    ]
    repeated = first.test if pair.case.variant == "repeat" else []
    return [
        *setups,
        *stale,
        *alignment,
        *_stall_reader(pair),
        label,
        *first.test,
        *target,
        *delays,
        *second.test,
        *repeated,
        *second.check,
        *_restore_lines(pair, load_vtype=bool(first_check)),
        *first_check,
        *end,
    ]


def _gate(pair: Pair, body: list[str], exclusions: list[str], data_count: int) -> list[str]:
    """Run the testcase only when the partner's extensions are implemented and the vector exclusions hold; otherwise
    the data pointer skips its test data, so later testcases stay aligned."""
    exts, test_data = pair.partner_exts, pair.test_data
    suite_exts = {test_data.config.testsuite, *test_data.config.extra_extensions}
    partner_gated = not set(exts) <= suite_exts  # the test already requires the partner's extensions
    conditions = [f"defined({ext.upper()}_SUPPORTED)" for ext in exts] if partner_gated else []
    conditions += exclusions
    gate = " && ".join(f"({c})" if "||" in c and len(conditions) > 1 else c for c in conditions) or None
    data_reg = test_data.int_regs.data_reg
    skip = [f"addi x{data_reg}, x{data_reg}, {data_count}*SIG_STRIDE # skip test data"] if data_count else None
    return gated(arch_block(body, *exts) if partner_gated else body, gate, skip)


def _hazard_testcase(
    instr_name: str,
    instr_type: str,
    operand: str,
    sew: int | None,
    coverpoint: str,
    case: Case,
    delay: int,
    test_data: TestData,
) -> TestChunk:
    partner = case.partner
    name, exts = resolve(partner, instr_name, operand, sew, test_data.xlen)
    if case.variant == "slow":
        exts += ("M",)
    role = choice(partner.roles.split("/"))
    pair = Pair(instr_name, instr_type, operand, sew, case, delay, test_data, name, exts, role, dict(partner.fixed))
    tc = test_data.begin_test_chunk()
    vec_regs = test_data.vec_regs.copy()
    relocate = _choose_iut(pair)
    if partner.instr_type == "B" and not case.iut_first:
        pair.fixed["rs2val"] = pair.fixed["rs1val"] = randint(0, 2**test_data.xlen - 1)  # taken, to reach the IUT
    if pair.memory:
        _choose_addresses(pair)
    pair.prelude, pair.wrong_path = choose_iut_values(instr_name, instr_type, operand, case, pair.iut, test_data)
    _choose_partner(pair)

    first = "IUT" if case.iut_first else "partner"
    tc.code.append(
        f"# Testcase {coverpoint} {case.kind.upper()}: {first} first; partner {name} {role}, "
        f"IUT {instr_name} {operand}, delay {delay}"
        + (f", SEW {sew}" if pair.vector_iut else "")
        + (", then the IUT again" if case.variant == "repeat" else "")
    )
    tc.code += relocate
    label = test_data.add_testcase(case.label_suffix(delay, sew), coverpoint)
    iut_block, partner_block = _format_pair(pair, tc)
    if partner is MASK_OVERWRITTEN:
        partner_block.check.clear()
    exclusions = list(dict.fromkeys(c for c in map(hoist_exclusion, (iut_block, partner_block)) if c))
    body = _arrange(pair, iut_block, partner_block, label)
    tc.code += _gate(pair, body, exclusions, len(tc.data_values))

    chunk = test_data.end_test_chunk()
    held = {*pair.iut.used_int_regs, *pair.partner.used_int_regs, *pair.extra_regs}
    test_data.int_regs.return_registers(sorted(held))
    test_data.float_regs.return_registers(sorted({*pair.iut.used_float_regs, *pair.partner.used_float_regs}))
    test_data.vec_regs.restore(vec_regs)
    return chunk


@add_coverpoint_generator("cp_hazard")
def make_cp_hazard(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Generate RAW, WAR and WAW hazard tests for one IUT operand at delay 0 and a random delay of 1-3,
    at each SEW of a vector IUT."""
    sews, coverpoint = extract_coverpoint_sews(coverpoint)
    operand = coverpoint.removeprefix("cp_hazard_").split("_")[0]  # cp_hazard_mem_<load|store|amo> -> mem
    if operand not in OPERANDS:
        raise ValueError(f"Unknown hazard operand {operand!r} in {coverpoint} for {instr_name}")
    return [
        _hazard_testcase(instr_name, instr_type, operand, sew, coverpoint, case, delay, test_data)
        for sew in sews or [None]
        for case in hazard_cases(operand, instr_type, sew, test_data)
        for delay in (0, randint(1, 3))
    ]


@add_coverpoint_generator("cp_hazard_vd_all")
def make_cp_hazard_vd_all(instr_name: str, instr_type: str, coverpoint: str, test_data: TestData) -> list[TestChunk]:
    """Read every register of a vector IUT's result with the next instruction, at each SEW. The LMUL is random, among
    those that give the result several registers."""
    sews, coverpoint = extract_coverpoint_sews(coverpoint)
    info = parse_vector_instruction_info(instr_name, instr_type)
    chunks: list[TestChunk] = []
    for sew in sews:
        results = multi_register_results(instr_name, instr_type, sew)
        assert results, f"{instr_name} has a result of one register at SEW {sew}"
        lmul, registers = choice(results)
        if info.segments > 1:  # the group may have any number of registers and start at any register
            partner = Partner(f"vsseg{info.segments}e{info.load_store_eew or sew}.v", "VSSEG", "vs3", "vmem")
        else:
            partner = choice(
                [
                    Partner(f"vmv{registers}r.v", "VMVR", "vs2", "vint"),
                    Partner(f"vs{registers}r.v", "VSR", "vs3", "vmem"),
                ]
            )
        case = Case("raw", True, partner, "repeat", lmul)
        chunks.append(_hazard_testcase(instr_name, instr_type, "vd", sew, coverpoint, case, 0, test_data))
    return chunks
