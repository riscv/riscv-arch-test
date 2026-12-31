# ACT Configuration for BOOM

[BOOM](https://github.com/riscv-boom/riscv-boom) (the Berkeley Out-of-Order Machine) is a
superscalar out-of-order RV64 core. This configuration runs BOOM v3 as Chipyard's
`MediumBoomV3Config`. It is built with unpatched [Chipyard](https://github.com/ucb-bar/chipyard) and
simulated with Verilator. `.github/scripts/install-chipyard.sh` pins all versions.

| Config                  | ISA                                                   | Modes     |
| ----------------------- | ----------------------------------------------------- | --------- |
| `boom-v3-medium-rv64gc` | RV64IMAFDC_Zicsr_Zifencei_Zicntr_Zihpm_Za64rs_Za128rs | M + S + U |

- Privileged specification 1.12 (`Sm 1.12.0`, `S 1.12.0`); Sv39; Svade.
- PMP: 8 regions, 4-byte granule, OFF/TOR/NA4/NAPOT.
- 6 HPM counters (`mhpmcounter3`-`8`), 40 bits wide.
- `time` is not implemented (chipsalliance/rocket-chip#3207), so `TIME_CSR_IMPLEMENTED` is false and
  the framework emulates `time` from the CLINT `mtime`.
- BOOM writes 0 to `xtval` on illegal-instruction exceptions.
- A misaligned load, store, LR, SC or AMO raises a misaligned exception before translation, with
  priority over page and access faults (`MISALIGNED_LDST_EXCEPTION_PRIORITY: high`).
- BOOM v3 has no bit-manipulation, Zicond, Zfh or vector support (`useZba`, `useZbb`, `useZbs`
  and `useConditionalZero` are false in `BoomCoreParams`), and no hypervisor or debug triggers.

## Chipyard configuration

`.github/scripts/install-chipyard.sh` adds `ACTMediumBoomV3Config` to Chipyard:

```scala
new chipyard.config.WithBroadcastManager ++
new chipyard.config.WithNoDebug ++
new chipyard.MediumBoomV3Config
```

These are the only changes to `MediumBoomV3Config`, and neither changes the core:

- `WithBroadcastManager` replaces the inclusive L2 cache with a broadcast coherence manager in
  front of DRAM, which makes the model faster to build and to simulate.
- `WithNoDebug` removes the debug module. ACT does not use it, and without it the harness has no
  JTAG/DMI port to drive.

The script builds without Chipyard's conda environment: it installs Verilator, a JDK, CIRCT
firtool, espresso and Spike's `libfesvr`/`libriscv`. espresso is required: without it Chisel falls
back to its QMC minimizer, which can run out of memory on large decoders.

## Building and running

```bash
.github/scripts/install-chipyard.sh ~/boom-act boom
export PATH=$HOME/boom-act/bin:$PATH
make CONFIG_FILES=config/cores/boom/boom-v3-medium-rv64gc/test_config.yaml
./run_tests.py "run-chipyard.sh --elf" work/boom-v3-medium-rv64gc/elfs
```

`ci.yaml` excludes the test groups that fail on BOOM or stop its simulator, and gives the cause of
each.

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
- `RVMODEL_BOOT` clears `mie` (the boot ROM leaves `mie.MSIE` set) and disables the UART source in
  both PLIC contexts.
