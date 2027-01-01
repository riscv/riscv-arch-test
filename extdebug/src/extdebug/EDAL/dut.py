##################################
# EDAL/dut.py
#
# Helpers to start and stop a DUT process
#
# David Harris (David_Harris@hmc.edu) with Claude, 8 November 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from pathlib import Path
from typing import IO

from extdebug.EDAL.base import EDALError
from extdebug.EDAL.config import ACT_ROOT, DutConfig


def launch(
    config: DutConfig, command: list[str], stdin: int, stdout: int | IO[str], env: dict[str, str] | None = None
) -> subprocess.Popen[bytes]:
    """Run command in the ACT root (run_cmd.txt paths are relative to it), with the config's environment.
    The DUT gets its own session, so that stop() reaches every process that command starts."""
    return subprocess.Popen(
        command,
        cwd=ACT_ROOT,
        env={**os.environ, **config.env, **(env or {})},
        stdin=stdin,
        stdout=stdout,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )


def start(
    config: DutConfig, command: list[str], log: Path, env: dict[str, str] | None = None
) -> subprocess.Popen[bytes]:
    """Launch a DUT that needs no input, with its output in log"""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w") as f:
        f.write(" ".join(command) + "\n")
        f.flush()
        return launch(config, command, subprocess.DEVNULL, f, env)


def drop_option(command: list[str], option: str, takes_value: bool) -> list[str]:
    """Remove option (as 'option value', or 'option=value') from command"""
    out: list[str] = []
    skip = False
    for tok in command:
        if skip:
            skip = False
        elif tok == option:
            skip = takes_value
        elif not tok.startswith(option + "="):
            out.append(tok)
    return out


def wait_for_port(proc: subprocess.Popen[bytes], log: Path, pattern: str, timeout: float) -> int:
    """Wait until log contains pattern (a regex with one integer group) and return that integer"""
    deadline = time.monotonic() + timeout
    regex = re.compile(pattern)
    while time.monotonic() < deadline:
        m = regex.search(log.read_text(errors="replace")) if log.exists() else None
        if m:
            return int(m.group(1))
        if proc.poll() is not None:
            raise EDALError(f"DUT exited with status {proc.returncode} before opening its debug port; see {log}")
        time.sleep(0.05)
    raise EDALError(f"DUT did not open its debug port within {timeout} s; see {log}")


def stop(proc: subprocess.Popen[bytes], timeout: float = 5.0) -> None:
    """Stop a DUT and every process it started, killing any that do not exit"""

    def signal_group(sig: int) -> bool:
        """Signal the DUT's process group.  Return False if no process is left in it."""
        try:
            os.killpg(proc.pid, sig)  # launch() made proc the leader, so the group has its ID
        except ProcessLookupError:
            return False
        return True

    try:
        deadline = time.monotonic() + timeout
        signal_group(signal.SIGTERM)
        while time.monotonic() < deadline:
            proc.poll()  # reap proc, which stays in the group until then
            if not signal_group(0):
                return
            time.sleep(0.05)
    finally:  # also when a second Ctrl-C or SIGTERM interrupts the wait
        signal_group(signal.SIGKILL)
        proc.wait()
