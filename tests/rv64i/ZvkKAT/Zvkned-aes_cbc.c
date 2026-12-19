///////////////////////////////////////////
// rv64i/ZvkKAT/Zvkned-aes_cbc.c
//
// AES-128-CBC and AES-256-CBC with Zvkned, checked against NIST CAVP known-answer vectors.
// Adapted from aes-cbc-test.c in riscv-code-samples (zvk-vector-crypto).
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
//
// Modified by David Harris, 2026, for the RISC-V Architectural Tests:
//  - Split from aes-cbc-test.c into an ACT C test; the test logic is in lib/aes_cbc_test.h.
///////////////////////////////////////////

// ##### START_TEST_CONFIG #####
// REQUIRED_EXTENSIONS: ['I', 'M', 'Zicsr', 'Zve32x', 'Zvl128b', 'Zvkned']
// params:
//   MXLEN: 64
// MARCH: rv64im_zicsr_zifencei_zve32x_zvl128b_zvkned
// NEEDS_SIGNATURE: false
// ##### END_TEST_CONFIG #####

#include "lib/aes_cbc_test.h"
#include "lib/vectors/aes_cbc_vectors.h"

int main(void)
{
  aes_cbc_run_all(aes_cbc_tests, ZVK_COUNT(aes_cbc_tests));
  return 0;
}
