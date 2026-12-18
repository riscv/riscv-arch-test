///////////////////////////////////////////
// rv64i/ZvkKAT/Zvksed-sm4.c
//
// SM4 encryption and decryption with Zvksed, checked against the GB/T 32907-2016 example.
// Adapted from sm4-test.c in riscv-code-samples (zvk-vector-crypto) by Rivos Inc.
// The example's two 1,000,000-iteration cases are left out to keep the run time short.
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
///////////////////////////////////////////

// ##### START_TEST_CONFIG #####
// REQUIRED_EXTENSIONS: ['I', 'M', 'Zicsr', 'U', 'Zve32x', 'Zvl128b', 'Zvksed']
// params:
//   MXLEN: 64
// MARCH: rv64im_zicsr_zifencei_zve32x_zvl128b_zvksed
// NEEDS_SIGNATURE: false
// ##### END_TEST_CONFIG #####

#include "lib/zvk_test.h"
#include "lib/zvksed.h"
#include "lib/vectors/sm4_vectors.h"

struct sm4_test
{
  const uint32_t *message;
  const uint32_t *output;
  bool encrypt;
};

static const struct sm4_test sm4_tests[] = {
    {gbt32907m1, gbt32907e1, true},
    {gbt32907e1, gbt32907m1, false},
};

__attribute__((aligned(16))) static uint32_t buf[SM4_BLOCK_SIZE];

int main(void)
{
  tsbi_goto_umode();
  for (size_t i = 0; i < ZVK_COUNT(sm4_tests); i++)
  {
    const struct sm4_test *t = &sm4_tests[i];
    if (t->encrypt)
    {
      zvksed_sm4_encode_vv(buf, t->message, sizeof(buf), gbt32907k1);
    }
    else
    {
      zvksed_sm4_decode_vv(buf, t->message, sizeof(buf), gbt32907k1);
    }
    if (memcmp(buf, t->output, sizeof(buf)) != 0)
    {
      zvk_fail("SM4 test %d failed\n", (int)i);
    }
  }
  return 0;
}
