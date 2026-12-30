# ACT Configuration for the VexRiscv Core

[VexRiscv](https://github.com/SpinalHDL/VexRiscv) is Charles Papon's in-order RV32 core, written in
SpinalHDL as a set of plugins on a 5-stage pipeline. This configuration runs the netlist that LiteX
uses for `--cpu-type=vexriscv --cpu-variant=imac` in the Verilator testbench
`.github/scripts/vexriscv-tb.cpp`. `.github/scripts/install-vexriscv.sh` pins all versions.

| Config          | ISA                                         | Modes  |
| --------------- | ------------------------------------------- | ------ |
| `vexriscv-imac` | RV32IMAC_Zicsr_Zicntr_Zifencei_Zaamo_Zalrsc | M only |

- Privileged specification 1.11 (`Sm 1.11.0`): there is no `mstatush`, `menvcfg` or `mconfigptr`.
- 4 KiB instruction and data caches; the data cache is write-through. Addresses with bit 31 set are
  uncached I/O.
- No PMP, `mcounteren` or `mcountinhibit`, and `mhpmcounter3`-`31` read 0.
- `Zicntr` is claimed with `TIME_CSR_IMPLEMENTED: false`: `time` is not implemented, so the tests
  emulate it from the testbench's `mtime`.

`ci.yaml` excludes the test groups that fail and gives the cause of each.

## Netlist

`VexRiscv_IMAC.v` from
[litex-hub/pythondata-cpu-vexriscv](https://github.com/litex-hub/pythondata-cpu-vexriscv) is used
unchanged. That repository generates it with

```
sbt compile "runMain vexriscv.GenCoreDefault --csrPluginConfig all --atomics true \
  --compressedGen true --outputFile VexRiscv_IMAC"
```

and every other `GenCoreDefault` option at its default. `imac` is the most complete standard netlist
whose M-mode CSRs are readable and writable. LiteX's Linux variants make `mtvec` write-only and omit
`misa`, so the ACT framework could not install or restore its trap handler.

## Testbench

`vexriscv-tb.cpp` models what a LiteX SoC gives the core. Its header lists the memory map: RAM at
`0x4000_0000` and, at `0xF000_0000`, the console, an exit register, a CLINT and the external
interrupt register. No address raises an access fault, because the core ignores bus errors.

## Building and running

```bash
.github/scripts/install-vexriscv.sh ~/repos/vexriscv-builds
export PATH=$HOME/repos/vexriscv-builds/bin:$PATH
make vexriscv-imac
```
