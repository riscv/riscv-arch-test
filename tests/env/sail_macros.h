# sail_macros.h
# RVMODEL macro definitions for Sail reference model
# Jordan Carlin jcarlin@hmc.edu October 2025, Sadhvi Narayana sanarayanan@hmc.edu February 2026
# SPDX-License-Identifier: BSD-3-Clause

// The reference model's rvmodel_macros.h. It is included in place of the DUT's
// for Sail builds (RVTEST_SAIL_MACROS): the reference driver assembled from
// rvmodel_driver.S, the signature-generation test objects, and the coverage
// objects. It supplies Sail-compatible IO, termination and interrupts, and
// overrides the device addresses and timings that dut_environment.h set from the
// config. Values the reference model must share with the DUT (e.g.
// RVMODEL_ACCESS_FAULT_ADDRESS_*, RVMODEL_HPM_COUNTER) are NOT redefined here.

#ifndef _SAIL_MACROS_H
#define _SAIL_MACROS_H

#ifndef SAIL_CLINT_BASE_ADDRESS
  #error "SAIL_CLINT_BASE_ADDRESS is not defined, should have been passed by the ACT compilation framework."
#endif

#ifndef SAIL_SIMPLE_INTERRUPT_GENERATOR_BASE_ADDRESS
  #error "SAIL_SIMPLE_INTERRUPT_GENERATOR_BASE_ADDRESS is not defined, should have been passed by the ACT compilation framework."
#endif

#ifndef SAIL_HARTID
  #error "SAIL_HARTID is not defined, should have been passed by the ACT compilation framework."
#endif

// Sail's CLINT has one msip (4 bytes) and one mtimecmp (8 bytes) per hart, indexed by mhartid.
#define SAIL_MSIP_ADDRESS (SAIL_CLINT_BASE_ADDRESS + 4 * (SAIL_HARTID))
#define SAIL_MTIMECMP_ADDRESS (SAIL_CLINT_BASE_ADDRESS + 0x4000 + 8 * (SAIL_HARTID))
#define SAIL_MTIME_ADDRESS (SAIL_CLINT_BASE_ADDRESS + 0xBFF8)
#define SAIL_SIG_ADDRESS (SAIL_SIMPLE_INTERRUPT_GENERATOR_BASE_ADDRESS + 0x4)
#define SAIL_SIG_GUEST_ADDRESS (SAIL_SIMPLE_INTERRUPT_GENERATOR_BASE_ADDRESS + 0x8)

// Don't use invisible trap emulation for expected result generation
#undef RVTEST_EMULATE_TIME_CSR
#undef RVTEST_DUT_INVISIBLE_TRAP_HANDLER

// Sail does not model Smrnmi yet, so the signature build must not write mnstatus at boot.
// The self-checking build for a DUT with Smrnmi still sets mnstatus.NMIE.
#undef SMRNMI_SUPPORTED

#undef RVMODEL_DATA_SECTION
#define RVMODEL_DATA_SECTION \
        .pushsection .tohost,"aw",@progbits;                \
        .balign 8; .global tohost; tohost: .dword 0;         \
        .balign 8; .global fromhost; fromhost: .dword 0;     \
        .popsection

##### STARTUP #####

# Perform boot operations. Can be empty or left undefined unless needed for
# DUT-specific behavior such as turning on a memory controller or
# initializing custom state.
#undef RVMODEL_BOOT
// #define RVMODEL_BOOT

##### TERMINATION #####

// SAIL uses HTIF (Host-Target Interface) to terminate simulation.
// Writing to 'tohost' with value 1 indicates success, 3 indicates failure.

# Terminate test with a pass indication.
# When the test is run in simulation, this should end the simulation.
#undef RVMODEL_HALT_PASS
#define RVMODEL_HALT_PASS  \
  li x1, 1                ;\
  la t0, tohost           ;\
  write_tohost_pass:      ;\
    sw x1, 0(t0)          ;\
    sw x0, 4(t0)          ;\
    j write_tohost_pass   ;\


# Terminate test with a fail indication.
# When the test is run in simulation, this should end the simulation.
#undef RVMODEL_HALT_FAIL
#define RVMODEL_HALT_FAIL \
  li x1, 3                ;\
  la t0, tohost           ;\
  write_tohost_fail:      ;\
    sw x1, 0(t0)          ;\
    sw x0, 4(t0)          ;\
    j write_tohost_fail   ;\


##### IO #####

# Initialization steps needed prior to writing to the console
# _R1, _R2, and _R3 can be used as temporary registers if needed.
# Do not modify any other registers (or make sure to restore them).
# Can be empty or left undefined if no initialization is needed.
#undef RVMODEL_IO_INIT
// #define RVMODEL_IO_INIT(_R1, _R2, _R3)


# Prints a null-terminated string using a DUT specific mechanism.
# A pointer to the string is passed in _STR_PTR.
# _R1, _R2, and _R3 can be used as temporary registers if needed.
# Do not modify any other registers (or make sure to restore them).
#undef RVMODEL_IO_WRITE_STR
#define RVMODEL_IO_WRITE_STR(_R1, _R2, _R3, _STR_PTR)               \
1:                           ;                       \
  lbu _R1, 0(_STR_PTR)        ;/* Load byte */        \
  beqz _R1, 3f                ;/* Exit if null */     \
2: /* htif_putc */           ;                      \
  la _R2, tohost       ;   \
  sw _R1, 0(_R2)     ; \
  /* device=1 (terminal), cmd=1 (output) */ \
  li _R1, 0x01010000 ;\
  sw _R1, 4(_R2)   ;\
  addi _STR_PTR, _STR_PTR, 1 ;/* Next char */        \
  j 1b                       ;/* Loop */             \
3:

##### Machine Timer #####

#ifdef RVMODEL_MTIMECMP_ADDRESS
  #undef RVMODEL_MTIMECMP_ADDRESS
  #define RVMODEL_MTIMECMP_ADDRESS SAIL_MTIMECMP_ADDRESS
#endif

#ifdef RVMODEL_MTIME_ADDRESS
  #undef RVMODEL_MTIME_ADDRESS
  #define RVMODEL_MTIME_ADDRESS SAIL_MTIME_ADDRESS
#endif

#ifdef RVMODEL_MSIP_ADDRESS
  #undef RVMODEL_MSIP_ADDRESS
  #define RVMODEL_MSIP_ADDRESS SAIL_MSIP_ADDRESS
#endif

##### Machine Interrupts #####

// Interrupt latency configuration
#undef RVMODEL_INTERRUPT_LATENCY
#define RVMODEL_INTERRUPT_LATENCY 1

#undef RVMODEL_TIMER_INT_SOON_DELAY
#define RVMODEL_TIMER_INT_SOON_DELAY 5000 // Sail ticks once per instruction; T-SBI round trips in the *_INT_SOON macros cost up to ~1000 ticks

#undef RVMODEL_SET_MEXT_INT
#undef RVMODEL_SET_MEXT_INT_M
#define RVMODEL_SET_MEXT_INT(_R1, _R2)        \
  li _R1, (1 << 31) | (1 << 11);               \
  li _R2, SAIL_SIG_ADDRESS;    \
  sw _R1, 0(_R2)            ; /* Set MEXT interrupt */ \


#undef RVMODEL_CLR_MEXT_INT
#undef RVMODEL_CLR_MEXT_INT_M
#define RVMODEL_CLR_MEXT_INT(_R1, _R2)        \
  li _R1, (1 << 11);               \
  li _R2, SAIL_SIG_ADDRESS;    \
  sw _R1, 0(_R2)            ; /* Clear MEXT interrupt */ \

#undef RVMODEL_SET_MSW_INT
#undef RVMODEL_SET_MSW_INT_M
#define RVMODEL_SET_MSW_INT(_R1, _R2)        \
  li _R1, 1;                 \
  li _R2, SAIL_MSIP_ADDRESS;              \
  sw _R1, 0(_R2);


#undef RVMODEL_CLR_MSW_INT
#undef RVMODEL_CLR_MSW_INT_M
#define RVMODEL_CLR_MSW_INT(_R1, _R2)        \
  li _R2, SAIL_MSIP_ADDRESS;              \
  sw zero, 0(_R2);



##### Supervisor Interrupts #####
// Defined only when the config says the DUT has them (SEXT_INT_EXTERNAL in the dut_environment
// block). A DUT without a supervisor external interrupt controller raises SEI through mip.SEIP,
// and the reference build must do the same: software SEIP and an external SEI differ in what
// csrrs and csrrc of mip write back.
#ifdef RVTEST_DUT_SEXT_INT_EXTERNAL
  #undef RVMODEL_SET_SEXT_INT
  #undef RVMODEL_SET_SEXT_INT_M
  #define RVMODEL_SET_SEXT_INT(_R1, _R2)        \
    li _R1, (1 << 31) | (1 << 9);               \
    li _R2, SAIL_SIG_ADDRESS;    \
    sw _R1, 0(_R2)            ; /* Set SEXT interrupt */ \

  #undef RVMODEL_CLR_SEXT_INT
  #undef RVMODEL_CLR_SEXT_INT_M
  #define RVMODEL_CLR_SEXT_INT(_R1, _R2)        \
    li _R1, (1 << 9);               \
    li _R2, SAIL_SIG_ADDRESS;    \
    sw _R1, 0(_R2)            ; /* Clear SEXT interrupt */ \

#endif

#undef RVMODEL_SET_SSW_INT
#undef RVMODEL_SET_SSW_INT_M
#define RVMODEL_SET_SSW_INT(_R1, _R2)        \
  li _R1, (1 << 31) | (1 << 1);               \
  li _R2, SAIL_SIG_ADDRESS;    \
  sw _R1, 0(_R2)            ; /* Set SSW interrupt */ \

#undef RVMODEL_CLR_SSW_INT
#undef RVMODEL_CLR_SSW_INT_M
#define RVMODEL_CLR_SSW_INT(_R1, _R2)        \
  li _R1, (1 << 1);               \
  li _R2, SAIL_SIG_ADDRESS;    \
  sw _R1, 0(_R2)            ; /* Clear SSW interrupt */ \

##### Guest External Interrupts #####
// The reference driver never sees the DUT's macros, so these are always defined here; the DUT
// driver build is where check_defines.h reports a DUT with GEILEN > 0 that lacks them. The Sail
// config's extensions.H.geilen must match the DUT's GEILEN.
#undef RVMODEL_SET_GUEST_EXT_INT
#undef RVMODEL_SET_GUEST_EXT_INT_M
#define RVMODEL_SET_GUEST_EXT_INT(_GEI, _R1, _R2)        \
  li _R1, (1 << 31);               \
  or _R1, _R1, _GEI;               \
  li _R2, SAIL_SIG_GUEST_ADDRESS;    \
  sw _R1, 0(_R2)            ; /* Set hgeip bit _GEI */ \

#undef RVMODEL_CLR_GUEST_EXT_INT
#undef RVMODEL_CLR_GUEST_EXT_INT_M
#define RVMODEL_CLR_GUEST_EXT_INT(_GEI, _R1, _R2)        \
  li _R2, SAIL_SIG_GUEST_ADDRESS;    \
  sw _GEI, 0(_R2)            ; /* Clear hgeip bit _GEI */ \



##### Sscofpmf #####
# The reference build triggers Sail's own event counter instead of the DUT's.
# The Sail model is configured to count fences.
# Defined only when the config names a counter (RVMODEL_HPM_COUNTER in the dut_environment block),
# so that check_defines.h still checks the Sscofpmf macros.
#ifdef RVMODEL_HPM_COUNTER
  #undef RVMODEL_MHPMEVENT_CODE
  #define RVMODEL_MHPMEVENT_CODE(_R1, _R2) \
    fence
#endif

#endif // _SAIL_MACROS_H
