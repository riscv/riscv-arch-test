##################################
# formatters/registry.py
#
# Instruction formatter registry with automatic discovery.
# jcarlin@hmc.edu Jan 2026
# SPDX-License-Identifier: Apache-2.0
##################################

"""Instruction formatter registration, lookup, and rendering."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from testgen.data.params import InstructionParams
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk
from testgen.discovery import discover_and_import_modules
from testgen.exceptions import MissingRegistryItemError

# Type alias for instruction formatter functions
InstructionFormatter = Callable[[str, TestData, InstructionParams], tuple[list[str], list[str], list[str]]]

# Type alias for random_element_generator: (element count, EEW, register, instruction, params, test_data) -> elements,
# or None for uniformly random elements
RandomElementGenerator = Callable[[int, int, str, str, InstructionParams, TestData], list[int] | None]


class MissingInstructionFormatterError(MissingRegistryItemError):
    """Raised when no instruction formatter is registered for a given instruction type."""

    def __init__(self, instr_type: str, available_types: list[str] | None = None) -> None:
        registry_location = Path(__file__).parent / "types"
        super().__init__(
            instr_type,
            available_types,
            item_type="instruction formatter",
            registry_location=registry_location,
        )
        self.instr_type = instr_type


@dataclass
class VectorTypeConfig:
    """
    Configuration for a vector instruction type.

    This data class holds metadata specific to vector instructions.

    Attributes:
        overlap_constraints: Set of pairs of vector registers that cannot overlap
        masked_constraints: Set of pairs of vector register that cannot overlap only when masked
        mask_regs: Set of registers used as mask registers
        scalar_regs: Set of registers used as scalar registers
        widened_regs: Set of registers that are widened
        segmented_regs: Set of registers that are segmented for segmented load-store
        maskable: Whether the instruction admits the optional v0.t operand
        random_element_generator: Generates a source register's random elements where uniformly random ones would break
            the test (unordered operations) or make its result uninformative (see vector_data.py). Also called for rs1
            and fs1, with a count of 1
        egs: Element group size (used in vector crypto instructions)
        index_register: Register used to store index variables (e.g. vs1 for vrgatherei16)
        vlmax_regs: Source registers loaded at VLMAX in every suite, so their data labels hold a whole register group
        observed_at_vlmax: Source operands a vl=1 test cannot check (e.g. vs2 of vslide1up), so their register, vector
            edge and immediate coverpoints run at vl=VLMAX
        imm_log_random: Random immediates favor small values, as for an element index or slide offset
        require_zero_vstart: Nonzero vstart will trap with an illegal instruction exception
    """

    overlap_constraints: set[tuple[str, str]] = field(default_factory=set)
    masked_constraints: set[tuple[str, str]] | None = None
    mask_regs: set[str] = field(default_factory=set)
    scalar_regs: set[str] = field(default_factory=set)
    widened_regs: set[str] = field(default_factory=set)
    segmented_regs: set[str] = field(default_factory=set)
    maskable: bool = True
    random_element_generator: RandomElementGenerator | None = None
    egs: int = 1
    index_register: str | None = None
    vlmax_regs: set[str] = field(default_factory=set)
    observed_at_vlmax: set[str] = field(default_factory=set)
    imm_log_random: bool = False
    require_zero_vstart: bool = False


@dataclass
class InstructionTypeConfig:
    """Configuration for an instruction type.

    This dataclass holds metadata about an instruction type needed for parameter
    generation and validation, such as required parameters, register ranges, and
    immediate value constraints.

    Attributes:
        required_params: Set of parameters required for this instruction type (rs1, rdval, immval, etc.).
        reg_range: Iterable of valid register numbers for this instruction type.
        imm_bits: Number of bits for immediates. Can also be "xlen", "xlen_log2", "flen", or "flen_log2".
        imm_range: Explicit (min, max) range for immediate values. Mutually exclusive with imm_bits.
        imm_signed: Whether the immediate value is signed (default: True).
        imm_nonzero: Whether the immediate value must be nonzero (default: False).
        pair_regs: Set of registers that use even register pairs (e.g., {"rd", "rs2"}).
        excluded_regs: Registers to exclude for each operand.
        instruction_class: List of strings containing broader instruction categories (e.g. "load", "store", "indexed")
        vector_data: Optional attribute containing data necessary for vector instructions
    """

    required_params: set[str] | None = None
    reg_range: Iterable[int] | None = None
    imm_bits: int | Literal["xlen", "xlen_log2", "flen", "flen_log2"] | None = None
    imm_range: tuple[int, int] | None = None  # Explicit (min, max) range
    imm_signed: bool = True
    imm_nonzero: bool = False
    pair_regs: set[str] = field(default_factory=set)  # Registers that use register pairs (e.g., {"rd", "rs2"})
    excluded_regs: dict[str, set[int]] = field(default_factory=dict)
    instruction_class: list[Literal["load", "store", "indexed", "strided", "vector_fp"]] = field(default_factory=list)
    vector_data: VectorTypeConfig | None = None


# Registry: dict mapping instruction type to (instruction formatter, instruction type config)
_INSTRUCTION_FORMATTERS: dict[str, tuple[InstructionFormatter, InstructionTypeConfig]] = {}


def add_instruction_formatter(
    instr_type: str, instruction_type_config: InstructionTypeConfig
) -> Callable[[InstructionFormatter], InstructionFormatter]:
    """
    Register an instruction formatter for an instruction type.

    Args:
        instr_type: The instruction type string (e.g., "R", "I", "S")
        instruction_type_config: Metadata specifying required parameters and operand constraints.
    """

    def decorator(formatter_func: InstructionFormatter) -> InstructionFormatter:
        _INSTRUCTION_FORMATTERS[instr_type] = (formatter_func, instruction_type_config)
        return formatter_func

    return decorator


def get_instruction_type_config(instr_type: str) -> InstructionTypeConfig:
    """Get the configuration registered for an instruction type."""
    if instr_type not in _INSTRUCTION_FORMATTERS:
        raise MissingInstructionFormatterError(instr_type, list(_INSTRUCTION_FORMATTERS))
    return _INSTRUCTION_FORMATTERS[instr_type][1]


def _get_instruction_formatter(instr_type: str) -> InstructionFormatter:
    """Get the formatter function registered for an instruction type."""
    if instr_type not in _INSTRUCTION_FORMATTERS:
        raise MissingInstructionFormatterError(instr_type, list(_INSTRUCTION_FORMATTERS))
    return _INSTRUCTION_FORMATTERS[instr_type][0]


def format_instruction(
    instr_name: str, instr_type: str, test_data: TestData, params: InstructionParams
) -> tuple[str, str, str]:
    """
    Generate instruction test (setup, test, check).

    This generates register setup and the instruction itself, with signature update.
    Used when generating instruction sequences where each instruction result is captured.

    Args:
        instr_name: Instruction mnemonic
        instr_type: Instruction type code
        test_data: Test data context
        params: Instruction parameters

    Returns:
        Tuple of (setup_code, test_code, check_code) as strings
    """
    formatter = _get_instruction_formatter(instr_type)
    setup, test, check = formatter(instr_name, test_data, params)
    return "\n".join(setup), "\n".join(test), "\n".join(check)


def format_single_testcase(
    instr_name: str,
    instr_type: str,
    test_data: TestData,
    params: InstructionParams,
    desc: str,
    bin_name: str,
    coverpoint: str,
) -> TestChunk:
    """
    Generate a complete single-instruction testcase with setup and signature update.

    This is the main entry point for generating a full testcase including:
    - Test description comment
    - Register initialization
    - The instruction itself
    - Signature update

    Args:
        instr_name: Instruction mnemonic
        instr_type: Instruction type code
        test_data: Test data context
        params: Instruction parameters
        desc: Test description (e.g., "cp_rd (Test destination rd = x5)")
        bin_name: Coverpoint bin covered by this testcase
        coverpoint: Coverpoint name
    Returns:
        TestChunk containing the complete testcase
    """
    tc = test_data.begin_test_chunk()
    tc.code.append(f"# Testcase {desc}")

    # Register the testcase label first so SIGUPD references the current testcase
    label_line = test_data.add_testcase(bin_name, coverpoint)

    # Add test and signature update lines
    setup, test, check = format_instruction(instr_name, instr_type, test_data, params)
    if setup:
        tc.code.append(setup)
    tc.code.extend(
        [
            label_line,
            test,
        ]
    )
    if check:
        tc.code.append(check)

    return test_data.end_test_chunk()


# Discover and import instruction formatter plugins at module load.
discover_and_import_modules(Path(__file__).parent / "types", "testgen.formatters.types")
