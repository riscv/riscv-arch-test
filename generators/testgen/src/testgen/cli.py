#!/usr/bin/env python3

##################################
# cli.py
#
# Command-line interface for test generation.
# jcarlin@hmc.edu Jan 2026
# SPDX-License-Identifier: Apache-2.0
##################################

"""Top-level command-line interface for test generation."""

import os
import shutil
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer
from rich import print as rprint
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)

from testgen.constants import E_EXTENSION_TESTS
from testgen.generate import generate_priv_test, generate_unpriv_extension_tests
from testgen.io.testplans import get_extensions
from testgen.priv import get_priv_test_suites

# CLI interface setup
testgen_app = typer.Typer(context_settings={"help_option_names": ["-h", "--help"]}, add_completion=False)


@dataclass
class UnprivTask:
    """Task for generating unprivileged tests."""

    xlen: int
    E_ext: bool
    testsuite: str
    testplan_dir: Path
    output_test_dir: Path
    slow_generation: bool
    is_priv: bool


@dataclass
class PrivTask:
    """Task for generating privileged tests."""

    testsuite: str
    output_test_dir: Path


def _remove_stale_suites(output_dir: Path, current_suites: set[str]) -> None:
    """Remove generated files for suites that no longer exist."""
    if output_dir.is_dir():
        for suite_dir in output_dir.iterdir():
            if suite_dir.is_dir() and suite_dir.name not in current_suites:
                shutil.rmtree(suite_dir)


def remove_stale_test_suites(
    output_test_dir: Path,
    available_unpriv_extensions: list[str],
    available_priv_extensions: list[str],
) -> None:
    """Remove generated files for deleted testplans and privileged generators."""
    _remove_stale_suites(output_test_dir / "priv", set(available_priv_extensions))
    _remove_stale_suites(output_test_dir / "rv32i", set(available_unpriv_extensions))
    _remove_stale_suites(output_test_dir / "rv32e", {*available_unpriv_extensions, "E"})
    _remove_stale_suites(output_test_dir / "rv64i", set(available_unpriv_extensions))
    _remove_stale_suites(output_test_dir / "rv64e", {*available_unpriv_extensions, "E"})


@testgen_app.command()
def generate_all_tests(
    testplan_dir: Annotated[
        Path, typer.Argument(exists=True, file_okay=False, help="Directory containing testplan CSV files")
    ],
    output_test_dir: Annotated[
        Path, typer.Option("--output_test_dir", "-o", file_okay=False, help="Directory to output generated tests")
    ] = Path("tests"),
    extensions: Annotated[
        str, typer.Option("--extensions", "-e", help="Comma-separated list of extensions to generate tests for")
    ] = "all",
    exclude: Annotated[
        str, typer.Option("--exclude", "-x", help="Comma-separated list of extensions to exclude from test generation")
    ] = "",
    jobs: Annotated[
        int,
        typer.Option("--jobs", "-j", help="Parallel build jobs (0 = auto-detect CPU count)"),
    ] = 0,
) -> None:
    """
    Generate riscv-arch-test tests.

    For unprivileged tests, uses the CSV testplan files in `testplan_dir`.
    """
    # Set number of parallel jobs to CPU count if not specified
    if jobs <= 0:
        jobs = os.cpu_count() or 1

    # Get available extensions
    available_unpriv_extensions = get_extensions(testplan_dir)
    available_priv_extensions = get_priv_test_suites()
    unpriv_ext_list: list[str] = []
    priv_ext_list: list[str] = []

    if extensions == "all":
        unpriv_ext_list = available_unpriv_extensions
        priv_ext_list = available_priv_extensions
    else:
        for ext in extensions.split(","):
            ext = ext.strip()
            if not ext:
                continue
            if ext in available_unpriv_extensions:
                unpriv_ext_list.append(ext)
            elif ext in available_priv_extensions:
                priv_ext_list.append(ext)
            else:
                print(
                    f"Extension {ext} not found in unpriv testplans at {testplan_dir} or priv test generators. This is normal for handwritten tests."
                )

    # Handle extension exclusions
    if exclude:
        for ext in exclude.split(","):
            ext = ext.strip()
            if ext in unpriv_ext_list:
                unpriv_ext_list.remove(ext)
            if ext in priv_ext_list:
                priv_ext_list.remove(ext)

    # Delete any test suites that testgen no longer produces
    remove_stale_test_suites(output_test_dir, available_unpriv_extensions, available_priv_extensions)

    # Build list of test generation tasks
    tasks: list[UnprivTask | PrivTask] = []

    for xlen in [32, 64]:
        for E_ext in [False, True]:
            for testsuite in sorted(unpriv_ext_list):
                if E_ext and testsuite not in E_EXTENSION_TESTS:
                    continue

                slow_generation = testsuite.startswith(("V", "Zv", "Exceptions"))
                is_priv = testsuite.startswith("Exceptions")
                tasks.append(
                    UnprivTask(xlen, E_ext, testsuite, testplan_dir, output_test_dir, slow_generation, is_priv)
                )

    tasks.extend(PrivTask(testsuite, output_test_dir) for testsuite in sorted(priv_ext_list))
    tasks.sort(key=lambda task: 0 if isinstance(task, UnprivTask) and task.slow_generation else 1)

    # Generate all tests in parallel
    with ProcessPoolExecutor(max_workers=jobs) as executor:
        futures = [executor.submit(_dispatch_test_gen, task) for task in tasks]

        with _progress("Generating tests...") as progress:
            task_id = progress.add_task("generate", total=len(futures))
            for future in as_completed(futures):
                future.result()  # Re-raise any exceptions
                progress.advance(task_id)

    rprint(f"[bold green]✓ Generated {len(tasks)} test suite(s)[/]")


def _progress(description: str) -> Progress:
    """Construct the standard project progress display."""
    return Progress(
        SpinnerColumn(),
        TextColumn(f"[cyan]{description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TaskProgressColumn(),
        TextColumn("elapsed:"),
        TimeElapsedColumn(),
        transient=True,
    )


def _dispatch_test_gen(task: UnprivTask | PrivTask) -> None:
    """Dispatch test generation based on task type."""
    if isinstance(task, UnprivTask):
        generate_unpriv_extension_tests(
            xlen=task.xlen,
            E_ext=task.E_ext,
            testsuite=task.testsuite,
            testplan_dir=task.testplan_dir,
            output_test_dir=task.output_test_dir,
            is_priv=task.is_priv,
        )
    elif isinstance(task, PrivTask):
        generate_priv_test(
            testsuite=task.testsuite,
            output_test_dir=task.output_test_dir,
        )
    else:
        raise TypeError("Invalid task type.")


def main() -> None:
    """Entry point for the CLI."""
    testgen_app()


if __name__ == "__main__":
    main()
