# rvmodel_macros.h
# SPDX-License-Identifier: Apache-2.0
# whisper-rv64-max with RAM above the Sv48 virtual address range.

// The RAM base address with bits 38:0 cleared
#define RVMODEL_VA_OFFSET 0x800000000000

#include "../whisper-rv64-max/rvmodel_macros.h"
