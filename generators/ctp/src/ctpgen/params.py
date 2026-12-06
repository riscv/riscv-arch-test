# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: Apache-2.0

"""UDB parameter tables from the coverpoints/param mappings."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ctpgen import adoc
from ctpgen.norm import load_yaml, strings


@dataclass(frozen=True)
class UdbParam:
    description: str  # AsciiDoc, escaped for an 'a' table cell
    defined_by: str  # extensions


def udb_params() -> dict[str, UdbParam]:
    """Every parameter that UDB defines, except the mock parameters of its test extension."""
    # TODO: use the UDB Python API when it is available.
    from act.parse_udb_config import _bundle_exec, _ensure_udb_installed

    _ensure_udb_installed()
    result = _bundle_exec(["udb", "list", "parameters", "-f", "json"], check=True, capture_output=True)
    params = {}
    for p in json.loads(result.stdout):
        # Extension names in a requirement such as "(Zicbom>=0 || Zicboz>=0)"
        exts = re.findall(r"\b([A-Z][A-Za-z0-9]*)\s*(?:>=|<=|==|>|<)", p["exts"])
        if not p["name"].startswith("MOCK"):
            params[p["name"]] = UdbParam(p["description"].strip().replace("|", "\\|"), ", ".join(dict.fromkeys(exts)))
    return params


def load_param_files(param_dir: Path, params: dict[str, UdbParam]) -> dict[Path, list[dict[str, Any]]]:
    """The entries of each coverpoints/param file. Raise ValueError for names that are not UDB parameters."""
    files = {
        path: load_yaml(path, "parameter_definitions")["parameter_definitions"]
        for path in sorted(param_dir.glob("*.yaml"))
    }
    for path, entries in files.items():
        for e in entries:
            for field in ("coverpoint", "effect"):
                strings(e.get(field), f"{path}: {e['name']}: {field}")
    unknown = [f"{path}: {e['name']}" for path, entries in files.items() for e in entries if e["name"] not in params]
    if unknown:
        raise ValueError("Not UDB parameters:\n  " + "\n  ".join(unknown))
    return files


def write_tables(root: Path, out_dir: Path) -> None:
    """Write <suite>_parameters.adoc for each coverpoints/param file, and summary.adoc."""
    param_dir = root / "coverpoints/param"
    params = udb_params()
    files = load_param_files(param_dir, params)
    out_dir.mkdir(parents=True, exist_ok=True)

    users: dict[str, list[str]] = {}
    for path, entries in files.items():
        suite = path.stem
        rows = []
        for e in entries:
            users.setdefault(e["name"], []).extend(f"{suite}_cg/{cp}" for cp in e["coverpoint"])
            cells = [e["name"], ", ".join(e["coverpoint"]), ", ".join(e["effect"])]
            rows.append(adoc.row([adoc.cell(cells[0]), params[e["name"]].description, *map(adoc.cell, cells[1:])]))
        lines = adoc.table(
            ["Parameter", "Description", "Coverpoint", "Effect"],
            rows,
            "1,3a,2,2",
            f"{suite} UDB Parameters",
            f"t-{suite}-parameters",
        )
        text = "\n".join([*adoc.header(path.relative_to(root)), *lines])
        (out_dir / f"{suite}_parameters.adoc").write_text(text, encoding="utf-8")

    used = [
        adoc.row(
            [*map(adoc.cell, [n, ", ".join(dict.fromkeys(users[n])), params[n].defined_by]), params[n].description]
        )
        for n in sorted(users)
    ]
    unused = [
        adoc.row([*map(adoc.cell, [n, params[n].defined_by]), params[n].description])
        for n in sorted(params.keys() - users.keys())
    ]
    lines = [
        *adoc.header(param_dir.relative_to(root)),
        *adoc.table(
            ["Parameter", "Dependent Coverpoints", "Defined By", "Description"],
            used,
            "1,3,2,3a",
            "Used UDB Parameters",
            "t-used-parameters",
        ),
        *adoc.table(
            ["Parameter", "Defined By", "Description"], unused, "1,2,3a", "Unused UDB Parameters", "t-unused-parameters"
        ),
    ]
    (out_dir / "summary.adoc").write_text("\n".join(lines), encoding="utf-8")
