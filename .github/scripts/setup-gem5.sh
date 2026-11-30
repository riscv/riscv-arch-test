#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Set up the environment for gem5 after install / cache restore
# Usage: setup-gem5.sh <install-dir>

set -euo pipefail

INSTALL_DIR="${1:?Usage: setup-gem5.sh <install-dir>}"

export GEM5="$INSTALL_DIR/bin"
echo "$INSTALL_DIR/bin" >>"$GITHUB_PATH"
echo "GEM5=$INSTALL_DIR" >>"$GITHUB_ENV"
