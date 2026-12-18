///////////////////////////////////////////
// rv64i/ZvkKAT/Zvksh-sm3.c
//
// SM3 hashing with Zvksh, checked against the GB/T 32905-2016 and GB/T 32918-2016 examples.
// Adapted from sm3-test.c in riscv-code-samples (zvk-vector-crypto). The routine needs VLEN >= 256.
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
///////////////////////////////////////////

// ##### START_TEST_CONFIG #####
// REQUIRED_EXTENSIONS: ['I', 'M', 'Zicsr', 'Zifencei', 'U', 'Zve32x', 'Zvl256b', 'Zvksh']
// MARCH: rv64im_zicsr_zifencei_zve32x_zvl256b_zvksh
// NEEDS_SIGNATURE: false
// ##### END_TEST_CONFIG #####

#include "lib/zvk_test.h"
#include "lib/zvksh.h"

struct sm3_test_vector
{
  const uint32_t *message;
  const uint32_t *expected;
  size_t message_len;
};

#include "lib/vectors/sm3_vectors.h"

__attribute__((aligned(16))) static uint32_t buf[128];

// Append the 1 bit, zeros and the 64-bit big-endian message length in bits.
static size_t sm3_pad(uint8_t *output, const uint8_t *input, size_t len)
{
  uint64_t blen = 8 * (uint64_t)len;
  size_t padding;
  uint32_t word;

  memset(output, 0, sizeof(buf));
  memcpy(output, input, len);
  output[len++] |= 0x80;
  padding = 64 - (len % 64);
  if (padding < sizeof(uint64_t))
    padding += 64;
  len += padding;
  word = zvk_bswap32((uint32_t)(blen >> 32));
  memcpy(output + len - 8, &word, 4);
  word = zvk_bswap32((uint32_t)blen);
  memcpy(output + len - 4, &word, 4);
  return len;
}

int main(void)
{
  tsbi_goto_umode();
  for (size_t i = 0; i < ZVK_COUNT(sm3_test_vectors); i++)
  {
    const struct sm3_test_vector *v = &sm3_test_vectors[i];
    ZVK_ASSERT(v->message_len + 128 < sizeof(buf));
    size_t len = sm3_pad((uint8_t *)buf, (const uint8_t *)v->message, v->message_len);
    zvksh_sm3_encode_vv(buf, buf, len);
    if (memcmp(buf, v->expected, 32) != 0)
      zvk_fail("SM3 vector %d failed\n", (int)i);
  }
  return 0;
}
