# ACT Configuration for the Shakti E-class Core

[Shakti](https://shakti.org.in) is IIT Madras's family of RISC-V cores, written in Bluespec
SystemVerilog. This configuration compiles E-class with the open-source Bluespec compiler and
simulates the core's own test SoC under Verilator. `.github/scripts/install-shakti.sh` pins the
versions. The C-class configuration is in [`../shakti-cclass`](../shakti-cclass); the two share
their install and run scripts.

| Config                   | Core                                                      | ISA                                                        | Modes                 |
| ------------------------ | --------------------------------------------------------- | ---------------------------------------------------------- | --------------------- |
| `shakti-eclass-rv32imac` | [E-class](https://gitlab.com/shaktiproject/cores/e-class) | RV32IMAC_Zicsr_Zifencei_Zicntr_Zihpm_Zihintntl_Zihintpause | M + U, 16 PMP entries |

E-class implements privileged specification 1.10; the configuration declares `Sm` 1.11, the lowest
version UDB offers.

## Build options

`install-shakti.sh` builds E-class from `base-sim/templates/rv32imac.inc` with the reset PC at the
base of RAM and 16 PMP entries, and without user-level traps, the instruction trace, debug
triggers or the event counter. It also connects a byte register at 0x20004 in the signature-dump
device to the core's external interrupt input, which base-sim leaves unconnected. Its comments give
the reason for each change.

## Building and running

```bash
.github/scripts/install-shakti.sh $HOME/shakti eclass
export PATH=$HOME/shakti/bin:$PATH
make shakti-eclass
```

`install-shakti.sh` builds Verilator and the simulator, unpacks bsc, and installs `run-shakti.sh`
beside the simulator. Without the core argument it takes the core from the install directory's name
(`shakti-eclass`), as in CI. It uses the bsc tarball for Ubuntu 24.04; set `BSC_PLATFORM` (and
`BSC_SHA256`) for another platform, for example `BSC_PLATFORM=rockylinux-9.5`.

`ci.yaml` excludes the test groups that fail and gives the cause of each.
