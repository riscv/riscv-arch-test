# gem5_act.py
# gem5 system script for running ACT4 ELFs on a bare-metal RISC-V HiFive platform.
# SPDX-License-Identifier: Apache-2.0
#
# Usage: gem5.opt gem5_act.py --isa-config <gem5_isa.json> [--cpu-type <type>] <elf>
#
# The test terminates through semihosting SYS_EXIT. ADP_Stopped_ApplicationExit with subcode 0
# exits with status 0. Any other exit cause or code exits with a non-zero status.

import argparse
import json
import sys
from pathlib import Path

import m5
from m5.objects import (
    AddrRange,
    BadAddr,
    Bridge,
    Frequency,
    HiFive,
    IOXBar,
    PMAChecker,
    RiscvAtomicSimpleCPU,
    RiscvBareMetal,
    RiscvMinorCPU,
    RiscvNonCachingSimpleCPU,
    RiscvO3CPU,
    RiscvRTC,
    RiscvSemihosting,
    RiscvSystem,
    RiscvTimingSimpleCPU,
    Root,
    SimpleMemory,
    SrcClockDomain,
    SystemXBar,
    VoltageDomain,
)

CPU_TYPES = {
    "atomic": RiscvAtomicSimpleCPU,
    "noncaching": RiscvNonCachingSimpleCPU,
    "timing": RiscvTimingSimpleCPU,
    "minor": RiscvMinorCPU,
    "o3": RiscvO3CPU,
}

parser = argparse.ArgumentParser()
parser.add_argument("elf", help="ELF to run")
parser.add_argument("--isa-config", required=True, help="JSON file with RiscvISA parameters")
parser.add_argument("--mem-base", type=lambda x: int(x, 0), default=0x80000000)
parser.add_argument("--mem-size", default="2GiB")
parser.add_argument("--cpu-type", choices=CPU_TYPES, default="atomic", help="CPU model (default: atomic)")
parser.add_argument("--max-insts", type=int, default=200_000_000, help="Instruction limit (hang guard)")
args = parser.parse_args()

with Path(args.isa_config).open() as f:
    isa_cfg = json.load(f)

cpu_class = CPU_TYPES[args.cpu_type]

system = RiscvSystem()
system.mem_mode = cpu_class.memory_mode()
system.mem_ranges = [AddrRange(start=args.mem_base, size=args.mem_size)]

system.voltage_domain = VoltageDomain()
system.clk_domain = SrcClockDomain(clock="1GHz", voltage_domain=system.voltage_domain)

system.workload = RiscvBareMetal(
    bootloader=args.elf,
    semihosting=RiscvSemihosting(files_root_dir="/nonexistent", cmd_line=args.elf),
)

system.iobus = IOXBar()
system.membus = SystemXBar(badaddr_responder=BadAddr())
system.membus.default = system.membus.badaddr_responder.pio
system.system_port = system.membus.cpu_side_ports

system.platform = HiFive()
system.platform.rtc = RiscvRTC(frequency=Frequency("100MHz"))
system.platform.clint.int_pin = system.platform.rtc.int_pin
system.platform.terminal.outfile = "stdoutput"

system.platform.pci_host.internal_connect()
system.platform.pci_host.connect_upper_bus(system.iobus, True)

system.bridge = Bridge(delay="50ns")
system.bridge.mem_side_port = system.iobus.cpu_side_ports
system.bridge.cpu_side_port = system.membus.mem_side_ports
system.bridge.ranges = system.platform._off_chip_ranges()

system.platform.attachOnChipIO(system.membus)
system.platform.attachOffChipIO(system.iobus)
system.platform.attachPlic()
system.platform.setNumCores(1)

system.iobridge = Bridge(delay="50ns", ranges=system.mem_ranges)
system.iobridge.cpu_side_port = system.iobus.mem_side_ports
system.iobridge.mem_side_port = system.membus.cpu_side_ports

system.mem_ctrl = SimpleMemory(range=system.mem_ranges[0], latency="0ns")
system.mem_ctrl.port = system.membus.mem_side_ports

system.cpu = cpu_class(cpu_id=0, max_insts_any_thread=args.max_insts)
system.cpu.createThreads()
isa = system.cpu.isa[0]
for key in ("riscv_profile", "extra_extensions", "privilege_mode_set", "vlen", "elen", "wfi_resume_on_pending"):
    if key in isa_cfg:
        setattr(isa, key, isa_cfg[key])
system.cpu.createInterruptController()
system.cpu.icache_port = system.membus.cpu_side_ports
system.cpu.dcache_port = system.membus.cpu_side_ports
system.cpu.mmu.connectWalkerPorts(system.membus.cpu_side_ports, system.membus.cpu_side_ports)
system.cpu.mmu.pma_checker = PMAChecker(
    uncacheable=[*system.platform._on_chip_ranges(), *system.platform._off_chip_ranges()]
)

root = Root(full_system=True, system=system)
m5.instantiate()
event = m5.simulate()
cause = event.getCause()
code = event.getCode()
print(f"gem5 exit @ tick {m5.curTick()}: {cause} (code {code})", flush=True)

if cause == "semi:ADP_Stopped_ApplicationExit" and code == 0:
    sys.exit(0)
sys.exit(1 if code == 0 else code)
