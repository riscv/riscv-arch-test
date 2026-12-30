##################################
# EDAL/config.py
#
# Use an ACT DUT configuration (config/**/test_config.yaml and run_cmd.txt):
# start the DUT with its run_cmd.txt, and build the program its hart runs
# with ACT's boot code, its rvmodel_macros.h, and its linker script.
#
# David Harris (David_Harris@hmc.edu) with Claude, 8 November 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from __future__ import annotations

import re
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from act.build import build
from act.build_plan import generate_build_plan
from act.config import Config, CoverageSimulator, load_config
from act.parse_test_constraints import extract_yaml_config
from act.parse_udb_config import get_config_params, prepare_dut_outputs

from extdebug.EDAL.base import EDALError

ACT_ROOT = Path.cwd()  # like act, the tests run from the root of the ACT repository
CONFIG_ROOT = ACT_ROOT / "config"
WORK_ROOT = ACT_ROOT / "work" / "extdebug"  # apart from work/<config>/elfs, where make runs every ELF
IDLE_SOURCE = Path(__file__).with_name("idle.S")

_DEBUG_PLACEHOLDER_RE = re.compile(r"\{debug:[^}]*\}")


def parse_run_cmd(run_cmd: str) -> tuple[dict[str, str], list[str]]:
    """Drop the {debug:...} placeholders and split off the leading KEY=VALUE environment assignments"""
    command = shlex.split(_DEBUG_PLACEHOLDER_RE.sub("", run_cmd))
    env: dict[str, str] = {}
    while command and "=" in command[0] and not command[0].startswith("-"):
        key, _, value = command.pop(0).partition("=")
        env[key] = value
    return env, command


@dataclass
class DutConfig:
    """One ACT configuration directory, e.g. config/spike/spike-rv64-max"""

    dir: Path
    act: Config
    xlen: int
    env: dict[str, str] = field(default_factory=dict)  # leading KEY=VALUE assignments in run_cmd.txt
    command: list[str] = field(default_factory=list)  # run_cmd.txt without {debug:...}; the ELF goes last

    @property
    def name(self) -> str:
        return self.act.name

    @property
    def simulator(self) -> str:
        """The DUT family, which selects the EDAL: spike, whisper, imperas, or the core vendor (cvw)"""
        parts = self.dir.relative_to(CONFIG_ROOT).parts
        return parts[1] if parts[0] == "cores" else parts[0]

    @property
    def workdir(self) -> Path:
        return WORK_ROOT / self.name

    @classmethod
    def load(cls, config_dir: Path) -> DutConfig:
        config_dir = config_dir.resolve()
        act = load_config(config_dir / "test_config.yaml")
        xlen = get_config_params(act.udb_config).get("MXLEN")
        if not isinstance(xlen, int):
            raise EDALError(f"cannot find MXLEN in {act.udb_config}")
        env, command = parse_run_cmd((config_dir / "run_cmd.txt").read_text())
        return cls(dir=config_dir, act=act, xlen=xlen, env=env, command=command)

    def build_idle_elf(self) -> Path:
        """Build idle.S with the tasks that ACT uses for its own tests"""
        prepare_dut_outputs([self.act], WORK_ROOT, jobs=1, verbose=False)
        tasks = generate_build_plan(
            self.act,
            self.xlen,
            {IDLE_SOURCE.name: extract_yaml_config(IDLE_SOURCE)},
            tests_dir=ACT_ROOT / "tests",
            coverpoint_dir=ACT_ROOT / "coverpoints",
            workdir=WORK_ROOT,
            coverage_enabled=False,
            coverage_simulator=CoverageSimulator.VERILATOR,
        )
        result = build(tasks, jobs=1, cache_root=WORK_ROOT)
        if result.errors:
            raise EDALError(f"building {result.errors[0].task_name} failed:\n{result.errors[0].output}")
        return self.workdir / "elfs" / "idle.elf"

    def symbol(self, elf: Path, name: str) -> int:
        """Address of symbol name in elf"""
        nm = Path(str(self.act.compiler_exe).replace("gcc", "nm").replace("clang", "llvm-nm"))
        result = subprocess.run([str(nm), str(elf)], check=False, capture_output=True, text=True)
        for line in result.stdout.splitlines():
            fields = line.split()
            if len(fields) == 3 and fields[2] == name:
                return int(fields[0], 16)
        raise EDALError(f"{elf} has no symbol {name}")


def find_configs(selector: str) -> list[DutConfig]:
    """Resolve a config path or a name, like the Makefile run targets.

    A name selects every config with a run_cmd.txt that has the name as a directory
    in its path: 'spike-rv64-max' selects one config, 'spike' every Spike config,
    'cvw' every cvw config.
    """
    path = Path(selector)
    if path.is_file():
        path = path.parent
    if path.is_dir() and (path / "run_cmd.txt").exists():
        return [DutConfig.load(path)]
    matches = sorted(
        f.parent for f in CONFIG_ROOT.rglob("run_cmd.txt") if selector in f.parent.relative_to(CONFIG_ROOT).parts
    )
    if not matches:
        raise EDALError(f"no ACT config with a run_cmd.txt matches {selector!r}")
    return [DutConfig.load(d) for d in matches]
