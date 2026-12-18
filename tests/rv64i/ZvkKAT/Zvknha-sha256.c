///////////////////////////////////////////
// rv64i/ZvkKAT/Zvknha-sha256.c
//
// SHA-256 with Zvknha or Zvknhb (and Zvkb for vrev8.v), checked against NIST CAVP known-answer vectors.
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
///////////////////////////////////////////

// ##### START_TEST_CONFIG #####
// REQUIRED_EXTENSIONS: ['I', 'M', 'Zicsr', 'U', 'Zve32x', 'Zvl128b', ['Zvknha', 'Zvknhb'], 'Zvkb']
// params:
//   MXLEN: 64
// MARCH: rv64im_zicsr_zifencei_zve32x_zvl128b_zvknha_zvkb
// NEEDS_SIGNATURE: false
// ##### END_TEST_CONFIG #####

#include "lib/zvknh_sha256.h"
#include "lib/sha_test.h"
#include "lib/vectors/sha256_vectors.h"

int main(void)
{
  tsbi_goto_umode();
  sha_run_all(sha256_tests, ZVK_COUNT(sha256_tests), &sha256_param, "SHA-256");
  return 0;
}
