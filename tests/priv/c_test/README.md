# Directory-Level C Test Units

These suites come from the damo-rv-priv-ats privileged test framework and cover privileged and
Hypervisor behaviour. Each directory is one test unit: all of its `SOURCES` plus the
`RUNTIME` groups it names are linked into a single self-booting ELF. The units are assertion-based
and set `NEEDS_SIGNATURE: False`, so they check themselves and need no reference-model signature.

Each unit boots through the runtime's `entry.S` and registers its cases into a `.test_table`
section, so the ACT4 C runtime (`tests/env/c_test_start.S`) is not linked in.

## Prerequisites

- `mise` (`.mise.toml` pins `uv`, Ruby, Bundler and `prek`). Use `uv run` or Make targets for Python;
  do not use bare `python` or `pip`.
- A RISC-V cross compiler on `PATH`, matching the config's `compiler_exe`
  (`riscv64-unknown-elf-gcc` for the RV64 configs).
- The simulator itself, for running: `spike` or `qemu-system-riscv64`.

## Which configs can build these

The runtime reads the platform address map (UART, memory base, CLINT) from `platform_config.h` in
the config's DUT include directory. Only two H-extension configs provide one:

- `config/spike/spike-rv64-max`
- `config/qemu/qemu-rv64-max`

Any other config skips these units with a warning instead of failing the build, so `make` and CI are
unaffected. To build them for another DUT, add a `platform_config.h` to that config's directory.

## Build and run

Build every unit and run it on Spike:

```sh
EXTENSIONS=c_test make spike-rv64-max
```

`c_test` matches this directory, so it selects all 26 units and no generated tests. A passing run
ends with `RESULT: All 26 tests passed.`

The same works for QEMU:

```sh
EXTENSIONS=c_test make qemu-rv64-max
```

To build without running, use the default target with `CONFIG_FILES`:

```sh
CONFIG_FILES=config/spike/spike-rv64-max/test_config.yaml make EXTENSIONS=c_test
```

## One suite at a time

A unit's directory name is a valid `EXTENSIONS` value:

```sh
EXTENSIONS=Hypervisor_Svinval make spike-rv64-max
EXTENSIONS=Sv39x4 make spike-rv64-max
```

`Sv39x4` selects only that unit, not the `Sv39x4_Sv39`/`Sv39x4_Sv48`/`Sv39x4_Sv57` combinations.

Note that `EXTENSIONS` filters the **build** only. The run stage executes every ELF already present
under `work/<config>/elfs/`, so ELFs left over from an earlier build are run again. Use `make clean`
to clear them, or run the ELF directly as shown below.

## Running an ELF directly

```sh
ISA=$(sed 's/.*--isa=/--isa=/' config/spike/spike-rv64-max/run_cmd.txt)
spike --instructions=1000000000 $ISA work/spike-rv64-max/elfs/priv/c_test/Sv39x4.elf
```

Taking `--isa` from `run_cmd.txt` keeps it consistent with the config's UDB declaration instead of
retyping the extension list.

## Artifacts

| What                | Where                                                    |
| ------------------- | -------------------------------------------------------- |
| ELF                 | `work/<config>/elfs/priv/c_test/<Suite>.elf`              |
| Console output      | `work/<config>/logs/priv/c_test/<Suite>.log`              |
| Instruction trace   | `work/<config>/logs/priv/c_test/<Suite>.trace.log`        |
| Overall summary     | `work/<config>/summary.log`                               |
| Intermediate objects | `work/<config>/build/`                                    |
| Generated UDB header | `work/<config>/env/rvtest_config.h`                       |

## Reading the results

A unit prints a per-case line and a summary:

```
[TEST] TS-GM-32: VS=1G   / G=2M
[PASS] TS-GM-32: VS=1G   / G=2M
...
  Total:   161
  Passed:  160
  Failed:  1
  Skipped: 0
```

The harness parses the last line:

- `RVCP-SUMMARY: TEST PASSED - Test File "<name>"` — the unit passed
- `RVCP-SUMMARY: TEST FAILED - Test File "<name>"` — at least one case failed
- `RVCP-SUMMARY: TEST SIGRUN` — the ELF is not self-checking; these units never print it
- no summary line at all — the unit crashed or was cut short

`Skipped` is not a failure. Cases skip when the config does not declare the extension they need, or
when the paging mode they are written for is not the one the platform selected.

## Debugging

```sh
EXTENSIONS=Sv39x4 DEBUG=True make spike-rv64-max
```

`DEBUG=True` expands the `{debug:...}` part of `run_cmd.txt`, so Spike writes a per-instruction
commit log to the `.trace.log` path above, and adds `.elf.objdump`, `.sig.elf.objdump` and
`.sig.trap_report` files. It slows the build considerably. `VERBOSE=True` implies `DEBUG`, sets
`JOBS=1` and prints each command.

Objdumps are not generated without `DEBUG`. There is no `FAST` option; its former behaviour is now
the default.

## The units

| Group                        | Suites                                                                                                                                     |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Hypervisor CSR and traps     | `Hypervisor_CSR`, `Hypervisor_Interrupts`, `Hypervisor_Exceptions`                                                                           |
| Hypervisor Sv extensions     | `Hypervisor_Svadu`, `Hypervisor_Svinval`, `Hypervisor_Svnapot`, `Hypervisor_Svpbmt`                                                          |
| Augmented Hypervisor (`Sh*`) | `Sha`, `Shcounterenw`, `Shgatpa`, `Shvsatpa`, `Shtvala`, `Shvstvala`, `Shvstvecd`                                                            |
| G-stage only                 | `Sv39x4`, `Sv48x4`, `Sv57x4`                                                                                                                 |
| Two-stage combinations       | `Sv39x4_Sv39`, `Sv39x4_Sv48`, `Sv39x4_Sv57`, `Sv48x4_Sv39`, `Sv48x4_Sv48`, `Sv48x4_Sv57`, `Sv57x4_Sv39`, `Sv57x4_Sv48`, `Sv57x4_Sv57` |

`Sv48x4`, `Sv57x4` and the nine two-stage combinations reach `kernel.ld` and `tests/` through
symlinks into their master directory, so only `main.c`, `Makefile` and `suite.yaml` are real files
there. The build cache hashes file contents and therefore follows the symlinks: editing a master
source invalidates every ELF that shares it.

## Notes

- Spike's `--instructions` cap in `run_cmd.txt` is 1000000000. These units carry 161 to 177 cases
  per ELF and the largest needs roughly 115M instructions, so the 100M value used for ACT4's
  one-testcase-per-ELF tests is not enough. When Spike hits the cap it exits 0 with truncated output
  and no diagnostic, which looks like a crash. The 300s per-test timeout in `run_tests.py` already
  covers genuine hangs and reports them explicitly.
- `config/qemu/qemu-rv64-max/run_cmd.txt` passes `-cpu` properties that match the config's UDB
  declarations (`smpmpmt`, `smdbltrp`, `ssdbltrp`). A QEMU build without them refuses to start, so
  use a QEMU new enough to provide them.
