##################################
# act.py
#
# jcarlin@hmc.edu 14 Sept 2025
# SPDX-License-Identifier: Apache-2.0
#
# Main entry point for RISC-V architecture verification framework
##################################

import os
import shutil
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich import print as rprint

from act.build import build, prune_empty_dirs
from act.build_plan import find_rvmodel_dir, generate_build_plan
from act.build_types import BuildTask
from act.certificate_tests import certificate_exists, get_certificate_extensions
from act.config import CoverageSimulator
from act.coverreport import print_coverage_summary
from act.parse_test_constraints import TestYamlHeaderError, generate_test_dict
from act.select_tests import prepare_configs_and_select_tests, write_test_list

# CLI interface setup
act_app = typer.Typer(context_settings={"help_option_names": ["-h", "--help"]})


@act_app.command()
def run_act(
    config_files: Annotated[
        list[Path], typer.Argument(exists=True, file_okay=True, dir_okay=False, help="Path to configuration file(s)")
    ],
    test_dir: Annotated[
        Path, typer.Option("--test-dir", "-t", exists=True, file_okay=False, help="Path to tests directory")
    ] = Path("tests"),
    coverpoint_dir: Annotated[
        Path, typer.Option("--coverpoint-dir", "-c", exists=True, file_okay=False, help="Path to coverpoint directory")
    ] = Path("coverpoints"),
    workdir: Annotated[
        Path | None,
        typer.Option("--workdir", "-w", file_okay=False, help="Path to working directory", show_default="./work"),
    ] = None,
    extensions: Annotated[
        str,
        typer.Option("--extensions", "-e", help="Comma-separated list of extensions or test groups to select"),
    ] = "all",
    exclude: Annotated[
        str,
        typer.Option("--exclude", "-x", help="Comma-separated list of extensions or test groups to exclude"),
    ] = "",
    certificate: Annotated[
        str | None,
        typer.Option(help="Only select tests for the specified certificate"),
    ] = None,
    jobs: Annotated[
        int,
        typer.Option("--jobs", "-j", help="Parallel build jobs (0 = auto-detect CPU count)"),
    ] = 0,
    rvmodel_dir: Annotated[
        Path | None,
        typer.Option(
            "--rvmodel-dir",
            exists=True,
            file_okay=False,
            help="Directory with the DUT's rvmodel_macros.h (default: each config's dut_include_dir). "
            "Without one, the build stops at the certified objects.",
        ),
    ] = None,
    *,
    objects_only: Annotated[
        bool,
        typer.Option(
            "--objects-only",
            help="Stop at the certified objects (work/<config>/objects), even when rvmodel_macros.h is "
            "available: no DUT driver and no ELFs. These are what a DUT owner links with their own macros.",
        ),
    ] = False,
    coverage: Annotated[bool, typer.Option(help="Enable coverage generation")] = False,
    debug: Annotated[bool, typer.Option(help="Enable debug output (objdumps, trace files, and trap reports)")] = False,
    clean_intermediates: Annotated[bool, typer.Option(help="Delete intermediate build/ dirs")] = False,
    verbose: Annotated[
        bool, typer.Option(help="Implies --debug, serializes builds (jobs=1), and prints each command as it runs")
    ] = False,
    keep_going: Annotated[bool, typer.Option("--keep-going", "-k", help="Continue building after failures")] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", "-n", help="Show what would be built without executing")
    ] = False,
    coverage_simulator: Annotated[
        CoverageSimulator,
        typer.Option(help="Coverage simulator backend", case_sensitive=False),
    ] = CoverageSimulator.QUESTA,
    enable_experimental_extensions: Annotated[
        bool,
        typer.Option(help="Enable tests for experimental extensions"),
    ] = False,
) -> None:

    # Parse options
    if verbose:
        debug = True
        jobs = 1

    if debug and clean_intermediates:
        raise typer.BadParameter("--debug and --clean-intermediates cannot be used together")

    if objects_only and coverage:
        raise typer.BadParameter("--objects-only stops at the certified objects, so it cannot be used with --coverage")

    # A directory given by hand must hold the header. Without this check the build would quietly
    # stop at the certified objects and delete the ELFs of an earlier build.
    if rvmodel_dir is not None and not (rvmodel_dir / "rvmodel_macros.h").is_file():
        raise typer.BadParameter(f"{rvmodel_dir} has no rvmodel_macros.h", param_hint="--rvmodel-dir")

    if workdir is None:
        workdir = Path.cwd() / "work"

    if jobs <= 0:
        jobs = os.cpu_count() or 1

    exclude_sm = False
    if certificate:
        if not certificate_exists(certificate):
            raise typer.BadParameter(f"Unknown certificate '{certificate}'.", param_hint="--certificate")
        rprint(
            "[bold yellow]Certification mode:[/] "
            f"selected certificate [bold]{certificate}[/]. M-mode tests and extensions that are not part of the certificate will not be run."
        )
        # Coverage for a certificate without machine mode skips Sm coverpoints
        exclude_sm = "Sm" not in get_certificate_extensions(certificate)

    # Resolve paths
    test_dir = test_dir.absolute()
    coverpoint_dir = coverpoint_dir.absolute()
    workdir = workdir.absolute()

    # Generate test list
    try:
        full_test_dict = generate_test_dict(test_dir, extensions, exclude)
    except TestYamlHeaderError as e:
        e.print()
        raise typer.Exit(1) from None

    config_names: list[str] = []
    no_rvmodel: list[str] = []
    selected_counts: dict[str, int] = {}
    tasks: list[BuildTask] = []

    # Load all configs and prepare every DUT's generated files
    # (extensions.txt, rvtest_config.{h,svh}, dut_environment.h and rvmodel_macros.svh) in
    # one parallel UDB pass, then select tests per config.
    for config, config_params, selected_tests in prepare_configs_and_select_tests(
        config_files,
        certificate,
        full_test_dict,
        workdir,
        jobs=jobs,
        verbose=verbose,
        enable_experimental_extensions=enable_experimental_extensions,
    ):
        mxlen = config_params["MXLEN"]
        if not isinstance(mxlen, int):
            raise TypeError(f"MXLEN must be an integer, got {type(mxlen)}: {mxlen!r}")

        config_names.append(config.name)
        selected_counts[config.name] = len(selected_tests)
        config_rvmodel_dir = None if objects_only else find_rvmodel_dir(config, rvmodel_dir)
        if config_rvmodel_dir is None and not objects_only:
            no_rvmodel.append(config.name)
            # ELFs left from an earlier build were linked against a driver this
            # build no longer has; don't leave them around to be run.
            if not dry_run:
                shutil.rmtree(workdir / config.name / "elfs", ignore_errors=True)
        if not dry_run:
            test_list_file = workdir / config.name / "test_list.md"
            write_test_list(config.name, selected_tests, test_list_file)
            rprint(f"[bold cyan]Selected test list:[/] {test_list_file}")
        try:
            config_tasks, _ = generate_build_plan(
                config,
                mxlen,
                selected_tests,
                test_dir,
                coverpoint_dir,
                workdir,
                coverage,
                coverage_simulator,
                debug,
                verbose,
                dry_run,
                enable_experimental_extensions,
                exclude_sm,
                max(1, jobs // len(config_files)),
                rvmodel_dir=config_rvmodel_dir,
            )
        except ValueError as e:
            rprint(f"[bold red]{e}[/]", file=sys.stderr)
            raise typer.Exit(1) from None
        tasks.extend(config_tasks)

    # Run all tasks to compile ELFs
    result = build(
        tasks,
        jobs=jobs,
        cache_root=workdir,
        keep_going=keep_going,
        dry_run=dry_run,
        verbose=verbose,
        clean_intermediates=clean_intermediates,
    )

    # Print summary
    parts = []
    if result.succeeded:
        parts.append(f"[green]{result.succeeded} succeeded[/]")
    if result.skipped:
        parts.append(f"[dim]{result.skipped} up-to-date[/]")
    if result.failed:
        parts.append(f"[bold red]{result.failed} failed[/]")
    summary = ", ".join(parts)

    if result.errors:
        rprint(f"\n[bold red]✗ Build failed:[/] {summary}", file=sys.stderr)
        if len(result.errors) > 1:
            rprint(f"  [red]{len(result.errors)} task(s) failed (see details above):[/]", file=sys.stderr)
            for error in result.errors:
                rprint(f"    - {error.task_name}", file=sys.stderr)
        sys.exit(1)
    rprint(f"[bold green]✓ Build complete:[/] {summary}")
    for name in no_rvmodel:
        rprint(
            f"[yellow]{name}:[/] no rvmodel_macros.h, so the build stopped at the certified objects in "
            f"{workdir / name / 'objects'}. Pass --rvmodel-dir (RVMODEL_DIR=... with make) to link and run them."
        )
    if objects_only and not dry_run and not result.errors:
        for name in config_names:
            rprint(
                f"[bold cyan]{name}:[/] {selected_counts[name]} certified objects in {workdir / name / 'objects'}. "
                "Link them with the DUT's driver, or package them with `make kit`."
            )

    # Prune empty build directories if requested
    if clean_intermediates and not dry_run:
        for name in config_names:
            prune_empty_dirs(workdir / name / "build")

    # Always print coverage summaries when coverage is enabled, even if up-to-date
    if coverage:
        for name in config_names:
            overall_summary = workdir / name / "reports" / "_overall_summary.txt"
            if overall_summary.exists():
                print()
                print_coverage_summary(overall_summary, name)


def main() -> None:
    act_app()


if __name__ == "__main__":
    main()
