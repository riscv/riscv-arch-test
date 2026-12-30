##################################
# DM.py
#
# Debug Module Non-ISA Tests
#
# David_Harris@hmc.edu 8 November 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from extdebug.DM_helpers import (
    DUT,
    covergroup,
    coverpoint,
    dm_access_register,
    dm_assert,
    dm_error,
    dm_poll,
    dm_read_arg0,
    dm_read_field,
    dm_read_hartsel,
    dm_report,
    dm_write_arg0,
    dm_write_field,
    dm_write_hartsel,
)
from extdebug.DM_regs import (
    ACKHAVERESET,
    ALLHALTED,
    ALLHAVERESET,
    ALLRESUMEACK,
    ALLRUNNING,
    ANYNONEXISTENT,
    DMACTIVE,
    DMCONTROL,
    DMSTATUS,
    HALTREQ,
    NDMRESET,
    NDMRESETPENDING,
    RESUMEREQ,
)
from extdebug.EDAL import dmi_write, xlen
from extdebug.EDAL.base import REGNO_GPR

HART_LIMIT = 1024  # stop counting harts here, so that the search ends in a reasonable time on any DM


def hart_exists(index: int) -> bool:
    """Select hart index and return whether it exists.  hartsel is WARL; an index it does not accept has no hart"""
    dm_write_hartsel(index)
    return dm_read_hartsel() == index and dm_read_field(DMSTATUS, ANYNONEXISTENT) == 0


@coverpoint
def cp_dmcontrol_dmactive_reset() -> None:
    """Test that dmactive can be cleared and set by writing dmcontrol"""

    # dmactive resets to 0, so set it first to show that it can be cleared
    dmi_write(DMCONTROL, 1)
    dm_poll(DMCONTROL, DMACTIVE, 1, "Timeout waiting for dmactive to set after writing dmcontrol=1")

    # Write dmcontrol to clear dmactive and reset the DM.  Poll for completion
    dmi_write(DMCONTROL, 0)
    dm_poll(DMCONTROL, DMACTIVE, 0, "Timeout waiting for dmactive to clear after writing dmcontrol=0")

    # Write dmcontrol to set dmactive and clear everything else.  Poll for completion
    dmi_write(DMCONTROL, 1)
    dm_poll(DMCONTROL, DMACTIVE, 1, "Timeout waiting for dmactive to set again after writing dmcontrol=1")


@coverpoint
def cp_dmcontrol_ndmreset() -> None:
    """Test that ndmreset can be set and cleared by writing dmcontrol, and that it resets the hart"""

    # Clear havereset, so that only this reset can set it
    dm_write_field(DMCONTROL, ACKHAVERESET, 1)
    dm_poll(
        DMSTATUS, ALLHAVERESET, 0, "Timeout waiting for allhavereset to clear after writing dmcontrol.ackhavereset=1"
    )

    dm_write_field(DMCONTROL, NDMRESET, 1)
    dm_assert(dm_read_field(DMCONTROL, NDMRESET) == 1, "ndmreset did not set after writing dmcontrol.ndmreset=1")

    dm_write_field(DMCONTROL, NDMRESET, 0)
    dm_assert(dm_read_field(DMCONTROL, NDMRESET) == 0, "ndmreset did not clear after writing dmcontrol.ndmreset=0")

    # Check ndmresetpending falls and allhavereset rises
    dm_poll(
        DMSTATUS, NDMRESETPENDING, 0, "Timeout waiting for ndmresetpending to clear after writing dmcontrol.ndmreset=0"
    )
    dm_poll(DMSTATUS, ALLHAVERESET, 1, "Timeout waiting for allhavereset to set after writing dmcontrol.ndmreset=0")


@coverpoint
def cp_dmcontrol_hartsel() -> None:
    """Find number of harts and check they exist"""

    # Write all 1s to hartsel and read back the bits that are writable
    dm_write_hartsel(0xFFFFF)
    DUT.hartsellen = dm_read_hartsel().bit_length()
    highest = 2**DUT.hartsellen - 1

    # Select each hart from 0 until one does not exist or the highest index is reached
    DUT.numharts = 0
    while DUT.numharts <= highest and DUT.numharts < HART_LIMIT and hart_exists(DUT.numharts):
        DUT.numharts += 1
    dm_assert(DUT.numharts > 0, "hart 0 must exist but ANYNONEXISTENT is set on hartsel = 0")

    # Harts are contiguous, so none exists above the first nonexistent index.  Probe the next index and the highest.
    if DUT.numharts < HART_LIMIT:
        for i in sorted({DUT.numharts + 1, highest}):
            if DUT.numharts < i <= highest:
                dm_assert(not hart_exists(i), f"hart {i} exists but hart {DUT.numharts} does not exist")

    # Check hartsel can be written to 0
    dm_write_hartsel(0)
    dm_assert(dm_read_hartsel() == 0, "hartsel not written with dmcontrol.hartsel=0")


def check_gpr_write(regno: int) -> None:
    """Write a GPR of the halted hart, read it back, and restore it.  Check that an access wider than the GPR fails"""
    aarsize = 3 if xlen() == 64 else 2  # the full register, because a DM need not support a narrower write
    dm_assert(
        dm_access_register(regno, 0, aarsize + 1) != 0,
        f"Access Register read of regno {regno:#x} with aarsize={aarsize + 1} succeeded, but the register is narrower",
    )
    cmderr = dm_access_register(regno, 0, aarsize)
    if cmderr:
        dm_error(f"Access Register read of regno {regno:#x} failed with cmderr={cmderr}")
        return
    original = dm_read_arg0(aarsize)
    value = original ^ (0xA5A5A5A55A5A5A5A if aarsize == 3 else 0x5A5A5A5A)
    write_cmderr = dm_access_register(regno, 1, aarsize, value)
    dm_write_arg0(aarsize, original)  # so that only the read can bring back value
    read_cmderr = dm_access_register(regno, 0, aarsize)
    val = dm_read_arg0(aarsize)
    dm_access_register(regno, 1, aarsize, original)
    dm_assert(
        write_cmderr == 0 and read_cmderr == 0 and val == value,
        f"regno {regno:#x} read {val:#x} after writing {value:#x}; cmderr={write_cmderr} on write, {read_cmderr} on read",
    )


@coverpoint
def cp_access_register() -> None:
    """Test the Access Register abstract command"""

    dm_write_field(DMCONTROL, HALTREQ, 1)  # halt the hart
    dm_poll(DMSTATUS, ALLHALTED, 1, "Timeout waiting for hart to halt")
    dm_write_field(DMCONTROL, HALTREQ, 0)

    # Read x0.  Fill arg0 first, so that a DM that ignores the command fails
    dm_write_arg0(2, 0xFFFFFFFF)
    cmderr = dm_access_register(REGNO_GPR, 0, 2)
    val = dm_read_arg0(2)
    dm_assert(
        (cmderr == 0) and (val == 0), f"Access Register x0 abstract command failed with cmderr={cmderr}, val={val}"
    )

    check_gpr_write(REGNO_GPR + 5)

    dm_write_field(DMCONTROL, RESUMEREQ, 1)  # resume the hart
    dm_poll(DMSTATUS, ALLRESUMEACK, 1, "Timeout waiting for hart to acknowledge resume")
    # The resume ack may reset to 1, so also check that the hart runs.  It stays in the loop in idle.S.
    dm_poll(DMSTATUS, ALLRUNNING, 1, "Timeout waiting for hart to run after resume")


#######################################
# Main Debug Module test function
#######################################

covergroup("DM_cg")

cp_dmcontrol_dmactive_reset()
cp_dmcontrol_ndmreset()
cp_dmcontrol_hartsel()
cp_access_register()

dm_report()
