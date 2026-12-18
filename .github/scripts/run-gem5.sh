#!/usr/bin/env bash
# run-gem5.sh
# Run one ACT4 ELF on gem5. Set GEM5 to the gem5 binary (default: gem5.opt on PATH).
# SPDX-License-Identifier: Apache-2.0
#
# Usage: run-gem5.sh [--trace <file>] --isa-config <gem5_isa.json> [gem5_act.py options] <elf>

set -euo pipefail

GEM5=${GEM5:-gem5.opt}
if ! command -v "$GEM5" >/dev/null; then
  echo "run-gem5.sh: gem5 binary '$GEM5' not found. Set GEM5 to build/RISCV/gem5.opt." >&2
  exit 1
fi
script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

gem5_opts=(--quiet)
if [[ ${1:-} == --trace ]]; then
  gem5_opts+=("--debug-flags=Exec,Faults,Semihosting" "--debug-file=$2")
  shift 2
fi

outdir=$(mktemp -d "${TMPDIR:-/tmp}/gem5-act.XXXXXX")
trap 'rm -rf "$outdir"' EXIT

"$GEM5" -d "$outdir" "${gem5_opts[@]}" "$script_dir/gem5_act.py" "$@"
