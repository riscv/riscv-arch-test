# ACT Configuration for the Shakti C-class Core

[Shakti](https://shakti.org.in) is IIT Madras's family of RISC-V cores, written in Bluespec
SystemVerilog. This configuration compiles C-class with the open-source Bluespec compiler and
simulates the core's own test SoC under Verilator. `.github/scripts/install-shakti.sh` pins the
versions. The E-class configuration is in [`../shakti-eclass`](../shakti-eclass); the two share
their install and run scripts.

| Config                 | Core                                                      | ISA                                                               | Modes                         |
| ---------------------- | --------------------------------------------------------- | ----------------------------------------------------------------- | ----------------------------- |
| `shakti-cclass-rv64gc` | [C-class](https://gitlab.com/shaktiproject/cores/c-class) | RV64IMAFDC_Zicsr_Zifencei_Zicntr_Zihpm_Zihintntl_Zihintpause_Sv39 | M + S + U, 8 of 16 PMP usable |

C-class implements privileged specification 1.11 with the 1.12 `menvcfg`; the configuration
declares `Sm` 1.11.

## Build options

`install-shakti.sh` builds C-class from `sample_config/c64` with the reset PC at the base of RAM, 8
usable PMP entries (and the CSRs of all 16), `medeleg` and `mideleg` masks that delegate only what
the privileged specification allows, and 8 writable `satp.ASID` bits. It also connects byte
registers at 0x20004 (MEIP) and 0x20005 (SEIP) in the signature-dump device to the core's external
interrupt inputs, which test_soc ties to 0. Its comments give the reason for each change.

## Building and running

```bash
.github/scripts/install-shakti.sh $HOME/shakti cclass
export PATH=$HOME/shakti/bin:$PATH
make shakti-cclass
```

`install-shakti.sh` builds Verilator and the simulator, unpacks bsc, and installs `run-shakti.sh`
beside the simulator. Without the core argument it takes the core from the install directory's name
(`shakti-cclass`), as in CI. It uses the bsc tarball for Ubuntu 24.04; set `BSC_PLATFORM` (and
`BSC_SHA256`) for another platform, for example `BSC_PLATFORM=rockylinux-9.5`.

`ci.yaml` excludes the test groups that fail and gives the cause of each.
