// zvk_test.h
// Support code for the vector crypto known-answer tests in ZvkKAT
// SPDX-License-Identifier: Apache-2.0
//
// The tests run in U-mode, link without a C library, and report through rvtest_pass
// and rvtest_fail like other ACT tests. This header supplies the few library functions
// they use. The compiler may also emit calls to memcpy and memset for structure copies,
// so those are defined with external linkage.

#ifndef ZVK_TEST_H
#define ZVK_TEST_H

#include <stdarg.h>

#include "riscv_arch_test_c.h"

int vprintf(const char *fmt, va_list ap);

void *memcpy(void *dest, const void *src, size_t n)
{
  uint8_t *d = dest;
  const uint8_t *s = src;
  while (n-- != 0)
  {
    *d++ = *s++;
  }
  return dest;
}

void *memset(void *dest, int c, size_t n)
{
  uint8_t *d = dest;
  while (n-- != 0)
  {
    *d++ = (uint8_t)c;
  }
  return dest;
}

int memcmp(const void *a, const void *b, size_t n)
{
  const uint8_t *x = a;
  const uint8_t *y = b;
  for (; n != 0; n--, x++, y++)
  {
    if (*x != *y)
    {
      return *x < *y ? -1 : 1;
    }
  }
  return 0;
}

// Byte swaps written out, because __builtin_bswap* calls libgcc without Zbb.
static inline uint32_t zvk_bswap32(uint32_t x)
{
  return (x >> 24) | ((x >> 8) & 0xff00) | ((x << 8) & 0xff0000) | (x << 24);
}

static inline uint64_t zvk_bswap64(uint64_t x)
{
  return ((uint64_t)zvk_bswap32((uint32_t)x) << 32) | zvk_bswap32((uint32_t)(x >> 32));
}

// Report a failure. Printing goes through RVMODEL_IO_WRITE_STR, which may need M-mode,
// so switch to M-mode first.
static void __attribute__((noreturn, format(printf, 1, 2))) zvk_fail(const char *fmt, ...)
{
  va_list ap;
  tsbi_goto_mmode();
  va_start(ap, fmt);
  vprintf(fmt, ap);
  va_end(ap);
  rvtest_fail();
}

#define ZVK_ASSERT(cond)                                                                 \
  do                                                                                     \
  {                                                                                      \
    if (!(cond))                                                                         \
    {                                                                                    \
      zvk_fail("%s:%d: assertion failed: %s\n", __FILE__, __LINE__, #cond);              \
    }                                                                                    \
  } while (0)

#define ZVK_COUNT(a) (sizeof(a) / sizeof((a)[0]))

#endif // ZVK_TEST_H
