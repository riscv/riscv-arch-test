#!/usr/bin/env bash
# Copyright (c) 2026, Harvey Mudd College
# SPDX-License-Identifier: Apache-2.0
# Build the NEORV32 Verilator testbench for CI.
# Usage: install-neorv32.sh <install-dir>
# Needs GNAT (to build GHDL) and the Verilator build dependencies; see ci.yaml.
# Cache key derives from sha256(this file); bump the pins below to invalidate. After editing
# neorv32-act-top.vhd or neorv32-act-tb.sv, update its checksum here, or CI reuses the old simulator.

set -euo pipefail

INSTALL_DIR="${1:?Usage: install-neorv32.sh <install-dir>}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
NEORV32_REPO="https://github.com/stnolting/neorv32.git"
NEORV32_TAG="v1.14.0"
NEORV32_COMMIT="9d5abacac5359c0df09455fc7d0b7937317b3968"
GHDL_VERSION="v6.0.0"
VERILATOR_VERSION="v5.052"
TOP_SHA256="d24df1f959005e0f67887d2df5c8b4e1c7de727f87af330f80fdef8b4ba05e7d"
TB_SHA256="4430e23455d4fc15a0d5cad7959475f353f4c54b0cc109b9ca57aae9da001f0c"

printf '%s  %s\n' "$TOP_SHA256" "$SCRIPT_DIR/neorv32-act-top.vhd" "$TB_SHA256" "$SCRIPT_DIR/neorv32-act-tb.sv" |
  sha256sum -c -

mkdir -p "$INSTALL_DIR/bin"
INSTALL_DIR="$(cd "$INSTALL_DIR" && pwd)"
export PATH="$INSTALL_DIR/bin:$PATH"

# 1. GHDL, mcode backend, from source. It converts the VHDL processor to Verilog.
git clone --depth 1 --branch "$GHDL_VERSION" https://github.com/ghdl/ghdl.git "$INSTALL_DIR/ghdl-src"
(
  cd "$INSTALL_DIR/ghdl-src"
  mkdir build
  cd build
  ../configure --prefix="$INSTALL_DIR"
  make -j"$(nproc)"
  make install
)
rm -rf "$INSTALL_DIR/ghdl-src"

# 2. Verilator from source.
git clone --depth 1 --branch "$VERILATOR_VERSION" https://github.com/verilator/verilator.git "$INSTALL_DIR/verilator-src"
(
  cd "$INSTALL_DIR/verilator-src"
  autoconf
  ./configure --prefix="$INSTALL_DIR"
  make -j"$(nproc)"
  make install
)
rm -rf "$INSTALL_DIR/verilator-src"

# 3. NEORV32 at the pinned release.
git clone --depth 1 --branch "$NEORV32_TAG" "$NEORV32_REPO" "$INSTALL_DIR/neorv32"
if [ "$(git -C "$INSTALL_DIR/neorv32" rev-parse HEAD)" != "$NEORV32_COMMIT" ]; then
  echo "install-neorv32.sh: $NEORV32_TAG is not $NEORV32_COMMIT" >&2
  exit 1
fi

# 4. Convert the processor, configured by neorv32-act-top.vhd, to one Verilog module, as
#    NEORV32's own rtl/verilog flow does.
BUILD="$INSTALL_DIR/build"
mkdir -p "$BUILD"
cp "$SCRIPT_DIR/neorv32-act-top.vhd" "$SCRIPT_DIR/neorv32-act-tb.sv" "$BUILD/"
(
  cd "$BUILD"
  ghdl -i --std=08 --work=neorv32 --workdir=. "$INSTALL_DIR"/neorv32/rtl/core/*.vhd neorv32-act-top.vhd
  ghdl -m --std=08 --work=neorv32 --workdir=. neorv32_act_top
  ghdl synth --std=08 --work=neorv32 --workdir=. --out=verilog neorv32_act_top >neorv32_act_top.v
)

# 5. Verilate the testbench around it.
(
  cd "$BUILD"
  verilator --binary -O3 --x-assign fast --x-initial fast -Wno-fatal -Wno-lint -Wno-style \
    -j "$(nproc)" --top-module neorv32_act_tb --Mdir obj_dir neorv32-act-tb.sv neorv32_act_top.v
)

install -m 0755 "$BUILD/obj_dir/Vneorv32_act_tb" "$INSTALL_DIR/bin/neorv32-tb"
install -m 0755 "$SCRIPT_DIR/run-neorv32.sh" "$INSTALL_DIR/bin/run-neorv32.sh"
