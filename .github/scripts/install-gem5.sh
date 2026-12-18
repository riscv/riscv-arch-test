#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Install the gem5 simulator from source
# Usage: install-gem5.sh <install-dir>
# Update GEM5_COMMIT to rebuild with a newer version (cache key is derived from this script's hash).
# When GEM5_COMMIT changes, check config/gem5 against the extensions and behavior of the new commit.

set -euo pipefail

INSTALL_DIR="${1:?Usage: install-gem5.sh <install-dir>}"
GEM5_COMMIT="5d105c6ee92ac035ccc55cc8fd40c1aafc632440"

git init gem5
cd gem5
git fetch --depth 1 https://github.com/gem5/gem5.git "$GEM5_COMMIT"
git checkout FETCH_HEAD
scons build/RISCV/gem5.opt --ignore-style -j"$(nproc)"
cd ..
mkdir -p "$INSTALL_DIR/bin"
# Debug symbols make up most of the binary; the --debug-flags trace does not need them.
strip -o "$INSTALL_DIR/bin/gem5.opt" gem5/build/RISCV/gem5.opt
