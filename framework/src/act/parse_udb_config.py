##################################
# parse_udb_config.py
#
# jcarlin@hmc.edu 6 Sept 2025
# SPDX-License-Identifier: Apache-2.0
#
# Parse UDB configuration file
##################################

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import riscv_udb
from rich import print as rprint
from rich.console import Console
from riscv_udb.generators import generate_config_header
from ruamel.yaml import YAML

from act.build import build
from act.build_cache import BuildCache
from act.build_types import BuildTask, PythonAction
from act.dut_environment import generate_dut_environment_header
from act.dut_macros import generate_rvmodel_svh

if TYPE_CHECKING:
    from act.config import Config


def without_dut_environment(config_text: str) -> str:
    """Return a UDB config's text with its top-level dut_environment block commented out."""
    lines = config_text.splitlines(keepends=True)
    in_block = False
    for index, line in enumerate(lines):
        if line.startswith("dut_environment:"):
            in_block = True
        elif in_block and line.strip() and not line[0].isspace() and not line.startswith("#"):
            in_block = False
        if in_block and line.strip():
            lines[index] = "# " + line
    return "".join(lines)


def write_udb_outputs(udb_config_file: Path, env_dir: Path, udb_version: str) -> None:
    """Configure UDB for one config and write its C header, SystemVerilog header and extension list.

    udb_version is only in the args so that a new UDB version makes the outputs stale.
    """
    # UDB's config schema allows no top-level key of its own, so the ACT-specific dut_environment
    # block is commented out of the text that UDB reads. Line numbers in its messages stay right.
    text = without_dut_environment(udb_config_file.read_text())
    configuration = riscv_udb.Configuration.from_yaml(text, source=str(udb_config_file))
    arch = riscv_udb.Database.bundled().configure(configuration)
    # generate_config_header runs arch.check() and fails if the config is not valid.
    (env_dir / "rvtest_config.h").write_text(generate_config_header(arch, "c"))
    (env_dir / "rvtest_config.svh").write_text(generate_config_header(arch, "sv"))
    (env_dir / "extensions.txt").write_text("".join(f"{ext.name}\n" for ext in arch.possible_extensions))


def write_dut_environment_outputs(udb_config_file: Path, env_dir: Path) -> None:
    """Write dut_environment.h and rvmodel_macros.svh from the config's dut_environment block."""
    env_dir.mkdir(parents=True, exist_ok=True)
    generate_dut_environment_header(udb_config_file, env_dir / "dut_environment.h")
    generate_rvmodel_svh(udb_config_file, env_dir)


def prepare_dut_outputs(configs: list[Config], workdir: Path, jobs: int, verbose: bool) -> None:
    """Generate every DUT-derived file (extensions.txt, rvtest_config.{h,svh},
    dut_environment.h, rvmodel_macros.svh) for every config, using the same
    `build()` DAG executor as the main pipeline. Each config has one BuildTask
    for its three UDB-derived files and one for the two files generated from
    its dut_environment block.
    """
    if not configs:
        return

    tasks: list[BuildTask] = []
    for cfg in configs:
        env_dir = workdir / cfg.name / "env"
        tasks.append(
            BuildTask(
                outputs=(env_dir / "rvtest_config.h", env_dir / "rvtest_config.svh", env_dir / "extensions.txt"),
                action=PythonAction(write_udb_outputs, (cfg.udb_config, env_dir, riscv_udb.__version__)),
                extra_inputs=(cfg.udb_config,),
                label=f"UDB outputs ({cfg.name})",
            )
        )
        # dut_environment is an ACT-specific top-level block of the UDB config. UDB does not
        # emit it, so ACT generates dut_environment.h itself, and mirrors the block into
        # rvmodel_macros.svh for coverage.
        tasks.append(
            BuildTask(
                outputs=(env_dir / "dut_environment.h", env_dir / "rvmodel_macros.svh"),
                action=PythonAction(write_dut_environment_outputs, (cfg.udb_config, env_dir)),
                extra_inputs=(cfg.udb_config,),
                label=f"DUT environment ({cfg.name})",
            )
        )

    start = time.monotonic()
    # Load the database only if a task is out of date. Load it before build() starts its
    # threads, because the parallel load starts worker processes.
    if BuildCache(workdir, {task.key: task for task in tasks}).needed_tasks():
        with Console(stderr=True).status("[cyan]Loading UDB..."):
            riscv_udb.Database.bundled(workers=max(jobs, 1))
    # The UDB tasks are CPU-bound Python, so threads only compete for the GIL. Run them one at a time.
    result = build(tasks, jobs=1, cache_root=workdir, verbose=verbose, phase_label="Preparing DUT configs")
    elapsed = time.monotonic() - start

    if result.errors:
        rprint(f"[bold red]✗ DUT prep failed:[/] {result.failed} task(s)", file=sys.stderr)
        sys.exit(1)

    n = len(configs)
    suffix = "all up to date" if result.succeeded == 0 else f"in {elapsed:.1f}s"
    rprint(f"[bold green]✓ DUT configs prepared:[/] {n} config{'s' if n != 1 else ''} {suffix}")


def get_config_params(udb_config_file: Path) -> dict[str, int | bool | str | list[int | str | bool]]:
    yaml = YAML(typ="safe", pure=True)
    udb_config = yaml.load(udb_config_file.read_text())
    config_params = udb_config["params"]
    return config_params


def get_implemented_extensions(extension_list_file: Path) -> frozenset[str]:
    return frozenset(extension_list_file.read_text().splitlines())


# TODO: Generate Sail config file from UDB
