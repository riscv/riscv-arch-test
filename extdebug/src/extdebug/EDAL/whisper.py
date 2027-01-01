##################################
# EDAL/whisper.py
#
# Hart-level EDAL for Whisper, which models Sdext but has no Debug Module.
# Whisper runs in interactive mode on the idle program:
#   halt         enter_debug (dcsr.cause = haltreq)
#   resume       exit_debug
#   is_halted    the PC is in the Debug Mode park loop (debug_park_loop)
#   read_reg     peek;  write_reg  poke
# Interactive Whisper executes only when told to: the EDAL first runs the boot
# code up to the idle loop, then advances a running hart RUN_BURST instructions
# each time it checks whether the hart halted.
#
# David Harris (David_Harris@hmc.edu) with Claude, 8 November 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from __future__ import annotations

import contextlib
import json
import os
import re
import select
import subprocess

from extdebug.EDAL import dut
from extdebug.EDAL.base import EDAL, REGNO_CSR, REGNO_FPR, REGNO_GPR, EDALError
from extdebug.EDAL.config import DutConfig

RUN_BURST = 16
READ_TIMEOUT = 60.0  # seconds without output from Whisper before a command fails
END_MARKER = "extdebug_end"
_VALUE_RE = re.compile(r"^0x[0-9a-fA-F]+\s*$")


class WhisperEDAL(EDAL):
    """Drive Whisper's interactive mode from the config's run_cmd.txt"""

    name = "WhisperEDAL"

    def __init__(self, config: DutConfig, args: str = "") -> None:
        super().__init__(config.xlen)
        elf = config.build_idle_elf()
        self.park = config.symbol(elf, "extdebug_park")
        extra = config.workdir / "whisper-extdebug.json"
        extra.write_text(json.dumps({"debug_park_loop": hex(self.park), "debug_trap_address": hex(self.park)}) + "\n")
        command = dut.drop_option(config.command, "--maxinst", takes_value=True)
        if "--config" not in command:
            raise EDALError(f"{config.name}: run_cmd.txt has no --config")
        i = command.index("--config")
        command[i : i + 2] = ["--configfile", f"{command[i + 1]},{extra}"]
        command = [*command, "--interactive", *args.split(), str(elf)]
        self.log = config.workdir / "whisper.log"
        self.logf = self.log.open("w")
        self.logf.write(" ".join(command) + "\n")
        self.halted = False
        self.proc = dut.launch(config, command, subprocess.PIPE, subprocess.PIPE)
        try:
            # Run the ACT boot code up to the idle loop, where the other DUTs are when a test starts
            self._command(f"until {config.symbol(elf, 'extdebug_idle'):#x}")
        except BaseException:
            self.close()
            raise

    def _command(self, line: str, *, value: bool = False) -> int:
        """Send one interactive command; with value, return the number it prints"""
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.logf.write(f"> {line}\n")
        with contextlib.suppress(OSError):  # if Whisper has exited, the loop below reads why
            # Whisper reports END_MARKER as an unknown command, which shows where the output of line ends.
            self.proc.stdin.write(f"{line}\n{END_MARKER}\n".encode())
            self.proc.stdin.flush()
        out = ""
        while END_MARKER not in out:
            if not select.select([self.proc.stdout], [], [], READ_TIMEOUT)[0]:
                raise EDALError(f"Whisper printed nothing for {READ_TIMEOUT} s during '{line}'; see {self.log}")
            chunk = os.read(self.proc.stdout.fileno(), 65536).decode(errors="replace")
            if not chunk:
                raise EDALError(f"Whisper exited during '{line}'; see {self.log}")
            self.logf.write(chunk)
            out += chunk
        lines = [x for x in out.splitlines() if END_MARKER not in x]
        errors = [x for x in lines if x.startswith(("Error", "Failed"))]
        if errors:
            raise EDALError(f"Whisper '{line}': {errors[0]}")
        if not value:
            return 0
        values = [x for x in lines if _VALUE_RE.match(x)]
        if not values:
            raise EDALError(f"Whisper '{line}' printed no value; see {self.log}")
        return int(values[0], 16)

    def _resource(self, regno: int) -> str:
        if REGNO_CSR <= regno < REGNO_GPR:
            return f"c {regno:#x}"
        if REGNO_GPR <= regno < REGNO_FPR:
            return f"r x{regno - REGNO_GPR}"
        if REGNO_FPR <= regno < REGNO_FPR + 32:
            return f"f f{regno - REGNO_FPR}"
        raise EDALError(f"regno {regno:#x} is not a CSR, GPR, or FPR")

    def halt(self) -> None:
        if not self.halted:
            self._command("enter_debug")
            self.halted = True

    def resume(self) -> None:
        self._command("exit_debug")
        self.halted = False

    def is_halted(self) -> bool:
        if not self.halted:
            self._command(f"step {RUN_BURST}")
            pc = self._command("peek pc", value=True)
            self.halted = self.park <= pc < self.park + 4
        return self.halted

    def read_reg(self, regno: int) -> int:
        return self._command(f"peek {self._resource(regno)}", value=True)

    def write_reg(self, regno: int, value: int) -> None:
        self._command(f"poke {self._resource(regno)} {value:#x}")

    def close(self) -> None:
        assert self.proc.stdin is not None
        with contextlib.suppress(OSError):
            self.proc.stdin.write(b"quit\n")
        with contextlib.suppress(OSError):
            self.proc.stdin.close()
        dut.stop(self.proc)
        self.logf.close()
