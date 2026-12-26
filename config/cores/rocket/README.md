# ACT Configuration for the Rocket Core

[Rocket](https://github.com/chipsalliance/rocket-chip) is the in-order RV64 core of rocket-chip. This
configuration runs it with the [Saturn](https://github.com/ucb-bar/saturn-vectors) vector unit and
the hypervisor extension. It is built with [Chipyard](https://github.com/ucb-bar/chipyard) and
simulated with Verilator. `.github/scripts/install-chipyard.sh` pins all versions.

| Config                   | ISA                                                                | Modes               |
| ------------------------ | ------------------------------------------------------------------ | ------------------- |
| `rocket-saturn-rv64gcvh` | RV64IMAFDCVH_Zfh_Zba_Zbb_Zbs_Zvfh_Zvbb_Zicsr_Zifencei_Zihpm_Za64rs | M + S + U + VS + VU |

- Privileged specification 1.12 (`Sm 1.12.0`, `S 1.12.0`), `H 1.0`; Sv39 and Sv48, Sv39x4 and
  Sv48x4; Svade.
- V 1.0 from Saturn: VLEN 128, DLEN 64, ELEN 64, with Zvfh and Zvbb.
- PMP: 8 regions, 4 KiB granule (the hypervisor extension raises it from 4 bytes), OFF/TOR/NAPOT.
- 29 HPM counters, 40 bits wide.
- `Zicntr` is claimed with `TIME_CSR_IMPLEMENTED: false`: `time` is not implemented
  (chipsalliance/rocket-chip#3207), so the tests emulate it from `mtime`.
- `B` is not claimed: Zba, Zbb and Zbs are implemented, but `misa.B` reads 0.

## Chipyard configuration

`.github/scripts/install-chipyard.sh` adds `ACTRocketSaturnHConfig` to Chipyard:

```scala
new chipyard.config.WithNPerfCounters(29) ++
new freechips.rocketchip.rocket.WithHypervisor ++
new freechips.rocketchip.rocket.WithSV48 ++
new chipyard.config.WithBroadcastManager ++
new chipyard.config.WithNoDebug ++
new chipyard.MINV128D64RocketConfig
```

The broadcast coherence manager (instead of the L2) and the removal of the debug module do not
change the core; with the smaller Saturn configuration they make the model about 1.7x faster than
`REFV256D128RocketConfig`. The script builds without Chipyard's conda environment: it installs
Verilator, a JDK, CIRCT firtool, espresso and Spike's `libfesvr`/`libriscv`. espresso is required:
without it Chisel falls back to its QMC minimizer, which runs out of memory on Saturn's decoder.

## rocket-chip and Saturn versions

The script uses upstream master commits of rocket-chip and Saturn instead of Chipyard's pins, and
changes nothing in either. These commits have fixes that ACT needs:

- [chipsalliance/rocket-chip#3837](https://github.com/chipsalliance/rocket-chip/pull/3837): without
  it, a VS/VU load or store whose VS-stage leaf is a 2 MiB or 1 GiB page and whose G-stage
  translation faults neither retires nor traps.
- [ucb-bar/saturn-vectors#112](https://github.com/ucb-bar/saturn-vectors/pull/112): without it,
  the permute and reduction sequencers can deadlock, and many vector tests hang.
- [ucb-bar/saturn-vectors#113](https://github.com/ucb-bar/saturn-vectors/pull/113): vector FP flag
  fixes.

`ci.yaml` excludes the test groups that still fail and gives the cause of each. CI does not run this
configuration because it takes too long on a GitHub runner.

## Building and running

```bash
.github/scripts/install-chipyard.sh ~/repos/chipyard-builds rocket
export PATH=$HOME/repos/chipyard-builds/bin:$PATH
make CONFIG_FILES=config/cores/rocket/rocket-saturn-rv64gcvh/test_config.yaml
./run_tests.py "run-chipyard.sh --elf" work/rocket-saturn-rv64gcvh/elfs
```

## Platform

- RAM: 256 MiB at `0x8000_0000`. The ELF is preloaded with `+loadmem`, and the boot ROM jumps to
  `0x8000_0000` once fesvr raises `msip`.
- Console and exit: HTIF `tohost`/`fromhost`, polled by fesvr over the serial-TileLink port. The
  console waits for `tohost` to read 0 before each character.
- CLINT at `0x0200_0000`; `mtime` advances once every 1000 core cycles.
- External interrupts come from the SiFive UART (`0x1002_0000`, PLIC source 1): its transmit
  watermark interrupt fires when `txmark` = 1 and the FIFO is empty. PLIC context 0 is M-mode,
  context 1 S-mode.
- `RVMODEL_ACCESS_FAULT_ADDRESS` is `0x4000_0000` (unmapped).
- `RVMODEL_BOOT` clears `mie`: the boot ROM leaves `mie.MSIE` set.
