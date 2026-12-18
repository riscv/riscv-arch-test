///////////////////////////////////////////
// rv64i/ZvkKAT/Zvkned-aes_cbc.c
//
// AES-128-CBC and AES-256-CBC with Zvkned, checked against NIST CAVP known-answer vectors.
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
///////////////////////////////////////////

// ##### START_TEST_CONFIG #####
// REQUIRED_EXTENSIONS: ['I', 'M', 'Zicsr', 'U', 'Zve32x', 'Zvl128b', 'Zvkned']
// params:
//   MXLEN: 64
// MARCH: rv64im_zicsr_zifencei_zve32x_zvl128b_zvkned
// NEEDS_SIGNATURE: false
// ##### END_TEST_CONFIG #####

#include "lib/aes_cbc_test.h"
#include "lib/vectors/aes_cbc_vectors.h"

int main(void)
{
  tsbi_goto_umode();
  aes_cbc_run_all(aes_cbc_tests, ZVK_COUNT(aes_cbc_tests));
  return 0;
}
