##################################
# generate/unpriv.py
#
# Unprivileged test generation orchestration.
# jcarlin@hmc.edu Jan 2026
# SPDX-License-Identifier: Apache-2.0
##################################

"""Unprivileged test generation from CSV testplans."""

from pathlib import Path

from testgen.constants import (
    INDENT,
    PRIV_EXCLUDE_REGS,
    PRIV_TRAP_SIGUPD_COUNT,
    TESTCASES_PER_FILE,
    VLEN_MAX,
    get_flen_for_extensions,
)
from testgen.coverpoints import generate_tests_for_coverpoint
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.config import TestConfig
from testgen.data.registers import IntegerRegisterFile
from testgen.data.state import TestData
from testgen.data.test_chunk import TestChunk, split_test_chunks
from testgen.formatters.registry import get_instruction_type_config
from testgen.io.templates import canonicalize_extensions
from testgen.io.testplans import read_testplan
from testgen.io.writer import write_test_file


def _append_sig_reg_reset(test_file_chunks: list[TestChunk]) -> None:
    """Move the signature pointer back to the default register after the last testcase.

    Coverpoints that target x2 as a source/destination relocate the signature
    pointer to another register and leave it there. The test teardown code
    (RVTEST_CODE_END) assumes the signature pointer is in DEFAULT_SIG_REG, so
    emit a `mv` at the end of the final chunk to restore it.
    """
    last_chunk = test_file_chunks[-1]
    if last_chunk.end_sig_reg == IntegerRegisterFile.default_sig_reg:
        return
    reset = (
        "\n"
        f"{INDENT}mv x{IntegerRegisterFile.default_sig_reg}, x{last_chunk.end_sig_reg}"
        f" # restore signature pointer to default register for teardown"
    )
    last_chunk.code.append(reset)


def generate_unpriv_extension_tests(
    xlen: int, E_ext: bool, testsuite: str, testplan_dir: Path, output_test_dir: Path, is_priv: bool
) -> None:
    """
    Generate tests for all instructions in a given unprivileged testsuite.

    Args:
        xlen: Target XLEN (32 or 64)
        E_ext: Whether to generate RV32E tests
        testsuite: Testsuite to generate tests for (e.g., 'I', 'M', 'Zcb', 'Zicclsm')
        testplan_dir: Directory containing testplan CSV files
        output_test_dir: Directory to output generated tests
        is_priv: Set for csv-driven privileged tests
    """
    # Read testplan for this testsuite
    if is_priv:
        testplan_dir = testplan_dir / "priv"
    instructions = read_testplan(testplan_dir / f"{testsuite}.csv")
    if testsuite == "I" and E_ext:
        testsuite = "E"

    # Create testsuite-wide test configuration
    if is_priv:
        output_dir = output_test_dir / "priv" / testsuite
    else:
        output_dir = output_test_dir / f"rv{xlen}{'e' if E_ext else 'i'}/{testsuite}"
    output_dir.mkdir(parents=True, exist_ok=True)
    generated_files: set[Path] = set()

    # One test configuration per ExtraExtensions entry; a row with an extra extension gets its own
    # file/covergroup name prefix, header requirements, and FLEN, but stays in this testsuite's directory.
    test_configs: dict[tuple[str, ...], TestConfig] = {}
    for extra_extensions in {instr_data.extra_extensions for instr_data in instructions}:
        ext_components, _ = canonicalize_extensions(testsuite, xlen, E_ext, extra_extensions=extra_extensions)
        test_configs[extra_extensions] = TestConfig(
            xlen=xlen,
            flen=get_flen_for_extensions(ext_components),
            testsuite=testsuite,
            E_ext=E_ext,
            extra_extensions=extra_extensions,
            march_extensions=[] if testsuite == "Zilx" else None,
        )

    # Iterate through each instruction in the testsuite; generate separate test files for each
    for instr_data in instructions:
        # Skip instructions not valid for this xlen
        if (xlen == 32 and not instr_data.rv32) or (xlen == 64 and not instr_data.rv64):
            continue

        generated_files.update(
            _generate_unpriv_tests_for_instruction(
                instr_data.instr_name,
                instr_data.instr_type,
                instr_data.coverpoints,
                test_configs[instr_data.extra_extensions],
                output_dir,
                is_priv,
            )
        )

    # Priv generates both xlens in the same directory
    glob = f"*_rv{xlen}*.S" if is_priv else "*.S"
    for stale_file in set(output_dir.glob(glob)) - generated_files:
        stale_file.unlink()


def _generate_unpriv_tests_for_instruction(
    instr_name: str,
    instr_type: str,
    coverpoints: list[str],
    test_config: TestConfig,
    output_dir: Path,
    is_priv: bool,
) -> set[Path]:
    """
    Generate tests for a specific instruction based on its coverpoints.
    Splits test chunks into multiple test files if they exceed TESTCASES_PER_FILE.

    Args:
        instr_name: Instruction mnemonic (e.g., 'add', 'lw')
        instr_type: Type of instruction (e.g., 'R', 'I')
        coverpoints: List of coverpoints to generate
        test_config: Test configuration
        output_dir: Directory to output generated tests
        is_priv: Set for csv-driven priv tests
    """
    test_data = TestData(test_config, instr_name)
    all_test_chunks: list[TestChunk] = []
    generated_files: set[Path] = set()

    # F-type instructions do not have a registered formatter
    is_vector = get_instruction_type_config(instr_type).vector_data is not None

    if is_priv:
        test_data.int_regs.consume_registers(PRIV_EXCLUDE_REGS)

    # Iterate through each coverpoint and generate test chunks
    for coverpoint in coverpoints:
        # Skip cp_asm_count, std_vec, and std_trap_vec if mixed with other coverpoints
        _, cleaned_cp = extract_coverpoint_sews(coverpoint)
        if cleaned_cp in ["cp_asm_count", "std_vec", "std_trap_vec"] and len(coverpoints) > 1:
            continue

        all_test_chunks.extend(generate_tests_for_coverpoint(instr_name, instr_type, coverpoint, test_data))

    if is_priv:
        test_data.int_regs.return_registers(PRIV_EXCLUDE_REGS)

    # Split into test files and write
    test_files = split_test_chunks(all_test_chunks, TESTCASES_PER_FILE)
    for file_idx, test_file_chunks in enumerate(test_files):
        _append_sig_reg_reset(test_file_chunks)
        if is_vector:
            extra_defines = [
                "#define RVTEST_VECTOR",
                "#define VDSEW 64",
                f"#define RVTEST_VLEN_MAX {VLEN_MAX}",
            ]
        else:
            extra_defines = []

        if is_priv:
            extra_defines.append(f"#define TRAP_SIGUPD_COUNT {PRIV_TRAP_SIGUPD_COUNT}")

        generated_files.add(
            write_test_file(
                test_config,
                instr_name,
                test_file_chunks,
                output_dir,
                file_idx,
                extra_defines,
                is_vector=is_vector,
                csv_driven_priv=is_priv,
            )
        )

    # Clean up (make sure all registers were returned)
    test_data.destroy()
    return generated_files
