// Idle program for External Debug tests: ACT boot code, then spin.
// The hart spins in this loop while the debugger works through the DM.
// SPDX-License-Identifier: Apache-2.0

##### START_TEST_CONFIG #####
# REQUIRED_EXTENSIONS: ['I']
# MARCH: rv${XLEN}i_zicsr_zifencei
# NEEDS_SIGNATURE: false
##### END_TEST_CONFIG #####

#define SIGUPD_COUNT 0
#include "riscv_arch_test.h"

RVTEST_BEGIN
extdebug_idle:
  j extdebug_idle

// Debug Mode park loop, for EDALs whose DUT runs Debug Mode code from memory
// (Whisper's debug_park_loop and debug_trap_address)
  .globl extdebug_park
extdebug_park:
  j extdebug_park

// Never reached; these emit the boot, trap-handler, and RVMODEL support code and data
RVTEST_CODE_END
RVTEST_DATA_BEGIN
RVTEST_DATA_END
RVTEST_SIG_SETUP
