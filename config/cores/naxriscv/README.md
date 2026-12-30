# ACT Configuration for the NaxRiscv Core

[NaxRiscv](https://github.com/SpinalHDL/NaxRiscv) is Charles Papon's out-of-order superscalar
RISC-V core, written in SpinalHDL. This configuration runs its standard RV64 configuration in
NaxRiscv's own Verilator simulator. `.github/scripts/install-naxriscv.sh` pins all versions.

| Config                | ISA                                                         | Modes           |
| --------------------- | ----------------------------------------------------------- | --------------- |
| `naxriscv-rv64imafdc` | RV64IMAFDC_Zicsr_Zicntr_Zihpm_Zifencei_Zaamo_Zalrsc_Zca_Zcd | M + S + U, Sv39 |

- Privileged specification 1.11 (`Sm 1.11.0`, `S 1.11.0`): there is no `menvcfg`, `senvcfg`,
  `mconfigptr` or `mcountinhibit`. Sv39 with no ASID bits, 32-bit physical addresses, no PMP.
- `mhpmcounter3`-`6` count events. `Zicntr` is claimed with `TIME_CSR_IMPLEMENTED: false`: `time` is
  not implemented, so the tests emulate it from the simulator's `mtime`.
- `medeleg` can delegate only exceptions 0, 3, 8, 9, 12, 13 and 15.

`ci.yaml` excludes the test groups that fail and gives the cause of each.

## Building the simulator

The install script generates the RTL as NaxRiscv's Makefile does for its default target:

```
sbt "runMain naxriscv.Gen64 --withRvc --withFloat --withDouble"
```

It then builds the simulator with NaxRiscv's Spike fork, which the simulator links for an optional
lock-step check, and a few makefile changes that the script explains. The script also applies
`patches/naxriscv-sim-mtime.patch`, which changes the simulator's CLINT:

- `mtime` is writable. Without the patch, a store to it takes an access fault.
- `mtime` advances once every 10 cycles instead of every cycle, so that reading `time` through ACT's
  emulation trap handler returns a value close to a just-written `mtime`.
- `mip.MTIP` is set when `mtime >= mtimecmp` instead of `>`.

## Platform

- Memory at `0x8000_0000`, loaded by the simulator from the ELF; console and external interrupt
  controls at `0x1000_0000`; CLINT at `0x1001_0000`.
- A test passes when the `nax_pass` symbol commits and fails on a store to `0x1000_0080`. The
  simulator always exits 0, so `run-naxriscv.sh` turns its `PASS` file into the exit status.
- Lock-step checking against Spike is off, because the tests check themselves against Sail.
- `rvmodel_macros.h` explains the choice of access-fault addresses.

## Building and running

```bash
.github/scripts/install-naxriscv.sh ~/repos/naxriscv-builds
export PATH=$HOME/repos/naxriscv-builds/bin:$PATH
make naxriscv-rv64imafdc
```
