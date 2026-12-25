# RISC-V Architectural Certification Tests

The RISC-V Architectural Certification Tests (ACTs) are a set of assembly language tests intended to help test that a design faithfully implements the RISC-V specification. These are not verification tests and additional verification should be run on all processors.

The Architectural Certification Tests are used with the ACT4 Framework, a Makefile and Python based tool that replaces the deprecated riscof tool. The ACT4 Framework generates and compiles self-checking tests in Executable Linkable Format (ELF) for a device under test (DUT) and optionally collects coverage showing that the tests hit the coverpoints that check the normative rules. The user is then responsible for running all of the ELF files on the DUT with the user's own testbench. Each test reports success or failure, and if possible prints error messages to a console.

The ACT4 Framework requires a UDB configuration file specifying the extensions and parameters supported by the DUT, along with its device addresses and timings; an rvmodel_macros.h file defining DUT-specific operations such as printing to a console, terminating a test with a success/failure code, and generating interrupts; and a linker script describing the DUT memory map.

RISC-V is highly configurable, such as whether misaligned accesses are allowed or how many PMP registers are implemented. Therefore, the expected results of the tests differ based on the configuration of the DUT. The ACT4 Framework selects the appropriate tests to compile based on the capabilities of the DUT. It then uses the [RISC-V Sail reference model](https://github.com/riscv/sail-riscv), configured to match the DUT, to compute the expected results of each test.

The build is driver-based. Each test is assembled into a _certified object_ with its expected results built in, and without ever seeing `rvmodel_macros.h`. The DUT's macros are assembled separately into a small _driver library_, and each certified object is linked with it to form the final self-checking ELF. The reference model runs a signature build of the same test source, linked with its own driver, to produce those expected results. The objects therefore depend only on the configuration, and a DUT owner can be handed them as a [certification kit](#certification-kits) and link them against private macros that never leave their machine.

The Architectural Certification Tests are described in full detail in the [Certification Test Plan](https://riscv.github.io/riscv-arch-test/ctp.html) (CTP). For details on adding more tests and coverpoints, see the [ACT Developer's Guide](./docs/DeveloperGuide.md). Learn more about [RVA23 Certification Testing](./docs/RVA23Cert.md).

## Table of Contents

- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Get Source Code](#get-source-code)
  - [Configuration](#configuration)
  - [Generating Self-Checking ELFs](#generating-self-checking-elfs)
  - [Certification Kits](#certification-kits)
  - [Running Certification Tests](#running-certification-tests)
  - [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Licensing](#licensing)

## Getting Started

This section provides detailed step-by-step instructions to set up the ACT environment and generate ELFs for a Device Under Test (DUT).

### Prerequisites

The ACTs require several tools to generate and run correctly. Ensure all of the following tools are installed before proceeding.

#### 1. System Dependencies

The ACT4 framework uses `make` to run top-level commands. `git` is needed to clone the `riscv-arch-test` repository. Both of these packages are available in your system package manager.

To install system dependencies:

```bash
# On Ubuntu/Debian
sudo apt-get install make git

# On Fedora/CentOS/RHEL
sudo dnf install make git
```

#### 2. `mise` (Tool Manager)

The test generator and framework are written in Python. The recommended way of installing and running Python is using the `uv` project manager, which will handle Python versions, virtual environments, and dependencies transparently.

The framework also relies on the [`riscv-unified-db`](https://github.com/riscv/riscv-unified-db) (UDB) Python package, which `uv` installs with the other Python dependencies.

The recommended way of installing `uv` is using [`mise`](https://mise.jdx.dev/). `mise` handles tool versions and installation automatically — you don't need to install uv, Python, or UDB manually.

To install mise:

```bash
curl https://mise.jdx.dev/install.sh | sh
```

After installation, verify mise is available:

```bash
mise --version
```

> [!NOTE]
>
> For more details on mise and alternate installation methods, see the [mise getting started guide](https://mise.jdx.dev/getting-started.html).
>
> If you do not want to install mise, you can install `uv` directly (see the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)) or use an existing Python environment as described in [Installing without uv or mise](#installing-without-uv-or-mise).

> [!NOTE]
>
> See note on enabling trust in the `.mise.toml` file below.

##### Installing without uv or mise

If you already have your own Python environment, you can install the
framework packages into it with `pip` instead of using `mise`/`uv`. You are
responsible for providing Python 3.11+.

Activate your venv, then from the cloned repository run:

```bash
pip install -e ./framework -e ./generators/testgen -e ./generators/coverage
```

With the venv active, `make`, `make tests`, `make coverage`, `make spike-*`,
and the other documented targets work as usual.

#### 3. RISC-V Compiler (GCC or LLVM)

The ACT framework is compatible with GCC/Binutils or LLVM/Clang. Only the latest release of each is officially supported and tested in CI.
Currently, that is GCC 15/Binutils 2.44 or LLVM/Clang 22.

This guide uses GCC, but if you prefer LLVM you just need to set the path for the compiler appropriately when [creating your config file](#act-framework-configuration-file). See [config/sail/sail-rv64-max-clang/test_config.yaml](./config/sail/sail-rv64-max-clang/test_config.yaml) for an example.

> [!NOTE]
>
> The toolchain installation will take significant time (up to several hours depending on your system).

To install `riscv64-unknown-elf-gcc`:

```bash
# On Ubuntu/Debian: install dependencies
sudo apt-get install autoconf automake autotools-dev curl python3 python3-pip  \
  python3-tomli libmpc-dev libmpfr-dev libgmp-dev gawk build-essential bison   \
  flex texinfo gperf libtool patchutils bc zlib1g-dev libexpat-dev ninja-build \
  git cmake libglib2.0-dev libslirp-dev libncurses-dev

# On Fedora/CentOS/RHEL: install dependencies
sudo dnf install autoconf automake python3 libmpc-devel mpfr-devel gmp-devel \
  gawk  bison flex texinfo patchutils gcc gcc-c++ zlib-devel expat-devel     \
  libslirp-devel ncurses-devel

# On all distros: clone and build the toolchain:
git clone https://github.com/riscv/riscv-gnu-toolchain
cd riscv-gnu-toolchain
./configure --prefix=</path/to/install> --with-multilib-generator="rv32e-ilp32e--;rv32i-ilp32--;rv32im-ilp32--;rv32iac-ilp32--;rv32imac-ilp32--;rv32imafc-ilp32f--;rv32imafdc-ilp32d--;rv64i-lp64--;rv64ic-lp64--;rv64iac-lp64--;rv64imac-lp64--;rv64imafdc-lp64d--;rv64im-lp64--;"
sudo make  # sudo may be required depending on the selected `prefix`
```

> [!NOTE]
> If you don't have sudo access, you can install the tools locally in your home directory.
> Simply replace `</path/to/install>` with a local directory (e.g., `$HOME/riscv`) and run `make` without `sudo`.

**Important**: Add the toolchain to your `PATH` by adding this line to your `~/.bashrc`:

```bash
export PATH="/path/to/install/bin:$PATH"
```

Then verify the installation (from a new shell):

```bash
riscv64-unknown-elf-gcc --version
```

For more information or if you have issues installing the RISC-V toolchain, refer to the [riscv-gnu-toolchain README](https://github.com/riscv-collab/riscv-gnu-toolchain).

#### 4. RISC-V Sail Reference Model

The ACTs use the RISC-V Sail model to generate expected results. It is currently compatible with version 0.17.1 of the model.

To install the sail model:

```bash
curl --location https://github.com/riscv/sail-riscv/releases/download/0.17.1/sail-riscv-$(uname)-$(arch).tar.gz | sudo tar xvz --directory=/path/to/install --strip-components=1
```

> [!NOTE]
> Replace `/path/to/install` with your desired directory location.
> This is simpler if it matches the directory used for the `riscv-gnu-toolchain` so both tools share the same `bin` folder.

Add `/path/to/install/bin` to your `PATH` if you used a different directory than for the `riscv-gnu-toolchain`.

> [!NOTE]
> If you don't have sudo access, you can extract the Sail model into your home directory by specifying a local path: `curl --location <url> | tar xvz --directory=$HOME/riscv/ --strip-components=1`

Verify the installation:

```bash
sail_riscv_sim --version
```

For more details on the RISC-V Sail model and alternate installation methods, see the [sail-riscv README](https://github.com/riscv/sail-riscv).

### Get Source Code

Clone the `riscv-arch-test` repo:

```bash
git clone https://github.com/riscv/riscv-arch-test
```

On entering the top-level directory of the repository for the first
time, or on the first use of one of the build commands below, you may
see messages or a prompt from `mise` requiring enabling trust before
the `.mise.toml` configuration file can be used. This can be done by
selecting `Yes` in the prompt or with the following command in the
top-level directory of the repository:

```bash
mise trust .mise.toml
```

### Configuration

Several configuration files are needed to tell the ACT framework how to find your tools, what extensions and parameters are supported by your implementation, and how to perform implementation-specific functions.

Create a configuration directory for your DUT. If adding the configuration to the `riscv-arch-test` repo, it is recommended to place it under `config/cores/<vendor>/<dut-config-name>/`. For example: `config/cores/cvw/cvw-rv64gc/`. Configs can also be placed outside the repo. See [Generate Tests and Compile ELFs](#generate-tests-and-compile-elfs) for instructions on specifying the desired config file.

Your configuration directory should contain the following files:

1. `test_config.yaml` - ACT Framework configuration
2. `<dut-name>.yaml` - UDB configuration file, including a [`dut_environment`](#dut_environment-block) block
3. `rvmodel_macros.h` - DUT-specific macro implementations (the driver). Optional: without it, the build stops at the certified objects
4. `link.ld` - Linker script
5. `sail.json`, `rvtest_config.svh`, `rvtest_config.h` - Additional configs (will be auto-generated in the future)

See [config/cores/cvw/cvw-rv64gc](./config/cores/cvw/cvw-rv64gc) for a complete example configuration directory.

#### ACT Framework Configuration File

The ACT Framework configuration YAML file contains all of the top-level configuration options. It specifies the compiler and reference model along with the paths to your UDB config file, linker script, and header directory.

It should contain the following fields:

- `name`: Identifier for your DUT (used in output directories)
- `compiler_exe`: GCC or LLVM executable for compiling tests; absolute path or executable name on PATH
- `objdump_exe`: Optional; absolute path or executable name on PATH; if not provided, objdump will be skipped
- `ref_model_exe`: RISC-V Sail model executable (`sail_riscv_sim`); absolute path or executable name on PATH
- `udb_config`: Path to UDB YAML file; interpreted relative to framework config file
- `linker_script`: Path to linker script; interpreted relative to framework config file
- `dut_include_dir`: Directory containing `sail.json` and, if available, `rvmodel_macros.h`; interpreted relative to framework config file (use `.` for same directory as config file). `RVMODEL_DIR` can point the build at a different directory for `rvmodel_macros.h`.
- `harts`: Optional; number of harts available for testing; defaults to `1`
- `include_priv_tests`: Optional; defaults to `True`; if set to `False`, all tests that rely on privilege modes will be skipped

See [test_config.yaml](./config/cores/cvw/cvw-rv64gc/test_config.yaml) for an example framework config file.

#### UDB Config File

A [UDB](https://github.com/riscv/riscv-unified-db) configuration file is used to specify all of the implementation details for your DUT. This includes all of the supported extensions and the value of all relevant parameters.

See [cvw-rv64gc.yaml](./config/cores/cvw/cvw-rv64gc/cvw-rv64gc.yaml) for an example and [the riscv-unified-db repo](https://github.com/riscv/riscv-unified-db) for more details.

#### `dut_environment` Block

The device addresses and timings that tests use are set in a top-level `dut_environment` block of the UDB config file, not in `rvmodel_macros.h`. Test objects are assembled without `rvmodel_macros.h`, and the reference model needs the same values to compute matching results, so these values are part of the configuration. The framework turns the block into `dut_environment.h`.

```yaml
dut_environment:
  RVMODEL_ACCESS_FAULT_ADDRESS: 0x00000000
  RVMODEL_MSIP_ADDRESS: 0x02000000
  RVMODEL_MTIME_ADDRESS: 0x0200BFF8
  RVMODEL_MTIMECMP_ADDRESS: 0x02004000
  RVMODEL_INTERRUPT_LATENCY: 10
  RVMODEL_TIMER_INT_SOON_DELAY: 1000
  RVMODEL_HPM_COUNTER: 3
  RVMODEL_MHPMEVENT_VAL: 0x1
  STANDARD_SM_SUPPORTED: true
```

- `RVMODEL_INTERRUPT_LATENCY` and `RVMODEL_TIMER_INT_SOON_DELAY` are required.
- Omit `RVMODEL_ACCESS_FAULT_ADDRESS` if the DUT does not generate some/all access faults. `RVMODEL_ACCESS_FAULT_ADDRESS_{LOAD,STORE,FETCH,AMO,LRSC}` default to it; set one to use a different address for that type of access, or set only some to test only those types.
- `RVMODEL_MTIME_ADDRESS` is required if machine timer interrupts are implemented, or if Sstc is implemented without Zicntr. `RVMODEL_MTIMECMP_ADDRESS` is required if machine timer interrupts are implemented. Omit `RVMODEL_MSIP_ADDRESS` if MSIP is not memory-mapped (required only for Sm version 1.13 and above).
- `RVMODEL_HPM_COUNTER` (3 to 31) and `RVMODEL_MHPMEVENT_VAL` are required with Sscofpmf: the counter the tests use, and the `mhpmevent` selector that makes `RVMODEL_MHPMEVENT_CODE` count.
- `STANDARD_SM_SUPPORTED: true` declares a standard M-mode: the framework installs its trap handlers and boots through M-mode. Leave it out for a DUT without standard M-mode, such as an RVI20 core.
- `INVISIBLE_TRAP_HANDLER: true` declares that `rvmodel_macros.h` defines `RVMODEL_INVISIBLE_TRAP_HANDLER`.
- `SEXT_INT_EXTERNAL: true` declares that `rvmodel_macros.h` defines `RVMODEL_SET_SEXT_INT` and `RVMODEL_CLR_SEXT_INT`: the DUT raises supervisor external interrupts through an interrupt controller. Leave it out if they are raised only through `mip.SEIP`. The reference model raises them the same way, because the two differ in what a `csrrs` or `csrrc` of `mip` writes back.

The meaning of each value is described in the [CTP](https://riscv.github.io/riscv-arch-test/ctp.html#rvmodel-macros). A value that is also defined in `rvmodel_macros.h` must agree with the block, or the driver does not assemble.

#### `rvmodel_macros.h` DUT-Specific Macro Implementation

The ACT Framework uses a selection of assembly macros to run DUT-specific code to boot the DUT, print to a console, terminate the test, and trigger interrupts. These macros are defined and explained in detail in the [CTP](https://riscv.github.io/riscv-arch-test/ctp.html#rvmodel-macros).

Only the driver library is built from `rvmodel_macros.h`: the framework assembles [tests/env/rvmodel_driver.S](./tests/env/rvmodel_driver.S) against it once per config, and the test objects call the driver's routines (`rvmodel_halt_pass`, `rvtest_set_msw_int_m`, and so on; see [tests/env/rvtest_driver.h](./tests/env/rvtest_driver.h)). The reference model's driver is built the same way from [tests/env/sail_macros.h](./tests/env/sail_macros.h).

**Required Macros**:

- `RVMODEL_HALT_PASS`
- `RVMODEL_HALT_FAIL`

**Printing Macros**: Can be left blank if no console is available

- `RVMODEL_IO_INIT(_R1, _R2, _R3)` (can be omitted if not needed)
- `RVMODEL_IO_WRITE_STR(_R1, _R2, _R3, _STR_PTR)`

**DUT-Specific Functions**: Can be left blank if not needed

- `RVMODEL_DATA_SECTION`
- `RVMODEL_BOOT` (can be omitted if not needed)
- `RVMODEL_INVISIBLE_TRAP_HANDLER(_PC_REG, _INSTRUCTION_REG, _ACTION_REG, _DEST_REG, _VALUE_REG)` (can be omitted if the DUT does not trap and emulate instructions; when defined, set `INVISIBLE_TRAP_HANDLER: true` in the `dut_environment` block)

**Interrupt Macros**: Defined if a platform-specific interrupt controller is used to set or clear. MSW and SSW preferably use `msip` and `mip.ssip` rather than a platform-specific controller, but are available to be defined for designs that only support a controller. \_M flavors run in machine mode and do not use T-SBI. Others may be invoked from any mode and may need T-SBI if they access memory-mapped I/O that requires machine permissions. If the \_M flavor is identical to the regular flavor, it does not need to be defined.

- `RVMODEL_SET_MEXT_INT(_R1, _R2)`
- `RVMODEL_SET_MEXT_INT_M(_R1, _R2)`
- `RVMODEL_CLR_MEXT_INT(_R1, _R2)`
- `RVMODEL_CLR_MEXT_INT_M(_R1, _R2)`
- `RVMODEL_SET_MSW_INT(_R1, _R2)`
- `RVMODEL_SET_MSW_INT_M(_R1, _R2)`
- `RVMODEL_CLR_MSW_INT(_R1, _R2)`
- `RVMODEL_CLR_MSW_INT_M(_R1, _R2)`
- `RVMODEL_SET_SEXT_INT(_R1, _R2)` (when defined, set `SEXT_INT_EXTERNAL: true` in the `dut_environment` block)
- `RVMODEL_SET_SEXT_INT_M(_R1, _R2)`
- `RVMODEL_CLR_SEXT_INT(_R1, _R2)`
- `RVMODEL_CLR_SEXT_INT_M(_R1, _R2)`
- `RVMODEL_SET_SSW_INT(_R1, _R2)`
- `RVMODEL_SET_SSW_INT_M(_R1, _R2)`
- `RVMODEL_CLR_SSW_INT(_R1, _R2)`
- `RVMODEL_CLR_SSW_INT_M(_R1, _R2)`
- `RVMODEL_SET_GUEST_EXT_INT(_GEI, _R1, _R2)` (sets `hgeip` bit \_GEI, a register; required when H is supported with GEILEN > 0)
- `RVMODEL_SET_GUEST_EXT_INT_M(_GEI, _R1, _R2)`
- `RVMODEL_CLR_GUEST_EXT_INT(_GEI, _R1, _R2)` (clears `hgeip` bit \_GEI; required with `RVMODEL_SET_GUEST_EXT_INT`)
- `RVMODEL_CLR_GUEST_EXT_INT_M(_GEI, _R1, _R2)`

`RVMODEL_FENCEI` and `RVMODEL_BOOT_TO_MMODE`/`SMODE`/`UMODE` are not supported: they would expand inside the test object, which the reference model also runs. Put DUT-specific boot code in `RVMODEL_BOOT`, and leave `STANDARD_SM_SUPPORTED` out of the `dut_environment` block if the DUT has no standard M-mode.

**Sscofpmf Macro**: Required if Sscofpmf is supported. The counter and its event selector (`RVMODEL_HPM_COUNTER`, `RVMODEL_MHPMEVENT_VAL`) are values in the `dut_environment` block.

- `RVMODEL_MHPMEVENT_CODE(_R1, _R2)` (makes the selected counter count in the current privilege mode; \_R1 holds a scratch address the code may load from)

Complete examples are available for an example DUT ([config/cores/cvw/cvw-rv64gc/rvmodel_macros.h](./config/cores/cvw/cvw-rv64gc/rvmodel_macros.h)) and for the RISC-V Sail reference model ([config/sail/sail-RVA23S64/rvmodel_macros.h](./config/sail/sail-RVA23S64/rvmodel_macros.h)).

#### Linker Script

A linker script is needed to place the code and data regions in the appropriate place for the DUT's memory map. This can be customized as needed, but it must adhere to the following requirements:

- The `ENTRY` point must be `rvtest_entry_point`.
  - DUT-specific boot code can be run using the `RVMODEL_BOOT` macro, which `rvtest_entry_point` will jump to before anything else.
- There must be a `.text.init` output section that starts at `TEST_BASE`, contains the `.text.init` input section (i.e. `.text.init TEST_BASE : { *(.text.init) }`).
- There must be a `.text.rvtest` output section that contains the `.text.rvtest` input sections (i.e. `.text.rvtest . : { *(.text.rvtest) *(.text.rvtest.*) } > ram`). This must follow the `.text.init` section.
- The linker script should define a `MEMORY` region for the RAM used by the test ELF and place all standard ACT sections in that region.
  - When assigning sections to a `MEMORY` region with `> ram`, sections that rely on a previous location-counter assignment, alignment, or gap must explicitly use the current location counter as their address (for example, `.data . : { ... } > ram`).
- There must be `.rodata`, `.data`, and `.bss` output sections. The `.bss` section must define `__bss_start` and `__bss_end` for C test startup.
- The linker script must define `__stack_bottom` and `__stack_top`, using `__stack_size * __num_harts` bytes of stack space.
- There must be a `.text.rvmodel` output section for the driver and other DUT-specific (RVMODEL) code, with catch-all wildcards for any remaining text sections (i.e. `.text.rvmodel . : { *(.text.rvmodel) *(.text.rvmodel.*) *(.text) *(.text.*) } > ram`). This **must** follow the data and stack sections so that the driver, which differs in size between the DUT and the reference model, does not affect the addresses of test data symbols (such as `scratch` and `begin_signature`). This ensures the DUT ELF and the reference-model ELF agree on data addresses.
- On DUTs that support virtual memory, the test image must lie in a range the virtual memory tests leave mapped. 0x8000_0000 works for both RV32 and RV64. The safe ranges are:
  - RV32: 0x0140_0000–0x03FF_FFFF, 0x0440_0000–0x2FFF_FFFF, 0x3040_0000–0x8FFF_FFFF and 0x90C0_0000–0xFFBF_FFFF.
  - RV64: 0x4000_0000–0xBFFF_FFFF and 0x2_0000_0000–0x3F_FFFF_FFFF. The image must fit in the Sv39 address space, even on Sv48 or Sv57 harts.
  - The image must also fit inside one aligned 4 MiB (RV32) or 1 GiB (RV64) superpage. For the reasons, see the Linker Script section of the [CTP](./docs/ctp/src/abstraction.adoc#linker-script).

For an example linker script that should work for most basic implementations, see [config/cores/cvw/cvw-rv64gc/link.ld](./config/cores/cvw/cvw-rv64gc/link.ld). Most users should only need to modify the variables at the top of the sample linker script, before the `/* Most users should not need to modify anything below this line. */` comment:

- `RAM_ORIGIN`: starting address of the RAM region used by the ACT ELF.
- `RAM_LENGTH`: size of that RAM region.
- `TEST_BASE`: starting address of the ELF, usually the DUT reset vector. For most DUTs this is `RAM_ORIGIN`.
- `NUM_HARTS`: number of harts the test should initialize stacks for.

`STACK_SIZE` is defined below that comment and defaults to `0x20000` bytes per hart. Users with special needs can customize the lower section layout, change `STACK_SIZE`, or start at their own boot code (leaving the `RVMODEL_BOOT` macro blank) and then jump to `rvtest_entry_point`.

> [!NOTE]
>
> If you modify `RAM_ORIGIN` or `RAM_LENGTH`, you also need to modify the RISC-V Sail model memory map under the `memory.regions` key in `sail.json`.

For a detailed description of the test memory layout (section ordering, contents of each section, etc.), see [docs/memory_map.md](./docs/memory_map.md).

#### Other Config Files <!-- TODO: Remove this section when these files are autogenerated -->

The framework currently relies on three other config files. All three of these files will eventually be generated from the UDB config file, but that is still a work in progress, so they need to be handwritten for now. See [config/cores/cvw/cvw-rv64gc](./config/cores/cvw/cvw-rv64gc) for examples of these files.

- `sail.json` RISC-V Sail model configuration
- `rvtest_config.svh` and `rvtest_config.h` SystemVerilog and C header files that define the supported extensions and parameter values.

### Generating Self-Checking ELFs

Once all [dependencies](#prerequisites) are installed and the [configuration files](#configuration) for your DUT have been created, you can generate the self-checking test ELFs.

#### Generate Tests and Compile ELFs

Run the following command to generate test assembly files, compile them, and create self-checking ELFs:

```bash
CONFIG_FILES=<your_config_directory>/test_config.yaml make
```

This will create all of the certified objects that apply to your DUT (based on the provided UDB configuration) in `$WORKDIR/<config_name>/objects`, and the ELFs in `$WORKDIR/<config_name>/elfs`. These ELFs have the expected results compiled into them and are linked with the driver built from your macros, using your linker script.

If the config has no `rvmodel_macros.h`, the build stops after the certified objects and builds no ELFs. Supply the macros later with `RVMODEL_DIR=<dir with rvmodel_macros.h>`: the objects and expected results are reused, and only the driver and the links are built.

To build only the certified objects, for example for a DUT whose owner keeps `rvmodel_macros.h` private, use the `objects` target. It stops at `$WORKDIR/<config_name>/objects` even when the config has `rvmodel_macros.h`, and takes the same variables as `make`:

```bash
CONFIG_FILES=<your_config_directory>/test_config.yaml make objects
```

[`make kit`](#certification-kits) packages the same objects for the DUT owner.

The following variables can be set on the command line to customize the build (e.g., `DEBUG=True CONFIG_FILES=path/to/test_config.yaml make`):

| Variable                         | Default                                         | Description                                                                                                                                                                                                                                       |
| -------------------------------- | ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `CONFIG_FILES`                   | _(required)_                                    | Space-separated list of `test_config.yaml` paths to build ELFs for. `make coverage` defaults to the Sail rv32/rv64 max configs when unset.                                                                                                        |
| `RVMODEL_DIR`                    | _(empty — each config's `dut_include_dir`)_     | Directory containing the DUT's `rvmodel_macros.h`. Without one, the build stops at the certified objects.                                                                                                                                         |
| `KIT_DIR`                        | `$WORKDIR/kits`                                 | Output directory for `make kit`.                                                                                                                                                                                                                  |
| `WORKDIR`                        | `work`                                          | Directory where all build artifacts and ELFs are created.                                                                                                                                                                                         |
| `EXTENSIONS`                     | _(empty — all extensions)_                      | Comma-separated list of extensions (`Zicfiss`) or test groups (`Sm_mcsr_walk`, `I-add`) to select. When empty, selects all applicable tests.                                                                                                      |
| `EXCLUDE_EXTENSIONS`             | _(empty)_                                       | Comma-separated list of extensions or test groups to exclude, in the same format as `EXTENSIONS`. Applied as a negative filter after `EXTENSIONS`.                                                                                                |
| `CERTIFICATE`                    | _(empty)_                                       | Certificate name. Only include tests that apply to the specified certificate. Skips M-mode tests and tests for implemented extensions that are not part of the profile.                                                                           |
| `ENABLE_EXPERIMENTAL_EXTENSIONS` | _(empty)_                                       | Set to `True` to compile tests for unratified extensions. These tests are excluded by default.                                                                                                                                                    |
| `DEBUG`                          | _(empty)_                                       | Set to `True` to enable debug output (ELF objdumps, trace files, and trap report). Significantly slows down ELF generation.                                                                                                                       |
| `VERBOSE`                        | _(empty)_                                       | Set to `True` to enable verbose output (prints all commands). Also implies debug mode and serializes all commands (JOBS=1).                                                                                                                       |
| `CLEAN_INTERMEDIATES`            | _(empty)_                                       | Set to `True` to delete each config's intermediate `build/` directory (`.sig.elf`/`.sig`/`.results`/logs) after a successful build, keeping only the objects and ELFs. Saves disk space (useful for CI caching). Mutually exclusive with `DEBUG`. |
| `JOBS`                           | Auto-detected from `make -j` flag, or CPU count | Number of parallel build jobs for test compilation. Set to `1` for debugging test hangs.                                                                                                                                                          |

By default, both `CONFIG_FILES` and `WORKDIR` are relative to the `riscv-arch-test` directory. Use an absolute path if you need to specify a directory that is out-of-tree.

> [!NOTE]
>
> A test group entry matches every test whose file name starts with the entry followed by `_` or `-`. An entry that ends in `-` matches only that group: `S_scsr-` matches `S_scsr-00.S` but not `S_scsr_addr-00.S`.

For each config, the ACT framework first assembles `tests/env/rvmodel_driver.S` into the reference model's driver (from `sail_macros.h`) and, when `rvmodel_macros.h` is available, into the DUT's driver, in `$WORKDIR/<config_name>/driver`. For each test it then:

1. assembles a signature-generating object (`.sig.o`) and links it with the reference driver into a `.sig.elf`, in `$WORKDIR/<config_name>/build`;
2. simulates the `.sig.elf` on the RISC-V Sail reference model and saves the signature into a `.sig` file;
3. reassembles the test with the expected results included into the certified object in `$WORKDIR/<config_name>/objects`;
4. links the certified object with the DUT's driver into the self-checking ELF in `$WORKDIR/<config_name>/elfs`.

The build directory contents are only of interest when troubleshooting during test development. See [Debug Flag](#debug-flag) for details.

> [!NOTE]
>
> To generate the assembly tests and coverpoints without compiling or running them, run `make tests`. This only requires `make` and `mise` to be installed.

### Certification Kits

A certification kit lets a DUT owner run the tests without sharing `rvmodel_macros.h`. The certification authority builds the kit from the DUT's configuration alone:

```bash
CONFIG_FILES=<config_directory>/test_config.yaml make kit
```

This writes `$KIT_DIR/<config_directory_name>/`, containing the certified objects (also bundled per suite under `lib/`), the driver source `rvmodel_driver.S` and the env headers it needs, the config's linker script as `link.ld`, a `manifest.json` with a SHA-256 for every object, expected signature and build file, a `checksums.sha256` that covers every file, and `build_kit.sh`, which needs only bash, `sha256sum` and the compiler. Every object in a kit carries the kit's id. `act-package` prints the manifest's own SHA-256; record it.

The DUT owner then assembles the driver against their macros and links every object with it:

```bash
./build_kit.sh <dir with rvmodel_macros.h> [output dir]
```

Each test prints the digest of the expected results it checked against and the kit id. When the logs come back, the authority checks them against the manifest:

```bash
uv run act-verify-logs <kit>/manifest.json <returned logs dir> --kit-dir <kit>
```

This reports any test that failed, did not run, printed no signature digest, or ran against different expected results, and any log that does not carry this kit's id. A log may hold one test or the output of several, in the order they ran. Use the manifest you kept, or pass `--manifest-sha256 <digest>` with the digest recorded when the kit was built.
With `--kit-dir` it first re-hashes the build files, the archives and every object against the digests in the manifest.

These checks are bookkeeping. The kit id and the signature digests can be read from the kit, so a matching log shows which kit and which expected results it refers to, not that the run was genuine. Each check names what it compares with what (the log, the manifest field, the file) and prints sample rows with both values; `--details` lists every test.

### Running Certification Tests

All ELFs produced in the `$WORKDIR/<config_name>/elfs` directory must be run on your DUT for certification. Depending on your DUT, you may need to convert these ELFs into a format that your testbench accepts (hex files are common). It is recommended to use a script or Makefile to run all ELFs in the directory on your DUT. Some examples for this are coming soon.

When bringing up a new DUT environment, build and run the `Hello` suite first (`EXTENSIONS=Hello`). Its nine tests each check one layer of what the environment provides, in dependency order: boot and I/O, the signature mechanism, trap entry and return, privilege transitions, the machine and supervisor software and external interrupt macros, the timer, the access-fault address, the Sscofpmf event code, and the guest external interrupt macros. The first one that fails names the layer to fix.

Then run the `ConfigCheck` suite (`EXTENSIONS=ConfigCheck`) to check that the DUT matches its UDB config. Each testcase reads one value the config describes from the hart and compares it with the value the config implies. Its files cover misa; the mtvec and stvec modes and alignments; the delegatable medeleg and mideleg bits; what mtval reports for illegal instructions, breakpoints, misaligned accesses and access faults; the usable PMP entries and PMP granularity; the satp modes and ASID width; misaligned load/store support; the counter-enable and counter-inhibit bits; one instruction, CSR or `menvcfg` field per listed extension (on the DUT only for extensions the reference model lacks); VLEN, ELEN and the vector extensions; the cache block size; GEILEN, VMID width and the hgatp modes; the number of triggers; the pointer-masking lengths; and the Ssqosid ID widths. A mismatch prints the testcase, named after the UDB parameter or extension, with both values:

```
RVCP-CONFIG: mismatch "test: 19; cg: ConfigCheck_cg; cp: cp_pmp; bin: PMP_GRANULARITY"
RVCP-CONFIG:   config   0x0000000000001000
RVCP-CONFIG:   observed 0x0000000000000004
```

The test carries on after a mismatch, so one run lists every disagreement. The expected values come from the UDB config rather than the reference model, so the reference run checks `sail.json` against the same config and the build stops if they disagree.

Each test will print one of the following to the console:

- **PASSED**: `RVCP-SUMMARY: TEST PASSED - Test File "<test_name.S>"`
- **FAILED**: `RVCP-SUMMARY: TEST FAILED - Test File "<test_name.S>"`

### Troubleshooting

For any test that fails, additional debug information will be printed including:

- The failing PC (program counter)
- The failing instruction
- Which register mismatched
- Expected value
- Actual value

Debugging a failing test typically involves examining the object dump (.elf.objdump) file to understand the failing test. Rebuild with `DEBUG=True` to generate it. Search for the failing PC and review the test. If the actual value appears to be wrong, it is likely a bug in the DUT. If the expected value appears to be wrong, it is likely due to a configuration mismatch (see below). If it is not a configuration mismatch, then it may be a bug in the ACTs themselves, such as testing a feature whose behavior should be UNSPECIFIED and thus legitimately different between the DUT and reference model. If you believe there is a bug in the ACTs themselves, please [open an issue](https://github.com/riscv/riscv-arch-test/issues/new).

A common source of errors is configuration mismatches, so ensure that:

- Your UDB config file accurately reflects your DUT's capabilities, and its `dut_environment` block matches your DUT's device addresses
- The RISC-V Sail config file matches your UDB configuration and DUT
- Your `rvmodel_macros.h` macros correctly implement the required functionality
- Your linker script places code/data at the correct memory addresses

AI is particularly helpful for troubleshooting configuration mismatches, but of course review that the configs it produces match your design intent.

Once the configuration files accurately reflect your design, remaining mismatches may come from:

- DUT errors, in which your DUT does not conform to the specification. Fix it, or disable support for the extension in your config file.
- ACT errors, such as producing uncompilable tests for a certain configuration, or testing a feature whose behavior should be UNSPECIFIED. [Open an ACT issue](https://github.com/riscv/riscv-arch-test/issues/new).
- Parameter errors, in which the specification permits one of several behaviors. Your design has one behavior and the reference model expects a different behavior, and the configuration file lacks a parameter to choose the behavior. [Open a request for a new UDB parameter](https://github.com/riscv/riscv-unified-db/issues).
- Reference errors, in which the expected behavior is well-defined by the spec but is not produced by Sail. [Open a Sail issue](https://github.com/riscv/sail-riscv/issues/new).
- Specification ambiguities, in which it is unclear whether the DUT behavior is legal or not. [Open an ISA Manual clarification issue](https://github.com/riscv/riscv-isa-manual/issues).

Each of these repositories is maintained by volunteers. If you are seeking commercial support, many companies offer paid design verification services.

#### Debug Flag

If the standard debug information is insufficient, use the `DEBUG=True` flag to generate additional artifacts alongside each test that aid in debugging:

- **Object dumps** (`.elf.objdump` in `$WORKDIR/<config_name>/elfs` and `.sig.elf.objdump` in `$WORKDIR/<config_name>/build`) — Disassembly, symbol table, and section contents of the final and signature-generation ELFs.
- **Sail trace files** (`.sig.log`) — Instruction-by-instruction trace from the Sail reference model. Useful for understanding the expected execution flow.
- **Trap report** (`.sig.trap_report`) — Human-readable summary of every trap recorded in the trap signature region. Shows cause, mode, xepc, xtval, and status bits for each trap.

The trace files and trap reports are generated in the `$WORKDIR/<config_name>/build` directory alongside the `.sig` and `.sig.elf` files. Note that `DEBUG=True` significantly slows down ELF generation. It is recommended to only enable `DEBUG` for an individual extension that is failing (use the `EXTENSIONS` variable).

## Contributing

Contributors are always welcome. There are several ways to contribute:

- [Open issues](https://github.com/riscv/riscv-arch-test/issues/new) with bug reports or feature requests.
- [Submit PRs](https://github.com/riscv/riscv-arch-test/pulls) that fix open issues, add tests for new extensions, or add a new feature. Before opening a PR, make sure to review the guidelines and helpful tips in [`CONTRIBUTING.md`](./CONTRIBUTING.md)
- Join the [ACT SIG mailing list](https://lists.riscv.org/g/sig-arch-test). The mailing list and meetings are only open to RISC-V members.

## Licensing

In general:

- code is licensed under one of the following:
  - the BSD 3-clause license (SPDX license identifier `BSD-3-Clause`);
  - the Apache License (SPDX license identifier `Apache-2.0`); while
- documentation is licensed under the Creative Commons Attribution 4.0 International license (SPDX license identifier `CC-BY-4.0`).

The files [`COPYING.BSD`](./COPYING.BSD), [`COPYING.APACHE`](./COPYING.APACHE) and [`COPYING.CC`](./COPYING.CC) in the top level directory contain the complete text of these licenses.
