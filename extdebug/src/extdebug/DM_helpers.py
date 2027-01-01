##################################
# DM_helpers.py
#
# Helper functions for DM register access
#
# David_Harris@hmc.edu 8 November 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from __future__ import annotations

import functools
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import ParamSpec, TypeVar

from extdebug.DM_regs import (
    ABSTRACTCS,
    ACKHAVERESET,
    ACKUNAVAIL,
    BUSY,
    CLRKEEPALIVE,
    CLRRESETHALTREQ,
    CMDERR,
    COMMAND,
    DATA0,
    DMCONTROL,
    HARTSEL,
    RESUMEREQ,
    SETKEEPALIVE,
    SETRESETHALTREQ,
)
from extdebug.EDAL import dmi_read, dmi_write
from extdebug.EDAL.base import poll_attempts

Field = tuple[int, int]  # (msb, lsb)
DMCONTROL_W1_FIELDS = (
    RESUMEREQ,
    ACKHAVERESET,
    ACKUNAVAIL,
    SETKEEPALIVE,
    CLRKEEPALIVE,
    SETRESETHALTREQ,
    CLRRESETHALTREQ,
)
P = ParamSpec("P")
R = TypeVar("R")

#######################################
# Test structure: covergroup, coverpoints, and what the tests learn about the DUT
#######################################


class DUT:
    """What the tests have learned about the DUT's Debug Module"""

    hartsellen = 0  # number of writable bits in dmcontrol.hartsel
    numharts = 0  # number of harts found


_covergroup = "?"
_coverpoint = "?"


def covergroup(name: str) -> None:
    """Errors report this covergroup until the next covergroup() call"""
    global _covergroup
    _covergroup = name


def coverpoint(test: Callable[P, R]) -> Callable[P, R]:
    """Decorator: errors while test runs report its function name as the coverpoint"""

    @functools.wraps(test)
    def run(*args: P.args, **kwargs: P.kwargs) -> R:
        global _coverpoint
        _coverpoint = test.__name__
        try:
            return test(*args, **kwargs)
        finally:
            _coverpoint = "?"

    return run


def replace_bits(rval: int, field: Field, value: int) -> int:
    """Replace the bits in rval corresponding to field with value"""
    msb, lsb = field
    mask = ((1 << (msb - lsb + 1)) - 1) << lsb
    return (rval & ~mask) | ((value << lsb) & mask)


def dm_write_field(reg: int, field: Field, value: int) -> None:
    """Write a Debug Module register field"""
    rval = dmi_read(reg)  # read the register to get the current value
    if reg == DMCONTROL:
        # W1 fields should read 0 but may read 1.  Clear them, so that this write does not repeat an earlier request.
        for w1_field in DMCONTROL_W1_FIELDS:
            rval = replace_bits(rval, w1_field, 0)
    dmi_write(reg, replace_bits(rval, field, value))


def dm_read_field(reg: int, field: Field) -> int:
    """Read a Debug Module register field"""
    msb, lsb = field
    return (dmi_read(reg) >> lsb) & ((1 << (msb - lsb + 1)) - 1)


def swap_hartsel(value: int) -> int:
    """Convert between hartsel and the dmcontrol field, which holds hartsello above hartselhi"""
    return ((value & 0x3FF) << 10) | ((value >> 10) & 0x3FF)


def dm_write_hartsel(value: int) -> None:
    """Write hartsel, the hart index, to dmcontrol"""
    dm_write_field(DMCONTROL, HARTSEL, swap_hartsel(value))


def dm_read_hartsel() -> int:
    """Read hartsel, the hart index, from dmcontrol"""
    return swap_hartsel(dm_read_field(DMCONTROL, HARTSEL))


def dm_assert(condition: bool, msg: str) -> None:
    """Report an error at the caller's line if condition is false"""
    if not condition:
        dm_error(msg, stacklevel=2)


def dm_poll(reg: int, field: Field, expected_value: int, error_msg: str) -> int:
    """Poll a Debug Module register field until it matches the expected value or timeout occurs.
    On timeout, report an error at the caller's line.  Returns the last value read."""
    rval = 0
    for _ in poll_attempts():
        rval = dm_read_field(reg, field)
        if rval == expected_value:
            return rval
    dm_error(error_msg, stacklevel=2)
    return rval


def dm_read_arg0(aarsize: int) -> int:
    """Read arg0, the register's value in an Access Register command, from the data registers"""
    return sum(dmi_read(DATA0 + i) << (32 * i) for i in range(2**aarsize // 4))


def dm_write_arg0(aarsize: int, data: int) -> None:
    """Write arg0 to the data registers"""
    for i in range(2**aarsize // 4):
        dmi_write(DATA0 + i, (data >> (32 * i)) & 0xFFFFFFFF)


def dm_abstract_command(command: int) -> int:
    """Write an abstract command, whose arguments are already in the data registers, and poll for completion.
    Return cmderr, and clear it because the DM starts no command while it is nonzero."""
    dmi_write(COMMAND, command)
    dm_poll(ABSTRACTCS, BUSY, 0, "Timeout waiting for abstract command to complete")
    cmderr = dm_read_field(ABSTRACTCS, CMDERR)
    if cmderr:
        dm_write_field(ABSTRACTCS, CMDERR, 7)  # write 1 to clear
    return cmderr


def dm_access_register(regno: int, write: int, aarsize: int, data: int = 0) -> int:
    """Access a register using the Access Register abstract command.  Return cmderr.
    regno is the register number, write is 1 for write and 0 for read,
    aarsize is 2 for 32-bits, 3 for 64-bit, 4 for 128-bits, and data is the value to write.
    A read leaves the register's value in arg0; see dm_read_arg0."""
    # Write the arguments to the abstract command registers
    if aarsize < 2 or aarsize > 4:
        dm_error(f"Invalid aarsize {aarsize} for Access Register command", stacklevel=2)
    cmdtype = 0x0  # Access Register command
    aarpostincrement = 0
    postexec = 0
    transfer = 1
    command = (
        (cmdtype << 24)
        | (aarsize << 20)
        | (aarpostincrement << 19)
        | (postexec << 18)
        | (transfer << 17)
        | (write << 16)
        | regno
    )
    if write:
        dm_write_arg0(aarsize, data)
    return dm_abstract_command(command)


#######################################
# Errors and reporting
#######################################


class DMError(Exception):
    """A Debug Module test failure, with its covergroup, coverpoint, and the source location that reported it"""

    def __init__(self, cg: str, cp: str, msg: str, filename: str, lineno: int | None) -> None:
        super().__init__(f"{filename}:{lineno}: {cg}.{cp}: {msg}")
        self.cg = cg
        self.cp = cp
        self.msg = msg
        self.filename = filename
        self.lineno = lineno


# Errors reported by dm_error during the current test.  run_dm_tests.py calls
# dm_reset before each test and reports every error in the list afterwards.
dm_errors: list[DMError] = []


def dm_error(msg: str, stacklevel: int = 1) -> None:
    """Record a DMError for the current covergroup and coverpoint at the file and line
    of the caller, and continue the test.

    stacklevel works like warnings.warn: 1 reports the line that called dm_error;
    2 reports that function's caller, for use inside helper functions.
    """
    caller = traceback.extract_stack(limit=stacklevel + 1)[0]
    dm_errors.append(DMError(_covergroup, _coverpoint, msg, Path(caller.filename).name, caller.lineno))


def dm_report() -> None:
    """Print what the tests learned about the DUT and the number of errors"""
    print(f"      hartsellen = {DUT.hartsellen}, numharts = {DUT.numharts}, errors = {len(dm_errors)}", flush=True)


def dm_reset() -> None:
    """Start a new test: clear the errors and what was learned about the DUT"""
    global _covergroup, _coverpoint
    dm_errors.clear()
    DUT.hartsellen = 0
    DUT.numharts = 0
    _covergroup = "?"
    _coverpoint = "?"
