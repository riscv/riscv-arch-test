#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 RISC-V International
#
# Regression for the feature extractor, make_config.py and udb_to_sail.py.
#
# First convert every UDB architecture yaml under config/ with udb_to_sail.py and check that Sail
# accepts the result; this needs no DUT.  Then run make_config.py on every configuration that has
# a run_cmd.txt, skipping those whose simulator is not installed, and compare
#   1. the extensions and parameters the extractor measured with the configuration's yaml,
#   2. the generated sail.json with the configuration's sail.json, and
#   3. the configuration's own yaml with its own sail.json (through udb_to_sail.py).
# Differences are only reported, since the checked-in files can be wrong.  The exit status is 1
# when a run or conversion fails, the extractor prints a warning or does not finish (except at
# its last probe, where a Sail set to Fcsr_RM_Fatal stops), it uses a name
# UDB does not have, UDB or Sail rejects a generated file, or a configuration named in --configs is
# skipped.
#
# --extract-only runs the extractor and makes comparison 1 only; it does not need UDB or Sail.
#
# Adapted by David Harris from the original by Jayant Malvi (riscv-arch-test #1655),
# with assistance from Claude.
#
#   uv run tests-dev/priv/UDBFeatureExtractor/test/regression.py --build-dir work/UDBFeatureExtractor/regression --jobs 16

import argparse
import concurrent.futures
import json
import re
import sys
import traceback
from collections import Counter
from pathlib import Path
from typing import Any

import pyjson5
import riscv_udb

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import make_config
import udb_to_sail

# Extensions defined as exactly a set of others: a yaml that lists the members but not the name is
# not contradicted when the extractor reports the name
IMPLIED = {
    "A": {"Zaamo", "Zalrsc"},
    "B": {"Zba", "Zbb", "Zbs"},
    "Zkn": {"Zbkb", "Zbkc", "Zbkx", "Zkne", "Zknd", "Zknh"},
    "Zks": {"Zbkb", "Zbkc", "Zbkx", "Zksed", "Zksh"},
    "Zbkc": {"Zbc"},
}


def conversion_failures(build: Path) -> list[str]:
    """The checked-in UDB yamls that udb_to_sail.py cannot turn into a file Sail accepts."""
    failures = []
    out = build / "sail.json"
    for f, _ in make_config.architecture_yamls():
        try:
            out.write_text(udb_to_sail.convert_file(f, f.parent, {})[0])
            error = udb_to_sail.validate(out)
        except Exception as e:  # noqa: BLE001
            error = f"{type(e).__name__}: {e}"
        if error:
            failures.append(f"{f.relative_to(make_config.REPO_ROOT)}: {error}")
    return failures


def sail_diffs(
    conv: udb_to_sail.Converter,
    new: dict[str, Any],
    old: dict[str, Any],
    extra: dict[str, Any],
    assumed: set[str],
    untested: set[str],
) -> dict[str, list]:
    """Differences split by where the generated value came from."""
    out: dict[str, list] = {"udb": [], "measured": [], "assumed": [], "untested": [], "default": []}
    defaulted = set(conv.defaulted())
    for key, a, b in udb_to_sail.compare(conv, new, old):
        src = conv.sources.get(key, set())
        if key in extra:
            kind = "measured"
        elif key in defaulted:
            kind = "default"
        elif src & assumed:
            kind = "assumed"
        elif any(s.startswith("ext:") and s[4:] in untested and s[4:] not in conv.exts for s in src):
            kind = "untested"
        else:
            kind = "udb"
        out[kind].append((key, a, b))
    return out


def run_one(config_dir: Path, udb_yaml: Path, out_dir: Path, timeout: int, extract_only: bool) -> dict[str, Any]:
    result: dict[str, Any] = {"name": config_dir.name, "dir": str(config_dir.relative_to(make_config.REPO_ROOT))}
    try:
        extracted = make_config.extract(config_dir, out_dir, timeout)
        r = {} if extract_only else make_config.make_config(config_dir, out_dir, extracted, "sail_riscv_sim")
    except FileNotFoundError as e:
        return {**result, "status": "skip", "note": str(e)}
    except Exception as e:  # noqa: BLE001
        return {**result, "status": "FAIL", "note": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()}
    text = extracted["text"]
    result |= {k: extracted[k] for k in ("xlen", "skipped_probes", "incomplete")}
    result["warnings"] = [line[2:] for line in text.splitlines() if line.startswith(("# warning", "# FATAL"))]

    # 1. Extensions and measured parameters against the configuration's yaml
    old_yaml = make_config.load_yaml(udb_yaml.read_text())
    ext_lines, measured, _, _ = make_config.parse_output(text)
    reported = set(re.findall(r"name: (\w+)", "\n".join(ext_lines)))
    expected = {e["name"] if isinstance(e, dict) else str(e) for e in old_yaml["implemented_extensions"]}
    untested = make_config.untested_extensions(text)
    extra = reported - expected
    implied = {n for n in extra if n in IMPLIED and IMPLIED[n] <= expected}
    result["ext_match"] = sorted(expected & reported)
    result["ext_missing"] = sorted(expected - reported - untested)
    result["ext_extra"] = sorted(extra - implied)
    result["ext_untested"] = sorted(expected & untested)
    old_params = old_yaml.get("params") or {}
    result["param_match"] = sorted(k for k, v in measured.items() if k in old_params and old_params[k] == v)
    result["param_mismatch"] = {
        k: (v, old_params[k]) for k, v in measured.items() if k in old_params and old_params[k] != v
    }
    result["param_not_extracted"] = sorted(k for k in old_params if k not in measured)
    result["param_not_in_yaml"] = sorted(k for k in measured if k not in old_params)
    finished = extracted["incomplete"] in ("", make_config.SAIL_FATAL)
    result["status"] = "FAIL" if result["warnings"] or not finished else "ok"
    if extract_only:
        return result

    result |= {k: r[k] for k in ("udb_errors", "sail_error", "dropped")}
    if r["udb_errors"] or r["sail_error"] or any(d.endswith(make_config.NOT_IN_UDB) for d in r["dropped"]):
        result["status"] = "FAIL"
    params = make_config.load_yaml(r["yaml"].read_text())["params"]
    result["param_assumed"] = sorted(r["assumed"])
    result["param_assumed_differs"] = {
        k: (params[k], old_params[k]) for k in r["assumed"] if k in old_params and old_params[k] != params[k]
    }

    if (config_dir / "sail.json").exists():
        old_sail = pyjson5.loads((config_dir / "sail.json").read_text())
        # 2. Generated sail.json against the configuration's
        _, cfg, conv, _ = udb_to_sail.convert_file(r["yaml"], config_dir, r["sail_extra"])
        result["sail_diffs"] = sail_diffs(conv, cfg, old_sail, r["sail_extra"], set(r["assumed"]), untested)
        # 3. The configuration's yaml against its sail.json
        _, cfg, conv, _ = udb_to_sail.convert_file(udb_yaml, config_dir, {})
        result["own_sail_diffs"] = udb_to_sail.compare(conv, cfg, old_sail)
    return result


def fmt(v: object) -> str:
    if isinstance(v, int) and not isinstance(v, bool) and v > 9:
        return hex(v)
    s = json.dumps(v)
    return s if len(s) < 60 else s[:57] + "..."


def report(r: dict[str, Any]) -> None:
    if "ext_match" not in r:
        print(f"{r['status']:4} {r['name']}  {r['note']}")
        return
    print(f"{r['status']:4} {r['name']} (RV{r['xlen']})")
    for warning in r["warnings"]:
        print(f"  {warning}")
    if r["skipped_probes"]:
        print(f"  probes left out because they stopped the run: {', '.join(r['skipped_probes'])}")
    if r["incomplete"]:
        print(f"  the extractor did not finish: {r['incomplete']}")
    print(
        f"  extensions: {len(r['ext_match'])} match, {len(r['ext_untested'])} untested"
        + (f"; missing {' '.join(r['ext_missing'])}" if r["ext_missing"] else "")
        + (f"; extra {' '.join(r['ext_extra'])}" if r["ext_extra"] else "")
    )
    print(
        f"  params: {len(r['param_match'])} match, {len(r['param_mismatch'])} differ,"
        f" {len(r['param_not_extracted'])} not extracted"
        + (f"; not in the yaml: {' '.join(r['param_not_in_yaml'])}" if r["param_not_in_yaml"] else "")
    )
    if r["param_mismatch"]:
        print(
            "  params measured != yaml: "
            + ", ".join(f"{k} {fmt(a)} vs {fmt(b)}" for k, (a, b) in sorted(r["param_mismatch"].items()))
        )
    if "param_assumed" not in r:
        return
    print(f"  params assumed: {len(r['param_assumed'])} ({len(r['param_assumed_differs'])} differ from the yaml)")
    for d in r["dropped"]:
        print(f"  dropped {d}")
    for e in r["udb_errors"]:
        print(f"  UDB rejects the generated yaml: {e}")
    if r["sail_error"]:
        print("  Sail rejects the generated sail.json: " + r["sail_error"].replace("\n", " | ")[:300])
    for kind, diffs in r.get("sail_diffs", {}).items():
        if diffs:
            print(f"  sail.json [{kind}]: " + ", ".join(f"{k} {fmt(a)} vs {fmt(b)}" for k, a, b in diffs))
    if r.get("own_sail_diffs"):
        print(
            "  own yaml vs own sail.json: " + ", ".join(f"{k} {fmt(a)} vs {fmt(b)}" for k, a, b in r["own_sail_diffs"])
        )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build-dir", type=Path, required=True)
    ap.add_argument("--jobs", "-j", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=3600, help="seconds allowed per DUT run")
    ap.add_argument("--configs", default="", help="comma-separated configuration names to run (default all)")
    ap.add_argument("--extract-only", action="store_true", help="only compare what the extractor reports with the yaml")
    args = ap.parse_args()

    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=True)
    failures = []
    if not args.extract_only:
        riscv_udb.Database.bundled()  # load it once, before the threads use it
        failures = conversion_failures(build)
        for f in failures:
            print(f"FAIL udb_to_sail.py {f}")
        print(f"{len(make_config.architecture_yamls())} UDB yamls converted for Sail, {len(failures)} failed")
    wanted = set(args.configs.split(",")) if args.configs else None
    configs = [(d, y) for d, y in make_config.find_configs() if wanted is None or d.name in wanted]
    if wanted and len(configs) < len(wanted):
        sys.exit(f"no such configuration: {', '.join(sorted(wanted - {d.name for d, _ in configs}))}")
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(
            pool.map(lambda c: run_one(c[0], c[1], build / c[0].name, args.timeout, args.extract_only), configs)
        )
    (build / "results.json").write_text(json.dumps(results, indent=1, default=str))

    for r in results:
        report(r)
    count = Counter(r["status"] for r in results)
    print(f"{count['ok'] + count['FAIL']} configurations run, {count['skip']} skipped, {count['FAIL']} failed")
    sys.exit(1 if failures or count["FAIL"] or (wanted and count["skip"]) else 0)


if __name__ == "__main__":
    main()
