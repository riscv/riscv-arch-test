// c_test_start.S
// Startup code for ACT C tests
// Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
// SPDX-License-Identifier: Apache-2.0

#ifdef RVTEST_NOSIG
#define SIGUPD_COUNT 0
#define TRAP_SIGUPD_COUNT 0
#endif

#include "riscv_arch_test.h"

// a0 = hart index of this hart: mhartid - RVMODEL_HART_INDEX_BASE. A hart below the base
// wraps to a large unsigned value and parks like a hart beyond the configured count.
// Each hart computes it once, right after RVTEST_BEGIN, and keeps it in tp (C code does not use
// tp): every mhartid read is a T-SBI ecall, and the test harts share one trap save area per
// mode, so the hart index must not trap once the harts run concurrently.
#if RVMODEL_HART_INDEX_BASE != 0
#define C_HART_INDEX                 \
  RVTEST_TSBI_CSR_READ(CSR_MHARTID); \
  LI(t1, RVMODEL_HART_INDEX_BASE);   \
  sub   a0, a0, t1
#else
#define C_HART_INDEX RVTEST_TSBI_CSR_READ(CSR_MHARTID)
#endif

// Set up test environment and declare main entry point
RVTEST_BEGIN

  // Park harts outside the configured hart range.
  C_HART_INDEX
  mv    tp, a0
  LA(t1, c_num_harts)
  LREG  t1, 0(t1)
  bltu  a0, t1, 1f
c_park_extra_hart:
  j     c_park_extra_hart
1:

  // Stacks grow down from __stack_top in __stack_size chunks, one per hart index.
  LA(sp, __stack_top)
  LA(t1, c_stack_size)
  LREG  t1, 0(t1)
1:
  beqz  a0, 2f
  sub   sp, sp, t1
  addi  a0, a0, -1
  j     1b
2:
  andi  sp, sp, -16

  // Hart index 0 initializes .bss before releasing the other harts.
  mv    a0, tp
  bnez  a0, c_wait_release
  LA(t1, __bss_start)
  LA(t2, __bss_end)
1:
  bgeu  t1, t2, 2f
  SREG  zero, 0(t1)
  addi  t1, t1, REGWIDTH
  j     1b
2:
  LA(t1, c_boot_release)
  LI(t2, 1)
  fence rw, w
  sw    t2, 0(t1)
  j     c_released

c_wait_release:
  LA(t1, c_boot_release)
1:
  lw    t2, 0(t1)
  beqz  t2, 1b
  fence r, rw

c_released:
  call  main

  // Only hart index 0 reports the C test result.
  mv    s1, a0
  mv    a0, tp
  beqz  a0, 1f
c_park_done_hart:
  j     c_park_done_hart
1:
  mv    a0, s1
  call  c_test_exit
c_test_exit_returned:
  j     c_test_exit_returned

// C interface to T-SBI: a0 = operation code, a1 and a2 = arguments; result in a0.
// The RV64 ABI sign-extends the 32-bit operation code. T-SBI expects it zero-extended.
.global tsbi_call
tsbi_call:
#if __riscv_xlen == 64
  slli  a0, a0, 32
  srli  a0, a0, 32
#endif
  ecall
  ret

// Hart index of the calling hart, for C: kept in tp since start-up (see C_HART_INDEX).
.global rvtest_hart_index
rvtest_hart_index:
  mv    a0, tp
  ret

// T-SBI privilege-mode switches for C. Each returns to its caller in the new mode.
.global tsbi_goto_mmode
tsbi_goto_mmode:
  RVTEST_TSBI_GOTO_MMODE
  ret

.global tsbi_goto_smode
tsbi_goto_smode:
  RVTEST_TSBI_GOTO_SMODE
  ret

.global tsbi_goto_umode
tsbi_goto_umode:
  RVTEST_TSBI_GOTO_UMODE
  ret

#ifdef H_SUPPORTED
.global tsbi_goto_vsmode
tsbi_goto_vsmode:
  RVTEST_TSBI_GOTO_VSMODE
  ret

.global tsbi_goto_vumode
tsbi_goto_vumode:
  RVTEST_TSBI_GOTO_VUMODE
  ret
#endif

// Route pass/fail through ACT cleanup so DUT trap state is unwound normally.
.global c_halt_pass
c_halt_pass:
  j     rvtest_code_end

.global c_halt_fail
c_halt_fail:
  j     rvtest_fail_summary

RVTEST_CODE_END

RVTEST_DATA_BEGIN

.p2align 3
c_boot_release:
  .word 0

// Linker-defined constants are loaded through data slots so this works for
// memory maps whose absolute addresses cannot be materialized directly.
c_stack_size:
  RVTEST_WORD_PTR __stack_size
c_num_harts:
  RVTEST_WORD_PTR __num_harts

RVTEST_DATA_END

RVTEST_SIG_SETUP
