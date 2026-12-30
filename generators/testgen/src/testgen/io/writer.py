##################################
# io/writer.py
#
# Test file writing utilities.
# Jordan Carlin jcarlin@hmc.edu Jan 6 2026
# SPDX-License-Identifier: Apache-2.0
##################################

"""Test file writing utilities."""

import re
from pathlib import Path

from testgen.asm.sections import generate_test_data_section, generate_test_string_section, generate_vector_data_section
from testgen.constants import INDENT, indent_asm
from testgen.data.config import TestConfig
from testgen.data.registers import IntegerRegisterFile
from testgen.data.test_chunk import TestChunk
from testgen.io.templates import insert_footer_template, insert_header_template

SIGUPD_MARGIN = 10

# rvtest_Sroot_pg_tbl, and the rvtest_macros.h macros that name it
_S_PAGE_TABLE_RE = re.compile(
    r"rvtest_Sroot_pg_tbl"
    r"|\b(?:SUPERPAGE_)?PTE_SETUP_(?:RV32|RV64|SV32|SV39|SV48|SV57)"  # also the _FIXED variants
    r"|\bPTE_PERMUPD_RV32\b"
    r"|\bSATP_SETUP_(?:SV32|RV64)\b"
)


def _reinit_pointer_registers(first_chunk: TestChunk) -> str:
    """Emit code to restore non-default signature/data pointer registers.

    RVTEST_BEGIN initializes the signature pointer in x2 and the data pointer
    in x3 at the start of every test file. When an earlier file relocated
    those pointers (e.g. because a coverpoint tested `rd=x3`), subsequent
    files need to re-establish them in whichever registers the chunks expect.
    Uses independent LA macros rather than chained `mv`s so that the two
    loads never have read-after-write dependencies on each other.
    The signature pointer must be restored to the post-canary position used
    after RVTEST_BEGIN, not to the raw `signature_base` label itself.
    """
    lines: list[str] = []
    if first_chunk.start_sig_reg != IntegerRegisterFile.default_sig_reg:
        lines.extend(
            [
                f"{INDENT}LA(x{first_chunk.start_sig_reg}, signature_base) # restore signature pointer base",
                f"{INDENT}addi x{first_chunk.start_sig_reg}, x{first_chunk.start_sig_reg}, SIG_STRIDE # advance past canary",
            ]
        )
    if first_chunk.start_data_reg != IntegerRegisterFile.default_data_reg:
        lines.append(f"{INDENT}LA(x{first_chunk.start_data_reg}, rvtest_data_begin) # restore data pointer")
    return "\n".join(lines)


def write_test_file(
    test_config: TestConfig,
    instr_name: str | None,
    test_chunks: list[TestChunk],
    output_dir: Path,
    file_idx: int = 0,
    extra_defines: list[str] | None = None,
    split_name: str | None = None,
    is_vector: bool = False,
    csv_driven_priv: bool = False,
) -> Path:
    """
    Write a single test file and return its path.

    Args:
        test_config: Test configuration
        instr_name: Instruction name (None for priv tests)
        test_chunks: List of TestChunk objects containing assembly code and data
        output_dir: Directory to write the test file to
        file_idx: File index for the filename suffix (default 00)
        extra_defines: Additional #define statements for the test (e.g., trap handlers)
        split_name: Named-split label for priv tests (mutually exclusive with instr_name)
        is_vector: Set for vector tests
        csv_driven_priv: Set for tests that are csv-driven priv tests
    """
    if instr_name is not None and split_name is not None:
        raise ValueError("instr_name and split_name are mutually exclusive (unpriv tests should not use split_name).")
    if split_name is not None and (".." in split_name or "/" in split_name or "\\" in split_name):
        raise ValueError(f"Invalid split_name {split_name!r}; must not contain path separators or '..'.")
    testsuite = test_config.testsuite

    # Combine data from all test chunks
    data_values = [v for tc in test_chunks for v in tc.data_values]
    raw_data = [line for tc in test_chunks for line in tc.raw_data]
    vector_data_labels = [label for tc in test_chunks for label in tc.vector_labels]
    data_strings = [s for tc in test_chunks for s in tc.data_strings]
    sigupd_count = SIGUPD_MARGIN + sum(tc.sigupd_count for tc in test_chunks)
    trap_sigupd_count = sum(tc.trap_sigupd_count for tc in test_chunks)
    extra_defines = list(extra_defines or [])
    if trap_sigupd_count:
        extra_defines.append(f"#define TRAP_SIGUPD_COUNT {trap_sigupd_count}")
    if any("RVTEST_TEST_CSR" in line for tc in test_chunks for line in tc.code):
        extra_defines.append("#define RVTEST_USES_TEST_CSR")
    if any(_S_PAGE_TABLE_RE.search(line) for tc in test_chunks for line in [*tc.code, *tc.raw_data]):
        extra_defines.append("#define RVTEST_USES_S_PAGE_TABLES")
    if any(
        "rvtest_Hroot_pg_tbl" in line or "rvtest_Vroot_pg_tbl" in line
        for tc in test_chunks
        for line in [*tc.code, *tc.raw_data]
    ):
        extra_defines.append("#define RVTEST_USES_H_PAGE_TABLES")

    # Construct filename and paths
    if csv_driven_priv:
        filename = f"{test_config.name_prefix}_rv{test_config.xlen}-{instr_name}-{file_idx:02d}.S"
    elif instr_name is not None:
        filename = f"{test_config.name_prefix}-{instr_name}-{file_idx:02d}.S"
    elif split_name is not None:
        filename = f"{testsuite}_{split_name}-{file_idx:02d}.S"
    else:
        filename = f"{testsuite}-{file_idx:02d}.S"
    test_file = output_dir / filename
    if instr_name is None:
        arch_dir = f"rv{test_config.xlen}" if test_config.xlen else ""
    elif not csv_driven_priv:
        arch_dir = f"rv{test_config.xlen}{'e' if test_config.E_ext else 'i'}"
    else:
        arch_dir = ""
    test_file_relative = Path(arch_dir) / testsuite / filename

    # Test header
    header = insert_header_template(test_config, test_file_relative, sigupd_count, extra_defines)

    # Main test body: banner comment before coverpoint sections, 1 blank line between test chunks
    # Apply indent_asm to each line to ensure consistent indentation
    body_parts: list[str] = []
    # Re-establish signature/data pointers if the first chunk expects non-default registers
    # (because an earlier file's chunks relocated them via mv)
    reinit = _reinit_pointer_registers(test_chunks[0])
    if reinit:
        body_parts.append(reinit + "\n\n")
    for i, tc in enumerate(test_chunks):
        if tc.section_header:
            # Banner comment before coverpoint sections
            body_parts.append(tc.section_header + "\n\n")
        elif i > 0:
            body_parts.append("\n\n")
        body_parts.append("\n".join(indent_asm(line) for code in tc.code for line in code.split("\n")))
    body = "".join(body_parts)

    # Test footer
    test_data_section = generate_test_data_section(
        data_values,
        test_config.xlen,
        test_config.flen,
        is_vector,
    )
    vector_data_section = generate_vector_data_section(vector_data_labels)
    if test_data_section != "" and vector_data_section != "":
        test_data_section += "\n"
    test_data_section += vector_data_section
    if raw_data:
        raw_data_lines = "\n".join(raw_data).splitlines()
        test_data_section += "\n" + "\n".join(indent_asm(line) for line in raw_data_lines)
    test_string_section = generate_test_string_section(data_strings)
    footer = insert_footer_template(test_data_section, test_string_section)

    # Combine all test lines into final string
    test_string = f"{header}\n{body}\n{footer}"

    # Write test file if different from existing file. This avoids unnecessary rebuilds.
    test_bytes = test_string.encode()
    if not test_file.exists() or test_file.read_bytes() != test_bytes:
        test_file.write_bytes(test_bytes)

    return test_file
