# check_defines.h
# Ensures all RVMODEL macros are defined: device values (from dut_environment.h) in
# every build, and the DUT's macros (from rvmodel_macros.h) in the driver build
# Define _M flavors of RVMODEL_CLR_<type>_INT_M to match non-M if not defined by user
# Jordan Carlin jcarlin@hmc.edu December 2025
# SPDX-License-Identifier: BSD-3-Clause

########## test.S CHECKS ##########
#ifndef RVTEST_DRIVER
  #ifndef TEST_FILE
    #error "TEST_FILE not defined. It should be passed on the compiler command line."
  #endif

  #ifndef SIGUPD_COUNT
    #error "SIGUPD_COUNT not defined. It should be defined at the beginning of the test file."
  #endif
#endif

// TRAP_SIGUPD_COUNT is the number of expected traps. Each trap uses 4 signature
// words, or 6 when H is supported.
#ifndef TRAP_SIGUPD_COUNT
  #define TRAP_SIGUPD_COUNT 0
#endif

#ifdef H_SUPPORTED
  #define TRAP_SIGUPD_WORDS ((TRAP_SIGUPD_COUNT)*6)
#else
  #define TRAP_SIGUPD_WORDS ((TRAP_SIGUPD_COUNT)*4)
#endif

########## GLOBAL XLEN CHECK  ##########
#ifndef __riscv_xlen
  #error "__riscv_xlen not defined."
#endif

########## rvmodel_macros.h CHECKS ##########
// INVISIBLE_TRAP_HANDLER in the config's dut_environment block says the DUT's
// driver provides RVMODEL_INVISIBLE_TRAP_HANDLER; test objects cannot see the macro.
#if defined(RVTEST_DUT_INVISIBLE_TRAP_HANDLER) || defined(RVTEST_EMULATE_TIME_CSR)
  #define RVTEST_INVISIBLE_TRAP_HANDLER
#endif

// Only the driver (rvmodel_driver.S) sees the DUT's rvmodel_macros.h, or the
// reference model's sail_macros.h, so the implementation checks run there.
#ifdef RVTEST_DRIVER

#ifndef RVMODEL_DATA_SECTION
  #error "RVMODEL_DATA_SECTION not defined. Make sure to define it in rvmodel_macros.h."
#endif

##### TERMINATION #####
#ifndef RVMODEL_HALT_PASS
  #error "RVMODEL_HALT_PASS not defined. Make sure to define it in rvmodel_macros.h."
#endif

#ifndef RVMODEL_HALT_FAIL
  #error "RVMODEL_HALT_FAIL not defined. Make sure to define it in rvmodel_macros.h."
#endif

##### IO #####
#ifndef RVMODEL_IO_WRITE_STR
  #error "RVMODEL_IO_WRITE_STR not defined. Make sure to define it in rvmodel_macros.h."
#endif

##### INVISIBLE TRAP HANDLER #####
#if defined(RVMODEL_INVISIBLE_TRAP_HANDLER) && !defined(RVTEST_DUT_INVISIBLE_TRAP_HANDLER)
  #error "RVMODEL_INVISIBLE_TRAP_HANDLER is defined but the config does not declare it. Set INVISIBLE_TRAP_HANDLER: true in the dut_environment block of the UDB config."
#endif
#if defined(RVTEST_DUT_INVISIBLE_TRAP_HANDLER) && !defined(RVMODEL_INVISIBLE_TRAP_HANDLER)
  #error "The config's dut_environment block sets INVISIBLE_TRAP_HANDLER, but rvmodel_macros.h does not define RVMODEL_INVISIBLE_TRAP_HANDLER."
#endif

##### SUPERVISOR EXTERNAL INTERRUPT CONTROLLER #####
// SEXT_INT_EXTERNAL in the config's dut_environment block says the DUT's driver raises SEI
// through RVMODEL_SET_SEXT_INT. Test objects and the reference build go by the config.
#if defined(RVMODEL_SET_SEXT_INT) && !defined(RVTEST_DUT_SEXT_INT_EXTERNAL)
  #error "RVMODEL_SET_SEXT_INT is defined but the config does not declare it. Set SEXT_INT_EXTERNAL: true in the dut_environment block of the UDB config."
#endif
#if defined(RVTEST_DUT_SEXT_INT_EXTERNAL) && !defined(RVMODEL_SET_SEXT_INT)
  #error "The config's dut_environment block sets SEXT_INT_EXTERNAL, but rvmodel_macros.h does not define RVMODEL_SET_SEXT_INT."
#endif

##### UNSUPPORTED #####
// These would expand inside the test object, which is built without
// rvmodel_macros.h and is the same for the DUT and the reference model.
#ifdef RVMODEL_FENCEI
  #error "RVMODEL_FENCEI is not supported. The reference model must execute the same instruction stream as the DUT, so instruction-stream sync must be fence.i (declare Zifencei in the config) or unnecessary (coherent I-cache)."
#endif
#if defined(RVMODEL_BOOT_TO_MMODE) || defined(RVMODEL_BOOT_TO_SMODE) || defined(RVMODEL_BOOT_TO_UMODE)
  #error "RVMODEL_BOOT_TO_MMODE/SMODE/UMODE are not supported. Put DUT-specific boot code in RVMODEL_BOOT, and leave STANDARD_SM_SUPPORTED out of the dut_environment block if the DUT has no standard M-mode."
#endif

#endif // RVTEST_DRIVER (implementation checks)

##### ADDRESSES #####
// Each RVMODEL_ACCESS_FAULT_ADDRESS_<TYPE> defaults to RVMODEL_ACCESS_FAULT_ADDRESS.
// Access faults of a type are tested only if its macro is defined.
#if defined(RVMODEL_ACCESS_FAULT_ADDRESS) && !defined(RVMODEL_ACCESS_FAULT_ADDRESS_LOAD)
  #define RVMODEL_ACCESS_FAULT_ADDRESS_LOAD RVMODEL_ACCESS_FAULT_ADDRESS
#endif
#if defined(RVMODEL_ACCESS_FAULT_ADDRESS) && !defined(RVMODEL_ACCESS_FAULT_ADDRESS_STORE)
  #define RVMODEL_ACCESS_FAULT_ADDRESS_STORE RVMODEL_ACCESS_FAULT_ADDRESS
#endif
#if defined(RVMODEL_ACCESS_FAULT_ADDRESS) && !defined(RVMODEL_ACCESS_FAULT_ADDRESS_FETCH)
  #define RVMODEL_ACCESS_FAULT_ADDRESS_FETCH RVMODEL_ACCESS_FAULT_ADDRESS
#endif
#if defined(RVMODEL_ACCESS_FAULT_ADDRESS) && !defined(RVMODEL_ACCESS_FAULT_ADDRESS_AMO)
  #define RVMODEL_ACCESS_FAULT_ADDRESS_AMO RVMODEL_ACCESS_FAULT_ADDRESS
#endif
#if defined(RVMODEL_ACCESS_FAULT_ADDRESS) && !defined(RVMODEL_ACCESS_FAULT_ADDRESS_LRSC)
  #define RVMODEL_ACCESS_FAULT_ADDRESS_LRSC RVMODEL_ACCESS_FAULT_ADDRESS
#endif

##### MTIME #####

#ifdef RVTEST_EMULATE_TIME_CSR
  #ifndef RVMODEL_MTIME_ADDRESS
    #error "RVMODEL_MTIME_ADDRESS is required to emulate the time CSR"
  #endif
#endif

#if defined(RVMODEL_MTIME_ADDRESS) != defined(RVMODEL_MTIMECMP_ADDRESS)
  #error "RVMODEL_MTIME_ADDRESS and RVMODEL_MTIMECMP_ADDRESS must be defined together. Define both or neither in the dut_environment block of the UDB config."
#endif

// The interrupt raise and clear macros are in the driver, so their pairing is checked in the driver build.
#ifdef RVTEST_DRIVER

##### Paired interrupt macros #####
// Each RVMODEL_SET_<type>_INT needs the matching RVMODEL_CLR_<type>_INT, and the reverse.
#if defined(RVMODEL_SET_MEXT_INT) != defined(RVMODEL_CLR_MEXT_INT)
  #error "RVMODEL_SET_MEXT_INT and RVMODEL_CLR_MEXT_INT must be defined together. Define both or neither in rvmodel_macros.h."
#endif
#if defined(RVMODEL_SET_MSW_INT) != defined(RVMODEL_CLR_MSW_INT)
  #error "RVMODEL_SET_MSW_INT and RVMODEL_CLR_MSW_INT must be defined together. Define both or neither in rvmodel_macros.h."
#endif
#if defined(RVMODEL_SET_SEXT_INT) != defined(RVMODEL_CLR_SEXT_INT)
  #error "RVMODEL_SET_SEXT_INT and RVMODEL_CLR_SEXT_INT must be defined together. Define both or neither in rvmodel_macros.h."
#endif
#if defined(RVMODEL_SET_SSW_INT) != defined(RVMODEL_CLR_SSW_INT)
  #error "RVMODEL_SET_SSW_INT and RVMODEL_CLR_SSW_INT must be defined together. Define both or neither in rvmodel_macros.h."
#endif
#if defined(RVMODEL_SET_GUEST_EXT_INT) != defined(RVMODEL_CLR_GUEST_EXT_INT)
  #error "RVMODEL_SET_GUEST_EXT_INT and RVMODEL_CLR_GUEST_EXT_INT must be defined together. Define both or neither in rvmodel_macros.h."
#endif

// An _M flavor overrides its non-M macro in M-mode, so the non-M macro must also be defined.
#if defined(RVMODEL_SET_MEXT_INT_M) && !defined(RVMODEL_SET_MEXT_INT)
  #error "RVMODEL_SET_MEXT_INT_M is defined but RVMODEL_SET_MEXT_INT is not. Define it in rvmodel_macros.h."
#endif
#if defined(RVMODEL_CLR_MEXT_INT_M) && !defined(RVMODEL_CLR_MEXT_INT)
  #error "RVMODEL_CLR_MEXT_INT_M is defined but RVMODEL_CLR_MEXT_INT is not. Define it in rvmodel_macros.h."
#endif
#if defined(RVMODEL_SET_MSW_INT_M) && !defined(RVMODEL_SET_MSW_INT)
  #error "RVMODEL_SET_MSW_INT_M is defined but RVMODEL_SET_MSW_INT is not. Define it in rvmodel_macros.h."
#endif
#if defined(RVMODEL_CLR_MSW_INT_M) && !defined(RVMODEL_CLR_MSW_INT)
  #error "RVMODEL_CLR_MSW_INT_M is defined but RVMODEL_CLR_MSW_INT is not. Define it in rvmodel_macros.h."
#endif
#if defined(RVMODEL_SET_SEXT_INT_M) && !defined(RVMODEL_SET_SEXT_INT)
  #error "RVMODEL_SET_SEXT_INT_M is defined but RVMODEL_SET_SEXT_INT is not. Define it in rvmodel_macros.h."
#endif
#if defined(RVMODEL_CLR_SEXT_INT_M) && !defined(RVMODEL_CLR_SEXT_INT)
  #error "RVMODEL_CLR_SEXT_INT_M is defined but RVMODEL_CLR_SEXT_INT is not. Define it in rvmodel_macros.h."
#endif
#if defined(RVMODEL_SET_SSW_INT_M) && !defined(RVMODEL_SET_SSW_INT)
  #error "RVMODEL_SET_SSW_INT_M is defined but RVMODEL_SET_SSW_INT is not. Define it in rvmodel_macros.h."
#endif
#if defined(RVMODEL_CLR_SSW_INT_M) && !defined(RVMODEL_CLR_SSW_INT)
  #error "RVMODEL_CLR_SSW_INT_M is defined but RVMODEL_CLR_SSW_INT is not. Define it in rvmodel_macros.h."
#endif
#if defined(RVMODEL_SET_GUEST_EXT_INT_M) && !defined(RVMODEL_SET_GUEST_EXT_INT)
  #error "RVMODEL_SET_GUEST_EXT_INT_M is defined but RVMODEL_SET_GUEST_EXT_INT is not. Define it in rvmodel_macros.h."
#endif
#if defined(RVMODEL_CLR_GUEST_EXT_INT_M) && !defined(RVMODEL_CLR_GUEST_EXT_INT)
  #error "RVMODEL_CLR_GUEST_EXT_INT_M is defined but RVMODEL_CLR_GUEST_EXT_INT is not. Define it in rvmodel_macros.h."
#endif

##### Paired Sscofpmf macros #####
// The counter and its event value are in the config; the code that raises the event is in the driver.
#if defined(RVMODEL_HPM_COUNTER) != defined(RVMODEL_MHPMEVENT_CODE)
  #error "RVMODEL_HPM_COUNTER (dut_environment block) and RVMODEL_MHPMEVENT_CODE (rvmodel_macros.h) must be defined together. Define both or neither."
#endif

#endif // RVTEST_DRIVER (paired macros)

#if defined(RVMODEL_HPM_COUNTER) != defined(RVMODEL_MHPMEVENT_VAL)
  #error "RVMODEL_HPM_COUNTER and RVMODEL_MHPMEVENT_VAL must be defined together. Define both or neither in the dut_environment block of the UDB config."
#endif

// Interrupt macros are used only by the trap handler and privileged tests, which need a
// standard M-mode or S-mode. A DUT with neither need not define them.
#if defined(STANDARD_SM_SUPPORTED) || defined(S_SUPPORTED)

##### Interrupt Delays #####
#ifndef RVMODEL_INTERRUPT_LATENCY
  #error "RVMODEL_INTERRUPT_LATENCY not defined. Define it in the dut_environment block of the UDB config."
#endif
#ifndef RVMODEL_TIMER_INT_SOON_DELAY
  #error "RVMODEL_TIMER_INT_SOON_DELAY not defined. Define it in the dut_environment block of the UDB config."
#endif

##### Machine Interrupts #####
// UDB_{MEI,MTI,MSI}_INTR_IMPL say which machine interrupts the platform can raise. Each one that
// is implemented needs a way to raise it. The matching clear is checked above. The raise macros
// are in the driver, so those checks run in the driver build.

// Machine timer interrupts are armed by writing mtimecmp relative to mtime, so they need
// RVMODEL_MTIME_ADDRESS and RVMODEL_MTIMECMP_ADDRESS (paired above).
#if defined(UDB_MTI_INTR_IMPL) && !defined(RVMODEL_MTIME_ADDRESS)
  #error "UDB_MTI_INTR_IMPL is set but RVMODEL_MTIME_ADDRESS is not defined. Define it in the dut_environment block of the UDB config."
#endif

#ifdef RVTEST_DRIVER

#if defined(UDB_MEI_INTR_IMPL) && !defined(RVMODEL_SET_MEXT_INT)
  #error "UDB_MEI_INTR_IMPL is set but RVMODEL_SET_MEXT_INT is not defined. Define it in rvmodel_macros.h."
#endif

#if defined(UDB_MSI_INTR_IMPL) && !defined(RVMODEL_MSIP_ADDRESS) && !defined(RVMODEL_SET_MSW_INT)
  #error "UDB_MSI_INTR_IMPL is set but neither RVMODEL_MSIP_ADDRESS nor RVMODEL_SET_MSW_INT is defined. Define RVMODEL_MSIP_ADDRESS in the dut_environment block of the UDB config, or RVMODEL_SET_MSW_INT in rvmodel_macros.h."
#endif

#ifdef RVMODEL_SET_MEXT_INT
  #ifndef RVMODEL_CLR_MEXT_INT_M
    #define RVMODEL_CLR_MEXT_INT_M RVMODEL_CLR_MEXT_INT
  #endif

  #ifndef RVMODEL_SET_MEXT_INT_M
    #define RVMODEL_SET_MEXT_INT_M RVMODEL_SET_MEXT_INT
  #endif
#endif

#ifdef RVMODEL_SET_MSW_INT
  #ifndef RVMODEL_CLR_MSW_INT_M
    #define RVMODEL_CLR_MSW_INT_M RVMODEL_CLR_MSW_INT
  #endif

  #ifndef RVMODEL_SET_MSW_INT_M
    #define RVMODEL_SET_MSW_INT_M RVMODEL_SET_MSW_INT
  #endif
#endif

##### Supervisor Interrupts #####
// Sstc timer interrupts are armed relative to the time CSR (Zicntr), or to mtime without Zicntr.
#if defined(SSTC_SUPPORTED) && !defined(ZICNTR_SUPPORTED) && !defined(RVMODEL_MTIME_ADDRESS)
  #error "Sstc is implemented without Zicntr, so RVMODEL_MTIME_ADDRESS is needed to read the time. Define it in the dut_environment block of the UDB config."
#endif

#ifdef S_SUPPORTED
  // RVMODEL_SET_SEXT_INT / RVMODEL_CLR_SEXT_INT are optional: platforms without a supervisor
  // external interrupt controller leave them undefined and the trap handler uses mip.SEIP.

  #ifndef RVMODEL_CLR_SEXT_INT_M
    #ifdef RVMODEL_CLR_SEXT_INT
      #define RVMODEL_CLR_SEXT_INT_M RVMODEL_CLR_SEXT_INT
    #endif
  #endif

  #ifndef RVMODEL_SET_SEXT_INT_M
    #ifdef RVMODEL_SET_SEXT_INT
      #define RVMODEL_SET_SEXT_INT_M RVMODEL_SET_SEXT_INT
    #endif
  #endif

  // RVMODEL_SET_SSW_INT / RVMODEL_CLR_SSW_INT are optional: platforms without a supervisor
  // software interrupt controller leave them undefined and the trap handler uses mip.SSIP.

  #ifndef RVMODEL_CLR_SSW_INT_M
    #ifdef RVMODEL_CLR_SSW_INT
      #define RVMODEL_CLR_SSW_INT_M RVMODEL_CLR_SSW_INT
    #endif
  #endif

  #ifndef RVMODEL_SET_SSW_INT_M
    #ifdef RVMODEL_SET_SSW_INT
      #define RVMODEL_SET_SSW_INT_M RVMODEL_SET_SSW_INT
    #endif
  #endif
#endif

#endif // RVTEST_DRIVER (interrupt implementation checks)

#endif // STANDARD_SM_SUPPORTED || S_SUPPORTED

##### Guest External Interrupts #####
// RVTEST_SGEI_INTR_IMPL (H with GEILEN > 0, derived_config.h) says guest interrupt files exist.
// hgeip is read-only, so the platform must provide a way to raise and clear each hgeip bit.
// The raise and clear are in the driver, so these checks run in the driver build.
#ifdef RVTEST_DRIVER
  #if defined(RVTEST_SGEI_INTR_IMPL) && !defined(RVMODEL_SET_GUEST_EXT_INT)
    #error "H is implemented with NUM_EXTERNAL_GUEST_INTERRUPTS (GEILEN) > 0 but RVMODEL_SET_GUEST_EXT_INT is not defined. Define it in rvmodel_macros.h, or set GEILEN to 0 if the platform has no guest interrupt files."
  #endif

  #ifdef RVMODEL_SET_GUEST_EXT_INT
    #ifndef RVMODEL_CLR_GUEST_EXT_INT_M
      #define RVMODEL_CLR_GUEST_EXT_INT_M RVMODEL_CLR_GUEST_EXT_INT
    #endif

    #ifndef RVMODEL_SET_GUEST_EXT_INT_M
      #define RVMODEL_SET_GUEST_EXT_INT_M RVMODEL_SET_GUEST_EXT_INT
    #endif
  #endif
#endif // RVTEST_DRIVER

##### Sscofpmf #####
// The counter and its event selector are values in the dut_environment block. The code that
// raises the event is in the driver (rvmodel_mhpmevent_code).
#ifdef SSCOFPMF_SUPPORTED
  #if !defined(RVMODEL_HPM_COUNTER) || !defined(RVMODEL_MHPMEVENT_VAL)
    #error "Sscofpmf is implemented but RVMODEL_HPM_COUNTER or RVMODEL_MHPMEVENT_VAL is not defined. Define them in the dut_environment block of the UDB config."
  #endif
  #if defined(RVTEST_DRIVER) && !defined(RVMODEL_MHPMEVENT_CODE)
    #error "Sscofpmf is implemented but RVMODEL_MHPMEVENT_CODE is not defined. Define it in rvmodel_macros.h."
  #endif
  #if (RVMODEL_HPM_COUNTER < 3) || (RVMODEL_HPM_COUNTER > 31)
    #error "RVMODEL_HPM_COUNTER must be an HPM counter index from 3 to 31."
  #endif

  // UDB defines UDB_HPM_COUNTER<n>_WIDTH only for implemented counters, and #if reads an undefined
  // name as 0. RVMODEL_HPM_COUNTER is pasted into that name, so it must be a plain number.
  #define RVTEST_HPM_WIDTH_(n) UDB_HPM_COUNTER##n##_WIDTH
  #define RVTEST_HPM_WIDTH(n)  RVTEST_HPM_WIDTH_(n)
  #if RVTEST_HPM_WIDTH(RVMODEL_HPM_COUNTER) == 0
    #error "RVMODEL_HPM_COUNTER names an HPM counter that is not implemented (HPM_COUNTER_EN) or has width 0."
  #endif

  // CSRs of the HPM counter selected by RVMODEL_HPM_COUNTER. The high halves exist only on RV32.
  #define RVTEST_CSR_MHPMEVENT    (CSR_MHPMEVENT3 + RVMODEL_HPM_COUNTER - 3)
  #define RVTEST_CSR_MHPMCOUNTER  (CSR_MHPMCOUNTER3 + RVMODEL_HPM_COUNTER - 3)
  #define RVTEST_CSR_MHPMEVENTH   (CSR_MHPMEVENT3H + RVMODEL_HPM_COUNTER - 3)
  #define RVTEST_CSR_MHPMCOUNTERH (CSR_MHPMCOUNTER3H + RVMODEL_HPM_COUNTER - 3)
#endif // SSCOFPMF_SUPPORTED

##### Configuration Limitations #####
#if UDB_NUM_PMP_ENTRIES > 0
  #ifndef UDB_PMP_NAPOT_SUPPORTED
    #error "DUTs with PMP but without NAPOT support are not currently supported by ACTs. Please report this as an issue on the riscv/riscv-arch-test repository."
  #endif
  #if UDB_NUM_USABLE_PMP_ENTRIES < 8
    #error "DUTs with fewer than 8 usable PMP entries are not currently supported by ACTs. Please report this as an issue on the riscv/riscv-arch-test repository."
  #endif
#endif

// Boot and the S/U-mode tests write satp = 0 to run untranslated
#if defined(S_SUPPORTED) && !defined(UDB_SATP_MODE_BARE)
  #error "DUTs with S-mode but without satp.MODE = Bare (SATP_MODE_BARE: false) are not currently supported by ACTs. Please report this as an issue on the riscv/riscv-arch-test repository."
#endif

// Generated vector tests size their data and signature regions for VLEN <= RVTEST_VLEN_MAX.
// Larger VLENs are legal but not yet supported.
#if defined(RVTEST_VLEN_MAX) && (UDB_VLEN > RVTEST_VLEN_MAX)
    #error "UDB_VLEN exceeds RVTEST_VLEN_MAX, the largest VLEN the vector tests currently support. Please open an issue at https://github.com/riscv/riscv-arch-test/issues with your VLEN so that support can be prioritized."
#endif
