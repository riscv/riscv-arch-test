##################################
# constants.py
#
# Package-wide constants for testgen.
# jcarlin@hmc.edu Jan 2026
# SPDX-License-Identifier: Apache-2.0
##################################

"""Package-wide constants for testgen."""

# Assembly indentations
INDENT = "  "


def indent_asm(line: str) -> str:
    """Add INDENT to an assembly line unless it's already indented, a label, comment, or preprocessor directive."""
    if not line or line[0] in (" ", "\t", "#", "\n", "/"):
        return line
    colon_pos = line.find(":")
    if colon_pos > 0 and all(c.isalnum() or c == "_" for c in line[:colon_pos]):
        return line
    return f"{INDENT}{line}"


# =============================================================================
# Test Generation Configuration
# =============================================================================

# Max testcases per test file before splitting into multiple files. Individual test
# chunks won't be split, so if one test chunk exceeds this, the file will exceed this limit.
TESTCASES_PER_FILE = 1000
TESTCASES_PER_PRIV_FILE = 512

# Default number of traps allocated for a privileged test that does not specify its own count.
PRIV_TRAP_SIGUPD_COUNT = 1500

# Reserve registers for priv tests:
#   - x0: avoid so desired values are actually loaded into registers
#   - x1/ra: used as the return address for function calls
#   - x7 is clobbered in rtn_fm_mmode in rvtest_trap_handler.h  Might be freed up if this is redesigned.
#   - x10, x11, x12 (a0/a1/a2): Used by T-SBI.
#   - x16-x31: ensure the same test can be used for I or E bases
PRIV_EXCLUDE_REGS = [0, 1, 7, 10, 11, 12, *range(16, 32)]

# Bits 15:0 of mip/mie and their aliases hold the standard interrupts; bits 16 and up are for platform use.
STANDARD_INTERRUPT_BITS = 0xFFFF

# =============================================================================
# Extension Configuration
# =============================================================================

EXPERIMENTAL_EXTENSIONS = frozenset({"Zibi", "Zilx", "Zvabd"})

# Extensions that should generate RV32E/RV64E variants
# TODO: Add Zcmp and Zcmt when implemented
E_EXTENSION_TESTS = frozenset(
    {
        "I",
        "M",
        "Zmmul",
        "Zca",
        "Zcb",
        "Zba",
        "Zbb",
        "Zbs",
    }
)

# =============================================================================
# FLEN Mapping
# =============================================================================


def get_flen_for_extensions(extensions: list[str]) -> int:
    """Get the required FLEN for canonical extension components."""
    if "Q" in extensions:
        return 128
    if "D" in extensions:
        return 64
    return 32


# =============================================================================
# Coverpoint Configuration
# =============================================================================

# Coverpoints that don't need dedicated test generation
# (they are already covered by other tests)
SKIP_COVERPOINTS = frozenset(
    {
        # FP classification - covered elsewhere
        "cp_fclass",
    }
)

# =============================================================================
# Vector Configuration
# =============================================================================
MIN_SEW_MIN = 8
ELEN_MAX = 64
VLEN_MAX = 4096

# Bytes of vector test data emitted per data directive line
VECTOR_DATA_BYTES_PER_LINE = 32

# Length-suite operands share a pool of random data. Each operand of a testcase gets its own slot, which holds an
# EMUL=8 register group at VLEN_MAX.
VECTOR_LENGTH_DATA_POOL_SLOTS = 4
VECTOR_LENGTH_DATA_SLOT_BYTES = 8 * VLEN_MAX // 8
VECTOR_LENGTH_DATA_POOL_BYTES = VECTOR_LENGTH_DATA_POOL_SLOTS * VECTOR_LENGTH_DATA_SLOT_BYTES
