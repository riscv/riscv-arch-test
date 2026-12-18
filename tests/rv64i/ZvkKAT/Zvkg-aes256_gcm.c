///////////////////////////////////////////
// rv64i/ZvkKAT/Zvkg-aes256_gcm.c
//
// AES-256-GCM with Zvkned and Zvkg, checked against NIST CAVP known-answer vectors.
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
///////////////////////////////////////////

// ##### START_TEST_CONFIG #####
// REQUIRED_EXTENSIONS: ['I', 'M', 'Zicsr', 'U', 'Zve32x', 'Zvl128b', 'Zvkned', 'Zvkg']
// params:
//   MXLEN: 64
// MARCH: rv64im_zicsr_zifencei_zve32x_zvl128b_zvkned_zvkg
// NEEDS_SIGNATURE: false
// ##### END_TEST_CONFIG #####

#include "lib/aes_gcm_test.h"
#include "lib/vectors/aes256_gcm_vectors.h"

int main(void)
{
  tsbi_goto_umode();
  aes_gcm_run_all(aes256_gcm_tests, ZVK_COUNT(aes256_gcm_tests));
  return 0;
}
