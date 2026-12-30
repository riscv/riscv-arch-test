# ACT Configuration for the NEORV32 Processor

[NEORV32](https://github.com/stnolting/neorv32) is a small, highly configurable RISC-V
microcontroller written in VHDL by Stephan Nolting. The configuration runs it in a minimal
testbench. The RTL is not patched, and `.github/scripts/install-neorv32.sh` pins all versions.

| Config                     | ISA                                                                                                          | Modes                 |
| -------------------------- | ------------------------------------------------------------------------------------------------------------ | --------------------- |
| `neorv32-rv32imacbk-u-pmp` | RV32IMACB_Zbc_Zcb_Zcmop_Zicond_Zicsr_Zifencei_Zicntr_Zihpm_Zihintntl_Zihintpause_Zimop_Zkn_Zks_Zkt_Smcntrpmf | M + U, 16 PMP regions |

NEORV32 implements privileged specification 1.13.

`.github/scripts/neorv32-act-top.vhd` sets the generics of the processor: a fast single-core
microcontroller with a 4 KB instruction cache and every ratified standard extension NEORV32
implements, with these exceptions:

- Zfinx has no fused multiply-add, division or square root, and it flushes subnormals to zero, so it
  does not conform to IEEE 754.
- Zibi: ACT still builds its tests only with `--enable-experimental-extensions`.
- Sdext and Sdtrig: the on-chip debugger is not enabled.

Zk is not claimed because NEORV32 has no Zkr.

## Simulation

GHDL's synthesis front end converts the processor to a single Verilog module, as NEORV32's own
`rtl/verilog` flow does, and Verilator simulates that module inside
`.github/scripts/neorv32-act-tb.sv`. The testbench is the only device on the processor's external
bus. It provides 4 MB of RAM at `0x8000_0000` and console, exit and external-interrupt registers at
`0xF000_0000`, and it answers every other address with a bus error. The timer and software
interrupts come from the processor's CLINT at `0xFFF4_0000`.

## Building and running

```bash
.github/scripts/install-neorv32.sh ~/repos/neorv32-builds
export PATH=$HOME/repos/neorv32-builds/bin:$PATH
make neorv32-rv32imacbk-u-pmp
```

The install script builds GHDL and Verilator, converts and verilates the processor, and installs
the `run-neorv32.sh` runner next to the testbench. Building GHDL needs GNAT.
