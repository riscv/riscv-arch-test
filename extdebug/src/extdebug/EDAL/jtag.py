##################################
# EDAL/jtag.py
#
# JTAG Debug Transport Module (DTM) access over the remote_bitbang protocol.
# Spike (--rbb-port) and OpenOCD's remote_bitbang driver use this protocol;
# any DUT that serves it can use JtagEDAL.
#
# David Harris (David_Harris@hmc.edu) with Claude, 8 November 2026
# SPDX-License-Identifier: Apache-2.0
##################################

from __future__ import annotations

import contextlib
import socket
import time
from collections.abc import Callable
from pathlib import Path

from extdebug.EDAL import dut
from extdebug.EDAL.base import DMIEDAL, EDALError
from extdebug.EDAL.config import DutConfig

# JTAG DTM instructions (Debug Spec section 6.1.2)
IR_DTMCS = 0x10
IR_DMI = 0x11

# dtmcs fields
DTMCS_DMIRESET = 1 << 16

# DMI op values: requests and responses
DMI_OP_NOP = 0
DMI_OP_READ = 1
DMI_OP_WRITE = 2
DMI_OP_FAILED = 2
DMI_OP_BUSY = 3

MAX_BUSY_RETRIES = 100
IO_TIMEOUT = 60.0  # seconds for the DUT to answer one scan, which takes even a simulation much less


class RemoteBitbang:
    """Client for the remote_bitbang protocol: one ASCII character per pin change"""

    def __init__(self, host: str, port: int, timeout: float = 30.0, alive: Callable[[], bool] = lambda: True) -> None:
        """Connect to host:port, retrying until timeout while alive() reports the server process running"""
        deadline = time.monotonic() + timeout
        while True:
            try:
                self.sock = socket.create_connection((host, port), timeout=timeout)
                break
            except ConnectionRefusedError:
                if not alive():
                    raise EDALError(f"DUT exited before accepting a connection on {host}:{port}") from None
                if time.monotonic() > deadline:
                    raise EDALError(f"no remote_bitbang server on {host}:{port}") from None
                time.sleep(0.05)
        self.sock.settimeout(IO_TIMEOUT)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def clock(self, bits: list[tuple[int, int, bool]]) -> list[int]:
        """Apply one TCK cycle per (tms, tdi, sample) entry.

        Each cycle drives TCK low, samples TDO if requested, then drives TCK high.
        Returns the sampled TDO bits in order.
        """
        out = bytearray()
        nsamples = 0
        for tms, tdi, sample in bits:
            out += b"%d" % ((tms << 1) | tdi)
            if sample:
                out += b"R"
                nsamples += 1
            out += b"%d" % (4 | (tms << 1) | tdi)
        resp = bytearray()
        try:
            self.sock.sendall(out)
            while len(resp) < nsamples:
                chunk = self.sock.recv(nsamples - len(resp))
                if not chunk:
                    raise EDALError("remote_bitbang connection closed")
                resp += chunk
        except OSError as err:  # including a timeout
            raise EDALError(f"remote_bitbang connection failed: {err}") from err
        return [b - ord("0") for b in resp]

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self.sock.sendall(b"Q")
        self.sock.close()


class JtagTap:
    """JTAG TAP controller driver.  Every scan starts and ends in Run-Test/Idle."""

    def __init__(self, cable: RemoteBitbang, ir_length: int = 5) -> None:
        self.cable = cable
        self.ir_length = ir_length
        self.reset()

    def reset(self) -> None:
        """Go to Test-Logic-Reset with TMS high, then to Run-Test/Idle"""
        self.cable.clock([(1, 0, False)] * 6 + [(0, 0, False)])

    def idle(self, cycles: int) -> None:
        """Stay in Run-Test/Idle for cycles TCK cycles"""
        if cycles > 0:
            self.cable.clock([(0, 0, False)] * cycles)

    def _scan(self, head: list[int], value: int, length: int) -> int:
        bits = [(tms, 0, False) for tms in head]  # Run-Test/Idle -> Shift-xR
        for i in range(length):
            last = i == length - 1
            bits.append((int(last), (value >> i) & 1, True))  # last bit moves to Exit1-xR
        bits += [(1, 0, False), (0, 0, False)]  # Update-xR, Run-Test/Idle
        tdo = self.cable.clock(bits)
        return sum(bit << i for i, bit in enumerate(tdo))

    def scan_ir(self, value: int) -> int:
        """Shift value into IR; return the captured IR bits"""
        return self._scan([1, 1, 0, 0], value, self.ir_length)

    def scan_dr(self, value: int, length: int) -> int:
        """Shift value into the selected DR; return the captured DR bits"""
        return self._scan([1, 0, 0], value, length)


class JtagDtm:
    """JTAG DTM: dtmcs and DMI access (Debug Spec chapter 6)"""

    def __init__(self, tap: JtagTap) -> None:
        self.tap = tap
        self.ir: int | None = None
        dtmcs = self.read_dtmcs()
        version = dtmcs & 0xF
        if version != 1:
            raise EDALError(f"dtmcs.version = {version}; expected 1 (Debug Spec 0.13/1.0). dtmcs = {dtmcs:#010x}")
        self.abits = (dtmcs >> 4) & 0x3F
        self.idle_cycles = (dtmcs >> 12) & 0x7

    def _select(self, ir: int) -> None:
        if self.ir != ir:
            self.tap.scan_ir(ir)
            self.ir = ir

    def read_dtmcs(self) -> int:
        self._select(IR_DTMCS)
        return self.tap.scan_dr(0, 32)

    def write_dtmcs(self, value: int) -> None:
        self._select(IR_DTMCS)
        self.tap.scan_dr(value, 32)

    def _dmi_scan(self, op: int, addr: int, data: int) -> tuple[int, int]:
        self._select(IR_DMI)
        width = self.abits + 34
        r = self.tap.scan_dr((addr << 34) | ((data & 0xFFFFFFFF) << 2) | op, width)
        self.tap.idle(self.idle_cycles)
        return r & 3, (r >> 2) & 0xFFFFFFFF

    def _dmi_start(self, op: int, addr: int, data: int) -> int:
        """Scan op into dmi until the DTM accepts it.  Return the data of the operation before it.

        A scan captures the status of the operation before it.  The DTM ignores a scan that captures an error."""
        for _ in range(MAX_BUSY_RETRIES):
            status, result = self._dmi_scan(op, addr, data)
            if status == 0:
                return result
            self.write_dtmcs(DTMCS_DMIRESET)  # clear the sticky error; an operation in progress continues
            if status == DMI_OP_FAILED:
                raise EDALError("DMI operation failed (op = 2)")
            self.idle_cycles += 1  # busy: wait longer between scans
        raise EDALError(f"DMI still busy after {MAX_BUSY_RETRIES} retries")

    def _dmi_access(self, op: int, addr: int, data: int) -> int:
        """Start one operation, and return its data once it completes"""
        try:
            self._dmi_start(op, addr, data)
            return self._dmi_start(DMI_OP_NOP, 0, 0)
        except EDALError as err:
            raise EDALError(f"DMI {'read' if op == DMI_OP_READ else 'write'} of {addr:#x}: {err}") from None

    def dmi_read(self, addr: int) -> int:
        return self._dmi_access(DMI_OP_READ, addr, 0)

    def dmi_write(self, addr: int, data: int) -> None:
        self._dmi_access(DMI_OP_WRITE, addr, data)


class JtagEDAL(DMIEDAL):
    """EDAL for a DUT that serves remote_bitbang JTAG on a port that it prints"""

    name = "JtagEDAL"
    stop_timeout = 5.0  # seconds for the DUT to exit before it is killed

    def __init__(
        self, config: DutConfig, command: list[str], log: Path, timeout: float, env: dict[str, str] | None = None
    ) -> None:
        """Start the DUT with command and connect to its JTAG DTM"""
        super().__init__(config.xlen)
        self.log = log
        self.proc = dut.start(config, command, log, env)
        try:
            port = dut.wait_for_port(self.proc, log, r"remote bitbang connection on port (\d+)", timeout)
            self.cable = RemoteBitbang("127.0.0.1", port, timeout, alive=lambda: self.proc.poll() is None)
            self.dtm = JtagDtm(JtagTap(self.cable))
        except BaseException:
            dut.stop(self.proc, self.stop_timeout)
            raise

    def dmi_read(self, addr: int) -> int:
        return self.dtm.dmi_read(addr)

    def dmi_write(self, addr: int, data: int) -> None:
        self.dtm.dmi_write(addr, data)

    def close(self) -> None:
        try:
            self.cable.close()
        finally:
            dut.stop(self.proc, self.stop_timeout)
