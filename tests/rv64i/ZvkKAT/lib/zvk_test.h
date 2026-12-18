// zvk_test.h
// Support code for the vector crypto known-answer tests in ZvkKAT
// SPDX-License-Identifier: Apache-2.0
//
// The tests run in the lowest privilege mode the DUT supports, where the C startup code
// leaves main, link without a C library, and report through rvtest_pass and rvtest_fail
// like other ACT tests. This header supplies the few library functions
// they use. The compiler may also emit calls to memcpy and memset for structure copies,
// so those are defined with external linkage.
//
// ACT compiles C tests at -O0, where byte-at-a-time C loops would cost far more
// instructions than the crypto routines under test. So the memory and byte-swap helpers
// are written in assembly: they move 8 bytes at a time when both pointers are 8-byte
// aligned, and fall back to bytes otherwise, so they never make a misaligned access.

#ifndef ZVK_TEST_H
#define ZVK_TEST_H

#include <stdarg.h>

#include "riscv_arch_test_c.h"

int vprintf(const char *fmt, va_list ap);

void *memcpy(void *dest, const void *src, size_t n);
void *memset(void *dest, int c, size_t n);
int memcmp(const void *a, const void *b, size_t n);
uint32_t zvk_bswap32(uint32_t x);
uint64_t zvk_bswap64(uint64_t x);

__asm__(".pushsection .text\n"
        ".global memcpy\n"
        ".type memcpy, @function\n"
        "memcpy:\n"
        "    mv t0, a0\n"
        "    or t1, a0, a1\n"
        "    andi t1, t1, 7\n"
        "    bnez t1, 2f\n"
        "    li t2, 8\n"
        "1:  bltu a2, t2, 2f\n"
        "    ld t3, 0(a1)\n"
        "    sd t3, 0(t0)\n"
        "    addi a1, a1, 8\n"
        "    addi t0, t0, 8\n"
        "    addi a2, a2, -8\n"
        "    j 1b\n"
        "2:  beqz a2, 3f\n"
        "    lbu t3, 0(a1)\n"
        "    sb t3, 0(t0)\n"
        "    addi a1, a1, 1\n"
        "    addi t0, t0, 1\n"
        "    addi a2, a2, -1\n"
        "    j 2b\n"
        "3:  ret\n"
        "\n"
        ".global memset\n"
        ".type memset, @function\n"
        "memset:\n"
        "    mv t0, a0\n"
        "    andi a1, a1, 0xff\n"
        "    andi t1, a0, 7\n"
        "    bnez t1, 2f\n"
        "    slli t3, a1, 8\n"
        "    or a1, a1, t3\n"
        "    slli t3, a1, 16\n"
        "    or a1, a1, t3\n"
        "    slli t3, a1, 32\n"
        "    or a1, a1, t3\n"
        "    li t2, 8\n"
        "1:  bltu a2, t2, 2f\n"
        "    sd a1, 0(t0)\n"
        "    addi t0, t0, 8\n"
        "    addi a2, a2, -8\n"
        "    j 1b\n"
        "2:  beqz a2, 3f\n"
        "    sb a1, 0(t0)\n"
        "    addi t0, t0, 1\n"
        "    addi a2, a2, -1\n"
        "    j 2b\n"
        "3:  ret\n"
        "\n"
        ".global memcmp\n"
        ".type memcmp, @function\n"
        "memcmp:\n"
        "    or t1, a0, a1\n"
        "    andi t1, t1, 7\n"
        "    bnez t1, 2f\n"
        "    li t2, 8\n"
        "1:  bltu a2, t2, 2f\n"
        "    ld t3, 0(a0)\n"
        "    ld t4, 0(a1)\n"
        "    bne t3, t4, 2f\n" // find the differing byte below
        "    addi a0, a0, 8\n"
        "    addi a1, a1, 8\n"
        "    addi a2, a2, -8\n"
        "    j 1b\n"
        "2:  beqz a2, 3f\n"
        "    lbu t3, 0(a0)\n"
        "    lbu t4, 0(a1)\n"
        "    bne t3, t4, 4f\n"
        "    addi a0, a0, 1\n"
        "    addi a1, a1, 1\n"
        "    addi a2, a2, -1\n"
        "    j 2b\n"
        "3:  li a0, 0\n"
        "    ret\n"
        "4:  sub a0, t3, t4\n"
        "    ret\n"
        "\n"
        // Byte swaps, because __builtin_bswap* calls libgcc without Zbb.
        ".global zvk_bswap32\n"
        ".type zvk_bswap32, @function\n"
        "zvk_bswap32:\n"
        "    li t2, 4\n"
        "    li t0, 0\n"
        "1:  slli t0, t0, 8\n"
        "    andi t1, a0, 0xff\n"
        "    or t0, t0, t1\n"
        "    srli a0, a0, 8\n"
        "    addi t2, t2, -1\n"
        "    bnez t2, 1b\n"
        "    sext.w a0, t0\n" // the LP64 ABI keeps 32-bit values sign-extended
        "    ret\n"
        "\n"
        ".global zvk_bswap64\n"
        ".type zvk_bswap64, @function\n"
        "zvk_bswap64:\n"
        "    li t2, 8\n"
        "    li t0, 0\n"
        "1:  slli t0, t0, 8\n"
        "    andi t1, a0, 0xff\n"
        "    or t0, t0, t1\n"
        "    srli a0, a0, 8\n"
        "    addi t2, t2, -1\n"
        "    bnez t2, 1b\n"
        "    mv a0, t0\n"
        "    ret\n"
        ".popsection\n");

// Report a failure as an RVCP Test Info line, then end the test with the standard
// "RVCP-SUMMARY: TEST FAILED" line. Printing goes through RVMODEL_IO_WRITE_STR, which
// may need M-mode, so switch to M-mode first (from whatever mode the test runs in).
static void __attribute__((noreturn, format(printf, 1, 2))) zvk_fail(const char *fmt, ...)
{
  va_list ap;
  tsbi_goto_mmode();
  printf("\nRVCP: Test Info: ");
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
