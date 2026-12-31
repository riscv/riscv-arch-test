# AGENTS.md

## Communication

- Use clear, concise language. Keep sentences short and direct.
- Explain RISC-V behavior with precise architectural terms. Separate specification requirements from project conventions.
- Add comments only when the code is not clear without them. Describe what the code does, not the history of a change.
- Keep changes focused. Do not add speculative abstractions or unrelated refactors.
- Keep PR descriptions short and direct. State what changed and why. Do not add large summary or validation sections, and do not list routine checks unless something unusual occurred.

## Before Opening An Issue Or Pull Request

These rules apply when your user is not a maintainer of this repository. [CONTRIBUTING.md](./CONTRIBUTING.md#ai-assisted-contributions) gives the full policy.

- Do not open a PR without an issue on which a maintainer agreed that the change is wanted and how to do it. Search open and recently closed issues and PRs first.
- Do not pick up items from #3040. It is a maintainer work list, not open for contributions.
- Each PR addresses one agreed issue and links it. Do not open several PRs for items from the same list.
- In the PR description, state why the change is needed and cite the specification section or normative rule for any change to expected behavior.
- Run what you change. Test changes must regenerate `tests/` and `coverpoints/`, pass on Sail and at least one other model (for example `EXTENSIONS=<suite> make sail spike`) and hit the intended coverpoint bins. Framework changes need a case that fails before the change and passes after it. State in one line what you ran.
- Say in the PR description which AI agent was used. The human who opens the PR must understand every line and answer review questions without relaying them to the agent.
- Do not open PRs or issues autonomously. Draft them, and let the human decide whether to submit.

## Repository

- This repository implements ACT4. It generates RISC-V architectural certification tests and builds self-checking ELFs with expected signatures from a reference model.
- Python is a `uv` workspace with three packages: `framework/` provides `act`, `generators/testgen/` provides `testgen`, and `generators/coverage/` provides `covergroupgen`.
- Files under `tests/` and generated parts of `coverpoints/` can be generated but checked in. Do not edit generated files directly. Change `testplans/`, generators, or templates, run `make tests`, and commit the tracked generated results.
- `work/` contains build output. `make clean` removes most artifacts but preserves `extensions.txt` files.
- Configurations are under `config/`. A directory with `run_cmd.txt` creates Make run targets for its directory name and each ancestor name, such as `make spike-rv64-max`, `make spike`, and `make cores`.

## Tooling

- Prefer `mise`; `.mise.toml` pins `uv` and `prek`.
- Use `uv run` or Make targets for Python commands. Do not use bare `python` or `pip`.
- Keep Python compatible with 3.11. CI tests the oldest supported version.
- Python must pass Ruff and Pyright. Ruff uses a 120-character line length. Pyright uses standard mode.
- `.editorconfig` uses two spaces by default, four spaces for Python, and tabs for Make recipes.
- Use `mise run prek-install` to install hooks and `mise exec -- prek run` to run them on staged files.
- Add an SPDX license header to new source files.

## Common Commands

- `make help`: list supported targets and variables.
- `make tests`: generate assembly tests and coverpoints without compiling them.
- `CONFIG_FILES=config/spike/spike-rv64-max/test_config.yaml make`: build tests, certified objects and ELFs for one or more configs. `CONFIG_FILES` is required for `make`. A config without `rvmodel_macros.h` stops at the objects.
- `make coverage` uses `CONFIG_FILES` if set. Otherwise, it uses the Sail rv32/rv64 max configs. Any configuration works. Sail runs a coverage ELF built with `sail_macros.h` to collect coverage.
- `RVMODEL_DIR=<dir> make`: take `rvmodel_macros.h` from `<dir>` instead of each config's `dut_include_dir`.
- `CONFIG_FILES=<config>/test_config.yaml make objects`: build only the certified objects in `work/<config>/objects`, even when the config has `rvmodel_macros.h`.
- `CONFIG_FILES=<config>/test_config.yaml make kit`: package the certified objects as a certification kit in `work/kits/`.
- `CONFIG_FILES=config/cores/<vendor>/<config>/test_config.yaml make`: build tests for one DUT configuration.
- `make <config-target>`: build and run one or more configurations discovered from `run_cmd.txt`.
- `EXTENSIONS=I,M make tests` or `EXTENSIONS=I make <config-target>`: restrict work to selected suites. `EXCLUDE_EXTENSIONS=Sm` applies a negative filter.
- `DEBUG=True make EXTENSIONS=<suite>`: emit ELF and signature objdumps, reference-model traces, and trap reports. Objdumps are not generated without `DEBUG`. `VERBOSE=True` also serializes the build.
- Let the project select parallelism for normal work. Use `JOBS=1` only to debug a hang or another parallel execution problem.
- `make coverage EXTENSIONS=<suite>`: run focused coverage. Full `make coverage` is expensive.
- Build CTP or CRD documentation from its directory. The builds use the `docs/docs-resources` submodule and Docker unless `SKIP_DOCKER=true`.

## Test Development

- Unprivileged tests use `testplans/<suite>.csv`, coverpoint templates under `generators/coverage/src/covergroupgen/templates/`, and generators under `generators/testgen/src/testgen/coverpoints/`.
- Privileged test generators are under `generators/testgen/src/testgen/priv/extensions/`. They write assembly under `tests/priv/`. Handwritten privileged functional coverage is under `coverpoints/priv/`.
- A testcase checks one coverpoint bin. A `TestChunk` is an unsplittable group of testcases. A test file is one `.S` or `.c` file. A test suite is one extension directory.
- Test headers are strict YAML between `START_TEST_CONFIG` and `END_TEST_CONFIG`. Supported keys are `REQUIRED_EXTENSIONS`, `FORBIDDEN_EXTENSIONS`, `MARCH`, `NEEDS_SIGNATURE`, `MIN_HARTS`, and `params`. Unknown keys fail validation.
- CSV columns start with `Instruction`, `Type`, `RV32`, and `RV64`, followed by an optional `ExtraExtensions` column (see `docs/DeveloperGuide.md`) and the coverpoints. `Type` must name a registered formatter. Coverpoint columns must name registered generators. Use `testplans/I.csv` as a reference.
- Registry modules are discovered automatically. Use the registry decorators and do not add manual imports. Files with names that start with `_` are not discovered.

| Subsystem              | Decorator                                    | Directory                                          |
| ---------------------- | -------------------------------------------- | -------------------------------------------------- |
| Coverpoint generators  | `@add_coverpoint_generator("cp_name")`       | `generators/testgen/src/testgen/coverpoints/`      |
| Instruction formatters | `@add_instruction_formatter("TYPE", config)` | `generators/testgen/src/testgen/formatters/types/` |
| Privileged generators  | `@add_priv_test_generator("Suite", ...)`     | `generators/testgen/src/testgen/priv/extensions/`  |

- Keep expected architectural behavior explicit. Each generated testcase must map to meaningful functional coverage.
- Use `ignore_bins` only for bins that are architecturally unreachable. When a test skips a legal case because a reference model or tool does not support it yet, leave the bins in place so coverage reports them as missing until a test hits them.
- The framework installs trap handlers for unprivileged tests when standard machine mode is available. Unexpected traps fail the test.
- Privileged tests should boot into their intended mode. Use T-SBI calls for operations that require a higher privilege level. Use `tsbi_call()` for supported CSR or memory instructions and `RVTEST_TSBI_GOTO_*` for mode changes.
- Allocate registers through `TestData` register allocators. Do not hard-code or separately exclude registers already reserved by the framework. Framework routines and T-SBI can clobber `ra` and `a0` through `a2`, so `generate/priv.py` removes them from the privileged-test pool so they are never allocated.
- To wait for an interrupt with WFI or WRS, use `wait_loop_arm()` and `wait_loop()` from `testgen/asm/wait.py`. A loop that checks whether the interrupt was taken and then executes the wait instruction can hang: an interrupt taken between the check and the wait is cleared by the trap handler, and the wait instruction then has nothing to wake it.
- In generated assembly, use Python loops to emit repeated code. Avoid assembly loops so testcase labels and debug strings stay unique.
- Do not use the target-dependent `.align` directive in assembly. Use `.p2align` or `.balign`.
- Do not use the `la` or `li` pseudoinstructions. Use `LA()` for labels and `LI()` for constants. Use `LI_FIXED_LEN()` for values that come from `RVMODEL_*` macros, so code size does not depend on the DUT. In generators, `load_constant()` selects `LI()` or `LI_FIXED_LEN()`.
- Do not hand-edit `framework/src/act/fcov/coverage/RISCV_imported_decode_pkg.svh`; it is generated from `riscv-opcodes`.

## Configurations And CI

- `test_config.yaml` references the UDB configuration, linker script, DUT include directory, compiler, and reference model. Paths are relative to `test_config.yaml`.
- The build is driver-based. Test objects (`work/<config>/objects`) never include `rvmodel_macros.h`; only the driver (`tests/env/rvmodel_driver.S`, routines in `rvtest_driver.h`) is assembled against it, and the reference model's driver against `sail_macros.h`. Without `rvmodel_macros.h` the build stops at the objects. Do not expand DUT code macros in test code; add a driver routine instead.
- Device addresses, timings and `STANDARD_SM_SUPPORTED` belong in the `dut_environment` block of the UDB configuration, not in `rvmodel_macros.h`.
- Audit every field copied from another DUT. The UDB configuration, `sail.json`, linker script, and DUT behavior must agree. For example, mismatched `mtvec` modes or alignment can break trap-handler setup.
- Keep `.text.rvmodel` after `.data` in linker scripts. The driver goes there, and it differs between the DUT and the reference model, so otherwise their ELFs can assign different addresses to test data. If the ELF base changes, update the memory map in `sail.json`.
- `run_cmd.txt` contains one command. `run_tests.py` appends the ELF path. Use `{debug:...}` for debug-only arguments, `__TRACEFILE__` for a separate trace, and `__SUMMARYFILE__` for redirected console summaries.
- CI discovers matrices from `config/*/ci.yaml` and `run_cmd.txt`. Run `make tests` before `.github/scripts/ci_config.py` because generated tests determine shard weights.
- CI verifies that checked-in generated files under `tests/` and `coverpoints/` match their generators.
- Branch from and target `act4`. Documentation release workflows also use `act4`.

## Before Committing

- Stage your changes, run `mise exec -- prek run`, and fix all failures. Some hooks modify files, so inspect the result.
- Run the narrowest relevant regression. For test or generator changes, build and run the affected suite with `EXTENSIONS=<suite> make <config-target>`. For coverage changes, use `make coverage EXTENSIONS=<suite>`.
- Use `make regression` for broad framework or configuration changes when the required simulators are available.
- After generator or testplan changes, run `make tests` and inspect the tracked generated diff.
- Check that changed documentation builds.

## Debugging

- Run summaries are in `work/<config>/summary.log`. Simulator logs are in `work/<config>/logs/`.
- Passing tests print `RVCP-SUMMARY: TEST PASSED - Test File "<test_name>"`. Failures print `TEST FAILED`. `SIGRUN` means the ELF is not self-checking.
- `DEBUG=True` adds `.elf.objdump` files under `work/<config>/elfs/` and `.sig.elf.objdump`, `.sig.log`, and `.sig.trap_report` files under `work/<config>/build/`.
- Triage failures in this order: UDB and DUT configuration, reference-model configuration, generated objdump and trace, then DUT behavior.
- By default, ACT stops after the first failed build task and cancels active tasks. The `succeeded` value counts DAG tasks, not tests. Use `-k` to continue independent tasks.
- To test one suite across simulators, use `EXTENSIONS=<suite> DEBUG=True make -k sail spike whisper qemu imperas cvw`. Each failing simulator log names the first divergent testcase on its `bin:` line.
- Simulator (not RTL) tests normally finish in seconds. If they run for much longer, inspect the simulation for a hang.
