///////////////////////////////////////////
// rv64i/ZvkKAT/Zvknhb-sha512.c
//
// SHA-512 with Zvknhb (and Zvkb for vrev8.v), checked against NIST CAVP known-answer vectors. The routine needs VLEN >= 256.
// Adapted from sha-test.c in riscv-code-samples (zvk-vector-crypto).
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
//
// Modified by David Harris, 2026, for the RISC-V Architectural Tests:
//  - Split from sha-test.c into an ACT C test per hash; the test logic is in lib/sha_test.h.
///////////////////////////////////////////

// ##### START_TEST_CONFIG #####
// REQUIRED_EXTENSIONS: ['I', 'M', 'Zicsr', 'Zve64x', 'Zvl256b', 'Zvknhb', 'Zvkb']
// params:
//   MXLEN: 64
// MARCH: rv64im_zicsr_zifencei_zve64x_zvl256b_zvknhb_zvkb
// NEEDS_SIGNATURE: false
// ##### END_TEST_CONFIG #####

#include "lib/zvknh_sha512.h"
#include "lib/sha_test.h"
#include "lib/vectors/sha512_vectors.h"

int main(void)
{
  sha_run_all(sha512_tests, ZVK_COUNT(sha512_tests), &sha512_param, "SHA-512");
  return 0;
}
