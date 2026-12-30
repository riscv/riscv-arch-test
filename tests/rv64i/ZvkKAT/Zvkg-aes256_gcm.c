///////////////////////////////////////////
// rv64i/ZvkKAT/Zvkg-aes256_gcm.c
//
// AES-256-GCM with Zvkned and Zvkg, checked against NIST CAVP known-answer vectors.
// Adapted from aes-gcm-test.c in riscv-code-samples (zvk-vector-crypto).
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
//
// Modified by David Harris, 2026, for the RISC-V Architectural Tests:
//  - Split from aes-gcm-test.c into an ACT C test per key size; the test logic is in lib/aes_gcm_test.h.
///////////////////////////////////////////

// ##### START_TEST_CONFIG #####
// REQUIRED_EXTENSIONS: ['I', 'M', 'Zicsr', 'Zve32x', 'Zvl128b', 'Zvkned', 'Zvkg']
// params:
//   MXLEN: 64
// MARCH: rv64im_zicsr_zifencei_zve32x_zvl128b_zvkned_zvkg
// NEEDS_SIGNATURE: false
// ##### END_TEST_CONFIG #####

#include "lib/aes_gcm_test.h"
#include "lib/vectors/aes256_gcm_vectors.h"

int main(void)
{
  aes_gcm_run_all(aes256_gcm_tests, ZVK_COUNT(aes256_gcm_tests));
  return 0;
}
