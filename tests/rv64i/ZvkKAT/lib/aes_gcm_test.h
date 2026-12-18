// aes_gcm_test.h
// AES-GCM authenticated encryption and decryption with Zvkned and Zvkg, checked against
// NIST known-answer vectors. The vector arrays are 16-byte aligned, so whole blocks are
// passed to the routines in place.
// Adapted from aes-gcm-test.c in riscv-code-samples (zvk-vector-crypto).
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
//
// Modified by David Harris, 2026, for the RISC-V Architectural Tests:
//  - Test logic moved into this header; the vectors come from lib/vectors/aes{128,256}_gcm_vectors.h, a subset of the NIST CAVP files.
//  - Runs as an ACT C test: no C library, and a failure prints an RVCP Test Info line naming the vector.
//  - GHASH uses only Zvkg; the Zvbc version is removed.
//  - CTR mode and GHASH work on whole 16-byte-aligned blocks, the counter is incremented in place, and the length block is built without byte swaps.

#ifndef AES_GCM_TEST_H
#define AES_GCM_TEST_H

#include "zvk_test.h"
#include "zvkg.h"
#include "zvkned.h"

struct aes_gcm_test
{
  const char *name; // NIST response file and record
  int keylen;
  bool encrypt;
  bool expect_fail;
  int ivlen;
  int ctlen;
  int aadlen;
  int taglen;
  __attribute__((aligned(16))) uint8_t key[32];
  const uint8_t *iv;
  const uint8_t *ct;
  const uint8_t *aad;
  const uint8_t *tag;
  const uint8_t *pt;
};

typedef union
{
  uint64_t dwords[2];
  uint8_t bytes[16];
} __attribute__((aligned(16))) uint128;

__attribute__((aligned(16))) static uint8_t aes_gcm_buf[1024];

static void encrypt_single(uint8_t *out, const uint8_t *in, const uint8_t *key, int keylen)
{
  if (keylen == 128)
    zvkned_aes128_encode_vv(out, in, 16, key);
  else
    zvkned_aes256_encode_vv(out, in, 16, key);
}

// Y = (Y ^ X) * H in GF(2^128) for each 16-byte block X of data, zero-padding the last one.
// data must be 16-byte aligned.
static void ghash_bytes(uint128 *Y, const uint8_t *data, int len, const uint128 *H)
{
  uint128 X;
  for (; len >= 16; data += 16, len -= 16)
    zvkg_ghash(Y->dwords, (const uint64_t *)data, H->dwords);
  if (len > 0)
  {
    X.dwords[0] = 0;
    X.dwords[1] = 0;
    memcpy(&X, data, len);
    zvkg_ghash(Y->dwords, X.dwords, H->dwords);
  }
}

// Y = (Y ^ ([a]_64 || [b]_64)) * H, with the bit lengths big-endian. They are below 2^32.
static void ghash_lengths(uint128 *Y, uint32_t a, uint32_t b, const uint128 *H)
{
  uint128 X;
  X.dwords[0] = 0;
  X.dwords[1] = 0;
  X.bytes[4] = a >> 24;
  X.bytes[5] = a >> 16;
  X.bytes[6] = a >> 8;
  X.bytes[7] = a;
  X.bytes[12] = b >> 24;
  X.bytes[13] = b >> 16;
  X.bytes[14] = b >> 8;
  X.bytes[15] = b;
  zvkg_ghash(Y->dwords, X.dwords, H->dwords);
}

// Increment the big-endian 32-bit counter in the last word of the counter block.
static void inc32(uint128 *cb)
{
  for (int j = 15; j >= 12; j--)
  {
    if (++cb->bytes[j] != 0)
      break;
  }
}

static int aes_gcm_run(const struct aes_gcm_test *t)
{
  uint128 Y, ICB, H, tag, ks, d;
  const uint8_t *xordata = t->encrypt ? t->pt : t->ct;

  ZVK_ASSERT(t->keylen == 128 || t->keylen == 256);
  ZVK_ASSERT(t->ctlen <= (int)sizeof(aes_gcm_buf));
  ZVK_ASSERT(t->taglen <= (int)sizeof(tag));

  // H = ENC(K, 0)
  H.dwords[0] = 0;
  H.dwords[1] = 0;
  encrypt_single(H.bytes, H.bytes, t->key, t->keylen);

  // ICB = IV || 0^31 || 1 for a 96-bit IV, otherwise GHASH(IV || 0^64 || [len(IV)]_64)
  ICB.dwords[0] = 0;
  ICB.dwords[1] = 0;
  if (t->ivlen == 12)
  {
    memcpy(&ICB, t->iv, 12);
    ICB.bytes[15] = 1;
  }
  else
  {
    ghash_bytes(&ICB, t->iv, t->ivlen, &H);
    ghash_lengths(&ICB, 0, 8 * t->ivlen, &H);
  }

  // The initial counter block encrypts the tag; the data starts at the next counter value.
  encrypt_single(tag.bytes, ICB.bytes, t->key, t->keylen);
  inc32(&ICB);

  // CTR mode: out = in ^ ENC(K, counter) a block at a time. The copies handle a partial last block.
  for (int i = 0; i < t->ctlen; i += 16)
  {
    int n = t->ctlen - i < 16 ? t->ctlen - i : 16;
    encrypt_single(ks.bytes, ICB.bytes, t->key, t->keylen);
    memcpy(&d, &xordata[i], n);
    d.dwords[0] ^= ks.dwords[0];
    d.dwords[1] ^= ks.dwords[1];
    memcpy(&aes_gcm_buf[i], &d, n);
    inc32(&ICB);
  }

  // The tag is ENC(K, ICB) ^ GHASH(A || C || [len(A)]_64 || [len(C)]_64).
  Y.dwords[0] = 0;
  Y.dwords[1] = 0;
  ghash_bytes(&Y, t->aad, t->aadlen, &H);
  ghash_bytes(&Y, t->encrypt ? aes_gcm_buf : t->ct, t->ctlen, &H);
  ghash_lengths(&Y, 8 * t->aadlen, 8 * t->ctlen, &H);
  tag.dwords[0] ^= Y.dwords[0];
  tag.dwords[1] ^= Y.dwords[1];

  // A decryption vector marked FAIL must not authenticate.
  if ((memcmp(&tag, t->tag, t->taglen) != 0) != t->expect_fail)
    return 1;
  if (t->expect_fail || t->ctlen == 0)
    return 0;
  return memcmp(aes_gcm_buf, t->encrypt ? t->ct : t->pt, t->ctlen);
}

static void aes_gcm_run_all(const struct aes_gcm_test *tests, size_t n)
{
  for (size_t i = 0; i < n; i++)
  {
    if (aes_gcm_run(&tests[i]) != 0)
      zvk_fail("AES-%d-GCM %s vector %d failed: %s\n", tests[i].keylen, tests[i].encrypt ? "encrypt" : "decrypt",
               (int)i, tests[i].name);
  }
}

#endif // AES_GCM_TEST_H
