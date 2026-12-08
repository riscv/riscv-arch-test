##################################
# dut_macros.py
#
# Jordan Carlin jcarlin@hmc.edu May 2026
# SPDX-License-Identifier: Apache-2.0
#
# Generate the SystemVerilog rvmodel_macros.svh from the DUT-provided
# rvmodel_macros.h so values are not duplicated across both files.
##################################

"""Derive a minimal rvmodel_macros.svh from rvmodel_macros.h."""

import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

# Defines mirrored from rvmodel_macros.h into rvmodel_macros.svh as 64-bit expressions.
# Only macros that are defined after preprocessing are emitted.
_ACCESS_FAULT_ADDRESS = "RVMODEL_ACCESS_FAULT_ADDRESS"
_ACCESS_FAULT_VARIANTS: list[str] = [
    f"{_ACCESS_FAULT_ADDRESS}_{kind}" for kind in ("LOAD", "STORE", "FETCH", "AMO", "LRSC")
]

_MIRRORED_DEFINES: list[str] = [
    _ACCESS_FAULT_ADDRESS,
    *_ACCESS_FAULT_VARIANTS,
    "RVMODEL_MSIP_ADDRESS",
    "RVMODEL_MTIME_ADDRESS",
]

# Defines mirrored as plain decimal numbers, so SystemVerilog can paste them into a name.
_MIRRORED_INDEX_DEFINES: list[str] = [
    "RVMODEL_HPM_COUNTER",
]

# Defines emitted without a value, only so coverpoints can test them with `ifdef. Each is emitted when any of
# its listed rvmodel_macros.h macros has an active #define, whatever its value or parameters.
_MIRRORED_FLAG_DEFINES: dict[str, list[str]] = {
    # The DUT raises SEI through a supervisor external interrupt controller, not only through mip.SEIP
    "RVMODEL_SEXT_INT_EXTERNAL": ["RVMODEL_SET_SEXT_INT", "RVMODEL_SET_SEXT_INT_M"],
}

_PROBE_PREFIX = "ACT_MIRROR_"
_C_INT_RE = re.compile(r"\b(?:0[xX]([0-9a-fA-F]+)|([0-9]+))\b")


def _to_sv_expr(expr: str) -> str:
    """Rewrite C integer literals in expr as 64-bit SystemVerilog literals."""
    return _C_INT_RE.sub(lambda m: f"64'h{m[1]}" if m[1] is not None else f"64'd{m[2]}", expr)


def _preprocess_defines(cpp_cmd: Sequence[str], names: list[str]) -> dict[str, str]:
    """Return the expanded value of each name that rvmodel_macros.h defines, as the test build sees it.

    The probe includes rvtest_config.h first, as riscv_arch_test.h does, so defines inside
    UDB or XLEN conditionals are resolved.
    """
    probe = ['#include "rvtest_config.h"', '#include "rvmodel_macros.h"']
    for index, name in enumerate(names):
        probe += [f"#ifdef {name}", f"{_PROBE_PREFIX}{index} {name}", "#endif"]
    result = subprocess.run(
        [*cpp_cmd, "-E", "-P", "-x", "assembler-with-cpp", "-"],
        input="\n".join(probe) + "\n",
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Preprocessing rvmodel_macros.h failed:\n{result.stderr}")

    values: dict[str, str] = {}
    for line in result.stdout.splitlines():
        tag, _, expr = line.strip().partition(" ")
        if tag.startswith(_PROBE_PREFIX):
            values[names[int(tag.removeprefix(_PROBE_PREFIX))]] = expr.strip()
    return values


def generate_rvmodel_svh(cpp_cmd: Sequence[str], output_svh: Path, guard_name: str) -> None:
    """Generate rvmodel_macros.svh from rvmodel_macros.h.

    cpp_cmd is the compiler command with target and include flags, without an input file.
    """
    flag_sources = [source for sources in _MIRRORED_FLAG_DEFINES.values() for source in sources]
    defines = _preprocess_defines(cpp_cmd, _MIRRORED_DEFINES + _MIRRORED_INDEX_DEFINES + flag_sources)
    # Same defaults as tests/env/check_defines.h: each undefined variant takes the general value.
    if _ACCESS_FAULT_ADDRESS in defines:
        for name in _ACCESS_FAULT_VARIANTS:
            defines.setdefault(name, defines[_ACCESS_FAULT_ADDRESS])

    guard = f"_RVMODEL_MACROS_SVH_{guard_name.upper().replace('-', '_')}_"
    lines = [
        "// Auto-generated from rvmodel_macros.h by act (do not edit)",
        "// SPDX-License-Identifier: Apache-2.0",
        "",
        f"`ifndef {guard}",
        f"`define {guard}",
        "",
    ]
    for name in _MIRRORED_DEFINES:
        if name in defines:
            lines.append(f"`define {name} ({_to_sv_expr(defines[name])})")
    for name in _MIRRORED_INDEX_DEFINES:
        if name in defines:
            lines.append(f"`define {name} {int(defines[name], 0)}")
    for name, sources in _MIRRORED_FLAG_DEFINES.items():
        if any(source in defines for source in sources):
            lines.append(f"`define {name}")
    lines += ["", f"`endif // {guard}", ""]

    output_svh.parent.mkdir(parents=True, exist_ok=True)
    output_svh.write_text("\n".join(lines))
