##################################
# build_plan.py
#
# Jordan Carlin jcarlin@hmc.edu 11 March 2026
# SPDX-License-Identifier: Apache-2.0
#
# Construct a list[BuildTask] DAG that mirrors the compilation pipeline
# previously expressed as generated Makefiles.
##################################

import importlib.resources
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

import pyjson5
import rich

from act.build_types import COVERAGE_STEP_TIMEOUT_SECONDS, BuildTask, PythonAction, SubprocessAction
from act.config import Config, CoverageSimulator, RefModelType
from act.coverreport import generate_report, merge_summaries
from act.parse_test_constraints import TestMetadata
from act.sail_to_rvvi import sailLog2Trace
from act.sig_modify import process_signature_file
from act.toolchain import Toolchain
from act.trap_report import generate_trap_report

# Flags used when generating .elf.objdump files.
# -x: print all headers (file, section, program segment, relocation)
# -d: disassemble executable sections
# -S: intermix original source lines with each disassembled instruction (requires DWARF debug info)
# -M no-aliases,numeric: suppress pseudo-instructions; use numeric register names (x0–x31, f0–f31)
# -t: print the full symbol table
# -s: print a full hex+ASCII dump of every section
_OBJDUMP_FLAGS = ["-x", "-d", "-S", "-M", "no-aliases,numeric", "-t", "-s"]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Directory under tests/env/ holding the shared C runtime that directory-level
# test units boot from and link against.
C_RUNTIME_DIR = "c_common"


def load_runtime_sources(env_dir: Path, groups: Sequence[str]) -> tuple[Path, ...]:
    """Resolve RUNTIME group names to the sources listed in their manifests.

    Each group names a ``RUNTIME_SOURCES.<group>.txt`` file under
    ``tests/env/<C_RUNTIME_DIR>/`` listing sources relative to that directory.
    Blank lines and ``#`` comments are ignored.
    """
    runtime_dir = env_dir / C_RUNTIME_DIR
    sources: list[Path] = []
    for group in groups:
        manifest = runtime_dir / f"RUNTIME_SOURCES.{group}.txt"
        if not manifest.is_file():
            raise FileNotFoundError(f"Unknown RUNTIME group '{group}': {manifest} not found")
        for line in manifest.read_text().splitlines():
            name = line.split("#", 1)[0].strip()
            if name:
                sources.append((runtime_dir / name).absolute())
    return tuple(sources)


def _sail_platform_base(data: dict[object, object], name: str, path: Path) -> int:
    platform = data.get("platform")
    if not isinstance(platform, dict):
        raise TypeError(f"Sail config {path} is missing the `platform` object.")

    device = platform.get(name)
    if not isinstance(device, dict):
        raise TypeError(f"Sail config {path} is missing the `platform.{name}` object.")

    if device.get("supported") is not True:
        raise ValueError(
            f"Sail config {path} must set `platform.{name}.supported` to true. "
            "ACT signature generation requires this Sail device even when the DUT uses a different "
            "interrupt mechanism or does not provide the same device. Enable the device in the sail "
            "config and place it in an IO memory region. Select an address that does not map to DUT "
            "memory, or it may overlap the DUT's own IO memory."
        )

    base = device.get("base")
    if not isinstance(base, int):
        raise TypeError(f"Sail config {path} must set `platform.{name}.base` to an integer.")
    return base


def _sail_platform_defines(sail_config_path: Path) -> tuple[str, ...]:
    """Build compiler defines for Sail platform devices used by sail_macros.h."""
    if not sail_config_path.exists():
        raise FileNotFoundError(f"Sail config file not found: {sail_config_path}")

    config_data = pyjson5.loads(sail_config_path.read_text())
    if not isinstance(config_data, dict):
        raise TypeError(f"Sail config {sail_config_path} must contain a JSON object.")

    clint_base = _sail_platform_base(config_data, "clint", sail_config_path)
    sig_base = _sail_platform_base(config_data, "simple_interrupt_generator", sail_config_path)
    hartid = config_data["platform"]["hartid"]
    return (
        f"-DSAIL_CLINT_BASE_ADDRESS=0x{clint_base:x}",
        f"-DSAIL_SIMPLE_INTERRUPT_GENERATOR_BASE_ADDRESS=0x{sig_base:x}",
        f"-DSAIL_HARTID={hartid}",
    )


def _ref_model_sig_cmd(
    config: Config,
    sig_elf: Path,
    sig_file: Path,
    sig_trace_file: Path,
    xlen: int,
    debug: bool,
    enable_experimental_extensions: bool,
) -> list[str]:
    """Build the command for invoking the reference model to produce a signature file."""
    if config.ref_model_type == RefModelType.SAIL:
        sail_config_path = config.dut_include_dir / "sail.json"
        cmd = [str(config.ref_model_exe)]
        if enable_experimental_extensions:
            cmd.append("--enable-experimental-extensions")
        if debug:
            cmd.append("--trace")
            cmd.extend(["--trace-output", str(sig_trace_file)])
        cmd.extend(["--config", str(sail_config_path)])
        cmd.extend(config.ref_model_type.signature_flags(sig_file, xlen // 8))
        cmd.append(str(sig_elf))
        return cmd
    raise ValueError(f"Unsupported reference model type: {config.ref_model_type}")


# ---------------------------------------------------------------------------
# Per-test task generators
# ---------------------------------------------------------------------------


def gen_compile_tasks(
    test_name: Path,
    test_metadata: TestMetadata,
    base_dir: Path,
    env_dir: Path,
    xlen: int,
    config: Config,
    toolchain: Toolchain,
    signature_compile_flags: tuple[str, ...] = (),
    compile_inputs: tuple[Path, ...] = (),
    c_runtime_sources: tuple[Path, ...] = (),
    c_common_files: tuple[Path, ...] = (),
    ref_model_inputs: tuple[Path, ...] = (),
    debug: bool = False,
    enable_experimental_extensions: bool = False,
    coverage: bool = False,
) -> list[BuildTask]:
    """Generate BuildTasks for the compilation pipeline of a single test.

    Signature tests build through the reference-model signature pipeline:
        add.S -> add.sig.elf -> add.sig (ref model) -> add.results (sig_modify) -> add.elf
    Tests with NEEDS_SIGNATURE: false compile directly to the final ELF.
    With coverage, the self-checking test is built with Sail macros as coverage/add.elf instead of add.elf.

    Args:
        test_name: Name of the test.
        test_metadata: Metadata for the test.
        base_dir: Base directory for the build.
        env_dir: Directory that contains shared test-environment headers.
        xlen: XLEN (32 or 64).
        config: Configuration object.
        toolchain: Toolchain used to resolve compiler ISA flags for this test.
        compile_inputs: Shared inputs for compilation.
        c_runtime_sources: Runtime sources compiled into C tests.
        c_common_files: Shared runtime files tracked as inputs for directory-level test units.
        ref_model_inputs: Shared inputs for the reference model (e.g. sail.json for Sail).
        debug: Whether to generate debug output (objdumps, trace files, and trap reports).
        enable_experimental_extensions: Whether to enable experimental extensions.
        coverage: Whether to build the coverage ELF that Sail runs for coverage traces instead of the final ELF.
    """
    tasks: list[BuildTask] = []

    # Paths
    build_dir = base_dir / "build"
    elf_dir = base_dir / "elfs"
    coverage_dir = base_dir / "coverage"
    sig_elf = build_dir / test_name.with_suffix(".sig.elf")
    sig_file = build_dir / test_name.with_suffix(".sig")
    result_file = build_dir / test_name.with_suffix(".results")
    sig_trace_file = build_dir / test_name.with_suffix(".sig.trace")
    sig_log_file = build_dir / test_name.with_suffix(".sig.log")
    final_elf = elf_dir / test_name.with_suffix(".elf")
    coverage_elf = coverage_dir / test_name.with_suffix(".elf")

    # Directory-level test units bring their own runtime, headers, and linker
    # script; single-file tests use the shared ACT4 environment.
    is_suite = test_metadata.is_suite
    suite_include_flags: list[str] = []
    suite_flags: list[str] = []
    suite_inputs: tuple[Path, ...] = ()
    suite_sources: tuple[Path, ...] = ()
    runtime_sources: tuple[Path, ...] = ()

    linker_script = config.linker_script.absolute()

    if is_suite:
        suite_dir = test_metadata.suite_dir.absolute()
        runtime_dir = (env_dir / C_RUNTIME_DIR).absolute()

        suite_sources = tuple((suite_dir / name).absolute() for name in test_metadata.sources)
        runtime_sources = load_runtime_sources(env_dir, test_metadata.runtime)

        if test_metadata.linker_script is not None:
            linker_script = (suite_dir / test_metadata.linker_script).absolute()

        # Ahead of the shared env include path so the runtime's own headers win
        # over any same-named ACT4 test-environment header.
        suite_include_flags = [f"-I{runtime_dir}", f"-I{suite_dir}"]
        suite_flags = [
            "-include",
            str(runtime_dir / "act4_config.h"),
            "-mno-relax",
            "-fno-common",
            "-fno-omit-frame-pointer",
            "-fno-stack-protector",
            "-nostartfiles",
            "-nodefaultlibs",
            "-Wl,-z,max-page-size=4096",
            f"-Wl,--defsym=__riscv_xlen={xlen}",
            # Lets a per-suite linker script INCLUDE the config's linker script by name.
            f"-L{config.linker_script.parent.absolute()}",
        ]
        for flag in test_metadata.extra_cflags:
            suite_flags.append(flag.replace("{c_common}", str(runtime_dir)).replace("{suite_dir}", str(suite_dir)))

        suite_inputs = (
            *suite_sources,
            *runtime_sources,
            *c_common_files,
            *tuple(sorted(p.absolute() for p in test_metadata.suite_dir.rglob("*") if p.is_file())),
        )

    compile_prefix = [
        *toolchain.compile_prefix(xlen),
        f"-I{config.dut_include_dir.absolute()}",
        *suite_include_flags,
        f"-T{linker_script}",
        "-O0",
        "-g",
        "-mcmodel=medany",
        "-nostdlib",
        f"-I{env_dir}",
        f"-I{base_dir.absolute() / 'env'}",
        *suite_flags,
    ]
    if enable_experimental_extensions:
        compile_prefix.append("-DENABLE_EXPERIMENTAL_EXTENSIONS")

    # Metadata
    march_flags = toolchain.march_flags(
        xlen,
        test_metadata.march,
        assembly=not test_metadata.is_c_test,
        e_ext=test_metadata.e_ext,
    )
    test_flen = test_metadata.flen
    test_path = test_metadata.test_path
    mabi = f"{'i' if xlen == 32 else ''}lp{xlen}{'e' if test_metadata.e_ext else ''}"
    c_compile_flags = (
        ["-ffreestanding", "-fno-builtin", "-msmall-data-limit=0", "-std=gnu99"] if test_metadata.is_c_test else []
    )
    # Assembly tests set up their own sp; only C tests need the linker script's stack.
    # 128 bytes rather than 0 leaves room for RVMODEL macros that use the stack.
    stack_flags = [] if test_metadata.is_c_test else ["-Wl,--defsym=__stack_size=128"]

    # Compilation sources and inputs
    if is_suite:
        test_sources = [str(source) for source in (*suite_sources, *runtime_sources)]
        test_inputs = (*suite_inputs, *compile_inputs)
    else:
        test_sources = [str(test_path)]
        if test_metadata.is_c_test:
            test_sources = [str(source) for source in c_runtime_sources] + test_sources
        test_inputs = (test_path, *compile_inputs)

    if test_metadata.needs_signature:
        # 1. sig.elf – compile with -DSIGNATURE
        sig_elf_cmd = [
            *compile_prefix,
            *c_compile_flags,
            *stack_flags,
            "-o",
            str(sig_elf),
            *march_flags,
            f"-mabi={mabi}",
            "-DSIGNATURE",
            *signature_compile_flags,
            f"-DTEST_FLEN={test_flen}",
            f'-DTEST_FILE="{test_name.name}"',
            *test_sources,
        ]
        tasks.append(
            BuildTask(
                outputs=(sig_elf,),
                extra_inputs=test_inputs,
                action=SubprocessAction(cmd=sig_elf_cmd),
                intermediate=True,
            )
        )

        # 1a. sig.elf.objdump (optional, debug only)
        if debug and config.objdump_exe is not None:
            objdump_file = Path(f"{sig_elf}.objdump")
            tasks.append(
                BuildTask(
                    outputs=(objdump_file,),
                    deps=(sig_elf,),
                    action=SubprocessAction(
                        cmd=[str(config.objdump_exe), *_OBJDUMP_FLAGS, str(sig_elf)],
                        stdout_file=objdump_file,
                    ),
                )
            )

        # 2. sig – run reference model
        ref_model_cmd = _ref_model_sig_cmd(
            config, sig_elf, sig_file, sig_trace_file, xlen, debug, enable_experimental_extensions
        )
        ref_model_outputs = (sig_file, sig_trace_file) if debug else (sig_file,)
        tasks.append(
            BuildTask(
                outputs=ref_model_outputs,
                deps=(sig_elf,),
                extra_inputs=ref_model_inputs,
                action=SubprocessAction(cmd=ref_model_cmd, stdout_file=sig_log_file),
                intermediate=True,
            )
        )

        # 2a. trap report (optional, debug only)
        if debug:
            trap_report_file = Path(f"{sig_file}.trap_report")
            # Derive nm executable from objdump executable (e.g. riscv64-unknown-elf-objdump -> riscv64-unknown-elf-nm)
            nm_exe: Path | None = None
            if config.objdump_exe is not None:
                objdump_exe = config.objdump_exe
                candidate = objdump_exe.with_name(objdump_exe.name.replace("objdump", "nm"))
                if candidate.exists():
                    nm_exe = candidate
            tasks.append(
                BuildTask(
                    outputs=(trap_report_file,),
                    deps=(sig_file, sig_elf),
                    action=PythonAction(fn=generate_trap_report, args=(sig_file, xlen, sig_elf, nm_exe)),
                )
            )

        # 3. results – process signature file
        tasks.append(
            BuildTask(
                outputs=(result_file,),
                deps=(sig_file,),
                action=PythonAction(fn=process_signature_file, args=(sig_file, xlen)),
                intermediate=True,
            )
        )

    # Non-signature tests start here
    # 4. Self-checking ELF – compile with -DRVTEST_SELFCHECK.
    # Coverage builds use Sail macros and write coverage/<test>.elf so that Sail can run them for any DUT.
    selfcheck_flags = [
        *march_flags,
        f"-mabi={mabi}",
        "-DRVTEST_SELFCHECK",
        *([f'-DSIGNATURE_FILE="{result_file}"'] if test_metadata.needs_signature else ["-DRVTEST_NOSIG"]),
        f"-DXLEN={xlen}",
        f"-DTEST_FLEN={test_flen}",
        f'-DTEST_FILE="{test_name.name}"',
    ]
    if coverage:
        elf = coverage_elf
        selfcheck_flags.extend(["-DRVTEST_SAIL_MACROS", *signature_compile_flags])
    else:
        elf = final_elf
    elf_cmd = [
        *compile_prefix,
        *c_compile_flags,
        *stack_flags,
        "-o",
        str(elf),
        *selfcheck_flags,
        *test_sources,
    ]
    tasks.append(
        BuildTask(
            outputs=(elf,),
            extra_inputs=test_inputs,
            deps=(result_file,) if test_metadata.needs_signature else (),
            action=SubprocessAction(cmd=elf_cmd),
        )
    )

    # 4a. objdump (optional, debug only)
    if debug and config.objdump_exe is not None:
        objdump_file = Path(f"{elf}.objdump")
        tasks.append(
            BuildTask(
                outputs=(objdump_file,),
                deps=(elf,),
                action=SubprocessAction(
                    cmd=[str(config.objdump_exe), *_OBJDUMP_FLAGS, str(elf)],
                    stdout_file=objdump_file,
                ),
            )
        )

    return tasks


def gen_rvvi_tasks(
    test_name: Path,
    base_dir: Path,
    config: Config,
    ref_model_inputs: tuple[Path, ...] = (),
    enable_experimental_extensions: bool = False,
) -> list[BuildTask]:
    """Generate BuildTasks for RVVI trace generation (coverage pipeline).

    Only supported when the reference model is Sail; the converter parses Sail's
    trace format.
    """
    if config.ref_model_type != RefModelType.SAIL:
        raise ValueError(
            f"Coverage trace generation requires the Sail reference model, "
            f"but ref_model_type={config.ref_model_type.value} was selected."
        )
    tasks: list[BuildTask] = []

    # Paths
    coverage_dir = base_dir / "coverage"
    elf = coverage_dir / test_name.with_suffix(".elf")
    sail_trace = coverage_dir / test_name.with_suffix(".trace")
    sail_log = coverage_dir / test_name.with_suffix(".log")
    rvvi_trace = coverage_dir / test_name.with_suffix(".rvvi")

    # Run Sail with trace
    sail_cmd = [str(config.ref_model_exe)]
    if enable_experimental_extensions:
        sail_cmd.append("--enable-experimental-extensions")
    sail_cmd.extend(
        [
            "--trace",
            "--trace-ptw",
            "--trace-output",
            str(sail_trace),
            "--config",
            str(config.dut_include_dir / "sail.json"),
            str(elf),
        ]
    )
    tasks.append(
        BuildTask(
            outputs=(sail_trace,),
            deps=(elf,),
            extra_inputs=ref_model_inputs,
            action=SubprocessAction(cmd=sail_cmd, stdout_file=sail_log),
            intermediate=True,
        )
    )

    # Convert to RVVI
    tasks.append(
        BuildTask(
            outputs=(rvvi_trace,),
            deps=(sail_trace,),
            action=PythonAction(fn=sailLog2Trace, args=(sail_trace, rvvi_trace)),
            intermediate=True,
        )
    )

    return tasks


def gen_coverage_tasks(
    coverage_targets: dict[Path, list[Path]],
    coverpoint_dir: Path,
    base_dir: Path,
    config_report_dir: Path,
    udb_header_dir: Path,
    env_header_dir: Path,
    coverage_simulator: CoverageSimulator,
    verbose: bool = False,
    dry_run: bool = False,
    enable_experimental_extensions: bool = False,
    exclude_sm: bool = False,
    jobs: int = 1,
) -> list[BuildTask]:
    """Generate BuildTasks for coverage UCDB generation, reports, and summary merging."""
    tasks: list[BuildTask] = []
    coverage_reports: list[Path] = []
    # Split this config's job share across its Verilator builds so the total stays near jobs.
    simulator_build_env: tuple[tuple[str, str], ...] = ()
    if coverage_simulator == CoverageSimulator.VERILATOR:
        simulator_build_env = (("VERILATOR_BUILD_JOBS", str(max(1, jobs // len(coverage_targets)))),)

    # Resolve package resources once for use in commands and dependency tracking.
    # Uses importlib.resources.files() which returns a real filesystem path when the
    # package is installed from source (the current workflow). If act is ever published
    # as a zipped wheel, these resources will need to be materialized via as_file() with
    # a context that spans task execution.
    act_resources = importlib.resources.files("act")
    fcov_path = Path(str(act_resources / "fcov")).absolute()
    script_name = {
        CoverageSimulator.QUESTA: "riscv-arch-test.do",
        CoverageSimulator.VCS: "riscv-arch-test-vcs.sh",
        CoverageSimulator.VERILATOR: "riscv-arch-test-verilator.sh",
    }[coverage_simulator]
    sim_script = Path(str(act_resources / script_name)).absolute()

    # Collect shared file dependencies for staleness checking. Extension-specific
    # coverpoints are added to each coverage task below so changing one extension
    # does not invalidate every coverage group.
    shared_coverpoint_files = tuple(
        sorted(
            p.absolute()
            for path in (coverpoint_dir, coverpoint_dir / "coverage", coverpoint_dir / "general")
            for p in path.iterdir()
            if p.is_file()
        )
    )
    fcov_files = tuple(sorted(p.absolute() for p in fcov_path.rglob("*") if p.is_file()))
    udb_svh_files = tuple(sorted(p.absolute() for p in udb_header_dir.iterdir() if p.suffix == ".svh"))
    env_svh_files = tuple(sorted(p.absolute() for p in env_header_dir.iterdir() if p.suffix == ".svh"))
    shared_coverage_inputs = (*shared_coverpoint_files, *fcov_files, *udb_svh_files, *env_svh_files, sim_script)

    for coverage_group, traces in sorted(coverage_targets.items()):
        # Paths
        coverage_dir = base_dir / coverage_group
        base_name = coverage_dir / coverage_group.stem
        tracelist_file = base_name.with_suffix(".tracelist")
        coverage_db_ext = {
            CoverageSimulator.QUESTA: "ucdb",
            CoverageSimulator.VCS: "vdb",
            CoverageSimulator.VERILATOR: "dat",
        }[coverage_simulator]
        simulator_artifact = base_name.with_suffix(f".{coverage_db_ext}")
        simulator_log = base_name.with_suffix(f".{coverage_db_ext}.log")
        work_dir = base_name.parent / f"{coverage_db_ext}_work"
        report_file_base = config_report_dir / coverage_group.stem
        summary_file = Path(f"{report_file_base}_summary.txt")

        coverpoint_kind = "priv" if coverage_group.parts[0] == "priv" else "unpriv"
        group_coverpoint_dir = coverpoint_dir / coverpoint_kind
        group_coverpoint_files = (
            (group_coverpoint_dir / f"{coverage_group.stem}_coverage.svh").absolute(),
            (group_coverpoint_dir / f"{coverage_group.stem}_coverage_init.svh").absolute(),
        )
        coverage_inputs = (
            *shared_coverage_inputs,
            *group_coverpoint_files,
        )

        # Write tracelist file, but only when its contents actually change so its mtime
        # reflects real changes. This lets us include it in extra_inputs below without
        # forcing a coverage rebuild on every run.
        if not dry_run:
            tracelist_file.parent.mkdir(parents=True, exist_ok=True)
            tracelist_contents = (
                f"# Tests for coverage group: {coverage_group}\n"
                "# Generated automatically by riscv-arch-test act framework\n"
                + "\n".join(str(trace) for trace in sorted(traces))
            )
            if not tracelist_file.exists() or tracelist_file.read_text() != tracelist_contents:
                tracelist_file.write_text(tracelist_contents)

        # Coverage collection task
        coverage_tag = f"{coverage_group.stem.upper()}_COVERAGE"
        coverage_define_list = [coverage_tag]
        if verbose:
            coverage_define_list.append("FCOV_VERBOSE")
        if enable_experimental_extensions:
            coverage_define_list.append("ENABLE_EXPERIMENTAL_EXTENSIONS")
        if exclude_sm:
            coverage_define_list.append("EXCLUDE_SM")
        coverage_defines = " ".join(coverage_define_list)
        if coverage_simulator == CoverageSimulator.QUESTA:
            do_script = (
                f"do {sim_script} "
                f"{tracelist_file} "
                f"{simulator_artifact} "
                f"{work_dir} "
                f"{fcov_path} "
                f"{coverpoint_dir} "
                f"{udb_header_dir} "
                f"{env_header_dir} "
                f"{{{coverage_defines}}}"
            )
            coverage_cmd = ["vsim", "-c", "-do", do_script]
        else:
            coverage_cmd = [
                "bash",
                str(sim_script),
                str(tracelist_file),
                str(simulator_artifact),
                str(work_dir),
                str(fcov_path),
                str(coverpoint_dir),
                str(udb_header_dir),
                str(env_header_dir),
                coverage_defines,
            ]

        # Deps: all rvvi traces for this coverage group must be done
        # The rvvi traces have the same stems as the traces list but with .rvvi suffix
        rvvi_deps = tuple(sorted(traces))

        tasks.append(
            BuildTask(
                outputs=(simulator_artifact,),
                deps=rvvi_deps,
                extra_inputs=coverage_inputs if dry_run else (*coverage_inputs, tracelist_file),
                action=SubprocessAction(
                    cmd=coverage_cmd, stdout_file=simulator_log, cwd=coverage_dir, env=simulator_build_env
                ),
                intermediate=True,
                timeout=COVERAGE_STEP_TIMEOUT_SECONDS,
            )
        )

        # Coverage report generation
        coverage_reports.append(summary_file)
        tasks.append(
            BuildTask(
                outputs=(summary_file,),
                deps=(simulator_artifact,),
                action=PythonAction(
                    fn=generate_report, args=(simulator_artifact, report_file_base, coverage_simulator)
                ),
            )
        )

    # Overall summary merging
    if coverage_reports:
        overall_summary = config_report_dir / "_overall_summary.txt"
        report_deps = tuple(sorted(coverage_reports))
        tasks.append(
            BuildTask(
                outputs=(overall_summary,),
                deps=report_deps,
                action=PythonAction(fn=merge_summaries, args=(sorted(coverage_reports), overall_summary)),
            )
        )

    return tasks


# ---------------------------------------------------------------------------
# Top-level build plan construction
# ---------------------------------------------------------------------------

_COVERAGE_GROUPS_WITHOUT_COVERPOINTS: frozenset[Path] = frozenset({Path("priv/c_test")})

# The shared C runtime reads the DUT's platform address map (UART, memory base,
# CLINT) from this header, so a config that does not provide one cannot build
# directory-level test units.
PLATFORM_HEADER = "platform_config.h"


def _drop_unsupported_suites(config: Config, selected_tests: dict[str, TestMetadata]) -> dict[str, TestMetadata]:
    """Drop directory-level test units that the config cannot build."""
    suites = sorted(name for name, metadata in selected_tests.items() if metadata.is_suite)
    if not suites:
        return selected_tests

    platform_header = config.dut_include_dir / PLATFORM_HEADER
    if platform_header.is_file():
        return selected_tests

    rich.print(
        f"[yellow][bold]WARNING:[/bold] config '{config.name}' does not provide {platform_header}, so "
        f"{len(suites)} directory-level C test unit(s) were not built: {', '.join(suites)}. "
        f"Add that header to {config.dut_include_dir} to build them for this DUT.[/yellow]"
    )
    return {name: metadata for name, metadata in selected_tests.items() if not metadata.is_suite}


def generate_build_plan(
    config: Config,
    xlen: int,
    selected_tests: dict[str, TestMetadata],
    tests_dir: Path,
    coverpoint_dir: Path,
    workdir: Path,
    coverage_enabled: bool,
    coverage_simulator: CoverageSimulator,
    debug: bool = False,
    verbose: bool = False,
    dry_run: bool = False,
    enable_experimental_extensions: bool = False,
    exclude_sm: bool = False,
    jobs: int = 1,
) -> list[BuildTask]:
    """Build the full DAG of tasks for a single config."""
    if coverage_enabled and config.ref_model_type != RefModelType.SAIL:
        raise ValueError(
            "Coverage generation is only supported with the Sail reference model, "
            f"but ref_model_type={config.ref_model_type.value} was selected for "
            f"config '{config.name}'. Switch back to Sail or drop --coverage."
        )

    tasks: list[BuildTask] = []

    config_wkdir = workdir / config.name
    config_coverage_dir = config_wkdir / "coverage"
    config_report_dir = config_wkdir / "reports"

    coverage_targets: defaultdict[Path, list[Path]] = defaultdict(list)
    toolchain = Toolchain(config.compiler_exe, config.compiler_type)

    # Collect shared file dependencies that affect all compilations.
    # Any change to env headers, DUT headers, or the linker script should trigger recompilation.
    env_dir = tests_dir / "env"
    env_files = tuple(sorted(p.absolute() for p in env_dir.iterdir() if p.is_file()))
    c_runtime_sources = tuple((env_dir / name).absolute() for name in ("c_test_start.S", "c_test_support.c"))
    c_common_dir = env_dir / C_RUNTIME_DIR
    c_common_files = (
        tuple(sorted(p.absolute() for p in c_common_dir.rglob("*") if p.is_file())) if c_common_dir.is_dir() else ()
    )
    selected_tests = _drop_unsupported_suites(config, selected_tests)
    dut_headers = tuple(sorted(p.absolute() for p in config.dut_include_dir.iterdir() if p.suffix == ".h"))
    udb_headers = tuple(sorted(p.absolute() for p in (config_wkdir / "env").iterdir() if p.suffix == ".h"))
    # sail_macros.h is included by every test, so the platform defines from the Sail config are needed
    # whatever the reference model is, and a change to the Sail config must recompile every test.
    sail_config = config.dut_include_dir / "sail.json"
    signature_compile_flags = _sail_platform_defines(sail_config)
    compile_inputs = (*env_files, *dut_headers, *udb_headers, config.linker_script.absolute(), sail_config.absolute())

    # Sail config affects reference model output.
    ref_model_inputs: tuple[Path, ...] = ()
    if config.ref_model_type == RefModelType.SAIL:
        ref_model_inputs = (sail_config.absolute(),)

    for test_name_str, test_metadata in sorted(selected_tests.items()):
        test_name = Path(test_name_str)

        # Compile test
        tasks.extend(
            gen_compile_tasks(
                test_name,
                test_metadata,
                config_wkdir,
                env_dir,
                xlen,
                config,
                toolchain,
                signature_compile_flags,
                compile_inputs,
                c_runtime_sources,
                c_common_files,
                ref_model_inputs,
                debug,
                enable_experimental_extensions,
                coverage_enabled,
            )
        )

        # Coverage trace generation
        if coverage_enabled:
            trace_name = test_name.with_suffix(".rvvi")
            trace_path = config_coverage_dir / trace_name
            coverage_group_dir = trace_path.parent.relative_to(config_coverage_dir)
            coverpoint_kind = "priv" if coverage_group_dir.parts[0] == "priv" else "unpriv"
            coverage_file = coverpoint_dir / coverpoint_kind / f"{coverage_group_dir.stem}_coverage.svh"

            if coverage_group_dir in _COVERAGE_GROUPS_WITHOUT_COVERPOINTS:
                if coverage_file.is_file():
                    raise ValueError(
                        f"Coverage group '{coverage_group_dir}' is listed as having no coverpoints, "
                        f"but '{coverage_file}' exists"
                    )
                continue

            if not coverage_file.is_file():
                raise FileNotFoundError(
                    f"Coverage group '{coverage_group_dir}' has no coverpoint file at '{coverage_file}'. "
                    "Add coverpoints or list the group in _COVERAGE_GROUPS_WITHOUT_COVERPOINTS."
                )

            coverage_targets[coverage_group_dir].append(trace_path.absolute())
            tasks.extend(
                gen_rvvi_tasks(
                    test_name,
                    config_wkdir,
                    config,
                    ref_model_inputs,
                    enable_experimental_extensions,
                )
            )

    # Coverage report tasks
    if coverage_enabled and coverage_targets:
        tasks.extend(
            gen_coverage_tasks(
                coverage_targets,
                coverpoint_dir,
                config_coverage_dir,
                config_report_dir,
                config_wkdir / "env",
                tests_dir / "env",
                coverage_simulator,
                verbose,
                dry_run,
                enable_experimental_extensions,
                exclude_sm,
                jobs,
            )
        )

    return tasks
