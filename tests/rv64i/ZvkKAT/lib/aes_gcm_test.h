// aes_gcm_test.h
// AES-GCM authenticated encryption and decryption with Zvkned and Zvkg, checked against
// NIST known-answer vectors. Adapted from aes-gcm-test.c in riscv-code-samples
// (zvk-vector-crypto), using only the Zvkg GHASH (the original also checks a Zvbc version).
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0

#ifndef AES_GCM_TEST_H
#define AES_GCM_TEST_H

#include "zvk_test.h"
#include "zvkg.h"
#include "zvkned.h"

#define ZVK_MIN(a, b) ((a) < (b) ? (a) : (b))

struct aes_gcm_test
{
  int keylen;
  bool encrypt;
  bool expect_fail;
  int ivlen;
  int ctlen;
  int aadlen;
  int taglen;
  uint8_t key[32];
  const uint8_t *iv;
  const uint8_t *ct;
  const uint8_t *aad;
  const uint8_t *tag;
  const uint8_t *pt;
};

typedef union
{
  uint64_t dwords[2];
  uint32_t words[4];
  uint8_t bytes[16];
} uint128;

__attribute__((aligned(16))) static uint8_t aes_gcm_buf[1024];

// Y = (Y ^ X) * H in GF(2^128)
static void ghash(uint128 *Y, const uint128 *X, const uint128 *H)
{
  zvkg_ghash(&Y->dwords[0], &X->dwords[0], &H->dwords[0]);
}

static void encrypt_single(uint8_t *out, const uint8_t *in, const uint8_t *key, int keylen)
{
  if (keylen == 128)
    zvkns_aes128_encode_vv(out, in, 16, key);
  else
    zvkns_aes256_encode_vv(out, in, 16, key);
}

// GHASH a buffer of len bytes, padding the last block with zeros.
static void ghash_bytes(uint128 *Y, const uint8_t *data, int len, const uint128 *H)
{
  uint128 X;
  while (len > 0)
  {
    memset(&X, 0, sizeof(X));
    memcpy(&X, data, ZVK_MIN(len, 16));
    ghash(Y, &X, H);
    data += 16;
    len -= 16;
  }
}

static void prepare_icb(uint128 *ICB, const uint128 *H, const uint8_t *iv, int ivlen)
{
  uint128 X;

  // ICB = IV || 0^31 || 1 for a 96-bit IV
  if (ivlen == 12)
  {
    memcpy(&ICB->words[0], iv, ivlen);
    ICB->words[3] = 0;
    ICB->bytes[15] = 1;
    return;
  }
  // Otherwise ICB = GHASH(IV padded to a block || 0^64 || [len(IV)]_64)
  memset(ICB, 0, sizeof(*ICB));
  ghash_bytes(ICB, iv, ivlen, H);
  X.dwords[0] = 0;
  X.dwords[1] = zvk_bswap64(8 * (uint64_t)ivlen);
  ghash(ICB, &X, H);
}

static int aes_gcm_run(const struct aes_gcm_test *t)
{
  uint128 temp, Y, ICB, H, tag;
  const uint8_t *xordata = t->encrypt ? t->pt : t->ct;
  uint32_t counter;
  int rc;

  ZVK_ASSERT(t->keylen == 128 || t->keylen == 256);
  ZVK_ASSERT(t->ctlen + 16 <= (int)sizeof(aes_gcm_buf));
  ZVK_ASSERT(t->taglen <= (int)sizeof(tag));

  // H = ENC(K, 0)
  memset(&temp, 0, sizeof(temp));
  encrypt_single(&H.bytes[0], &temp.bytes[0], t->key, t->keylen);
  prepare_icb(&ICB, &H, t->iv, t->ivlen);

  // The initial counter block encrypts the tag; the data starts at the next counter value.
  tag = ICB;
  counter = zvk_bswap32(ICB.words[3]);
  ICB.words[3] = zvk_bswap32(++counter);

  memset(&Y, 0, sizeof(Y));
  ghash_bytes(&Y, t->aad, t->aadlen, &H);

  for (int i = 0; i < t->ctlen; i += 16)
  {
    int n = ZVK_MIN(t->ctlen - i, 16);
    if (!t->encrypt)
      ghash_bytes(&Y, &xordata[i], n, &H);
    encrypt_single(&aes_gcm_buf[i], &ICB.bytes[0], t->key, t->keylen);
    for (int j = 0; j < n; j++)
      aes_gcm_buf[i + j] ^= xordata[i + j];
    if (t->encrypt)
      ghash_bytes(&Y, &aes_gcm_buf[i], n, &H);
    ICB.words[3] = zvk_bswap32(++counter);
  }
  temp.dwords[0] = zvk_bswap64(8 * (uint64_t)t->aadlen);
  temp.dwords[1] = zvk_bswap64(8 * (uint64_t)t->ctlen);
  ghash(&Y, &temp, &H);

  encrypt_single(&tag.bytes[0], &tag.bytes[0], t->key, t->keylen);
  tag.dwords[0] ^= Y.dwords[0];
  tag.dwords[1] ^= Y.dwords[1];

  // A decryption vector marked FAIL must not authenticate.
  rc = memcmp(&tag, t->tag, t->taglen);
  if ((rc != 0) != t->expect_fail)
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
      zvk_fail("AES-%d-GCM %s vector %d failed\n", tests[i].keylen, tests[i].encrypt ? "encrypt" : "decrypt",
               (int)i);
  }
}

#endif // AES_GCM_TEST_H
