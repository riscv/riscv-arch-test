// aes_cbc_test.h
// AES-CBC encryption and decryption with Zvkned, checked against NIST known-answer vectors.
// Adapted from aes-cbc-test.c in riscv-code-samples (zvk-vector-crypto).
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
//
// Modified by David Harris, 2026, for the RISC-V Architectural Tests:
//  - Test logic moved into this header; the vectors come from lib/vectors/aes_cbc_vectors.h, a subset of the NIST CAVP files.
//  - Runs as an ACT C test: no C library, and a failure prints an RVCP Test Info line naming the vector.
//  - Key and IV are 16-byte aligned, and the CBC chaining XORs 64 bits at a time.

#ifndef AES_CBC_TEST_H
#define AES_CBC_TEST_H

#include "zvk_test.h"
#include "zvkned.h"

struct aes_cbc_test
{
  const char *name; // NIST response file and record
  int keylen;
  bool encrypt;
  int len;
  __attribute__((aligned(16))) uint8_t key[32];
  __attribute__((aligned(16))) uint8_t iv[16];
  const uint8_t *plaintext;
  const uint8_t *ciphertext;
};

__attribute__((aligned(16))) static uint8_t aes_cbc_input[256];
__attribute__((aligned(16))) static uint8_t aes_cbc_output[256];

static void aes_cbc_block(const struct aes_cbc_test *t, const uint8_t *in, uint8_t *out)
{
  if (t->keylen == 128)
  {
    if (t->encrypt)
      zvkned_aes128_encode_vv(out, in, 16, t->key);
    else
      zvkned_aes128_decode_rk_vv(out, in, 16, t->key);
  }
  else
  {
    if (t->encrypt)
      zvkned_aes256_encode_vv(out, in, 16, t->key);
    else
      zvkned_aes256_decode_rk_vv(out, in, 16, t->key);
  }
}

static int aes_cbc_run(const struct aes_cbc_test *t)
{
  const uint64_t *iv = (const uint64_t *)t->iv;
  const uint8_t *expected = t->encrypt ? t->ciphertext : t->plaintext;
  uint64_t *in = (uint64_t *)aes_cbc_input;
  uint64_t *out = (uint64_t *)aes_cbc_output;

  ZVK_ASSERT(t->len % 16 == 0 && t->len <= (int)sizeof(aes_cbc_input));
  ZVK_ASSERT(t->keylen == 128 || t->keylen == 256);
  // Copy the input, to leave the test data intact.
  memcpy(aes_cbc_input, t->encrypt ? t->plaintext : t->ciphertext, t->len);

  // Encryption XORs the previous ciphertext block into the input; decryption XORs it into the output.
  for (int i = 0; i < t->len / 16; i++)
  {
    if (t->encrypt)
    {
      in[0] ^= iv[0];
      in[1] ^= iv[1];
      iv = out;
    }
    aes_cbc_block(t, (const uint8_t *)in, (uint8_t *)out);
    if (!t->encrypt)
    {
      out[0] ^= iv[0];
      out[1] ^= iv[1];
      iv = in;
    }
    in += 2;
    out += 2;
  }
  return memcmp(aes_cbc_output, expected, t->len);
}

static void aes_cbc_run_all(const struct aes_cbc_test *tests, size_t n)
{
  for (size_t i = 0; i < n; i++)
  {
    if (aes_cbc_run(&tests[i]) != 0)
      zvk_fail("AES-%d-CBC %s vector %d failed: %s\n", tests[i].keylen, tests[i].encrypt ? "encrypt" : "decrypt",
               (int)i, tests[i].name);
  }
}

#endif // AES_CBC_TEST_H
