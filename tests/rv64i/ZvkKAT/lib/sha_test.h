// sha_test.h
// SHA-256 and SHA-512 with Zvknha/Zvknhb, checked against NIST known-answer vectors.
// Include zvknh_sha256.h or zvknh_sha512.h first.
// Adapted from sha-test.c in riscv-code-samples (zvk-vector-crypto).
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
//
// Modified by David Harris, 2026, for the RISC-V Architectural Tests:
//  - Test logic moved into this header; the vectors come from lib/vectors/sha{256,512}_vectors.h, a subset of the NIST CAVP files.
//  - Runs as an ACT C test: no C library, and a failure prints an RVCP Test Info line naming the vector.
//  - The SHA-256 and SHA-512 routines are in separate headers, because the SHA-512 one needs Zve64x.

#ifndef SHA_TEST_H
#define SHA_TEST_H

#include "zvk_test.h"

struct sha_test
{
  const char *name; // NIST response file and record
  int msglen;
  const uint8_t *msg;
  uint8_t md[64];
};

typedef void (*sha_block_t)(uint8_t *hash, const void *block, const void *round_constants);

struct sha_param
{
  int digest_size;
  int block_size;
  int size_field_len;
  const void *initial_hash;
  int initial_hash_size;
  const void *round_constants;
  sha_block_t block;
};

#ifdef ZVKNH_SHA256_H
static const struct sha_param sha256_param = {
    sha256_digest_size,         sha256_block_size,     8, kSha256InitialHash, sizeof(kSha256InitialHash),
    kSha256RoundConstants,      sha256_block,
};

#endif

#ifdef ZVKNH_SHA512_H
static const struct sha_param sha512_param = {
    sha512_digest_size,         sha512_block_size,     16, kSha512InitialHash, sizeof(kSha512InitialHash),
    kSha512RoundConstants,      sha512_block,
};
#endif

// Large enough for SHA-512: a 64-byte digest and two 128-byte blocks.
__attribute__((aligned(16))) static uint8_t sha_hash[64];
__attribute__((aligned(16))) static uint8_t sha_buf[256];

// Convert the "native" order of the hash words to the NIST order and endianness.
static void final_bswap_32(uint32_t *h)
{
  uint32_t f = zvk_bswap32(h[0]), e = zvk_bswap32(h[1]), b = zvk_bswap32(h[2]), a = zvk_bswap32(h[3]);
  uint32_t hh = zvk_bswap32(h[4]), g = zvk_bswap32(h[5]), d = zvk_bswap32(h[6]), c = zvk_bswap32(h[7]);
  h[0] = a;
  h[1] = b;
  h[2] = c;
  h[3] = d;
  h[4] = e;
  h[5] = f;
  h[6] = g;
  h[7] = hh;
}

static void final_bswap_64(uint64_t *h)
{
  uint64_t f = zvk_bswap64(h[0]), e = zvk_bswap64(h[1]), b = zvk_bswap64(h[2]), a = zvk_bswap64(h[3]);
  uint64_t hh = zvk_bswap64(h[4]), g = zvk_bswap64(h[5]), d = zvk_bswap64(h[6]), c = zvk_bswap64(h[7]);
  h[0] = a;
  h[1] = b;
  h[2] = c;
  h[3] = d;
  h[4] = e;
  h[5] = f;
  h[6] = g;
  h[7] = hh;
}

static int sha_run(const struct sha_test *t, const struct sha_param *p)
{
  int len = t->msglen;
  const uint8_t *block = t->msg;
  int padding;
  uint64_t bits;

  memcpy(sha_hash, p->initial_hash, p->initial_hash_size);
  while (len >= p->block_size)
  {
    p->block(sha_hash, block, p->round_constants);
    block += p->block_size;
    len -= p->block_size;
  }

  // Pad the last block: a 1 bit, zeros, and the message length in bits.
  memcpy(sha_buf, block, len);
  sha_buf[len++] = 0x80;
  padding = p->block_size - len;
  if (padding < p->size_field_len)
    padding += p->block_size;
  padding -= p->size_field_len;
  memset(&sha_buf[len], 0, padding);
  len += padding;
  if (p->size_field_len == 16)
  {
    // The message length always fits in the low 64 bits.
    memset(&sha_buf[len], 0, 8);
    len += 8;
  }
  bits = zvk_bswap64(8 * (uint64_t)t->msglen);
  memcpy(&sha_buf[len], &bits, 8);
  len += 8;

  p->block(sha_hash, sha_buf, p->round_constants);
  if (len > p->block_size)
    p->block(sha_hash, sha_buf + p->block_size, p->round_constants);

  if (p->size_field_len == 8)
    final_bswap_32((uint32_t *)sha_hash);
  else
    final_bswap_64((uint64_t *)sha_hash);
  return memcmp(t->md, sha_hash, p->digest_size);
}

static void sha_run_all(const struct sha_test *tests, size_t n, const struct sha_param *p, const char *name)
{
  for (size_t i = 0; i < n; i++)
  {
    if (sha_run(&tests[i], p) != 0)
      zvk_fail("%s vector %d failed: %s\n", name, (int)i, tests[i].name);
  }
}

#endif // SHA_TEST_H
