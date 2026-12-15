#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build the OpenHW CVA6 Verilator testharness for CI.
# Usage: install-cva6.sh <install-dir>
# Cache key derives from sha256(this file); bump the pins below to invalidate.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

INSTALL_DIR="${1:?Usage: install-cva6.sh <install-dir>}"
mkdir -p "$INSTALL_DIR/bin"
INSTALL_DIR="$(cd "$INSTALL_DIR" && pwd)"
CVA6_REPO="https://github.com/openhwfoundation/cva6.git"
# main, the development branch. master is read-only.
CVA6_COMMIT="2b5dbdfc09603647e343838f62ab70252d72af1b"
# Only AXI targets: the Verilator testharness does not support the OBI ones (cv32a65x, cv32a60x).
TARGETS="fpga_linux_cv32a6 fpga_linux_cv64a6"

export NUM_JOBS="${NUM_JOBS:-$(nproc)}"
export VERILATOR_INSTALL_DIR="$INSTALL_DIR/verilator"
export SPIKE_INSTALL_DIR="$INSTALL_DIR/spike"

# 1. Clone CVA6 at the pinned commit. The ISA manual and riscv-dv submodules are not
#    needed to build the testharness.
git init "$INSTALL_DIR/cva6"
(
  cd "$INSTALL_DIR/cva6"
  git remote add origin "$CVA6_REPO"
  git fetch --depth 1 origin "$CVA6_COMMIT"
  git checkout FETCH_HEAD
  mapfile -t submodules < <(git config -f .gitmodules --get-regexp '\.path$' |
    awk '{ print $2 }' | grep -v -e '^docs/' -e '^verif/sim/dv$')
  git submodule update --init --recursive -- "${submodules[@]}"
  # Apply the submodule patches CVA6's git-dependencies recipe applies
  # (submodule_patches in flows/repo_config/dependencies.yml), e.g. the HPDcache bufferable
  # attribute the cache adapters depend on. A "<patch>:<subdir>" entry applies in <subdir>.
  awk '/^submodule_patches:/ { f = 1; next }
       f && /^[^ #]/ { f = 0 }
       f && /^  [^ #-]/ { path = $1; sub(/:$/, "", path) }
       f && /^ +- "/ { patch = $0; sub(/^ +- "/, "", patch); sub(/".*/, "", patch); print path, patch }' \
    flows/repo_config/dependencies.yml |
    while read -r path spec; do
      patch="${spec%%:*}"
      dir=()
      [ "$patch" = "$spec" ] || dir=(--directory="${spec#*:}")
      git -C "$path" apply --whitespace=nowarn "${dir[@]}" "$PWD/$patch"
    done
)

# 2. Verilator and Spike, at the versions CVA6's own CI uses. The testharness links
#    Spike's libfesvr/libriscv/libdisasm, and spike-dasm decodes the debug trace.
bash "$INSTALL_DIR/cva6/verif/regress/install-verilator.sh"
rm -rf "$VERILATOR_INSTALL_DIR"/build-*
# CVA6's Spike bundles an old yaml-cpp. It declares a CMake minimum below 3.5, which CMake 4
# rejects, and it uses <cstdint> types without the include, which GCC 15 rejects.
# "-g -O2" keeps the autoconf default flags that CXXFLAGS replaces.
CMAKE_POLICY_VERSION_MINIMUM=3.5 CXXFLAGS="-g -O2 -include cstdint" \
  bash "$INSTALL_DIR/cva6/verif/regress/install-spike.sh"

# 3. Verilate one testharness per target into work-ver-<target>, with the command of CVA6's
#    verilator-testharness-comp recipe (flows/recipes/verilator_testharness_comp.py) and
#    compact (FST) tracing. It runs from the CVA6 tree: Flist.cva6 and Flist.testharness
#    name their files through CVA6_REPO_DIR, TARGET_CFG, HPDCACHE_DIR and SPIKE_INSTALL_DIR.
CVA6_DIR="$INSTALL_DIR/cva6"
for target in $TARGETS; do
  rm -rf "$CVA6_DIR/work-ver-$target"
  (
    cd "$CVA6_DIR"
    CVA6_REPO_DIR="$CVA6_DIR" TARGET_CFG="$target" \
      HPDCACHE_DIR="$CVA6_DIR/core/cache_subsystem/hpdcache" \
      "$VERILATOR_INSTALL_DIR/bin/verilator" --build -j "$NUM_JOBS" --no-timing \
      "$CVA6_DIR/verilator_config.vlt" \
      -f "$CVA6_DIR/config/target/$target/Flist.cva6" \
      -f "$CVA6_DIR/verif/tb/core/Flist.testharness" \
      -DPRELOAD=1 --unroll-count 256 \
      -Wall -Werror-PINMISSING -Werror-IMPLICIT -Wno-fatal -Werror-USERFATAL \
      -Wno-PINCONNECTEMPTY -Wno-ASSIGNDLY -Wno-DECLFILENAME -Wno-UNUSED -Wno-UNOPTFLAT \
      -Wno-BLKANDNBLK -Wno-style \
      -LDFLAGS "-L$SPIKE_INSTALL_DIR/lib -Wl,-rpath,$SPIKE_INSTALL_DIR/lib -lfesvr -lriscv -ldisasm -lyaml-cpp -lpthread -lz" \
      -CFLAGS "-I$CVA6_DIR -I$SPIKE_INSTALL_DIR/include -I$SPIKE_INSTALL_DIR/include/riscv -I$SPIKE_INSTALL_DIR/include/disasm -I$CVA6_DIR/corev_apu/tb/dpi -std=c++17 -O3 -DVL_DEBUG" \
      --cc --vpi \
      --trace-fst --trace-structs +define+VM_TRACE +define+VM_TRACE_FST \
      --top-module ariane_testharness --threads-dpi none \
      --Mdir "$CVA6_DIR/work-ver-$target" -O3 \
      --exe "$CVA6_DIR/corev_apu/tb/ariane_tb.cpp" "$CVA6_DIR/corev_apu/tb/dpi/SimDTM.cc" \
      "$CVA6_DIR/corev_apu/tb/dpi/SimJTAG.cc" "$CVA6_DIR/corev_apu/tb/dpi/remote_bitbang.cc" \
      "$CVA6_DIR/corev_apu/tb/dpi/msim_helper.cc"
  )
  test -x "$CVA6_DIR/work-ver-$target/Variane_testharness"
done

# 4. Install the shared per-test runner (the core is chosen with --target)
install -m 0755 "$SCRIPT_DIR/run-cva6.sh" "$INSTALL_DIR/bin/run-cva6.sh"
