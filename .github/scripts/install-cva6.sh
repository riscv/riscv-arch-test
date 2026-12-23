#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build the OpenHW CVA6 Verilator testharness for CI with CVA6's own recipes (cook.py).
# Usage: install-cva6.sh <install-dir>
# Env:   CVA6_TRACE_MODE  notrace (default), or compact to support FST waveforms at the cost of
#                         slower simulation
# Cache key derives from sha256(this file); bump the pins below to invalidate.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

INSTALL_DIR="${1:?Usage: install-cva6.sh <install-dir>}"
mkdir -p "$INSTALL_DIR/bin"
INSTALL_DIR="$(cd "$INSTALL_DIR" && pwd)"
CVA6_REPO="https://github.com/openhwfoundation/cva6.git"
# main, the development branch. master is read-only.
CVA6_COMMIT="bc70d82da186048a64b95060fb22f388895a2909"
# Only AXI targets: the Verilator testharness does not support the OBI ones (cv32a65x, cv32a60x).
TARGETS="fpga_linux_cv32a6 fpga_linux_cv64a6 profile_rva23s64"
TRACE_MODE="${CVA6_TRACE_MODE:-notrace}"

CVA6_DIR="$INSTALL_DIR/cva6"
export NUM_JOBS="${NUM_JOBS:-$(nproc)}"
export VERILATOR_INSTALL_DIR="$INSTALL_DIR/verilator"
# The testharness recipe links Spike from tools/spike.
export SPIKE_INSTALL_DIR="$CVA6_DIR/tools/spike"

# 1. Clone CVA6 at the pinned commit. The ISA manual, riscv-dv, formal model (Sail) and
#    unified-db submodules are not needed to build the testharness.
git init "$CVA6_DIR"
cd "$CVA6_DIR"
git remote add origin "$CVA6_REPO"
git fetch --depth 1 origin "$CVA6_COMMIT"
git checkout FETCH_HEAD
mapfile -t submodules < <(git config -f .gitmodules --get-regexp '\.path$' |
  awk '{ print $2 }' | grep -v -e '^docs/' -e '^verif/sim/dv$' -e '^verif/formal-model/' -e '^config/ssot/')
git submodule update --init --recursive -- "${submodules[@]}"

# 2. Python environment for cook.py, with the Python and package versions CVA6's CI uses.
uv venv --python 3.12 "$INSTALL_DIR/venv"
uv pip install --python "$INSTALL_DIR/venv/bin/python" \
  -c .github/cook/constraints.txt -r flows/requirements.txt
export PATH="$VERILATOR_INSTALL_DIR/bin:$INSTALL_DIR/venv/bin:$PATH"

# 3. Apply the submodule patches, without cloning any of the other dependencies.
python cook.py git-dependencies --submodules-only

# 4. Verilator and Spike, with CVA6's scripts.
bash verif/regress/install-verilator.sh
rm -rf "$VERILATOR_INSTALL_DIR"/build-*
# CVA6's Spike bundles an old yaml-cpp. It declares a CMake minimum below 3.5, which CMake 4
# rejects, and it uses <cstdint> types without the include, which GCC 15 rejects.
# "-g -O2" keeps the autoconf default flags that CXXFLAGS replaces.
CMAKE_POLICY_VERSION_MINIMUM=3.5 CXXFLAGS="-g -O2 -include cstdint" \
  bash verif/regress/install-spike.sh

# 5. Verilate one testharness per target into build/<target>/elab/sim_rtl_verilator_testharness.
for target in $TARGETS; do
  python cook.py verilator-testharness-comp --target "$target" \
    --trace-mode "$TRACE_MODE" --jobs "$NUM_JOBS"
done

# 6. Only the build runs cook.py: drop its Python environment to keep the cache small.
rm -rf "$INSTALL_DIR/venv"

# 7. Install the shared per-test runner (the core is chosen with --target)
install -m 0755 "$SCRIPT_DIR/run-cva6.sh" "$INSTALL_DIR/bin/run-cva6.sh"
