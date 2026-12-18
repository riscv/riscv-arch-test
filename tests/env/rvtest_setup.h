# test_setup.h
# Main riscv-arch-test test macros
# Jordan Carlin jcarlin@hmc.edu October 2025, Sadhvi Narayanan sanarayanan@hmc.edu February 2026
# SPDX-License-Identifier: BSD-3-Clause

// Absolute .option arch strings used to bracket the FP/vector register init below.
// An absolute arch string resets the arch for the block (rather than adding to the
// test's -march), so it drops any mutually-exclusive extension the test declared
// (e.g. Zfinx in the Sm/Ssstateen suites, which conflicts with F). .option pop then
// restores the test's real march. Supersets are harmless: only the init instructions
// are emitted inside the block. See rv..imafdcv (V implies zve64d->d->f->m).
#if __riscv_xlen == 64
  #define RVTEST_FP_INIT_ARCH  rv64if
  #define RVTEST_VEC_INIT_ARCH rv64imfv
#else
  #define RVTEST_FP_INIT_ARCH  rv32if
  #define RVTEST_VEC_INIT_ARCH rv32imfv
#endif

/*************************************** RVTEST_BEGIN **************************************/
/**** RVTEST_BEGIN sets up the test environment and is run before the actual test code. ****/
/**** - sets up main entry point labels                                                 ****/
/**** - runs model specific boot code                                                   ****/
/**** - instantiates trap prologs when STANDARD_SM_SUPPORTED is defined                 ****/
/**** - initializes regs                                                                ****/
/**** - defines rvtest_code_begin global label                                          ****/
/*******************************************************************************************/
.macro RVTEST_BEGIN
  // Set text section for code begin
  .section .text.init
  .global rvtest_entry_point
  rvtest_entry_point:

  // Globally disable linker relaxation
  // The linker tries to simplify some code sequences (auipc + addi, jumps, etc.) by default.
  // This disables that behavior to ensure tests match the desired assembly. The unusual structure
  // of the ACT tests (compared to standard production code) also has a tendency to hit bugs in the
  // relaxation process (including incorrect addresses being loaded and c.nops being inserted when
  // they shouldn't be), so just disable it since we don't care about optimizations.
  .option push
  .option norelax

  // Disable assembler/linker optimizations for RVTEST_BEGIN
  .option push
  .option norvc

  // Include model specific boot code
  // potentially long call to code after the data segment.
  LA(ra, rvmodel_boot)
  jalr ra

  // Create new section so that .{b/p2}align directives in the test code don't affect the
  // entry point address. The assembler increases a section's overall alignment to
  // the largest .{b/p2}align in that section, so any large .{b/p2}align used in a test would
  // increase .text.init's alignment, shifting rvtest_entry_point to an unexpected
  // address. Placing test code in its own section avoids that because the .text.rvtest
  // section will have its own alignment. This requires .text.init and .text.rvtest
  // to be in separate output sections in the linker script.
  .section .text.rvtest

  // Test initialization
  // Start of test
  .global rvtest_code_begin
  rvtest_code_begin:

  .option pop
.endm
/*********************************** end of RVTEST_BEGIN ***********************************/


/************************************* RVTEST_CODE_END *************************************/
/**** RVTEST_CODE_END is run after the actual test code.                                ****/
/**** - Switch to M Mode                                                                ****/
/**** - instantiates trap epilogs when STANDARD_SM_SUPPORTED is defined                 ****/
/**** - Instantiate trap handlers for each priv mode                                    ****/
/**** - Include headers that contain code (not macros) that would throw off the address ****/
/**** - Terminate test with call to RVMODEL_HALT                                        ****/
/*******************************************************************************************/
// Turn off M-mode landing pads (mseccfg.MLPE) on the way out of a test. The end-of-test
// and failure code, the epilogs and rvmodel_halt_fail are not written with landing pads,
// so an indirect jump among them (such as jr T1 to rvmodel_halt_fail) would otherwise
// raise a software-check exception when a test left MLPE set.
.macro RVTEST_MLPE_OFF
  #if defined(ZICFILP_SUPPORTED) && defined(STANDARD_SM_SUPPORTED) // runs in M-mode only with the T-SEE
    LI(     T1, MSECCFG_MLPE)
    csrc    mseccfg, T1
  #endif
.endm

.macro RVTEST_CODE_END
  // Disable assembler/linker optimizations for RVTEST_CODE_END
  .option push
  .option norvc
  .global rvtest_code_end       // define the label and make it available
  /**** MPRV must be clear here !!! ****/

  // The following epilog and checks are needed if there is any trap handler.  Right now, it is not
  // invoked unless there is STANDARD_SM_SUPPORTED.  A user with custom M-mode will need
  // to reimplement many parts of this macro.
  // Start the end-of-test code and the trap handlers that follow it on a fresh page, so a
  // test can map its own code for U-mode while keeping the handlers supervisor-only.
  // Jump over the alignment padding rather than executing it.
  j rvtest_code_end
  .p2align 12
  rvtest_code_end:
  // The default unexpected-interrupt handlers reach rvtest_code_end and
  // rvtest_code_end_mmode with jr T1, which sets ELP when Zicfilp is enabled in that
  // mode, so both start with a 4-byte-aligned lpad 0 (a no-op otherwise).
    auipc   x0, 0                     // lpad 0

  // The checks and epilogs read M-mode CSRs. The test body and the default
  // unexpected-interrupt handlers can reach this point in any mode. Callers in
  // the M-mode trap handler use the _mmode entry (see rvtest_fail_epilogs).
    #ifdef STANDARD_SM_SUPPORTED
      RVTEST_TSBI_GOTO_MMODE
    #endif
  .p2align 2
  rvtest_code_end_mmode:
    auipc   x0, 0                     // lpad 0
    RVTEST_MLPE_OFF

  // An early exit from a trap handler (trap signature overflow, a handler abort or an
  // unexpected interrupt) leaves a marker in T5. Report it first: the test did not run
  // to completion, so the signature counts below would mismatch, and the signature
  // pointer (DEFAULT_SIG_REG = sp) still holds the handler's save-area pointer.
  #ifdef STANDARD_SM_SUPPORTED
    check_trap_sig_overflow:
      LA(     T4, trap_sig_overflow)
      bne     T4, T5, check_abort_test
      LA(a0, failstr)
      call rvmodel_io_write_str
      LA(a0, begin_debugstr)
      call rvmodel_io_write_str
      LA(a0, trap_sig_overflowstr)
      call rvmodel_io_write_str
      LA(a0, endstr)
      call rvmodel_io_write_str
      j       rvtest_fail_epilogs_mmode // already in M-mode after the switch above

    check_abort_test:
      LI(     T4, 0xBAD0DEAD)           // T5 holds 0xBAD0DEAD if abort_test was executed
      bne     T4, T5, check_unexpected_int
      jal     T2, failedtest_trap_x7_x9
      RVTEST_WORD_PTR abort_test
      RVTEST_WORD_PTR abortstr
      .word   CSR_MEPC

    // T5 holds unexpected_int_str if a default RVMODEL interrupt macro or the trap
    // handler's default clear routine aborted the test (see RVTEST_DFLT_INT_HNDLR).
    check_unexpected_int:
      LA(     T4, unexpected_int_str)
      bne     T4, T5, check_end_of_abnormal
      LA(a0, failstr)
      call rvmodel_io_write_str
      LA(a0, begin_debugstr)
      call rvmodel_io_write_str
      LA(a0, unexpected_int_str)
      call rvmodel_io_write_str
      LA(a0, endstr)
      call rvmodel_io_write_str
      j       rvtest_fail_epilogs_mmode // already in M-mode after the switch above
    check_end_of_abnormal:
  #endif

  #ifndef RVTEST_NOSIG
    // Check the regular signature offset to make sure the correct number of
    // signature updates occurred.
    check_regular_sig_offset:
      LA(     T4, signature_base)       // T4, not T1: rvmodel_io_write_str clobbers T1-T3
      sub     T4, DEFAULT_SIG_REG, T4
      LA(     T3, final_sig_offset)
    #ifdef RVTEST_SELFCHECK
      LREG    DEFAULT_TEMP_REG, 0(T3)
      beq     DEFAULT_TEMP_REG, T4, check_regular_sig_offset_done
    #else
      SREG    T4, 0(T3)
      beq     x0, x0, check_regular_sig_offset_done
    #endif

      // Print only the expected and actual offsets for this framework error.
      LA(a0, failstr)
      call rvmodel_io_write_str
      LA(a0, begin_debugstr)
      call rvmodel_io_write_str
      LA(a0, regular_sig_offset_header)
      call rvmodel_io_write_str
      LA(a0, regular_sig_offset_actual_str)
      call rvmodel_io_write_str
      mv      a0, T4
      li      a1, UDB_MXLEN
      jal     ra, failedtest_hex_to_str
      LA(a0, ascii_buffer)
      call rvmodel_io_write_str
      LA(a0, regular_sig_offset_expected_str)
      call rvmodel_io_write_str
      LA(T3, final_sig_offset)
      LREG    a0, 0(T3)
      li      a1, UDB_MXLEN
      jal     ra, failedtest_hex_to_str
      LA(a0, ascii_buffer)
      call rvmodel_io_write_str
      LA(a0, endstr)
      call rvmodel_io_write_str
      j       rvtest_fail_epilogs_mmode // already in M-mode after the switch above
    check_regular_sig_offset_done:
  #endif

  #ifdef STANDARD_SM_SUPPORTED
    // Check trap signature offset to make sure the correct number of traps occurred.
    // This is a trap-framework diagnostic, not a normal signature check. Pass the
    // already-available actual and expected offsets to the trap failure entry before
    // any diagnostic code can fault and overwrite trap CSRs.
    check_trap_sig_offset:
    #ifndef RVTEST_NOSIG
      LA(     T1, Mtrap_sig)
      LREG    T1, 0(T1)               // Trap signature pointer
      LA(     T2, trap_sigptr)        // Base address of trap signature region
      sub     T1, T1, T2              // Calculate DUT trap signature byte count
      LA(     T3, final_trap_sig_offset)
    #ifdef RVTEST_SELFCHECK
      LREG    DEFAULT_TEMP_REG, 0(T3) // Reference trap signature byte count
      beq     DEFAULT_TEMP_REG, T1, run_epilogs
    #else
      SREG    T1, 0(T3)               // Save reference trap signature byte count
      beq     x0, x0, run_epilogs
    #endif
      jal     T2, failedtest_trap_x7_x9
      RVTEST_WORD_PTR check_trap_sig_offset
      RVTEST_WORD_PTR trap_sig_offset_mismatch
    #endif

  #endif

  // Restore xTVEC, trampoline, regs for each mode in opposite order that they were saved.
  run_epilogs:
    LI(T5, 0)                         // normal termination
    j   run_epilogs_body

  // Failure reporting reaches this entry after printing its diagnostic. Run the epilogs
  // before the failure halt. With Smdbltrp, an ecall to switch to M-mode is a double trap
  // when mstatus.MDT=1 in M-mode. Callers in an M-mode trap handler use the _mmode entry.
  // An M-mode test body can also set MDT, so skip the switch if the last T-SBI mode
  // change was to M-mode.
  // The failure paths in the trap handlers reach both entries with jr T1, which sets ELP
  // when Zicfilp is enabled in that mode, so each starts with a 4-byte-aligned lpad 0.
  .p2align 2
  rvtest_fail_epilogs:
    auipc   x0, 0                     // lpad 0
    #ifdef STANDARD_SM_SUPPORTED
      LA(T1, rvtest_current_mode)
      LREG T1, 0(T1)
      beqz T1, rvtest_fail_epilogs_mmode
      RVTEST_TSBI_GOTO_MMODE
    #endif
  .p2align 2
  rvtest_fail_epilogs_mmode:
    auipc   x0, 0                     // lpad 0
    RVTEST_MLPE_OFF
    LI(T5, 1)

  run_epilogs_body:
    #ifdef STANDARD_SM_SUPPORTED
      #ifdef S_SUPPORTED
        // Exact reverse of the prolog order (M, S, V).
        #ifdef H_SUPPORTED
          RVTEST_TRAP_EPILOG V        // actual v-mode prolog/epilog/handler code
        #endif
        RVTEST_TRAP_EPILOG S          // actual s-mode prolog/epilog/handler code
      #endif
      RVTEST_TRAP_EPILOG M            // actual m-mode prolog/epilog/handler code
      LA(T1, rvtest_trap_prolog_error)
      LREG T1, 0(T1)
      bnez T1, rvtest_trap_setup_failed
    #endif
    beqz T5, exit_cleanup
    LA(T1, rvmodel_halt_fail)
    jr T1

  // Terminate test with passing status
  exit_cleanup:
    LA(a0, successstr)
    call rvmodel_io_write_str
    call rvmodel_halt_pass

  // Terminate the test with a failure message
  // Does not include any debug information.
  // Used for C tests that print their own failure messages inline.
  .global rvtest_fail_summary
  rvtest_fail_summary:
    LA(a0, failstr)
    call rvmodel_io_write_str
    j       rvtest_fail_epilogs

  rvtest_fail_summary_mmode:
    LA(a0, failstr)
    call rvmodel_io_write_str
    j       rvtest_fail_epilogs_mmode

  rvtest_trap_setup_failed:
    bnez T5, 1f                       // failure path already printed failstr
    LA(a0, failstr)
    call rvmodel_io_write_str
1:
    LA(a0, rvtest_trap_prolog_error)
    LREG a0, 0(a0)
    call rvmodel_io_write_str
    LA(T1, rvmodel_halt_fail)
    jr T1

  // Terminate the test with a failure message indicating the trap signature overflowed
  trap_sig_overflow:
    LA(T5, trap_sig_overflow)
    j       rvtest_code_end // switch to M-mode and clean up and terminate
  trap_sig_overflow_mmode:            // from the M-mode trap handler, which leaves without mret
    RVTEST_CLEAR_MDT T4
    LA(T5, trap_sig_overflow)
    j       rvtest_code_end_mmode

  // Terminate test with a failure message
  abort_test:
    LI(     T5, 0xBAD0DEAD)
    j       rvtest_code_end // switch to M-mode and clean up and terminate
  abort_test_mmode:                   // from the M-mode trap handler, which leaves without mret
    RVTEST_CLEAR_MDT T4
    LI(     T5, 0xBAD0DEAD)
    j       rvtest_code_end_mmode

  // Instantiate trap handlers for each priv mode
  // Guard matches the RVTEST_TRAP_EPILOG guard above: rvtest_Mend (and sibling
  // labels) are defined by RVTEST_TRAP_EPILOG, so the handler that references
  // them must only be emitted when the epilog is also emitted.
  #ifdef STANDARD_SM_SUPPORTED
    INSTANTIATE_MODE_MACRO RVTEST_TRAP_HANDLER
    // Fast illegal-instruction handler for high-trap-volume suites (Ssstrict).
    // The prolog installs it in mtvec/stvec instead of the standard trampolines.
    #ifdef RVTEST_USE_FAST_TRAP_HANDLER
      RVTEST_FAST_TRAP_HANDLER
    #endif
  #endif

  // Include test failure handling code
  RVTEST_FAILURE_CODE

  // All model-specific (RVMODEL_*) code lives in the dedicated .text.rvmodel
  // section, placed AFTER .data by the linker script. This isolates variable-
  // sized macro expansions (they differ between the DUT build and the Sail
  // reference build) from the .text section so that test-visible symbols in
  // .data (scratch, begin_signature, etc.) have identical addresses in both
  // the .elf and .sig.elf builds.
  .pushsection .text.rvmodel,"ax",@progbits

  // Instantiate invisible trap handler if required
  #ifdef STANDARD_SM_SUPPORTED
    #ifdef RVTEST_INVISIBLE_TRAP_HANDLER
      RVTEST_INVISIBLE_TRAP_HANDLER_CODE
    #endif
  #endif

  // Model specific boot code
  rvmodel_boot:
    #ifdef RVMODEL_BOOT
      RVMODEL_BOOT
    #endif
    #ifdef RVMODEL_IO_INIT
      RVMODEL_IO_INIT(T1, T2, T3)
    #endif

    #ifdef S_SUPPORTED
      rvtest_identity_map:
        // Identity maps rvtest_data_begin, forming an aligned Sv32 megapage,
        // Sv39 gigapage, Sv48 terapage and Sv57 petapage.
        // This allows the S-mode trap handler and save area to be accessed
        // without requiring prior page table entries setup.
        // The map is written in M-mode before the boot mode switch, so sfence.vma can legally
        // order the stores before the implicit page-table reads of later translations.
        // The fence is needed even on harts without PMP, where boot does no other sfence.vma.
        LA(T1, rvtest_Sroot_pg_tbl)
        LA(T2, rvtest_data_begin)
        #if __riscv_xlen == 32
          srli T3, T2, 22
          andi T3, T3, 0x3FF
          slli T4, T3, 20
          ori  T4, T4, 0xCF
          slli T3, T3, 2
          add  T3, T1, T3
          sw   T4, 0(T3)
        #else
          .set VPN_SHIFT, 21
          .rept (3)
            .set VPN_SHIFT, VPN_SHIFT+9
            srli T3, T2, VPN_SHIFT
            andi T3, T3, 0x1FF
            slli T4, T3, VPN_SHIFT-2
            ori  T4, T4, 0xCF
            slli T3, T3, 3
            add  T3, T1, T3
            sd   T4, 0(T3)
          .endr
        #endif
        RVTEST_SFENCE_VMA_IF_SUPPORTED
    #endif

    // Boot to the lowest supported privilege mode unless a test requests M-mode or S-mode.
    RVTEST_BOOT_TO_MMODE
    // The BOOT_TO_MMODE symbol will be defined in any tests that should run in M-mode.
    // Otherwise continue to a lower privilege mode (if one exists) depending on the type of test
    #ifndef BOOT_TO_MMODE
      #ifdef S_SUPPORTED
        RVTEST_BOOT_TO_SMODE
      #endif
      // The BOOT_TO_SMODE symbol will be defined in any tests that should run in S-mode.
      // Otherwise continue to U-mode if U-mode supported
      #ifndef BOOT_TO_SMODE
        #ifdef U_SUPPORTED
          RVTEST_BOOT_TO_UMODE
        #endif
      #endif
    #endif

    // Clear the global trap counter at the end of boot code
    LA (T1, rvtest_trap_count)
    SREG zero, 0(T1)

    RVTEST_INIT_REGS // Put deterministic values in each register

    LA (T2, rvtest_code_begin)
    jr T2                         // Jump back to the start of the test; x7 does not set ELP (Zicfilp)

  rvmodel_io_write_str:
    // a0 = string pointer; T1-T3 (x6-x8) are scratch. Clobbers ra.
    // Use rvmodel_io_write_str_c for C-ABI compatible version.
    RVMODEL_IO_WRITE_STR(T1, T2, T3, a0)
    ret

  .global rvmodel_io_write_str_c
  rvmodel_io_write_str_c:
    addi sp, sp, -16
    SREG ra, 0(sp)
    SREG s0, REGWIDTH(sp)
    call rvmodel_io_write_str
    LREG s0, REGWIDTH(sp)
    LREG ra, 0(sp)
    addi sp, sp, 16
    ret

  rvmodel_halt_pass:
    RVMODEL_HALT_PASS
    j . // Explicit non-returning tail if the macro returns (it should not)

  rvmodel_halt_fail:
    RVMODEL_HALT_FAIL
    j . // Explicit non-returning tail if the macro returns (it should not)

  //////////////////////
  // Interrupt functions
  // All these functions can touch a0 and a1 and a2
  //////////////////////

  // Note: _ms and _su are shared implementations
  // used for multiple privilege modes

  // A write to msip, mtimecmp, or stimecmp reaches mip only eventually. After
  // clearing an interrupt source, poll mip until the pending bit reads 0, for at most
  // RVMODEL_INTERRUPT_LATENCY iterations, so the interrupt is not taken again
  // when the test next enables it. The _SET flavors wait for the bit to read 1.
  // The _SU flavors read mip through T-SBI. done is beqz or bnez.
  .macro RVTEST_WAIT_MIP_M mask, done
    LI_FIXED_LEN(a2, RVMODEL_INTERRUPT_LATENCY)
    1:
    csrr a0, mip
    andi a0, a0, \mask
    \done a0, 2f // pending bit has the expected value
    beqz a2, 2f // latency exhausted
    addi a2, a2, -1
    j 1b
    2:
  .endm

  .macro RVTEST_WAIT_MIP_SU mask, done
    LI_FIXED_LEN(a2, RVMODEL_INTERRUPT_LATENCY)
    1:
    RVTEST_TSBI_CSR_READ(CSR_MIP) // a0 = mip; a2 is preserved
    andi a0, a0, \mask
    \done a0, 2f // pending bit has the expected value
    beqz a2, 2f // latency exhausted
    addi a2, a2, -1
    j 1b
    2:
  .endm

  .macro RVTEST_WAIT_MIP_CLEAR_M mask
    RVTEST_WAIT_MIP_M \mask, beqz
  .endm

  .macro RVTEST_WAIT_MIP_SET_M mask
    RVTEST_WAIT_MIP_M \mask, bnez
  .endm

  .macro RVTEST_WAIT_MIP_CLEAR_SU mask
    RVTEST_WAIT_MIP_SU \mask, beqz
  .endm

  .macro RVTEST_WAIT_MIP_SET_SU mask
    RVTEST_WAIT_MIP_SU \mask, bnez
  .endm

  // Read the time that stimecmp is compared against into a0: the low (word = lo) or high (word = hi)
  // word on RV32, or all of it on RV64. With Zicntr this is the time CSR (natively, or emulated from
  // mtime by the invisible trap handler); otherwise it is mtime, read directly in M-mode or through
  // T-SBI from S- and U-mode. Clobbers a1; a2 is preserved.
  .macro RVTEST_READ_TIME mode, word=lo
    #ifdef ZICNTR_SUPPORTED
      .ifc \word, hi
        csrr a0, timeh
      .else
        csrr a0, time
      .endif
    #else
      LI_FIXED_LEN(a1, RVMODEL_MTIME_ADDRESS)
      .ifc \mode, M
        #if UDB_MXLEN == 32
          .ifc \word, hi
            lw a0, 4(a1)
          .else
            lw a0, 0(a1)
          .endif
        #else
          ld a0, 0(a1)
        #endif
      .else
        #if UDB_MXLEN == 32
          .ifc \word, hi
            RVTEST_TSBI_LWP4 // lw a0, 4(a1)
          .else
            RVTEST_TSBI_LW // lw a0, 0(a1)
          .endif
        #else
          RVTEST_TSBI_LD // ld a0, 0(a1)
        #endif
      .endif
    #endif
  .endm

  #if defined(H_SUPPORTED) && defined(SSTC_SUPPORTED)
    // vstimecmp = time + htimedelta + RVMODEL_TIMER_INT_SOON_DELAY, reading the time with
    // RVTEST_READ_TIME (mtime without Zicntr) in the given mode. On RV32 the low word is
    // written first, with the high word all 1s so the split update cannot fire early, and the
    // carries out of the low-word sums are added to the high word.
    .macro RVTEST_SET_VSSTC_INT_SOON mode
      #if UDB_MXLEN == 32
        li a0, -1
        csrw vstimecmph, a0
        RVTEST_READ_TIME \mode, lo // a0 = time low word
        csrr a1, htimedelta
        add a0, a0, a1
        sltu a2, a0, a1 // a2 = carry
        LI_FIXED_LEN(a1, RVMODEL_TIMER_INT_SOON_DELAY)
        add a0, a0, a1
        sltu a1, a0, a1
        add a2, a2, a1 // a2 = both carries
        csrw vstimecmp, a0
        RVTEST_READ_TIME \mode, hi // a0 = time high word; a2 is preserved
        add a2, a2, a0
        csrr a1, htimedeltah
        add a2, a2, a1
        csrw vstimecmph, a2
      #else
        RVTEST_READ_TIME \mode // a0 = time
        csrr a1, htimedelta
        add a0, a0, a1
        LI_FIXED_LEN(a1, RVMODEL_TIMER_INT_SOON_DELAY)
        add a0, a0, a1
        csrw vstimecmp, a0
      #endif
    .endm
  #endif

  // Flavors to run from M-mode

  #ifdef STANDARD_SM_SUPPORTED

    rvtest_set_mtime_int_soon_m:
      #if defined(RVMODEL_MTIME_ADDRESS) && defined(RVMODEL_MTIMECMP_ADDRESS) && defined(RVMODEL_TIMER_INT_SOON_DELAY)
        LI_FIXED_LEN(a2, RVMODEL_TIMER_INT_SOON_DELAY)
        #if UDB_MXLEN == 32
          LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
          li a0, -1
          sw a0, 4(a1) // mtimecmp high word = all 1s so the split update cannot fire early
          LI_FIXED_LEN(a1, RVMODEL_MTIME_ADDRESS)
          lw a0, 0(a1) // read mtime low word
          add a0, a0, a2 // add delay to mtime low word
          LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
          sw a0, 0(a1) // write to mtimecmp low word
          mv a2, a0 // Save mtimecmp low word
          LI_FIXED_LEN(a1, RVMODEL_MTIME_ADDRESS)
          lw a0, 4(a1) // read mtime high word
          LI_FIXED_LEN(a1, RVMODEL_TIMER_INT_SOON_DELAY)
          bgeu a2, a1, 1f // skip if didn't wrap
          addi a0, a0, 1 // increment mtime high word
          1:
          LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
          sw a0, 4(a1) // write to mtimecmp high word
        #else
          LI_FIXED_LEN(a1, RVMODEL_MTIME_ADDRESS)
          ld a0, 0(a1) // read mtime
          add a0, a2, a0 // add delay to mtime
          LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
          sd a0, 0(a1) // write to mtimecmp
        #endif
      #endif
      ret

    rvtest_set_mtime_int_m:
      #ifdef RVMODEL_MTIMECMP_ADDRESS
        LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
        sw zero, 4(a1)
        sw zero, 0(a1)
      #endif
      ret

    rvtest_clr_mtime_int_m:
      #ifdef RVMODEL_MTIMECMP_ADDRESS
        LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
        li a2, -1 // all 1s
        sw a2, 4(a1)      // don't bother with lower bits, which stay at 0
        RVTEST_WAIT_MIP_CLEAR_M 0x80 // mip.MTIP
      #endif
      ret

    rvtest_set_msw_int_m:
      #ifdef RVMODEL_MSIP_ADDRESS
        LI_FIXED_LEN(a1, RVMODEL_MSIP_ADDRESS)
        li a2, 1
        sw a2, 0(a1) // normal way to set MSI is to write a 1 to MSIP
      #elif defined(RVMODEL_SET_MSW_INT_M)
        RVMODEL_SET_MSW_INT_M(a0, a1) // if normal way isn't supported, use platform-specific method
      #endif
      ret

    rvtest_clr_msw_int_m:
      #ifdef RVMODEL_MSIP_ADDRESS
        LI_FIXED_LEN(a1, RVMODEL_MSIP_ADDRESS)
        sw zero, 0(a1) // normal way to clear MSI is to write a 0 to MSIP
        RVTEST_WAIT_MIP_CLEAR_M 0x8 // mip.MSIP
      #elif defined(RVMODEL_CLR_MSW_INT_M)
        RVMODEL_CLR_MSW_INT_M(a0, a1) // if normal way isn't supported, use platform-specific method
      #endif
      ret

    rvtest_set_mext_int_m:
      #ifdef RVMODEL_SET_MEXT_INT_M
        RVMODEL_SET_MEXT_INT_M(a0, a1) // platform-specific interrupt controller
      #endif
      ret

    rvtest_clr_mext_int_m:
      #ifdef RVMODEL_CLR_MEXT_INT_M
        RVMODEL_CLR_MEXT_INT_M(a0, a1) // platform-specific interrupt controller
      #endif
      ret

    #ifdef SSTC_SUPPORTED
      rvtest_set_sstc_int_soon_m:
        LI_FIXED_LEN(a2, RVMODEL_TIMER_INT_SOON_DELAY)
        #if UDB_MXLEN == 32
          li a0, -1
          csrw stimecmph, a0 // stimecmp high word = all 1s so the split update cannot fire early
          RVTEST_READ_TIME M, lo // a0 = time low word
          add a2, a0, a2 // stimecmp low word = time low word + delay
          csrw stimecmp, a2 // write low word of timer compare
          RVTEST_READ_TIME M, hi // a0 = time high word
          LI_FIXED_LEN(a1, RVMODEL_TIMER_INT_SOON_DELAY)
          bgeu a2, a1, 1f // skip if didn't wrap
          addi a0, a0, 1 // increment time high word
          1:
          csrw stimecmph, a0 // write high word of timer compare
        #else
          RVTEST_READ_TIME M // a0 = time
          add a1, a2, a0 // add delay to time
          csrw stimecmp, a1 // write to timer compare
        #endif
        ret

      // Set STI using Sstc. With menvcfg.STCE = 0, stimecmp has no effect, so skip the wait.
      rvtest_set_sstc_int_m:
        #if UDB_MXLEN == 32
          csrw stimecmph, zero // clear upper word of stimecmp
          csrr a0, menvcfgh
        #else
          csrr a0, menvcfg
        #endif
        csrw stimecmp, zero // clear stimecmp, set STI
        bgez a0, 3f // STCE is the sign bit
        RVTEST_WAIT_MIP_SET_M 0x20 // mip.STIP
        3:
        ret

      // Clear STI using Sstc.  Assumes menvcfg.STCE=1
      rvtest_clr_sstc_int_m:
        li a1, -1 // all 1s
        #if UDB_MXLEN == 32
          // Upper word first, which is what actually clears STI; the lower word then makes the
          // 64-bit stimecmp read all 1s as it does on RV64, and is never transiently armed.
          csrw stimecmph, a1 // set upper word of stimecmp to all 1s to clear STI
          csrw stimecmp, a1  // and the lower word, so the whole register is all 1s
        #else
          csrw stimecmp, a1 // set stimecmp to all 1s to clear STI
        #endif
        RVTEST_WAIT_MIP_CLEAR_M 0x20 // mip.STIP
        ret

      // Clear STI from S-mode using Sstc.  Assumes menvcfg.STCE=1
      rvtest_clr_sstc_int_s:
        li a1, -1 // all 1s
        #if UDB_MXLEN == 32
          // Upper word first, which is what actually clears STI; the lower word then makes the
          // 64-bit stimecmp read all 1s as it does on RV64, and is never transiently armed.
          csrw stimecmph, a1 // set upper word of stimecmp to all 1s to clear STI
          csrw stimecmp, a1  // and the lower word, so the whole register is all 1s
        #else
          csrw stimecmp, a1 // set stimecmp to all 1s to clear STI
        #endif
        RVTEST_WAIT_MIP_CLEAR_SU 0x20 // mip.STIP
        ret

      #ifdef H_SUPPORTED
        // VS-level timer through vstimecmp, which is compared with time + htimedelta.
        // Assumes menvcfg.STCE = 1 and henvcfg.STCE = 1. The _ms routine runs in M-mode or
        // HS-mode, and the _m and _s ones in the mode they name.
        rvtest_set_vsstc_int_soon_m:
          RVTEST_SET_VSSTC_INT_SOON M
          ret

        // time + htimedelta >= 0 always holds (unsigned), so vstimecmp = 0 raises VSTIP at once
        rvtest_set_vsstc_int_ms:
          #if UDB_MXLEN == 32
            csrw vstimecmph, zero
          #endif
          csrw vstimecmp, zero
          ret

        // All 1s in vstimecmp clears VSTIP unless time + htimedelta is all 1s
        rvtest_clr_vsstc_int_m:
          li a1, -1
          #if UDB_MXLEN == 32
            csrw vstimecmph, a1 // upper word first, which is what clears VSTIP
          #endif
          csrw vstimecmp, a1
          RVTEST_WAIT_MIP_CLEAR_M 0x40 // mip.VSTIP
          ret

        rvtest_clr_vsstc_int_s:
          li a1, -1
          #if UDB_MXLEN == 32
            csrw vstimecmph, a1 // upper word first, which is what clears VSTIP
          #endif
          csrw vstimecmp, a1
          RVTEST_WAIT_MIP_CLEAR_SU 0x40 // mip.VSTIP
          ret
      #endif // H_SUPPORTED
    #endif // SSTC_SUPPORTED

    #ifdef S_SUPPORTED
      rvtest_set_stime_int_m:
        li a1, 1<<5 // STIP bit
        csrs mip, a1        // Trigger mip.STIP
        ret

      rvtest_clr_stime_int_m:
        li a1, 1<<5 // STIP bit
        csrc mip, a1        // Clear mip.STIP
        ret

      rvtest_set_ssw_int_m:
        // trigger with platform-specific interrupt controller if it exists, otherwise with mip.SSIP
        #ifdef RVMODEL_SET_SSW_INT_M
          RVMODEL_SET_SSW_INT_M(a0, a1)
        #else
          csrsi mip, 1<<1 // Trigger mip.SSIP
        #endif
        ret

      rvtest_clr_ssw_int_m:
        // clear using both platform-specific interrupt controller if it exists and mip.SSIP
        #ifdef RVMODEL_CLR_SSW_INT_M
          RVMODEL_CLR_SSW_INT_M(a0, a1)
        #endif
        csrci mip, 1<<1             /* Always called from M-mode; mip.SSIP must be cleared via mip */
        ret

      rvtest_set_sext_int_m:
        // trigger with platform-specific interrupt controller if it exists, otherwise with mip.SEIP
        #ifdef RVMODEL_SET_SEXT_INT_M
          RVMODEL_SET_SEXT_INT_M(a0, a1)
        #else
          li a1, 1<<9 // SEIP bit
          csrs mip, a1        // Trigger mip.SEIP
        #endif
        ret

      rvtest_clr_sext_int_m:
        // clear both platform-specific interrupt controller if it exists and mip.SEIP
        #ifdef RVMODEL_CLR_SEXT_INT_M
          RVMODEL_CLR_SEXT_INT_M(a0, a1)
        #endif
        li a1, 1<<9 // SEIP bit
        csrc mip, a1 // clear mip.SEIP
        ret
    #endif // S_SUPPORTED

    #ifdef RVTEST_SGEI_INTR_IMPL
      // Guest external interrupt a0 (1 to GEILEN) through the platform, which alone can write hgeip
      rvtest_set_guest_ext_int_m:
        RVMODEL_SET_GUEST_EXT_INT_M(a0, a1, a2)
        ret

      rvtest_clr_guest_ext_int_m:
        RVMODEL_CLR_GUEST_EXT_INT_M(a0, a1, a2)
        ret
    #endif // RVTEST_SGEI_INTR_IMPL
  #endif

  // Flavors to run from supervisor mode

  // These reach machine interrupt sources only through T-SBI, so they need a T-SEE but not
  // a standard M-mode; they are emitted whenever a lower privilege mode can call them.
  #ifdef U_SUPPORTED

    rvtest_set_mtime_int_soon_su:
      #if defined(RVMODEL_MTIME_ADDRESS) && defined(RVMODEL_MTIMECMP_ADDRESS) && defined(RVMODEL_TIMER_INT_SOON_DELAY)
        LI_FIXED_LEN(a2, RVMODEL_TIMER_INT_SOON_DELAY)
        #if UDB_MXLEN == 32
          LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
          li a2, -1
          RVTEST_TSBI_SWP4 // sw a2, 4(a1) // mtimecmp high word = all 1s so the split update cannot fire early
          LI_FIXED_LEN(a1, RVMODEL_MTIME_ADDRESS)
          LI_FIXED_LEN(a2, RVMODEL_TIMER_INT_SOON_DELAY)
          RVTEST_TSBI_LW // lw a0, 0(a1) // read mtime low word
          add a2, a0, a2 // add delay to mtime low word
          LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
          RVTEST_TSBI_SW // sw a2, 0(a1) // write to mtimecmp low word
          LI_FIXED_LEN(a1, RVMODEL_MTIME_ADDRESS)
          RVTEST_TSBI_LWP4 // lw a0, 4(a1) // read mtime high word
          LI_FIXED_LEN(a1, RVMODEL_TIMER_INT_SOON_DELAY)
          bgeu a2, a1, 1f // skip if didn't wrap
          addi a0, a0, 1 // increment mtime high word
          1:
          LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
          mv a2, a0 // Save mtimecmp high word
          RVTEST_TSBI_SWP4 // sw a2, 4(a1) // write to mtimecmp high word
        #else
          LI_FIXED_LEN(a1, RVMODEL_MTIME_ADDRESS)
          RVTEST_TSBI_LD // ld a0, 0(a1) // read mtime
          add a2, a2, a0 // add delay to mtime
          LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
          RVTEST_TSBI_SD // sd a2, 0(a1) // write to mtimecmp
        #endif
      #endif
      ret


    rvtest_set_mtime_int_su:
      #ifdef RVMODEL_MTIMECMP_ADDRESS
        LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
        li a2, 0 // store zero
        #if UDB_MXLEN == 32
          RVTEST_TSBI_SW // sw a2, 0(a1)
          RVTEST_TSBI_SWP4 // sw a2, 4(a1)
        #else
          RVTEST_TSBI_SD // sd a2, 0(a1)
        #endif
      #endif
      ret

    rvtest_clr_mtime_int_su:
      #ifdef RVMODEL_MTIMECMP_ADDRESS
        LI_FIXED_LEN(a1, RVMODEL_MTIMECMP_ADDRESS)
        li a2, -1 // all 1s
        RVTEST_TSBI_SWP4 // sw a2, 4(a1)      // don't bother with lower bits, which stay at 0
        RVTEST_WAIT_MIP_CLEAR_SU 0x80 // mip.MTIP
      #endif
      ret

    rvtest_set_msw_int_su:
      #ifdef RVMODEL_MSIP_ADDRESS
        LI_FIXED_LEN(a1, RVMODEL_MSIP_ADDRESS)
        li a2, 1
        RVTEST_TSBI_SW // sw a2, 0(a1) // normal way to set MSI is to write a 1 to MSIP
      #elif defined(RVMODEL_SET_MSW_INT)
        RVMODEL_SET_MSW_INT(a0, a1) // if normal way isn't supported, use platform-specific method
      #endif
      ret

    rvtest_clr_msw_int_su:
      #ifdef RVMODEL_MSIP_ADDRESS
        LI_FIXED_LEN(a1, RVMODEL_MSIP_ADDRESS)
        li a2, 0
        RVTEST_TSBI_SW // sw a2, 0(a1) // normal way to clear MSI is to write a 0 to MSIP
        RVTEST_WAIT_MIP_CLEAR_SU 0x8 // mip.MSIP
      #elif defined(RVMODEL_CLR_MSW_INT)
        RVMODEL_CLR_MSW_INT(a0, a1) // if normal way isn't supported, use platform-specific method
      #endif
      ret

    rvtest_set_mext_int_su:
      #ifdef RVMODEL_SET_MEXT_INT
        RVMODEL_SET_MEXT_INT(a0, a1) // platform-specific interrupt controller
      #endif
      ret

    rvtest_clr_mext_int_su:
      #ifdef RVMODEL_CLR_MEXT_INT
        RVMODEL_CLR_MEXT_INT(a0, a1) // platform-specific interrupt controller
      #endif
      ret
  #endif // U_SUPPORTED

  #ifdef S_SUPPORTED
    #ifdef SSTC_SUPPORTED
      rvtest_set_sstc_int_soon_s:
        LI_FIXED_LEN(a2, RVMODEL_TIMER_INT_SOON_DELAY)
        #if UDB_MXLEN == 32
          li a0, -1
          csrw stimecmph, a0 // stimecmp high word = all 1s so the split update cannot fire early
          RVTEST_READ_TIME S, lo // a0 = time low word
          add a2, a0, a2 // stimecmp low word = time low word + delay
          csrw stimecmp, a2 // write low word of timer compare
          RVTEST_READ_TIME S, hi // a0 = time high word
          LI_FIXED_LEN(a1, RVMODEL_TIMER_INT_SOON_DELAY)
          bgeu a2, a1, 1f // skip if didn't wrap
          addi a0, a0, 1 // increment time high word
          1:
          csrw stimecmph, a0 // write high word of timer compare
        #else
          RVTEST_READ_TIME S // a0 = time
          add a1, a2, a0 // add delay to time
          csrw stimecmp, a1 // write to timer compare
        #endif
        ret

      // Set STI from S-mode using Sstc.  Assumes menvcfg.STCE=1
      rvtest_set_sstc_int_s:
        #if UDB_MXLEN == 32
          csrw stimecmph, zero // clear upper word of stimecmp
        #endif
        csrw stimecmp, zero // clear stimecmp, set STI
        RVTEST_WAIT_MIP_SET_SU 0x20 // mip.STIP
        ret

      #ifdef H_SUPPORTED
        // Arm vstimecmp from HS-mode
        rvtest_set_vsstc_int_soon_s:
          RVTEST_SET_VSSTC_INT_SOON S
          ret
      #endif // H_SUPPORTED
    #endif // SSTC_SUPPORTED

    rvtest_set_stime_int_su:
      RVTEST_TSBI_CSR_SET(CSR_MIP, 1<<5) // set mip.STIP
      ret

    rvtest_clr_stime_int_su:
      RVTEST_TSBI_CSR_CLEAR(CSR_MIP, 1<<5) // clear mip.STIP
      ret

    rvtest_set_ssw_int_su:
      // trigger with platform-specific interrupt controller if it exists, otherwise with mip.SSIP.
      // sip.SSIP is read-only zero unless SSI is delegated, so write mip.SSIP through T-SBI,
      // which works whether or not mideleg.SSI is set.
      #ifdef RVMODEL_SET_SSW_INT
        RVMODEL_SET_SSW_INT(a0, a1)
      #else
        RVTEST_TSBI_CSR_SET(CSR_MIP, 1<<1) // set mip.SSIP
      #endif
      ret

    rvtest_clr_ssw_int_su:
      // clear using both platform-specific interrupt controller if it exists and mip.SSIP
      #ifdef RVMODEL_CLR_SSW_INT
        RVMODEL_CLR_SSW_INT(a0, a1)
      #endif
      RVTEST_TSBI_CSR_CLEAR(CSR_MIP, 1<<1) // clear mip.SSIP
      ret

    rvtest_set_sext_int_su:
      // trigger with platform-specific interrupt controller if it exists, otherwise with mip.SEIP
      #ifdef RVMODEL_SET_SEXT_INT
        RVMODEL_SET_SEXT_INT(a0, a1)
      #else
        RVTEST_TSBI_CSR_SET(CSR_MIP, 1<<9) // set mip.SEIP
      #endif
      ret

    rvtest_clr_sext_int_su:
      // clear both platform-specific interrupt controller if it exists and mip.SEIP
      #ifdef RVMODEL_CLR_SEXT_INT
        RVMODEL_CLR_SEXT_INT(a0, a1)
      #endif
      RVTEST_TSBI_CSR_CLEAR(CSR_MIP, 1<<9) // clear mip.SEIP
      ret

    #ifdef RVTEST_SGEI_INTR_IMPL
      // Guest external interrupt a0 (1 to GEILEN) through the platform, from any mode below M
      rvtest_set_guest_ext_int_su:
        RVMODEL_SET_GUEST_EXT_INT(a0, a1, a2)
        ret

      rvtest_clr_guest_ext_int_su:
        RVMODEL_CLR_GUEST_EXT_INT(a0, a1, a2)
        ret
    #endif // RVTEST_SGEI_INTR_IMPL

    // Flavors to run from user mode

    #ifdef SSTC_SUPPORTED
      rvtest_set_sstc_int_soon_u:
        LI_FIXED_LEN(a2, RVMODEL_TIMER_INT_SOON_DELAY)
        #if UDB_MXLEN == 32
          li a1, -1
          RVTEST_TSBI_CSR_WRITE_A1(CSR_STIMECMPH) // stimecmp high word = all 1s so the split update cannot fire early
          RVTEST_READ_TIME U, lo // a0 = time low word
          add a2, a0, a2 // stimecmp low word = time low word + delay
          mv a1, a2
          RVTEST_TSBI_CSR_WRITE_A1(CSR_STIMECMP) // write low word of timer compare
          RVTEST_READ_TIME U, hi // a0 = time high word
          LI_FIXED_LEN(a1, RVMODEL_TIMER_INT_SOON_DELAY)
          bgeu a2, a1, 1f // skip if didn't wrap
          addi a0, a0, 1 // increment time high word
          1:
          mv a1, a0
          RVTEST_TSBI_CSR_WRITE_A1(CSR_STIMECMPH) // write high word of timer compare
        #else
          RVTEST_READ_TIME U // a0 = time
          add a1, a2, a0 // add delay to time
          RVTEST_TSBI_CSR_WRITE_A1(CSR_STIMECMP) // write timer compare
        #endif
        ret

      // Set STI using Sstc. With menvcfg.STCE = 0, stimecmp has no effect, so skip the wait.
      rvtest_set_sstc_int_u:
        #if UDB_MXLEN == 32
          RVTEST_TSBI_CSR_WRITE(CSR_STIMECMPH, 0) // clear upper word of stimecmp
        #endif
        RVTEST_TSBI_CSR_WRITE(CSR_STIMECMP, 0) // clear stimecmp, set STI
        #if UDB_MXLEN == 32
          RVTEST_TSBI_CSR_READ(CSR_MENVCFGH) // a0 = menvcfgh
        #else
          RVTEST_TSBI_CSR_READ(CSR_MENVCFG) // a0 = menvcfg
        #endif
        bgez a0, 3f // STCE is the sign bit
        RVTEST_WAIT_MIP_SET_SU 0x20 // mip.STIP
        3:
        ret

      // Clear STI using Sstc.  Assumes menvcfg.STCE=1
      rvtest_clr_sstc_int_u:
        li a1, -1 // all 1s
        #if UDB_MXLEN == 32
          RVTEST_TSBI_CSR_WRITE_A1(CSR_STIMECMPH) // set upper word of stimecmp to all 1s to clear STI
          RVTEST_TSBI_CSR_WRITE_A1(CSR_STIMECMP)  // and the lower word, so the whole register is all 1s
        #else
          RVTEST_TSBI_CSR_WRITE_A1(CSR_STIMECMP) // set stimecmp to all 1s to clear STI
        #endif
        RVTEST_WAIT_MIP_CLEAR_SU 0x20 // mip.STIP
        ret
    #endif // SSTC_SUPPORTED
  #endif // S_SUPPORTED

  nop // Padding to ensure valid memory at the edge of the section

  .popsection

  .option pop

  // Pop the .option norelax from RVTEST_BEGIN
  .option pop
.endm
/******************************** end of RVTEST_CODE_END ***********************************/


/************************************ RVTEST_DATA_BEGIN ************************************/
/**** RVTEST_DATA_BEGIN appears after RVTEST_CODE_END and creates several data regions  ****/
/**** - Scratch region for temporary data storage                                       ****/
/**** - Save areas for each priv mode trap handler                                      ****/
/**** - Defines the start of the test data region                                       ****/
/*******************************************************************************************/
// Size of the scratch region in bytes. The default 264 bytes = 33 doublewords is enough for
// atomic reservation tests with offsets up to 256 bytes. A test that loads or stores at larger
// offsets defines SCRATCH_SIZE before including riscv_arch_test.h.
#ifndef SCRATCH_SIZE
  #define SCRATCH_SIZE 264
#endif
#if SCRATCH_SIZE < 264
  #error "SCRATCH_SIZE must be at least 264"
#endif

// Offsets of the CSRs saved at reset in rvtest_reset_csrs when RESET_TEST is defined
#define RESET_MSTATUS_OFFSET  (0*REGWIDTH)
#define RESET_MSTATUSH_OFFSET (1*REGWIDTH)
#define RESET_MISA_OFFSET     (2*REGWIDTH)
#define RESET_HGATP_OFFSET    (3*REGWIDTH)
#define RESET_VSATP_OFFSET    (4*REGWIDTH)
#define RESET_MSECCFG_OFFSET  (5*REGWIDTH)
#define RESET_MSTATEEN0_OFFSET  (6*REGWIDTH)
#define RESET_MSTATEEN1_OFFSET  (7*REGWIDTH)
#define RESET_MSTATEEN2_OFFSET  (8*REGWIDTH)
#define RESET_MSTATEEN3_OFFSET  (9*REGWIDTH)
#define RESET_MSTATEEN0H_OFFSET (10*REGWIDTH)
#define RESET_MSTATEEN1H_OFFSET (11*REGWIDTH)
#define RESET_MSTATEEN2H_OFFSET (12*REGWIDTH)
#define RESET_MSTATEEN3H_OFFSET (13*REGWIDTH)
#define RESET_VL_OFFSET         (14*REGWIDTH)
#define RESET_VTYPE_OFFSET      (15*REGWIDTH)
#define RESET_TSELECT_OFFSET    (16*REGWIDTH)
#define RESET_MCONTEXT_OFFSET   (17*REGWIDTH)
#define RESET_SCONTEXT_OFFSET   (18*REGWIDTH)
#define RESET_TCONTROL_OFFSET   (19*REGWIDTH)
// tdata1 of each trigger, from trigger 0, then tdata3 of each trigger
#define RESET_TDATA1_OFFSET     (20*REGWIDTH)
#ifdef UDB_SDTRIG_NUM_TRIGGERS
  #define RESET_TDATA3_OFFSET   ((20 + UDB_SDTRIG_NUM_TRIGGERS)*REGWIDTH)
  #define RESET_CSR_COUNT       (20 + 2*UDB_SDTRIG_NUM_TRIGGERS)
#else
  #define RESET_CSR_COUNT       20
#endif

.macro RVTEST_DATA_BEGIN
  // Scratch region of memory for tests (ie for loads/stores that are not part of signature)
  // The first 264 bytes are initialized with distinct values so tests can detect unintended
  // zeroing or aliasing, while remaining obviously recognizable as uninitialized scratch defaults.
  .data
  .p2align 8
  scratch:
    .dword 0xDEAD0001FFFEBEEF, 0xDEAD0002FFFDBEEF
    .dword 0xDEAD0003FFFCBEEF, 0xDEAD0004FFFBBEEF
    .dword 0xDEAD0005FFFABEEF, 0xDEAD0006FFF9BEEF
    .dword 0xDEAD0007FFF8BEEF, 0xDEAD0008FFF7BEEF
    .dword 0xDEAD0009FFF6BEEF, 0xDEAD000AFFF5BEEF
    .dword 0xDEAD000BFFF4BEEF, 0xDEAD000CFFF3BEEF
    .dword 0xDEAD000DFFF2BEEF, 0xDEAD000EFFF1BEEF
    .dword 0xDEAD000FFFF0BEEF, 0xDEAD0010FFEFBEEF
    .dword 0xDEAD0011FFEEBEEF, 0xDEAD0012FFEDBEEF
    .dword 0xDEAD0013FFECBEEF, 0xDEAD0014FFEBBEEF
    .dword 0xDEAD0015FFEABEEF, 0xDEAD0016FFE9BEEF
    .dword 0xDEAD0017FFE8BEEF, 0xDEAD0018FFE7BEEF
    .dword 0xDEAD0019FFE6BEEF, 0xDEAD001AFFE5BEEF
    .dword 0xDEAD001BFFE4BEEF, 0xDEAD001CFFE3BEEF
    .dword 0xDEAD001DFFE2BEEF, 0xDEAD001EFFE1BEEF
    .dword 0xDEAD001FFFE0BEEF, 0xDEAD0020FFDFBEEF
    .dword 0xDEAD0021FFDEBEEF
    .fill SCRATCH_SIZE - 264, 1, 0 // rest of a larger SCRATCH_SIZE

  // Temporary memory for RVTEST_SIGUPD_F.
  .p2align 4
  fp_sigupd_temp:
    .dword 0xDEADF001FFFEBEEF, 0xDEADF002FFFDBEEF

  // Global counter of the number of traps taken, incremented by every mode's
  // trap handler. Lives in .data (NOT the signature region) so it does not
  // participate in signature self-checking. Readable from any privilege mode
  // when paging is off (Bare mode ignores the PTE U bit).
  .p2align 3
  .global rvtest_trap_count
  rvtest_trap_count:
    .dword 0

  // Wait loop armed by wait_loop_arm() in the test generator: {first instruction of the loop,
  // the loop's exit}, or an exit of 0 when no loop is armed. An interrupt clears the exit and,
  // if it was taken inside the loop, resumes at the exit. See common_Xint_handler.
  .p2align 3
  .global rvtest_wait_loop
  rvtest_wait_loop:
    .dword 0, 0

  // Target of the last T-SBI mode change: 0 for M-mode, nonzero for lower modes.
  .p2align 3
  rvtest_current_mode:
    .dword 0

  #ifdef RESET_TEST
    // CSR values captured at reset by RVTEST_BOOT_TO_MMODE, checked by the Sm reset test
    .p2align 3
    rvtest_reset_csrs:
      .fill RESET_CSR_COUNT, REGWIDTH, 0
  #endif

  .p2align 4

  // Create separate save areas for each priv mode trap handler
  // Guard matches RVTEST_TRAP_HANDLER guard: RVTEST_TRAP_SAVEAREA references
  // Mtrampoline (and sibling labels) which are only defined when RVTEST_TRAP_HANDLER
  // is instantiated.
  #ifdef STANDARD_SM_SUPPORTED
  INSTANTIATE_MODE_MACRO RVTEST_TRAP_SAVEAREA
  #endif

  // Data for use in test
  .p2align 4
  .global rvtest_data_begin
  rvtest_data_begin:
.endm
/********************************** end of RVTEST_DATA_BEGIN *******************************/


/************************************* RVTEST_DATA_END *************************************/
/**** RVTEST_DATA_END appears after test data                                           ****/
/**** - MMU page tables (filled with invalid PTEs)                                      ****/
/**** - End of data region label (rvtest_data_end)                                      ****/
/*******************************************************************************************/
.macro RVTEST_DATA_END

  // Root page tables
  #ifdef S_SUPPORTED
    .p2align 12
    rvtest_Sroot_pg_tbl:
      .zero(4096)                // 4KB page table
    #ifdef H_SUPPORTED
      .p2align 14
      rvtest_Hroot_pg_tbl:
        .zero(16384)               // 16KB page table
      .p2align 12
      rvtest_Vroot_pg_tbl:
        .zero(4096)              // 4KB page table
    #endif
  #endif

  // Failure detection data (strings and scratch space)
  RVTEST_FAILURE_DATA

  // End of data region
  .global rvtest_data_end
  rvtest_data_end:
.endm
/*********************************** end of RVTEST_DATA_END ********************************/


/************************************* RVTEST_SIG_SETUP ************************************/
/**** RVTEST_SIG_SETUP creates signature region to support self-checking tests          ****/
/**** - Main signature region for results from test, initialized with correct values    ****/
/****   for self-checking                                                               ****/
/**** - Trap handler signature region                                                   ****/
/*******************************************************************************************/
.macro RVTEST_SIG_SETUP
  .p2align 4
  .global begin_signature
  begin_signature:
  .global rvtest_sig_begin
  rvtest_sig_begin:

    // Main signature region
    #ifdef RVTEST_NOSIG
      // No signature storage; keep compatibility labels for shared ACT code.
      signature_base:
      final_trap_sig_offset:
      tsig_begin_canary:
      trap_sigptr:
      sig_end_canary:
    #elif defined(RVTEST_SELFCHECK)
      signature_base:
        // Preload signature region with correct values for self-checking
        #include SIGNATURE_FILE
    #else // SIGNATURE Mode
      // Canary is the first entry in the signature region; the dynamic canary
      // check at test start reads and verifies this value to ensure the signature
      // mechanism is functioning correctly.
      signature_base:
        CANARY
        // Initialize remaining signature region to known value for initial pass
        .fill SIGUPD_COUNT*(SIG_STRIDE>>2),4,0xdeadbeef

      // Fixed diagnostic slots for the final signature offsets.
      final_sig_offset_canary:
        FINAL_SIG_OFFSET_CANARY
      final_sig_offset:
        .fill (REGWIDTH>>2),4,0xdeadbeef
      final_trap_sig_offset_canary:
        FINAL_TRAP_OFFSET_CANARY
      final_trap_sig_offset:
        .fill (REGWIDTH>>2),4,0xdeadbeef

      // Signature region for trap handlers
      tsig_begin_canary:
        TRAP_CANARY

      trap_sigptr:
          .fill TRAP_SIGUPD_WORDS*(SIG_STRIDE>>2),4,0xdeadbeef

      // Create canary at end of signature region to detect overwrites
      sig_end_canary:
        CANARY
    #endif

  .p2align 4
  .global rvtest_sig_end
  rvtest_sig_end:
  .global end_signature
  end_signature:

  // Model specific data region (tohost/fromhost, etc). Defined in rvmodel_macros.h.
  // Placed after the signature so variable-size DUT data does not affect any
  // test-visible symbol addresses.
  RVMODEL_DATA_SECTION
.endm
/*********************************** end of RVTEST_SIG_SETUP *********************************/


/************************************ RVTEST_BOOT_TO_M_MODE ********************************/
/**** Set up M-mode trap handler and initialize M-mode CSRs                             ****/
/**** Can be overridden by DUT-specific RVMODEL_BOOT_TO_MMODE for custom M-mode         ****/
/*******************************************************************************************/
.macro RVTEST_BOOT_TO_MMODE
  #ifdef RVMODEL_BOOT_TO_MMODE
    // Run custom RVMODEL flavor if the DUT provides it to override this default boot
    RVMODEL_BOOT_TO_MMODE
  #else
    rvtest_boot_to_mmode:
    // Default implementation assumes standard M-mode or no M-mode registers
    // We are in M-mode now at initial boot time

    // Do setup that requires a standard M-mode
    #ifdef STANDARD_SM_SUPPORTED

      #ifdef RESET_TEST
        // Capture CSRs with architectural reset values before any boot code writes them.
        // The signature pointer is not set up yet, so the test body checks the saved values.
        // The trap prologs write vsatp, so this must precede them.
        LA(T1, rvtest_reset_csrs)
        csrr T2, mstatus
        SREG T2, RESET_MSTATUS_OFFSET(T1)
        #if __riscv_xlen == 32 && defined(SM1P12P0_OR_LATER_SUPPORTED)
          csrr T2, mstatush
          SREG T2, RESET_MSTATUSH_OFFSET(T1)
        #endif
        csrr T2, misa
        SREG T2, RESET_MISA_OFFSET(T1)
        #ifdef H_SUPPORTED
          csrr T2, hgatp
          SREG T2, RESET_HGATP_OFFSET(T1)
          csrr T2, vsatp
          SREG T2, RESET_VSATP_OFFSET(T1)
        #endif
        #ifdef ZICFILP_SUPPORTED
          csrr T2, mseccfg
          SREG T2, RESET_MSECCFG_OFFSET(T1)
        #endif
        // The Smstateen setup below writes mstateen0-3
        #ifdef SMSTATEEN_SUPPORTED
          csrr T2, mstateen0
          SREG T2, RESET_MSTATEEN0_OFFSET(T1)
          csrr T2, mstateen1
          SREG T2, RESET_MSTATEEN1_OFFSET(T1)
          csrr T2, mstateen2
          SREG T2, RESET_MSTATEEN2_OFFSET(T1)
          csrr T2, mstateen3
          SREG T2, RESET_MSTATEEN3_OFFSET(T1)
          #if __riscv_xlen == 32
            csrr T2, mstateen0h
            SREG T2, RESET_MSTATEEN0H_OFFSET(T1)
            csrr T2, mstateen1h
            SREG T2, RESET_MSTATEEN1H_OFFSET(T1)
            csrr T2, mstateen2h
            SREG T2, RESET_MSTATEEN2H_OFFSET(T1)
            csrr T2, mstateen3h
            SREG T2, RESET_MSTATEEN3H_OFFSET(T1)
          #endif
        #endif
        #ifdef ZVE32X_SUPPORTED
          // Reading vl and vtype needs mstatus.VS on; mstatus is restored to its reset value afterwards
          LI(T2, MSTATUS_VS)
          csrs mstatus, T2
          csrr T2, vl
          SREG T2, RESET_VL_OFFSET(T1)
          csrr T2, vtype
          SREG T2, RESET_VTYPE_OFFSET(T1)
          LREG T2, RESET_MSTATUS_OFFSET(T1)
          csrw mstatus, T2
        #endif
        #ifdef SDTRIG_SUPPORTED
          csrr T2, CSR_TSELECT
          SREG T2, RESET_TSELECT_OFFSET(T1)
          #ifdef UDB_MCONTEXT_IMPLEMENTED
            csrr T2, CSR_MCONTEXT
            SREG T2, RESET_MCONTEXT_OFFSET(T1)
          #endif
          #ifdef UDB_SCONTEXT_IMPLEMENTED
            csrr T2, CSR_SCONTEXT
            SREG T2, RESET_SCONTEXT_OFFSET(T1)
          #endif
          #ifdef UDB_TCONTROL_IMPLEMENTED
            csrr T2, CSR_TCONTROL
            SREG T2, RESET_TCONTROL_OFFSET(T1)
          #endif
          #ifdef UDB_SDTRIG_NUM_TRIGGERS
            // tdata1 and tdata3 of each trigger; tselect is restored to its reset value afterwards
            LI(T3, 0)
            LI(T4, UDB_SDTRIG_NUM_TRIGGERS)
          rvtest_reset_trigger_loop:
            csrw CSR_TSELECT, T3
            csrr T2, CSR_TDATA1
            SREG T2, RESET_TDATA1_OFFSET(T1)
            // tdata3 is optional, and accessing it traps if it is not implemented
            #ifdef UDB_TDATA3_IMPLEMENTED
              csrr T2, CSR_TDATA3
              SREG T2, RESET_TDATA3_OFFSET(T1)
            #endif
            addi T1, T1, REGWIDTH
            addi T3, T3, 1
            bltu T3, T4, rvtest_reset_trigger_loop
            LA(T1, rvtest_reset_csrs)
            LREG T2, RESET_TSELECT_OFFSET(T1)
            csrw CSR_TSELECT, T2
          #endif
        #endif
      #endif

      // Disable interrupts
      csrw mie, zero
      csrw mip, zero

      // disable trap delegation
      #ifdef S_SUPPORTED
        csrw mideleg, zero  // don't delegate interrupts (until S-mode handler is set up)
        csrw medeleg, zero  // don't delegate exceptions (until S-mode handler is set up)
      #endif

      // Set up trap handlers for all modes
      // S and H-mode setup could be deferred to RVTEST_BOOT_TO_SMODE, but that is upsetting the linker
      // and there is no harm setting up all the trap handlers here
      RVTEST_TRAP_PROLOG M
      #ifdef S_SUPPORTED
        // Order matches INSTANTIATE_MODE_MACRO: M, S, V.
        RVTEST_TRAP_PROLOG S
        #ifdef H_SUPPORTED
          RVTEST_TRAP_PROLOG V
        #endif
      #endif

      // Initialize trap CSRs to known values. This follows the prologs so that an
      // unimplemented CSR traps to the M-mode handler instead of an uninitialized mtvec.
      csrw mepc, zero
      csrw mtval, zero
      csrw mcause, zero
      #ifdef SMCSRIND_SUPPORTED
        csrw miselect, zero
      #endif
      #ifdef S_SUPPORTED
        csrw sepc, zero
        csrw stval, zero
        csrw scause, zero
        #ifdef H_SUPPORTED
          csrw mtval2, zero
          csrw mtinst, zero
          csrw htval, zero
          csrw htinst, zero
          csrw vsepc, zero
          csrw vstval, zero
          csrw vscause, zero
        #endif
        #ifdef SSCSRIND_SUPPORTED
          csrw siselect, zero
          #ifdef H_SUPPORTED
            csrw vsiselect, zero
          #endif
        #endif
      #endif

    rvtest_boot_to_mmode_csr_init:
      // Initialize M-mode CSRs

      // Put mstatus in a known initial state.
      // mstatus.SIE = 0: Disable S-mode interrupts
      // mstatus.MIE = 0: Disable M-mode interrupts
      // mstatus.SPIE = 0: Clear S-mode previous interrupt enable bit
      // mstatus.UBE = 0: User-mode Little Endian
      // mstatus.MPIE = 0: Clear M-mode previous interrupt enable bit
      // mstatus.SPP = 0: Clear previous privilege mode bit (set to U-mode)
      // mstatus.XS = 00: Set custom state to OFF
      // mstatus.FS = 00: Set floating-point state to OFF
      // mstatus.VS = 00: Set vector state to OFF
      // mstatus.MPRV = 0: Disable MPRV so memory accesses are in M-mode
      // mstatus.SUM = 0: Disable supervisor access to user memory
      // mstatus.MXR = 0: Disable Make eXecutable Readable
      // mstatus.TVM = 0: Disable Trap Virtual Memory
      // mstatus.TW = 0: Disable Timeout Wait
      // mstatus.TSR = 0: Enable SRET instruction when S-mode supported
      // mstatus.MPP = 11: Set previous privilege mode to M-mode
      // mstatus.UXL = XLEN (RV64 only)
      // mstatus.SXL = XLEN (RV64 only)
      // mstatus.SBE = 0: Set S-mode to little endian if supported
      // mstatus.MBE = 0: Set M-mode to little endian if supported
      // mstatus.GVA = 0: Guest virtual address
      // mstatus.MPV = 0: Previous virtualization OFF
      // mstatus.MPELP = 0: Disable landing pads
      // mstatus.MDT = 0: Disable double trap
      #if __riscv_xlen == 64
        #define MSTATUS_UXL_64         0x0000000200000000
        #define MSTATUS_SXL_64         0x0000000800000000
        li t0, MSTATUS_MPP | MSTATUS_UXL_64 | MSTATUS_SXL_64
        csrw mstatus, t0  // Set just all these fields
      #else    // RV32
        li t0, MSTATUS_MPP
        csrw mstatus, t0
        #ifdef SM1P12P0_OR_LATER_SUPPORTED
          csrw mstatush, zero // Clear all these fields
        #endif
      #endif

      // Disable all privileged environment configuration, and enable unprivileged configuration
      // Privileged tests that want to use these features should turn them on
      // Unprivileged tests don't make SBI calls so the features should already be enabled
      // menvcfg.STCE = 0: Disable Sstc supervisor timer compare
      // menvcfg.PBMTE = 0: Disable Svpbmt page-based memory types
      // menvcfg.ADUE = 0: Disable Svadu A/D bit update
      // menvcfg.CDE = 0: Disable counter delegation ***check
      // menvcfg.DTE = 0: Disable Ssdbltrp double traps
      // menvcfg.PMM = 00: Disable Smnpm pointer masking at next lower privilege mode
      // menvcfg.SSE = 0: Disable Zicfiss shadow stacks
      // menvcfg.LPE = 0: Disable Zicfilp landing pads
      // menvcfg.FIOM = 0: Disable Fence of I/O Implies Memory
      // menvcfg.CBZE = 1: Enable Zicboz cache block zero instructions
      // menvcfg.CBCFE = 1: Enable Zicbom cache block clean/flush instructions
      // menvcfg.CBIE = 11: Enable Zicbom cache block invalidate instructions to perform invalidate operation
      #ifdef U_SUPPORTED // menvcfg only exists if U-mode is supported
        #ifdef SM1P12P0_OR_LATER_SUPPORTED
          li t0, MENVCFG_CBIE | MENVCFG_CBCFE | MENVCFG_CBZE
          csrw menvcfg, t0
          #if __riscv_xlen == 32
            csrw menvcfgh, zero // Clear upper bits if they exist
          #endif
        #endif
      #endif

      // Disarm the Sstc supervisor timer: stimecmp has no defined reset value, so a test that sets
      // menvcfg.STCE could otherwise see STI pending before it writes stimecmp itself.
      // M-mode can write stimecmp whatever menvcfg.STCE is.
      #ifdef SSTC_SUPPORTED
        LI(t0, -1)
        #if __riscv_xlen == 32
          csrw stimecmph, t0 // upper word first so the split write never arms the timer
        #endif
        csrw stimecmp, t0
      #endif

      // Enable access to standard state from lower privilege modes.
      // mstateen0.SE0 = 1: Enable access to hstateen0, hstateen0h, and sstateen0
      // mstateen0.ENVCFG = 1: Enable access to henvcfg, henvcfgh, and senvcfg
      // mstateen0.CSRIND = 1: Enable access to supervisor indirect CSR state
      // mstateen0.AIA = 1: Enable access to Ssaia advanced interrupt architecture state
      // mstateen0.IMSIC = 1: Enable access to IMSIC state
      // mstateen0.CONTEXT = 1: Enable access to supervisor and hypervisor context registers
      // mstateen0.P1P13 = 1: Enable access to hedelegh
      // mstateen0.SRMCFG = 1: Enable access to srmcfg for Ssqosid
      // mstateen0.CTR = 1: Enable access to control transfer record state
      // mstateen0.JVT = 1: Enable access to jvt for Zcmt
      // mstateen0.FCSR = 1: Enable access to floating-point CSRs for Zfinx
      // Keep custom state and reserved bits disabled.
      #ifdef SMSTATEEN_SUPPORTED
        #if __riscv_xlen == 64
          LI(t0, MSTATEEN_HSTATEEN | MSTATEEN0_HENVCFG | MSTATEEN0_CSRIND | MSTATEEN0_AIA | \
                 MSTATEEN0_IMSIC | MSTATEEN0_HCONTEXT | MSTATEEN0_PRIV113 | MSTATEEN0_PRIV114 | \
                 MSTATEEN0_CTR | MSTATEEN0_JVT | MSTATEEN0_FCSR)
          csrw mstateen0, t0
        #else    // RV32
          LI(t0, MSTATEENH_HSTATEEN | MSTATEEN0H_HENVCFG | MSTATEEN0H_CSRIND | MSTATEEN0H_AIA | \
                 MSTATEEN0H_IMSIC | MSTATEEN0H_HCONTEXT | MSTATEEN0H_PRIV113 | MSTATEEN0H_PRIV114 | \
                 MSTATEEN0H_CTR)
          csrw mstateen0h, t0
          LI(t0, MSTATEEN0_JVT | MSTATEEN0_FCSR)
          csrw mstateen0, t0
        #endif

        // mstateen1-3.SE = 1: Enable access to sstateen1-3. Bit 63 is their only writable bit.
        #if __riscv_xlen == 64
          LI(t0, MSTATEEN_HSTATEEN)
          csrw mstateen1, t0
          csrw mstateen2, t0
          csrw mstateen3, t0
        #else    // RV32
          LI(t0, MSTATEENH_HSTATEEN)
          csrw mstateen1h, t0
          csrw mstateen2h, t0
          csrw mstateen3h, t0
        #endif
      #endif

      // Enable all performance counters if they exist.
      // mcountinhibit is optional and accessing the CSR is reserved
      // if it is not implemented.
      #ifdef UDB_MCOUNTINHIBIT_IMPLEMENTED
        csrw mcountinhibit, zero
      #endif

      // Initialize counter event selectors to 0.  All counters should be implemented, but a legal
      // implementation is to make both the counter and its corresponding event selector be read-only 0.
      csrw mhpmevent3, zero
      csrw mhpmevent4, zero
      csrw mhpmevent5, zero
      csrw mhpmevent6, zero
      csrw mhpmevent7, zero
      csrw mhpmevent8, zero
      csrw mhpmevent9, zero
      csrw mhpmevent10, zero
      csrw mhpmevent11, zero
      csrw mhpmevent12, zero
      csrw mhpmevent13, zero
      csrw mhpmevent14, zero
      csrw mhpmevent15, zero
      csrw mhpmevent16, zero
      csrw mhpmevent17, zero
      csrw mhpmevent18, zero
      csrw mhpmevent19, zero
      csrw mhpmevent20, zero
      csrw mhpmevent21, zero
      csrw mhpmevent22, zero
      csrw mhpmevent23, zero
      csrw mhpmevent24, zero
      csrw mhpmevent25, zero
      csrw mhpmevent26, zero
      csrw mhpmevent27, zero
      csrw mhpmevent28, zero
      csrw mhpmevent29, zero
      csrw mhpmevent30, zero
      csrw mhpmevent31, zero
      // mhpmevent*h high-half CSRs only exist on RV32 with Sscofpmf; otherwise
      // accessing them is reserved.
      #if __riscv_xlen == 32
        #ifdef SSCOFPMF_SUPPORTED
        csrw mhpmevent3h, zero
        csrw mhpmevent4h, zero
        csrw mhpmevent5h, zero
        csrw mhpmevent6h, zero
        csrw mhpmevent7h, zero
        csrw mhpmevent8h, zero
        csrw mhpmevent9h, zero
        csrw mhpmevent10h, zero
        csrw mhpmevent11h, zero
        csrw mhpmevent12h, zero
        csrw mhpmevent13h, zero
        csrw mhpmevent14h, zero
        csrw mhpmevent15h, zero
        csrw mhpmevent16h, zero
        csrw mhpmevent17h, zero
        csrw mhpmevent18h, zero
        csrw mhpmevent19h, zero
        csrw mhpmevent20h, zero
        csrw mhpmevent21h, zero
        csrw mhpmevent22h, zero
        csrw mhpmevent23h, zero
        csrw mhpmevent24h, zero
        csrw mhpmevent25h, zero
        csrw mhpmevent26h, zero
        csrw mhpmevent27h, zero
        csrw mhpmevent28h, zero
        csrw mhpmevent29h, zero
        csrw mhpmevent30h, zero
        csrw mhpmevent31h, zero
        #endif
      #endif

      #ifdef RVMODEL_MTIMECMP_ADDRESS
        // Initialize mtimecmp to all 1s so that it does not generate a timer interrupt prematurely
        LI_FIXED_LEN(t0, RVMODEL_MTIMECMP_ADDRESS)
        addi t1, zero, -1
        sw t1, 0(t0)
        sw t1, 4(t0)
      #elif defined(RVTEST_SAIL_MACROS)
        // Sail always has a CLINT, and its mtimecmp resets to 0, so park it even if the DUT has no timer.
        LI_FIXED_LEN(t0, SAIL_MTIMECMP_ADDRESS)
        addi t1, zero, -1
        sw t1, 0(t0)
        sw t1, 4(t0)
      #endif

      #ifdef RVMODEL_MSIP_ADDRESS
        // Initialize msip to 0 to avoid generating a software interrupt prematurely
        LI_FIXED_LEN(t0, RVMODEL_MSIP_ADDRESS)
        sw zero, 0(t0)
      #endif

      // make counters accessible to a lower privilege mode if one exists
      #ifdef U_SUPPORTED
        li t0, -1
        csrw mcounteren, t0 // Enable all counters for access from next lower priv mode
      #endif

      // msseccfg.MLL, MMWP, RLB, USEED, and SSEED reset to defined values.
      // if Pointer Masking is supported, mseccfg.PMM should be initialized to 0 to turn it off
      // might as well turn off everything
      #ifdef SMMPM_SUPPORTED
        csrw mseccfg, zero
      #endif

      #ifdef SMRNMI_SUPPORTED
        // Smrnmi resets with mnstatus.NMIE=0. With NMIE clear, M-mode exceptions
        // are routed to the RNMI exception vector instead of mtvec. Enable NMIE
        // so T-SBI ecalls and other M-mode traps use the normal handler.
        li t0, MNSTATUS_NMIE
        csrw mnstatus, t0
      #endif

      #if (UDB_NUM_PMP_ENTRIES > 0) && defined(U_SUPPORTED)
        // Set up PMP so lower privilege modes can access the full address space.
        LI(t0, -1)
        csrw pmpaddr0, t0   // all-ones address gives the largest TOR/NAPOT range
        #ifdef UDB_PMP_TOR_SUPPORTED
          csrw pmpcfg0, 0x0F   // configure PMP0 to TOR RWX
        #elif defined(UDB_PMP_NAPOT_SUPPORTED)
          csrw pmpcfg0, 0x1F   // configure PMP0 to NAPOT RWX
        #else
          #error "PMP initialization requires TOR or NAPOT support"
        #endif
        // sfence.vma is required after PMP entries are changed to sync the PMP with the virtual
        // memory system and any PMP or address translation caches. sfence.vma should not be
        // performed in a system that does not support virtual memory because it might raise
        // an illegal instruction.
        #if defined(SV32_SUPPORTED) || defined(SV39_SUPPORTED)
          csrw satp, zero // Sv BARE mode
          sfence.vma
        #endif // SV32 or SV39
      #endif // PMP

      #ifdef H_SUPPORTED
        // Initialize the HS-mode CSRs, whose reset values are UNSPECIFIED, and the CSRs that grant
        // VS/VU-mode access (hcounteren, henvcfg and hstateen0). This runs for every test, including
        // those that stay in M-mode: M-mode tests enter VS/VU-mode directly through T-SBI, so the
        // VS/VU permissions are set here rather than in RVTEST_BOOT_TO_SMODE beside their S-mode
        // counterparts. Tests that need other values set them themselves.
        // hstatus: every field zero except VSXL = 64 on RV64 (HUPMM exists only on RV64).
        LI(t0, HSTATUS_VSBE | HSTATUS_GVA | HSTATUS_SPV | HSTATUS_SPVP | HSTATUS_HU | \
               HSTATUS_VGEIN | HSTATUS_VTVM | HSTATUS_VTW | HSTATUS_VTSR | HSTATUS_HUKTE)
        csrc hstatus, t0
        #if __riscv_xlen == 64
          csrr t1, hstatus
          LI(t0, ~(HSTATUS_VSXL | HSTATUS_HUPMM))
          and t1, t1, t0
          LI(t0, 0x0000000200000000)  // VSXL = 2
          or t1, t1, t0
          csrw hstatus, t1
        #endif

        // vsstatus: every field zero except UXL = 64 on RV64 and FS/VS dirty when supported.
        li t0, 0
        #if __riscv_xlen == 64
          LI(t0, 0x0000000200000000)  // UXL = 2
        #endif
        #ifdef F_SUPPORTED
          LI(t1, SSTATUS_FS)
          or t0, t0, t1
        #endif
        #ifdef ZVL32B_SUPPORTED
          LI(t1, SSTATUS_VS)
          or t0, t0, t1
        #endif
        csrw vsstatus, t0

        // htimedelta is required only when the time CSR is implemented (norm:time_htimedelta_req).
        #ifdef UDB_TIME_CSR_IMPLEMENTED
          csrw htimedelta, zero
          #if __riscv_xlen == 32
            csrw htimedeltah, zero
          #endif
        #endif

        // Disarm the VS-level timer for the same reason as stimecmp above.
        #ifdef SSTC_SUPPORTED
          LI(t0, -1)
          #if __riscv_xlen == 32
            csrw vstimecmph, t0 // upper word first so the split write never arms the timer
          #endif
          csrw vstimecmp, t0
        #endif

        // No pending virtual interrupts and no guest external interrupts enabled.
        // hedeleg and hideleg are saved and cleared by RVTEST_TRAP_PROLOG S.
        csrw hvip, zero
        csrw hgeie, zero

        // Make counters accessible from VS/VU-mode
        li t0, -1
        csrw hcounteren, t0

        // henvcfg mirrors senvcfg: unprivileged configuration enabled, privileged features disabled.
        #ifdef S1P12P0_OR_LATER_SUPPORTED
          li t0, HENVCFG_CBIE | HENVCFG_CBCFE | HENVCFG_CBZE
          csrw henvcfg, t0
        #endif

        // hstateen0 enables VS/VU-mode access to standard state, matching mstateen0 above.
        // hstateen0.SE0 = 1: Enable access to sstateen0
        // hstateen0.ENVCFG = 1: Enable access to senvcfg
        // hstateen0.CSRIND = 1: Enable access to supervisor indirect CSR state
        // hstateen0.AIA = 1: Enable access to Ssaia advanced interrupt architecture state
        // hstateen0.IMSIC = 1: Enable access to IMSIC state
        // hstateen0.SCONTEXT = 1: Enable access to scontext
        // hstateen0.CTR = 1: Enable access to control transfer record state
        // hstateen0.JVT = 1: Enable access to jvt for Zcmt
        // hstateen0.FCSR = 1: Enable access to floating-point CSRs for Zfinx
        // Keep custom state and reserved bits disabled. hstateen0 has no P1P13 or SRMCFG
        // bit; that state is M-level only. A bit whose feature is not implemented reads
        // as zero, so enabling the whole set costs nothing on a smaller hart.
        #ifdef SSSTATEEN_SUPPORTED
          #if __riscv_xlen == 64
            LI(t0, HSTATEEN_SSTATEEN | HSTATEEN0_SENVCFG | HSTATEEN0_CSRIND | HSTATEEN0_AIA | \
                   HSTATEEN0_IMSIC | HSTATEEN0_SCONTEXT | HSTATEEN0_CTR | HSTATEEN0_JVT | \
                   HSTATEEN0_FCSR)
            csrw hstateen0, t0
          #else    // RV32
            LI(t0, HSTATEENH_SSTATEEN | HSTATEEN0H_SENVCFG | HSTATEEN0H_CSRIND | HSTATEEN0H_AIA | \
                   HSTATEEN0H_IMSIC | HSTATEEN0H_SCONTEXT | HSTATEEN0H_CTR)
            csrw hstateen0h, t0
            LI(t0, HSTATEEN0_JVT | HSTATEEN0_FCSR)
            csrw hstateen0, t0
          #endif
          // Setting mstateen1-3.SE above makes machine-level software responsible for initializing
          // the writable bits of the matching hstateen and sstateen CSRs, whose reset values are
          // unspecified (norm:hstateen_sstateen_zero_initialization).
          // hstateen1-3.SE = 1: Enable access to sstateen1-3 from VS-mode, as hstateen0.SE0 does for
          // sstateen0. Bit 63 (SE) is the only writable bit of hstateen1-3; the rest are reserved.
          #if __riscv_xlen == 64
            LI(t0, HSTATEEN_SSTATEEN)
            csrw hstateen1, t0
            csrw hstateen2, t0
            csrw hstateen3, t0
          #else    // RV32
            LI(t0, HSTATEENH_SSTATEEN)
            csrw hstateen1h, t0
            csrw hstateen2h, t0
            csrw hstateen3h, t0
            csrw hstateen1, zero
            csrw hstateen2, zero
            csrw hstateen3, zero
          #endif
        #endif
      #endif // H_SUPPORTED
    #endif // STANDARD_SM_SUPPORTED

  #endif // !RVMODEL_BOOT_TO_MMODE

  // Init floating-point and vector state if necessary, even if the rest of M-mode is not implemented
  INIT_FLOAT_VECTOR_STATE
.endm

/************************************ RVTEST_BOOT_TO_S_MODE ********************************/
/**** Set up S-mode trap handler and initialize S-mode CSRs                             ****/
/**** Switch into S-mode                                                                ****/
/*******************************************************************************************/
.macro RVTEST_BOOT_TO_SMODE
  // Runs in M-mode at boot, as the reference T-SEE's M-level setup for S-mode: it writes the
  // M-mode delegation CSRs directly, initializes the S-mode CSRs, and enters S-mode through
  // T-SBI. The M-mode boot already set up the S, HS and VS trap handlers if applicable. A DUT
  // with a nonstandard M-mode replaces the T-SEE rather than this macro.
  rvtest_boot_to_smode:

  // Delegate exceptions to S-mode, except those that must be directed to M-mode
  // medeleg[0] = 1: delegate instruction address misaligned exception
  // medeleg[1] = 1: delegate instruction access fault exception
  // medeleg[2] = 1: logically delegate illegal instruction exceptions to S-mode.
  //                 See RVTEST_SAVE_MEDELEG_ILLEGAL and RVTEST_RESTORE_MEDELEG_ILLEGAL
  //                 in rvtest_trap_handler.h for details on medeleg[2] emulation.
  // medeleg[3] = 1: delegate breakpoint exception
  // medeleg[4] = 1: delegate load address misaligned exception
  // medeleg[5] = 1: delegate load access fault exception
  // medeleg[6] = 1: delegate store/AMO address misaligned exception
  // medeleg[7] = 1: delegate store/AMO access fault exception
  // medeleg[8] = 1: delegate environment call from U-mode exception
  // medeleg[9] = 0: do not delegate environment call from S/HS-mode exception because SBI needs to reach M-mode
  // medeleg[10] = 1: delegate environment call from VS-mode exception
  // medeleg[11] = 0: do not delegate environment call from M-mode because that makes no sense
  // medeleg[12] = 1: delegate instruction page fault exception
  // medeleg[13] = 1: delegate load page fault exception
  // medeleg[14] = 0: reserved
  // medeleg[15] = 1: delegate store/AMO page fault exception
  // medeleg[16] = 0: do not delegate double trap because this is a M-mode feature
  // medeleg[17] = 0: reserved
  // medeleg[18] = 1: delegate software check
  // medeleg[19] = 1: delegate hardware check
  // medeleg[20] = 1: delegate instruction guest-page fault
  // medeleg[21] = 1: delegate load guest-page fault
  // medeleg[22] = 1: delegate virtual instruction
  // medeleg[23] = 1: delegate store guest-page fault
  // higher bits are reserved or custom
  li t0, 0x0FCB5FF
  csrw medeleg, t0

  // Delegate supervisor interrupts to S-mode. Do not delege M-mode interrupts.
  // mideleg.SSIP = 1: delegate supervisor software interrupts
  // mideleg.STIP = 1: delegate supervisor timer interrupts
  // mideleg.SEIP = 1: delegate supervisor external interrupts
  // mideleg.VSSIP = 1: delegate virtual supervisor software interrupts if applicable
  // mideleg.VSTIP = 1: delegate virtual supervisor timer interrupts if applicable
  // mideleg.VSEIP = 1: delegate virtual supervisor external interrupts if applicable
  // mideleg.LCOFIP = 1: delegate counter overflow interrupts if applicable
  // mideleg.SGEIP = 1: delegate supervisor guest external interrupts if applicable
  // mideleg.MSIP = 0: don't delegate machine software interrupts
  // mideleg.MTIP = 0: don't delegate machine timer interrupts
  // mideleg.MEIP = 0: don't delegate machine external interrupts
  li t0, 0x3666
  csrw mideleg, t0

  // Enable necessary state for access from lower privilege modes
  // sstateen0.JVT = 1: Enable jvt for Zcmt
  // sstateen0.FCSR = 1: Enable access to floating-point CSRs for Zfinx
  // Keep custom state and reserved bits disabled.
  #ifdef SSSTATEEN_SUPPORTED
    li t0, SSTATEEN0_JVT | SSTATEEN0_FCSR
    csrw sstateen0, t0 // enable access from lower privilege mode; clear the other writable bits
    csrw sstateen1, zero // keep any writable bits of sstateen1-3 disabled
    csrw sstateen2, zero
    csrw sstateen3, zero
  #endif

  // Initialize S-mode CSRs

  // make counters accessible to a lower privilege mode if one exists
  li t0, -1
  csrw scounteren, t0 // Enable all counters for access from next lower priv mode

  // Disable all privileged environment configuration, and enable unprivileged configuration
  // Privileged tests that want to use these features should turn them on
  // Unprivileged tests don't make SBI calls so the features should already be enabled
  // senvcfg.PMM = 00: Disable Smnpm pointer masking at next lower privilege mode (RV64 only)
  // senvcfg.SSE = 0: Disable Zicfiss shadow stacks
  // senvcfg.LPE = 0: Disable Zicfilp landing pads
  // senvcfg.FIOM = 0: Disable Fence of I/O Implies Memory
  // senvcfg.CBZE = 1: Enable Zicboz cache block zero instructions
  // senvcfg.CBCFE = 1: Enable Zicbom cache block clean/flush instructions
  // senvcfg.CBIE = 11: Enable Zicbom cache block invalidate instructions to perform invalidate operation
  #ifdef S1P12P0_OR_LATER_SUPPORTED
    li t0, SENVCFG_CBIE | SENVCFG_CBCFE | SENVCFG_CBZE
    csrw senvcfg, t0
  #endif

  // Boot into S-mode
  RVTEST_TSBI_GOTO_SMODE
.endm

/************************************ RVTEST_BOOT_TO_U_MODE ********************************/
/**** Switch into U-mode                                                                ****/
/*******************************************************************************************/
.macro RVTEST_BOOT_TO_UMODE
  // We arrive here in S-mode if S_SUPPORTED, else in M-mode.
  rvtest_boot_to_umode:
  RVTEST_TSBI_GOTO_UMODE // Boot into U-mode
  nop
.endm

/************************************ INIT_FLOAT_VECTOR_STATE ********************************/
/**** Initialize floating-point and vector state                                          ****/
/*******************************************************************************************/
.macro INIT_FLOAT_VECTOR_STATE

    // Additional setup that applies even without standard M-mode
    // mstatus.FS = 11: Set floating-point state to dirty if supported (F or Zfinx)
    // mstatus.VS = 11: Set vector state to dirty if supported (V)
    // If mstatus is not writable at boot time, use a custom RVMODEL_BOOT_TO_MMODE to set up the necessary state
    // for floating-point and vector
    #if defined(F_SUPPORTED) || defined(ZFINX_SUPPORTED)
      li t0, MSTATUS_FS
      csrs mstatus, t0 // Set FS to dirty to enable floating-point
      csrw fcsr, zero // Initialize fcsr
    #endif
    #ifdef ZVL32B_SUPPORTED  // this should be defined if there is any vector support whatsoever
      li t0, MSTATUS_VS
      csrs mstatus, t0 // Set VS to dirty to enable vector
      csrr t0, vlenb   // Read VLENB so coverage trace records VLEN/8 (used by vlmax computation)
      csrw vstart, x0  // vstart = 0
      csrw vcsr, x0    // vxrm = 0 (rnu), vxsat = 0: both have arbitrary values at reset
      #ifdef ZVE32X_SUPPORTED // this should be defined if EEW of 32 is supported
        .option push
        .option arch, RVTEST_VEC_INIT_ARCH
        vsetivli t0, 1, e32, m1, tu, mu // predictable initial state with 1 element, 32-bit EEW, LMUL=1, tail and masked elements undistrubed
        .option pop
      #endif // ZVE32X_SUPPORTED
    #endif // ZVL32B_SUPPORTED
.endm

/*****************************************************************/
/**** helper macro to initialize regs, just to make sure you catch any errors ****/
/*****************************************************************/

.macro DBLSHIFTR dstreg,     oldreg,       tmpreg, shamt       //this is just a rotate  using xtmp as a tmp
        slli    \tmpreg\(), \oldreg\(), UDB_MXLEN-\shamt
        srli    \dstreg\(), \oldreg\(),           \shamt
        or      \dstreg\(), \dstreg\(), \tmpreg\()
.endm

/************************************ RVTEST_INIT_REGS ********************************/
/**** Initialize registers and signature/data pointers                             ****/
/**************************************************************************************/

.macro RVTEST_INIT_REGS
  /* init regs, to ensure you catch any errors */
  rvtest_init_regs:

  // initialize GPRS 1-15
  LI (x1,  (0xFEEDBEADFEEDBEAD & MASK))
  DBLSHIFTR x2,  x1,  x15, 7
  DBLSHIFTR x3,  x2,  x15, 7
  DBLSHIFTR x4,  x3,  x15, 7
  DBLSHIFTR x5,  x4,  x15, 7
  DBLSHIFTR x6,  x5,  x15, 7
  DBLSHIFTR x7,  x6,  x15, 7
  DBLSHIFTR x8,  x7,  x15, 7
  DBLSHIFTR x9,  x8,  x15, 7
  DBLSHIFTR x10, x9,  x15, 7
  DBLSHIFTR x11, x10, x15, 7
  DBLSHIFTR x12, x11, x15, 7
  DBLSHIFTR x13, x12, x15, 7
  DBLSHIFTR x14, x13, x15, 7
  LI (x15, (0xFAB7FBB6FAB7FBB6 & MASK))

  #ifndef E_SUPPORTED
    // Initialize GPRs 16-31
    LI (x16, (0x7D5BFDDB7D5BFDDB & MASK))
    DBLSHIFTR x17, x16, x15, 7
    DBLSHIFTR x18, x17, x15, 7
    DBLSHIFTR x19, x18, x15, 7
    DBLSHIFTR x20, x19, x15, 7
    DBLSHIFTR x21, x20, x15, 7
    DBLSHIFTR x22, x21, x15, 7
    DBLSHIFTR x23, x22, x15, 7
    DBLSHIFTR x24, x23, x15, 7
    DBLSHIFTR x25, x24, x15, 7
    DBLSHIFTR x26, x25, x15, 7
    DBLSHIFTR x27, x26, x15, 7
    DBLSHIFTR x28, x27, x15, 7
    DBLSHIFTR x29, x28, x15, 7
    DBLSHIFTR x30, x29, x15, 7
    DBLSHIFTR x31, x30, x15, 7
  #endif

  // Initialize FPRs if they exist
  #ifdef F_SUPPORTED
    .option push
    .option arch, RVTEST_FP_INIT_ARCH
    fmv.w.x f0, x1 // x1 instead of x0 to avoid initializing f0 with zero value
    fmv.w.x f1, x1
    fmv.w.x f2, x2
    fmv.w.x f3, x3
    fmv.w.x f4, x4
    fmv.w.x f5, x5
    fmv.w.x f6, x6
    fmv.w.x f7, x7
    fmv.w.x f8, x8
    fmv.w.x f9, x9
    fmv.w.x f10, x10
    fmv.w.x f11, x11
    fmv.w.x f12, x12
    fmv.w.x f13, x13
    fmv.w.x f14, x14
    fmv.w.x f15, x15
    fmv.w.x f16, x0 // what the heck, make this zero :)
    fmv.w.x f17, x1
    fmv.w.x f18, x2
    fmv.w.x f19, x3
    fmv.w.x f20, x4
    fmv.w.x f21, x5
    fmv.w.x f22, x6
    fmv.w.x f23, x7
    fmv.w.x f24, x8
    fmv.w.x f25, x9
    fmv.w.x f26, x10
    fmv.w.x f27, x11
    fmv.w.x f28, x12
    fmv.w.x f29, x13
    fmv.w.x f30, x14
    fmv.w.x f31, x15
    .option pop
  #endif

  // initialize Vector Registers if they exist
  #ifdef ZVL32B_SUPPORTED
    .option push
    .option arch, RVTEST_VEC_INIT_ARCH
    // splat integer registers into all of vector registers
    vsetvli x1, x0, e32, m1, ta, ma // configure vector to vl = VLMAX
    LI (x1,  (0xFEEDBEADFEEDBEAD & MASK)) // restore x1 after vsetvli clobbers it
    vmv.v.x v0, x1 // x1 instead of x0 to avoid initializing v0 with zero value
    vmv.v.x v1, x1
    vmv.v.x v2, x2
    vmv.v.x v3, x3
    vmv.v.x v4, x4
    vmv.v.x v5, x5
    vmv.v.x v6, x6
    vmv.v.x v7, x7
    vmv.v.x v8, x8
    vmv.v.x v9, x9
    vmv.v.x v10, x10
    vmv.v.x v11, x11
    vmv.v.x v12, x12
    vmv.v.x v13, x13
    vmv.v.x v14, x14
    vmv.v.x v15, x15
    vmv.v.x v16, x0 // what the heck, make this zero :)
    vmv.v.x v17, x1
    vmv.v.x v18, x2
    vmv.v.x v19, x3
    vmv.v.x v20, x4
    vmv.v.x v21, x5
    vmv.v.x v22, x6
    vmv.v.x v23, x7
    vmv.v.x v24, x8
    vmv.v.x v25, x9
    vmv.v.x v26, x10
    vmv.v.x v27, x11
    vmv.v.x v28, x12
    vmv.v.x v29, x13
    vmv.v.x v30, x14
    vmv.v.x v31, x15
    .option pop
  #endif

  #ifndef RVTEST_NOSIG
    // Initialize signature pointer
    LA(DEFAULT_SIG_REG, signature_base)

    // Initial signature check to confirm self-checking is working
    canary_check:
    LI(T1, CANARY_VALUE)
    // The canary check runs in .text.rvmodel, which may be more than a jal away
    // from the shared failure handler. Preload the handler address into
    // DEFAULT_DATA_REG, which is reinitialized as the data pointer after this block.
    LA(DEFAULT_DATA_REG, failedtest_x5_x4)
    #ifdef RVTEST_SELFCHECK
      .option push
      .option norvc
      LREG DEFAULT_TEMP_REG, 0(DEFAULT_SIG_REG)
      beq DEFAULT_TEMP_REG, T1, 1f
      // Keep jalr immediately after the compare so the failure reporter can
      // decode the preceding LREG/beq pair using the DEFAULT_LINK_REG return address.
      jalr DEFAULT_LINK_REG, 0(DEFAULT_DATA_REG)
      RVTEST_WORD_PTR canary_check
      RVTEST_WORD_PTR canary_mismatch
      1:
      addi DEFAULT_SIG_REG, DEFAULT_SIG_REG, SIG_STRIDE
      .option pop
    #else
      // Increment sig pointer to skip the CANARY
      addi DEFAULT_SIG_REG, DEFAULT_SIG_REG, SIG_STRIDE
      // NOPs to keep the emitted code size/bytes aligned with the self-check
      // sequence above (including its embedded pointer words/dwords).
      nop
      nop
      nop
      nop
      nop
      #if __riscv_xlen == 64
        nop
        nop
      #endif // __riscv_xlen == 64
    #endif // !RVTEST_SELFCHECK
  #endif // RVTEST_NOSIG
  // Initialize test data pointer
  LA(DEFAULT_DATA_REG, rvtest_data_begin)
.endm
