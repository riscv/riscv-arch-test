#!/usr/bin/env bash
# Copyright (c) 2026, Harvey Mudd College
# SPDX-License-Identifier: Apache-2.0 WITH SHL-2.1
# Build the XiangShan Kunminghu V2 difftest emulator (Verilator).
# Usage: install-xiangshan.sh <install-dir>
# Cache key derives from sha256(this file); bump the pins below to invalidate.
#
# Needs a JDK 11 or newer on PATH (mill), clang, and about 24 GB of memory for Chisel elaboration.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

INSTALL_DIR="${1:?Usage: install-xiangshan.sh <install-dir>}"
XIANGSHAN_REPO="https://github.com/OpenXiangShan/XiangShan.git"
XIANGSHAN_COMMIT="f2145ad6dd8cd2568711123c28ea5859ef1a60f6" # kunminghu-v2
MILL_VERSION="0.12.3"
VERILATOR_VERSION="v5.036"

mkdir -p "$INSTALL_DIR/bin"

# 1. Verilator from source
git clone --depth 1 --branch "$VERILATOR_VERSION" https://github.com/verilator/verilator.git "$INSTALL_DIR/verilator-src"
(
  cd "$INSTALL_DIR/verilator-src"
  autoconf
  ./configure --prefix="$INSTALL_DIR"
  make -j"$(nproc)"
  make install
)
rm -rf "$INSTALL_DIR/verilator-src"

# 2. mill, at the version XiangShan pins in .mill-version
curl -fsSL -o "$INSTALL_DIR/bin/mill" \
  "https://repo1.maven.org/maven2/com/lihaoyi/mill-dist/$MILL_VERSION/mill-dist-$MILL_VERSION.jar"
chmod +x "$INSTALL_DIR/bin/mill"
export PATH="$INSTALL_DIR/bin:$PATH"

# 3. XiangShan and its submodules at the pinned commit
git init "$INSTALL_DIR/XiangShan"
(
  cd "$INSTALL_DIR/XiangShan"
  git remote add origin "$XIANGSHAN_REPO"
  git fetch --depth 1 origin "$XIANGSHAN_COMMIT"
  git checkout FETCH_HEAD
  make init
)

# 4. Elaborate KunminghuV2Config and build the single-threaded emulator. KunminghuV2Config is the
#    Kunminghu V2 system (CHI bus and OpenLLC); the cache-block management instructions are only
#    enabled on CHI configurations ("def HasCMO = coreParams.HasCMO && p(EnableCHI)"). The
#    Makefile's default OPT_FAST contains a clang-only flag, so the C++ is compiled with clang. It is
#    also linked with clang: Verilator links with g++ by default, which fails when clang compiled
#    against a newer libstdc++ than g++ links (undefined std::__glibcxx_assert_fail).
(
  cd "$INSTALL_DIR/XiangShan"
  NOOP_HOME="$PWD" make emu CONFIG=KunminghuV2Config EMU_THREADS=0 CXX=clang++ LINK=clang++ -j"$(nproc)"
)
cp -L "$INSTALL_DIR/XiangShan/build/emu" "$INSTALL_DIR/bin/emu"
install -m 0755 "$SCRIPT_DIR/run-xiangshan.sh" "$INSTALL_DIR/bin/run-xiangshan.sh"
