# gem5 configurations

These configurations run the [gem5](https://github.com/gem5/gem5) simulator for each RISC-V
profile that gem5 supports in its Verilator (`RiscvISA.riscv_profile` in gem5's
`src/arch/riscv/RiscvISA.py`).

| Configuration                                                      | Privilege modes | Privileged tests |
| ------------------------------------------------------------------ | --------------- | ---------------- |
| `gem5-RVI20U32`, `gem5-RVI20U64`                                   | M               | No               |
| `gem5-RVA20U64`, `gem5-RVA22U64`, `gem5-RVA23U64`, `gem5-RVB23U64` | M               | No               |
| `gem5-RVA20S64`, `gem5-RVA22S64`, `gem5-RVA23S64`, `gem5-RVB23S64` | M, S, U         | Yes              |

A user profile defines only the unprivileged ISA, so its configuration runs in M-mode and skips the privileged
tests, like the RVI20 configurations.

## Build and run

```bash
.github/scripts/install-gem5.sh ~/repos/gem5-builds
export GEM5=$HOME/repos/gem5-builds/gem5.opt
make gem5-RVA23S64   # one configuration
make gem5            # all configurations
```

`.github/scripts/run-gem5.sh` runs `.github/scripts/gem5_act.py`, a bare-metal HiFive system with an atomic CPU
and no caches, in a private output directory. `gem5_isa.json` sets the `RiscvISA` profile, privilege modes, VLEN,
and ELEN. The UART goes to stdout. Semihosting `SYS_EXIT` sets the exit status. With `DEBUG=True`, the `Exec`,
`Faults`, and `Semihosting` debug flags write the trace file.

CI builds gem5 at the commit pinned in `.github/scripts/install-gem5.sh`. Build gem5 from the same commit to
reproduce CI results. `ci.yaml` lists the test groups that fail because of gem5 bugs. A plain `make` runs them
too, so it reports failures. To skip them as CI does:

```bash
EXCLUDE_EXTENSIONS="$(uv run .github/scripts/ci_config.py --exclusions config/gem5/ci.yaml)" make gem5-RVA23U64
```

## Configuration notes

Each configuration lists the extensions gem5 reports for the profile, plus Zicsr, which gem5 always implements.
The files in each directory must agree with each other and with gem5:

- `gem5-<profile>.yaml` (UDB) and `sail.json` describe the same hart. Values that appear in both, such as the
  `medeleg` and `mideleg` masks, the counter-enable masks, ASID and VMID widths, and the PMP count and grain,
  must match.
- The LR/SC reservation set is 16 bytes. The ISA reserves a 64-byte cache block, but `SimpleMemory`, with no
  cache in front of it, keeps its lock record per 16-byte granule (`LockedAddr` in gem5's
  `src/mem/abstract_mem.hh`), and an SC succeeds only if both match. UDB has no 16-byte strategy, so the UDB
  configuration uses `custom`.
- RV32 main memory is 128 MiB, so it ends below 4 GiB. `link.ld`, the `sail.json` memory region, and
  `--mem-size` in `run_cmd.txt` use the same size.
- `RVMODEL_INTERRUPT_LATENCY` in `rvmodel_macros.h` is 300 because the gem5 8250 UART holds back a TX-empty
  interrupt raised within 225 ns of the previous one.

gem5 does not implement `menvcfg` or `mconfigptr`, so the configurations use privileged spec 1.11. gem5 still
runs these extensions, but the configurations leave them out, so ACT does not test them:

- Svnapot: UDB requires privileged spec 1.12.
- Zicbom and Zicboz, in configurations with U-mode: `menvcfg` enables them in S-mode and U-mode. gem5 checks
  only `senvcfg`, while Sail traps them because `menvcfg` is absent.
- Zicbop, in configurations with U-mode: the Sv Zicbop tests write `menvcfg` and `senvcfg`.
- Zic64b, when no Zicbo extension is left: UDB defines the cache block size only with a Zicbo extension.
