// rvtest_trap_handler.h
// RISC-V Architecture Test Framework — Trap Handler, T-SBI, and Helper Macros
//
// Copyright (c) 2020-2023. RISC-V International. All rights reserved.
// SPDX-License-Identifier: BSD-3-Clause
//
//************************************************************************************
//
//  FILE OVERVIEW
//  =============
//
//  This file is the core of the ACT4 (Architecture Compliance Test, version 4)
//  trap handling infrastructure. It is #included by test programs and provides:
//
//    1. REGISTER ALIASES        — T1..T4 mapped to x6..x9, T5/T6 to x14/x15;
//                                  DEFAULT_SIG/DATA/TEMP/LINK. a0/a1 (x10/x11) are
//                                  deliberately NOT used as handler temporaries: they
//                                  are the T-SBI argument/return registers.
//    2. ARCHITECTURE CONSTANTS  — interrupt/exception cause counts, masks, mode encodings
//    3. T-SBI DEFINITIONS       — Test Supervisor Binary Interface operation codes (in tsbi.h)
//    4. CSR RENAME MACROS       — XCSR_RENAME parameterizes CSR names by privilege mode
//    5. T-SBI CONVENIENCE MACROS— Test-facing macros for the a0-based SBI calling convention
//    6. DEFAULT INTERRUPT MACROS— Stubs for RVMODEL interrupt set/clear if not DUT-defined
//    7. RVTEST_TRAP_PROLOG      — Per-mode initialization: xSCRATCH, xTVEC, xEDELEG, xSATP
//    8. RVTEST_TRAP_HANDLER     — Per-mode trap entry, T-SBI dispatch, signature recording,
//                                 exception/interrupt handling, and restore/return
//    9. RVTEST_TRAP_EPILOG      — Per-mode cleanup: restore xTVEC, xEDELEG, xSATP, xSCRATCH
//   10. RVTEST_TRAP_SAVEAREA    — Per-mode data: trampoline save, pointers, register save areas
//
//  MEMORY LAYOUT (per privilege mode)
//  ===================================
//
//  Each privilege mode (M, S/HS, VS) gets one "save area" of size sv_area_sz bytes,
//  allocated by RVTEST_TRAP_SAVEAREA in the .data section. The save area contains:
//
//    Offset                 | Size          | Contents
//    -----------------------|---------------|--------------------------------------------
//    0                      | tramp_sz      | Saved original trampoline (if xTVEC was not writable)
//    tramp_sz + 0*8         | 8             | code_bgn_ptr   — rvtest_code_begin address
//    tramp_sz + 1*8         | 8             | code_seg_siz   — code segment size in bytes
//    tramp_sz + 2*8         | 8             | data_bgn_ptr   — rvtest_data_begin address
//    tramp_sz + 3*8         | 8             | data_seg_siz   — data segment size in bytes
//    tramp_sz + 4*8         | 8             | sig_bgn_ptr    — rvtest_sig_begin address
//    tramp_sz + 5*8         | 8             | sig_seg_siz    — signature segment size in bytes
//    tramp_sz + 6*8         | 8             | vmem_bgn_ptr   — virtual memory region begin
//    tramp_sz + 7*8         | 8             | vmem_seg_siz   — virtual memory region size
//    tramp_sz + 8*8         | 8             | trap_sig_ptr   — current trap signature write pointer
//    tramp_sz + 9*8         | 8             | xsatp_sv       — saved xSATP value
//    tramp_sz + 10*8        | 8             | sved_shared   — S-mode area: saved hgatp
//    tramp_sz + 11*8        | 8             | tentry_sv      — common handler entry point address
//    tramp_sz + 12*8        | 8             | xedeleg_sv     — saved xEDELEG value
//    tramp_sz + 13*8        | 8             | xtvec_new      — BASE (no MODE bits) currently in xTVEC
//    tramp_sz + 14*8        | 8             | xtvec_save     — original xTVEC value before prolog
//    tramp_sz + 15*8        | 8             | xscratch_save  — original xSCRATCH value before prolog
//    tramp_sz + 16*8        | 8             | medeleg_illegal_sv — shadow value of medeleg[2]
//    tramp_sz + 17*8        | 8             | tramp_copy_size — bytes saved for trampoline relocation
//    tramp_sz + 18*8        | 8*REGWIDTH    | trapreg_sv     — ra scratch (slot 0), T1..T6 (slots 1-6), sp (slot 7)
//    (after trapreg_sv)     | 8*REGWIDTH    | rvmodel_sv     — shared scratch area:
//                           |               |   slot 0: fast-handler invisible-trap handoff marker
//                           |               |   slots 2-3: fast-handler a1 and a2 save
//
//  xSCRATCH always points to the top of the current mode's save area (Xtramptbl_sv).
//  On trap entry, sp is swapped with xSCRATCH so sp points to the save area.
//
//  TRAP ENTRY CONTROL FLOW
//  ========================
//
//    1. Hardware vectors to xTVEC target (trampoline or relocated copy)
//    2. Trampoline: spreader jumps (one per vectored cause) -> per-cause stub
//    3. Per-cause stub: swap sp↔xSCRATCH, save T6, jal T6 to common_Xhandler
//    4. common_Xhandler: save T5, restore xSCRATCH, load tentry_addr, jr
//    5. common_Xentry: save T4..T1, read xcause into T5
//    6. Ecall detection -> T-SBI dispatch (if ecall and SBI call) OR normal trap sig
//    7. Normal path: record trap signature (vect+mode, cause, epc/ip, tval)
//    8. Exception: record xEPC, bump past trapping instruction
//    9. Interrupt: record xIP and xtval, clear interrupt source via dispatch table
//   10. resto_Xrtn: restore T1..T6 and sp, xret to resume execution
//
//  T-SBI (TEST SUPERVISOR BINARY INTERFACE)
//  =========================================
//
//  The T-SBI enables S-mode and U-mode tests to request services from the
//  execution environment without assuming a conforming M-mode. It is a
//  lightweight alternative to the ratified SBI (OpenSBI), designed for:
//    - Minimal code footprint (no ~1MB firmware binary)
//    - RV32E compatibility (doesn't use a6/a7)
//    - Non-conforming M-mode support (via RVMODEL overrides)
//
//  Calling convention:
//    - Invoke with `ecall`
//    - a0 = operation code (see TSBI_* constants below)
//    - a1 = optional argument (e.g., CSR rs1 value)
//    - Result returned in a0
//    - a0/a1 are the ONLY registers the handler may leave modified (a0 as the
//      return value). The handler never uses a0/a1 as internal temporaries;
//      its temporaries are T1..T6 (x6..x9, x14, x15), which are always
//      saved/restored through the save area.
//
//  Operations:
//    TSBI_GOTO_MMODE  (a0=1)          — Switch caller to M-mode
//    TSBI_GOTO_SMODE  (a0=2)          — Switch caller to S/HS-mode
//    TSBI_GOTO_UMODE  (a0=3)          — Switch caller to U-mode
//    TSBI_GOTO_VSMODE (a0=4)          — Switch caller to VS-mode (H required)
//    TSBI_GOTO_VUMODE (a0=5)          — Switch caller to VU-mode (H required)
//      All five GOTO ops relocate the resume address when a test runs with
//      translation on and has registered a code alias for its code region
//      (see TSBI_RELOCATE_EPC).
//    TSBI_ECALL_TEST  (a0=0x73)       — Record the ecall in the trap signature and return
//                                       past it with xEPC in a0
//    CSR_ACCESS       (a0=CSR opcode) — Execute CSR instruction; rd must be a0
//    TSBI_LW/LWP4/LD  (a0=load opcode) — Load from physical address a1 into a0
//    TSBI_SW/SWP4/SD  (a0=store opcode)— Store a2 to physical address a1
//    Any other value                  — Fails the test or returns -1 in a0 (TSBI_RESERVED_RET)
//
//  Dispatch hierarchy:
//    M-mode handler:  handles all operations directly
//    S-mode handler:  handles ECALL_TEST, GOTO_S/U/VS/VU, S-mode CSR_ACCESS locally;
//                     forwards GOTO_M, M-mode CSR_ACCESS, and loads/stores to M-mode via ecall
//    VS-mode handler: receives calls from VU-mode when hedeleg[8]=1. It handles
//                     ECALL_TEST and GOTO_VS/VU locally and forwards everything
//                     else to HS-mode via ecall. A forwarded GOTO_M/S/U leaves the
//                     guest: the HS handler recognizes the ecall at
//                     tsbi_Vforward_goto_ecall and resumes the VU caller
//                     instead of the VS handler. An ecall from VS-mode (cause 10)
//                     always goes to HS-mode because hedeleg[10] is read-only 0.
//
//  CSR_ACCESS from a guest runs in HS-mode, so S-mode CSR numbers access the
//  HS-mode CSRs. A guest must use the vs* CSR numbers to access its own state.
//
//************************************************************************************

#define DEFAULT_SIG_REG  x2                      // signature pointer register
#define DEFAULT_DATA_REG x3                      // test data pointer register
#define DEFAULT_TEMP_REG x4                      // general temporary for test macros
#define DEFAULT_LINK_REG x5                      // link register for test macros (jal return address)


#ifndef T1
  #define T1      x6                             // handler temporary 1
#endif
#ifndef T2
  #define T2      x7                             // handler temporary 2
#endif
#ifndef T3
  #define T3      x8                             // handler temporary 3
#endif
#ifndef T4
  #define T4      x9                             // handler temporary 4
#endif
#ifndef T5
  #define T5      x14                            // handler temporary 5
#endif
#ifndef T6
  #define T6      x15                            // handler temporary 6
#endif

//==============================================================================
// SECTION 2: ARCHITECTURE CONSTANTS
//
// NUM_SPECD_INTCAUSES:  number of specified interrupt causes (0..23)
// NUM_SPECD_EXCPTCAUSES: number of specified exception causes (0..23)
// INT_CAUSE_MSK:        mask for cause bits used in interrupt dispatch (5 bits)
// EXCPT_CAUSE_MSK:      mask for cause bits used in exception dispatch (5 bits)
//
// These define the sizes of the trampoline spreader region and the
// interrupt/exception dispatch tables in the handler.
//==============================================================================

#ifndef   NUM_SPECD_INTCAUSES
  #define NUM_SPECD_INTCAUSES 24                 // causes 0..23 have defined spreader entries
  #define INT_CAUSE_MSK ((1<<5)-1)               // 5-bit mask to extract cause index
#endif

#ifndef   NUM_SPECD_EXCPTCAUSES
  #define NUM_SPECD_EXCPTCAUSES 24               // causes 0..23 have defined dispatch entries
  #define EXCPT_CAUSE_MSK ((1<<5)-1)             // 5-bit mask to extract cause index
#endif

//==============================================================================
// SECTION 5: MODE ENCODING CONSTANTS
//
// These constants encode privilege modes in various formats:
//   - *MODE_SIG: 2-bit mode identifier stored in trap signature word 0 (bits 1:0)
//   - MPP_*:     mstatus.MPP field values (bits 12:11)
//   - *_LSB:     bit positions of key mstatus/hstatus fields
//
// The trap signature word 0 packs: mode(1:0), entry size in bytes(5:2), vector(10:6),
// xIE(11), xIP(12), xstatus(30:13). See RVTEST_TRAP_HANDLER for full encoding.
//==============================================================================

.set MMODE_SIG, 3                                // M-mode signature encoding (bits 1:0 = 11)
.set SMODE_SIG, 1                                // S-mode signature encoding (bits 1:0 = 01)
.set VMODE_SIG, 2                                // VS-mode signature encoding (bits 1:0 = 10)

#define GVA_LSB    6                             // hstatus.GVA bit position (guest virtual address indicator)
#define MPP_LSB   11                             // mstatus.MPP LSB position (previous privilege mode, 2 bits)
#define MODE_LSB  (UDB_MXLEN-4)                       // xSATP.MODE field LSB (top 4 bits on RV32, top 4 on RV64)
#define MPRV_LSB  17                             // mstatus.MPRV bit position (modify privilege for loads/stores)
#define MPV_LSB    7                             // mstatush.MPV bit position (previous virtualization mode)
#define MPP_SMODE (1<<MPP_LSB)                   // MPP value for S-mode (01 << 11 = 0x800)
#define MPP_HMODE (2<<MPP_LSB)                   // MPP value for reserved/HS (10 << 11 = 0x1000)
#define MPP_MMODE (3<<MPP_LSB)                   // MPP value for M-mode (11 << 11 = 0x1800)
#define SUM_LSB    18                             // mstatus.SUM bit position (permit supervisor/user memory access)
#define MXR_LSB    19                             // mstatus.MXR bit position (make executable readable)

//==============================================================================
// SECTION 6: TRAMPOLINE AND SAVE AREA SIZE CALCULATIONS
//
// The trampoline is the vectored interrupt entry point. It consists of:
//   1. VECTOR SPREADER: UDB_MXLEN jump instructions (one per possible vector)
//      - First NUM_SPECD_INTCAUSES jump to per-cause handler stubs
//      - Remaining jump to rvtest_Xendtest (abort for impossible causes)
//   2. PER-CAUSE STUBS: 3 instructions each × NUM_SPECD_INTCAUSES
//      - csrrw sp, xSCRATCH, sp    (swap sp with save area pointer)
//      - SREG T6, offset(sp)       (save T6 in temp save area)
//      - jal T6, common_Xhandler   (jump to common handler, T6 = vector addr)
//   3. ENDTEST TRAMPOLINE: 3 instructions (long jump to rvtest_Xend)
//   4. COMMON HANDLER ENTRY: 5 instructions (save T5, restore xSCRATCH, jump)
//
// actual_tramp_sz = total bytes of trampoline code
// tramp_sz        = actual_tramp_sz rounded up to 8-byte alignment
// sv_area_sz      = total save area per mode (trampoline save + pointers + regs)
//==============================================================================

#define actual_tramp_sz ((UDB_MXLEN + 3* NUM_SPECD_INTCAUSES + 3 + 5) * 4)  // total trampoline bytes
#define tramp_sz        ((actual_tramp_sz+4) & -8)                       // round up to dword alignment
#define ptr_sv_sz       (18*8)                                           // 18 metadata slots × 8 bytes each
#define reg_sv_sz       ( 8*REGWIDTH)                                    // 8 handler temp regs saved
#define model_sv_sz     ( 8*REGWIDTH)                                    // 8 slots for RVMODEL macro scratch
#define int_clr_sv_sz   ( 4*REGWIDTH)                                    // 4 slots: a0-a2 across interrupt clearing
#define sv_area_sz      (tramp_sz + ptr_sv_sz + reg_sv_sz + model_sv_sz + int_clr_sv_sz) // total save area per mode
#define int_hndlr_tblsz (UDB_MXLEN*2*WDBYTSZ)                                // size of combined int+exception dispatch tables

//==============================================================================
// SECTION 7: SAVE AREA OFFSET DEFINITIONS
//
// These #define constants give byte offsets from the top of a mode's save area
// (Xtramptbl_sv, stored in xSCRATCH, loaded into sp on trap entry).
//
// The save area layout is:
//   [0 .. tramp_sz-1]           trampoline save (original code if xTVEC not writable)
//   [tramp_sz + 0*8]            code_bgn_off    — rvtest_code_begin phys addr
//   [tramp_sz + 1*8]            code_seg_siz    — code segment size
//   ...                         (see full layout in FILE OVERVIEW above)
//   [tramp_sz + 16*8]           medeleg_illegal_sv_off — logical medeleg[2] value
//   [tramp_sz + 17*8]           tramp_copy_size_off — bytes saved for trampoline relocation
//   [tramp_sz + 18*8]           trap_sv_off     — start of handler register save (T1..T6,sp,spare)
//   [after trap_sv]             rvmodel_sv_off  — start of RVMODEL macro scratch area
//   [after rvmodel_sv]          int_clr_sv_off  — a0-a2 save across interrupt clearing
//
// The fast trap handler uses slot 0 as its invisible-trap handoff marker and
// slots 2-3 to save a1 and a2. These uses do not overlap in time.
//==============================================================================

#define tramp_sv_off                         ( 0*8) // offset to trampoline save area
#define code_bgn_off                (tramp_sz+ 0*8) // offset to code begin address pointer
#define code_seg_siz                (tramp_sz+ 1*8) // offset to code segment size
#define data_bgn_off                (tramp_sz+ 2*8) // offset to data begin address pointer
#define data_seg_siz                (tramp_sz+ 3*8) // offset to data segment size
#define sig_bgn_off                 (tramp_sz+ 4*8) // offset to signature begin address pointer
#define sig_seg_siz                 (tramp_sz+ 5*8) // offset to signature segment size
#define vmem_bgn_off                (tramp_sz+ 6*8) // offset to virtual memory region begin
#define vmem_seg_siz                (tramp_sz+ 7*8) // offset to virtual memory region size
#define trapsig_ptr_off             (tramp_sz+ 8*8) // offset to current trap signature write pointer
#define xsatp_sv_off                (tramp_sz+ 9*8) // offset to saved xSATP value
#define sved_shared_off             (tramp_sz+10*8) // S prolog saves hgatp in the S area's slot
                                                    //   and hideleg in the M area's slot
#define tentry_addr_off             (tramp_sz+11*8) // offset to common handler entry point address
#define xedeleg_sv_off              (tramp_sz+12*8) // offset to saved xEDELEG value
#define xtvec_new_off               (tramp_sz+13*8) // offset to new xTVEC BASE (trampoline addr, no MODE bits)
#define xtvec_sav_off               (tramp_sz+14*8) // offset to saved original xTVEC value
#define xscr_save_off               (tramp_sz+15*8) // offset to saved original xSCRATCH value
#define medeleg_illegal_sv_off      (tramp_sz+16*8) // offset to logical medeleg[2] value
#define tramp_copy_size_off         (tramp_sz+17*8) // number of bytes saved before overwriting the fixed vector
#define trap_sv_off                 (tramp_sz+18*8) // offset to handler register save area (8 regs)
// rvmodel_sv starts right after the 8 REGWIDTH-sized trapreg_sv slots. This must
// be expressed in REGWIDTH (not 8*8) so the offset also matches the emitted
// .data layout on RV32, where REGWIDTH is 4.
#define rvmodel_sv_off  (trap_sv_off+8*(REGWIDTH))    // offset to RVMODEL macro scratch area (8 regs)
#define int_clr_sv_off  (rvmodel_sv_off+8*(REGWIDTH))   // a0/a1/a2 save slots for interrupt clearing routines


// Invisible trap handling requires illegal instruction exceptions to always go through M-mode for possible
// emulation. When emulation does not occur, the trap must be forwarded to S-mode if delegation is supposed to
// be enabled and to the normal M-mode trap handler if delegation is supposed to be disabled. This requires an
// alternative way of tracking the desired state of medeleg[2] since it needs to be cleared in lower priv modes
// even when we want delegation to happen. The desired state is stored in the save area at medeleg_illegal_sv_off
// and is saved/restored during privilege mode switches using the macros below. When switching to M-mode, the real
// value of medeleg[2] must be restored so that code that reads medeleg seems the correct value. When switching to
// a lower-priv mode, the value of medeleg[2] must be saved and then cleared so that illegal instructions go
// through M-mode.


// Record the current value of medeleg[2] in the save area and clear it in the actual CSR.
// Used when switching from M-mode to a lower priv mode.
.macro RVTEST_SAVE_MEDELEG_ILLEGAL SAVE_AREA_REG, TMP_REG
#if defined(RVTEST_INVISIBLE_TRAP_HANDLER) && defined(S_SUPPORTED)
  csrr    \TMP_REG, CSR_MEDELEG
  andi    \TMP_REG, \TMP_REG, (1 << CAUSE_ILLEGAL_INSTRUCTION)
  SREG    \TMP_REG, medeleg_illegal_sv_off(\SAVE_AREA_REG)
  csrci   CSR_MEDELEG, (1 << CAUSE_ILLEGAL_INSTRUCTION)
#else
  nop
  nop
  nop
  nop
#endif
.endm

// Restore the saved value of medeleg[2] to the actual CSR.
// Used when switching from a lower priv mode back to M-mode.
.macro RVTEST_RESTORE_MEDELEG_ILLEGAL SAVE_AREA_REG, TMP_REG
#if defined(RVTEST_INVISIBLE_TRAP_HANDLER) && defined(S_SUPPORTED)
  csrci   CSR_MEDELEG, (1 << CAUSE_ILLEGAL_INSTRUCTION)
  LREG    \TMP_REG, medeleg_illegal_sv_off(\SAVE_AREA_REG)
  csrs    CSR_MEDELEG, \TMP_REG
#else
  nop
  nop
  nop
#endif
.endm

// Check the mode we are going to and save the current value of medeleg[2]
// if we are switching to a lower-priv mode. Used when doing a mode-switch
// to anything other than M-mode.
.macro RVTEST_PREPARE_MEDELEG_FOR_LOWER SAVE_AREA_REG, STATUS_REG, TMP_REG
  csrr    \STATUS_REG, CSR_MSTATUS
  LI(     \TMP_REG, MSTATUS_MPP)
  and     \STATUS_REG, \STATUS_REG, \TMP_REG
  bne     \STATUS_REG, \TMP_REG, 1f
  RVTEST_SAVE_MEDELEG_ILLEGAL \SAVE_AREA_REG, \TMP_REG
1:
.endm

// Check the mode we are coming from and restore the saved value of medeleg[2]
// if we are switching from a lower-priv mode. Used when doing a mode-switch to M-mode.
.macro RVTEST_PREPARE_MEDELEG_FOR_M SAVE_AREA_REG, STATUS_REG, TMP_REG
  csrr    \STATUS_REG, CSR_MSTATUS
  LI(     \TMP_REG, MSTATUS_MPP)
  and     \STATUS_REG, \STATUS_REG, \TMP_REG
  beq     \STATUS_REG, \TMP_REG, 1f
  RVTEST_RESTORE_MEDELEG_ILLEGAL \SAVE_AREA_REG, \TMP_REG
1:
.endm

// Clear mstatus.MDT on an M-mode trap handler failure exit, which does not use mret. The
// failure code can make T-SBI ecalls (RVTEST_VECTOR enables mstatus.VS that way), which are
// double traps while MDT is still 1 from trap entry. Failure exits clear it only after the
// trap state has been captured, so a passing trap never sees MDT changed.
.macro RVTEST_CLEAR_MDT TMP_REG
#ifdef SMDBLTRP_SUPPORTED
  #if (UDB_MXLEN==64)
        LI(\TMP_REG, MSTATUS_MDT)
        csrc    CSR_MSTATUS, \TMP_REG
  #else // RV32
        LI(\TMP_REG, MSTATUSH_MDT)
        csrc    CSR_MSTATUSH, \TMP_REG
  #endif // MXLEN
#endif // SMDBLTRP_SUPPORTED
.endm

// Relocate the resume address (xEPC, already past the ecall) of
// RVTEST_TSBI_GOTO_MMODE, RVTEST_TSBI_GOTO_SMODE and RVTEST_TSBI_GOTO_UMODE
// between the two mappings of the code region.
//
// The test image is identity mapped by the boot page tables, but that mapping is
// not user accessible, so a test that runs code in U-mode maps its code region a
// second time at a virtual alias. It registers that alias by writing it to code_bgn
// of the S save area, which is what SAVE_AREA_SETUP(VA, rvtest_code_begin, code,
// LEVEL) does. Both mappings cover the whole code region, so the offset from the
// region start is the same in either one and only the base has to be swapped.
//
// For example, an Sv39 test that maps rvtest_code_begin (0x80000000) at
// va_rvtest_code_begin (0xC0000000) and calls RVTEST_TSBI_GOTO_UMODE at 0x80000210
// resumes at 0xC0000210, and the RVTEST_TSBI_GOTO_SMODE that ends the U-mode
// excursion, reached at 0xC0000260, resumes at 0x80000260. GOTO_SMODE and
// GOTO_MMODE have to move back because M-mode does not translate and S-mode cannot
// execute a user page. The resume address may equal rvtest_code_end, which is where
// the end-of-test code starts.
//
// Each direction checks that xEPC really lies in the mapping it is moving out of, so
// a test that registers an alias but resumes somewhere else is left alone, as is one
// that never registers an alias. Uses T2-T4; a0 = GOTO operation code.
//
// M and S service different callers, so they get different halves:
//   M handles GOTO_UMODE, whose caller runs in the code region, and it is the only
//     one that has to ask whether translation is on at all. Reading satp there is
//     always legal; in S-mode it would raise an illegal instruction when
//     mstatus.TVM is set.
//   S only ever services callers already in U-mode, which reach it because
//     ecall-from-U is delegated, so it only moves them back out of the alias.
//
// A guest (VS or VU) runs its code in the alias registered in code_bgn of the VS
// save area, if any, which a test registers while its VS-stage and G-stage maps it.
// Both handlers move a caller entering the guest (GOTO_VSMODE/VUMODE from M, HS or
// U) from the code region to that alias, and a caller leaving it (GOTO_M/S/UMODE
// with mstatus.MPV or hstatus.SPV set) back. Calls within the guest stay put.
#ifdef RVMODEL_VA_OFFSET
// _R = bits 63:39 of image addresses in the mode that this handler's xRET returns to. Clobbers _T.
// The S handler reads satp here, so a test that sets mstatus.TVM must not use it with RVMODEL_VA_OFFSET.
.macro RVTEST_RETURN_VIEW __MODE__, _R, _T
  .ifc \__MODE__ , M
        csrr    \_R, CSR_MSTATUS
        LI(     \_T, MSTATUS_MPP)
        and     \_R, \_R, \_T
        bne     \_R, \_T, .Lview_lower_\@
        LI_FIXED_LEN(\_R, RVMODEL_VA_OFFSET)          // M-mode uses physical addresses
        j       .Lview_done_\@
.Lview_lower_\@:
  .endif
  #ifdef H_SUPPORTED
    .ifc \__MODE__ , M
        csrr    \_R, CSR_MSTATUS
        srli    \_R, \_R, 32
    .else
        csrr    \_R, CSR_HSTATUS
    .endif
        andi    \_R, \_R, (1 << MPV_LSB)             // mstatus.MPV and hstatus.SPV are both bit 7
        beqz    \_R, .Lview_host_\@
        RVTEST_GUEST_VIEW \_R, \_T
        j       .Lview_done_\@
.Lview_host_\@:
  #endif
        RVTEST_ATP_VIEW \_R, \_T, CSR_SATP
.Lview_done_\@:
.endm

#ifdef H_SUPPORTED
// _R = bits 63:39 of image addresses in the guest: set by vsatp, or by hgatp when vsatp is Bare.
.macro RVTEST_GUEST_VIEW _R, _T
        csrr    \_R, CSR_VSATP
        srli    \_R, \_R, 60
        beqz    \_R, .Lgview_g_\@
        RVTEST_ATP_VIEW \_R, \_T, CSR_VSATP
        j       .Lgview_done_\@
.Lgview_g_\@:
        RVTEST_ATP_VIEW \_R, \_T, CSR_HGATP
.Lgview_done_\@:
.endm
#endif

// If xEPC is in the test image, give it the view of the mode returned to, or with _PA the
// physical address. An alias that a test maps elsewhere is left alone. Clobbers T2..T4.
.macro RVTEST_XEPC_VIEW __MODE__, _PA=0
        csrr    T4, CSR_XEPC
        srli    T2, T4, 39
        beqz    T2, .Lxepc_image_\@
        LI_FIXED_LEN(T3, RVMODEL_VA_OFFSET >> 39)
        beq     T2, T3, .Lxepc_image_\@
        LI_FIXED_LEN(T3, RVTEST_SV57_VIEW >> 39)
        bne     T2, T3, .Lxepc_done_\@
.Lxepc_image_\@:
        RVTEST_SET_VIEW T4, x0
        RVTEST_VA(T2, rvtest_entry_point)
        bltu    T4, T2, .Lxepc_done_\@
        RVTEST_VA(T2, _end)
        bgeu    T4, T2, .Lxepc_done_\@
  .if \_PA
        LI_FIXED_LEN(T2, RVMODEL_VA_OFFSET)
  .else
        RVTEST_RETURN_VIEW \__MODE__, T2, T3
  .endif
        or      T4, T4, T2
        csrw    CSR_XEPC, T4
.Lxepc_done_\@:
.endm

// Move one mode's trap vector, scratch pointer and save-area addresses to view T4. Clobbers T2, T3.
.macro RVTEST_MOVE_TRAP_STATE __AREA__, _TVEC, _SCRATCH
        csrr    T3, \_TVEC
        RVTEST_SET_VIEW T3, T4
        csrw    \_TVEC, T3
        csrr    T3, \_SCRATCH
        RVTEST_SET_VIEW T3, T4
        csrw    \_SCRATCH, T3
        LA(     T2, \__AREA__\()tramptbl_sv)
  .irp _OFF, tentry_addr_off, xtvec_new_off, sig_bgn_off
        LREG    T3, \_OFF(T2)
        RVTEST_SET_VIEW T3, T4
        SREG    T3, \_OFF(T2)
  .endr
.endm
#endif

.macro TSBI_RELOCATE_EPC __MODE__
// Without S-mode there is no satp, and no S save area to register an alias in.
#ifdef S_SUPPORTED
  #ifdef RVMODEL_VA_OFFSET
        RVTEST_XEPC_VIEW \__MODE__, 1                // the save areas hold physical addresses
  #endif
  #ifdef H_SUPPORTED
        // Guests use the code alias registered in the V save area.
        LA(     T2, Mtramptbl_sv)
        addi    T2, T2, sv_area_sz                   // step past the M area: two areas overflow the load immediate
        LREG    T3, code_bgn_off+sv_area_sz(T2)      // T3 = registered guest code alias
        addi    T2, T2, -sv_area_sz
        LREG    T2, code_bgn_off(T2)                 // T2 = rvtest_code_begin
        beq     T2, T3, 7f                           // no guest alias registered
    .ifc \__MODE__ , M
      #if (UDB_MXLEN==32)
        csrr    T4, CSR_MSTATUSH                     // RV32: MPV lives in mstatush
      #else
        csrr    T4, CSR_MSTATUS
        srli    T4, T4, 32                           // RV64: MPV is in the upper half of mstatus
      #endif
    .else
        csrr    T4, CSR_HSTATUS                      // the S handler reads SPV instead
    .endif
        andi    T4, T4, (1 << MPV_LSB)               // mstatus.MPV and hstatus.SPV are both bit 7
        bnez    T4, 6f                               // caller ran in the guest

        // Host caller entering a guest: code region -> guest alias.
        li      T4, TSBI_GOTO_VSMODE
        blt     a0, T4, 7f                           // not entering a guest
        csrr    T4, CSR_XEPC
        sub     T4, T4, T2                           // T4 = offset into the code region
        LA(     T2, Mtramptbl_sv)
        LREG    T2, code_seg_siz(T2)                 // T2 = code region size
        bgtu    T4, T2, 7f                           // caller is not in the code region
        add     T4, T4, T3
        csrw    CSR_XEPC, T4
        j       9f

        // Guest caller resuming in the host: guest alias -> the target's own view.
6:      li      T4, TSBI_GOTO_VSMODE
        bge     a0, T4, 9f                           // staying in the guest
        csrr    T4, CSR_XEPC
        sub     T4, T4, T3                           // T4 = offset into the guest alias
        LA(     T3, Mtramptbl_sv)
        LREG    T3, code_seg_siz(T3)                 // T3 = code region size
        bgtu    T4, T3, 9f                           // caller is not in the guest alias
        li      T3, TSBI_GOTO_UMODE
        bne     a0, T3, 5f                           // M and S resume in the code region
        LA(     T2, Mtramptbl_sv)
        LREG    T2, code_bgn_off+sv_area_sz(T2)      // U resumes in the registered S alias
5:      add     T4, T4, T2
        csrw    CSR_XEPC, T4
        j       9f
7:
  #endif
        LA(     T2, Mtramptbl_sv)
        LREG    T3, code_bgn_off+sv_area_sz(T2)      // T3 = registered code alias
        LREG    T2, code_bgn_off(T2)                 // T2 = rvtest_code_begin
        beq     T2, T3, 9f                           // no alias registered
        li      T4, TSBI_GOTO_UMODE
  .ifc \__MODE__ , M
        beq     a0, T4, 1f                           // GOTO_UMODE: code region -> alias
  .else
        beq     a0, T4, 9f                           // U caller returning to U: already in the alias
  .endif
        bgtu    a0, T4, 9f                           // VS/VU: not relocated
        csrr    T4, CSR_XEPC                         // GOTO_M/SMODE: alias -> code region
        sub     T4, T4, T3                           // T4 = offset into the alias
        LA(     T3, Mtramptbl_sv)
        LREG    T3, code_seg_siz(T3)                 // T3 = code region size
  .ifc \__MODE__ , M
        bgtu    T4, T3, 8f                           // not in the alias: an M caller entering S goes the other way
  .else
        bgtu    T4, T3, 9f                           // caller is not in the alias
  .endif
        add     T4, T4, T2
        csrw    CSR_XEPC, T4
  .ifc \__MODE__ , M
        j       9f

        // An M-mode caller asking for S-mode runs in the code region, not the alias.
        // A test whose own map does not cover the code region -- one that maps a test VA
        // over the root slot the boot tables identity map it through -- can only fetch
        // through the alias, so send S-mode there, exactly as GOTO_UMODE does.
8:      li      T4, TSBI_GOTO_SMODE
        bne     a0, T4, 9f                           // GOTO_MMODE: M does not translate, nothing to do
        LA(     T3, Mtramptbl_sv)
        LREG    T3, code_bgn_off+sv_area_sz(T3)      // T3 = registered code alias (clobbered above)
1:      csrr    T4, CSR_SATP
    #if (UDB_MXLEN==32)
        bgez    T4, 9f                               // satp.MODE = Bare
    #else
        srli    T4, T4, MODE_LSB
        beqz    T4, 9f                               // satp.MODE = Bare
    #endif
        csrr    T4, CSR_XEPC
        sub     T4, T4, T2                           // T4 = offset into the code region
        LA(     T2, Mtramptbl_sv)
        LREG    T2, code_seg_siz(T2)                 // T2 = code region size
        bgtu    T4, T2, 9f                           // caller is not in the code region
        add     T4, T4, T3
        csrw    CSR_XEPC, T4
  .endif
9:
#endif
.endm

//==============================================================================
// SECTION 8: INSTANTIATE_MODE_MACRO
//
// Helper macro that replicates a given macro for each supported privilege mode.
// Called as: INSTANTIATE_MODE_MACRO RVTEST_TRAP_HANDLER
// This expands to:
//   RVTEST_TRAP_HANDLER M       — always (M-mode always exists)
//   RVTEST_TRAP_HANDLER S       — if S_SUPPORTED
//   RVTEST_TRAP_HANDLER V       — if S_SUPPORTED && H_SUPPORTED
//
// HS-mode uses the S-mode trap CSRs, so the S instantiation also serves HS.
// The S prolog and epilog save and restore hedeleg, hideleg, and hgatp.
//
// The order must stay M, S, V. The save areas and cross-area offsets assume it.
//
// Used for PROLOG, HANDLER, EPILOG, and SAVEAREA instantiation.
// The reverse order (V, S, M) is used for the epilogs in RVTEST_CODE_END.
//==============================================================================

.macro INSTANTIATE_MODE_MACRO MACRO_NAME
  \MACRO_NAME M                                  // always instantiate M-mode version
  #ifdef S_SUPPORTED
    \MACRO_NAME S                                // S-mode version, also used for HS-mode
    #ifdef H_SUPPORTED
      \MACRO_NAME V                              // instantiate VS-mode version if hypervisor supported
    #endif
  #endif
.endm

//==============================================================================
// SECTION 9: CSR RENAME MACROS
//
// XCSR_RENAME <MODE> sets assembler symbols (CSR_XSTATUS, CSR_XEPC, etc.)
// to the actual CSR names for the specified mode. This allows the handler
// code to be written once using CSR_X* names and instantiated per mode.
//
// Example: XCSR_RENAME M -> CSR_XEPC = CSR_MEPC, CSR_XCAUSE = CSR_MCAUSE, etc.
//          XCSR_RENAME S -> CSR_XEPC = CSR_SEPC, CSR_XCAUSE = CSR_SCAUSE, etc.
//
// Note: S and HS modes share the same CSR names (stvec, sepc, scause, etc.)
// because HS-mode uses the S-mode CSR space, which is why there is no separate
// HS instantiation. VS-mode has its own CSRs (vstvec, vsepc, vscause, etc.)
//
// V-mode needs TWO name sets, because which name is legal depends on where
// the code runs, not on which register it means:
//
//   XCSR_RENAME V         — for code EXECUTING in VS-mode (the V trap handler).
//                           With V=1, the hardware transparently aliases every
//                           S-mode CSR access to its VS counterpart, so `sepc`
//                           IS `vsepc`. Naming vsepc explicitly from VS-mode is
//                           a virtual instruction exception, which re-enters the
//                           handler and livelocks. So: use the S-mode names.
//
//   XCSR_RENAME_FROM_M V  — for M-mode code REACHING INTO VS-mode (prolog and
//                           epilog, which both run in M-mode). No aliasing
//                           applies there, so the VS CSRs must be named
//                           explicitly or the S-mode CSRs get clobbered instead.
//
// Every other mode names its own CSRs the same way from either context, so
// XCSR_RENAME_FROM_M just defers to XCSR_RENAME for M, S and H.
//==============================================================================

.macro _XCSR_RENAME_V
  _XCSR_RENAME_S                                // running in VS-mode: S-mode names alias to VS
.endm

.macro _XCSR_RENAME_V_FROM_M
  .set CSR_XSTATUS, CSR_VSSTATUS                // vsstatus — VS-mode status register
  .set CSR_XIE,     CSR_VSIE                    // vsie — VS-mode interrupt enable
  .set CSR_XIP,     CSR_VSIP                    // vsip — VS-mode interrupt pending
  .set CSR_XSATP,   CSR_VSATP                   // vsatp — VS-mode address translation
  .set CSR_XTVAL,   CSR_VSTVAL                  // vstval — VS-mode trap value
  .set CSR_XEDELEG, CSR_SEDELEG                 // sedeleg — VS delegates through S-mode
  .set CSR_XIDELEG, CSR_SIDELEG                 // sideleg — VS delegates through S-mode
  .set CSR_XENVCFG, CSR_SENVCFG                 // senvcfg — environment config (shared)
  .set CSR_XCOUNTEREN, CSR_SCOUNTEREN            // scounteren — counter access (shared)
  .set CSR_XTVEC,   CSR_VSTVEC                  // vstvec — VS-mode trap vector
  .set CSR_XSCRATCH,CSR_VSSCRATCH               // vsscratch — VS-mode scratch register
  .set CSR_XEPC,    CSR_VSEPC                   // vsepc — VS-mode exception PC
  .set CSR_XCAUSE,  CSR_VSCAUSE                 // vscause — VS-mode trap cause
#if (UDB_MXLEN==32)
  .set CSR_XEDELEGH, CSR_SEDELEGH               // sedelegh — upper half of sedeleg (RV32 only)
#endif
.endm

.macro _XCSR_RENAME_S
  .set CSR_XSTATUS, CSR_SSTATUS                 // sstatus — S-mode status register
  .set CSR_XIE,     CSR_SIE                     // sie — S-mode interrupt enable
  .set CSR_XIP,     CSR_SIP                     // sip — S-mode interrupt pending
  .set CSR_XSATP,   CSR_SATP                    // satp — S-mode address translation
  .set CSR_XTVAL,   CSR_STVAL                   // stval — S-mode trap value
  .set CSR_XEDELEG, CSR_SEDELEG                 // sedeleg — S-mode exception delegation
  .set CSR_XIDELEG, CSR_SIDELEG                 // sideleg — S-mode interrupt delegation
  .set CSR_XENVCFG, CSR_SENVCFG                 // senvcfg — S-mode environment configuration
  .set CSR_XCOUNTEREN, CSR_SCOUNTEREN            // scounteren — S-mode counter access enable
  .set CSR_XTVEC,   CSR_STVEC                   // stvec — S-mode trap vector base
  .set CSR_XSCRATCH,CSR_SSCRATCH                // sscratch — S-mode scratch register
  .set CSR_XEPC,    CSR_SEPC                    // sepc — S-mode exception program counter
  .set CSR_XCAUSE,  CSR_SCAUSE                  // scause — S-mode trap cause
#if (UDB_MXLEN==32)
  .set CSR_XEDELEGH, CSR_SEDELEGH               // sedelegh — upper half (RV32 only)
#endif
.endm

.macro _XCSR_RENAME_M
  .set CSR_XSTATUS, CSR_MSTATUS                 // mstatus — M-mode status register
  .set CSR_XIE,     CSR_MIE                     // mie — M-mode interrupt enable
  .set CSR_XIP,     CSR_MIP                     // mip — M-mode interrupt pending
  .set CSR_XSATP,   CSR_SATP                    // satp — address translation (M reads S-mode's)
  .set CSR_XTVAL,   CSR_MTVAL                   // mtval — M-mode trap value
  .set CSR_XEDELEG, CSR_MEDELEG                 // medeleg — M-mode exception delegation
  .set CSR_XIDELEG, CSR_MIDELEG                 // mideleg — M-mode interrupt delegation
  .set CSR_XENVCFG, CSR_MENVCFG                 // menvcfg — M-mode environment configuration
  .set CSR_XCOUNTEREN, CSR_MCOUNTEREN            // mcounteren — M-mode counter access enable
  .set CSR_XTVEC,   CSR_MTVEC                   // mtvec — M-mode trap vector base
  .set CSR_XSCRATCH,CSR_MSCRATCH                // mscratch — M-mode scratch register
  .set CSR_XEPC,    CSR_MEPC                    // mepc — M-mode exception program counter
  .set CSR_XCAUSE,  CSR_MCAUSE                  // mcause — M-mode trap cause
#if (UDB_MXLEN==32)
  .set CSR_XEDELEGH, CSR_MEDELEGH               // medelegh — upper half (RV32 only)
#endif
.endm

//==============================================================================
// XCSR_RENAME dispatcher — selects the correct _XCSR_RENAME_x based on __MODE__
//==============================================================================

 .macro XCSR_RENAME __MODE__
  .ifc   \__MODE__ , M                          // if mode == M
       _XCSR_RENAME_M                           //   set CSR_X* to M-mode CSR names
  .endif
  .ifc   \__MODE__ , S                          // if mode == S
       _XCSR_RENAME_S                           //   set CSR_X* to S-mode CSR names
  .endif
  .ifc  \__MODE__ ,  V                          // if mode == V (VS-mode)
       _XCSR_RENAME_V                           //   set CSR_X* to S-mode names (aliased to VS when V=1)
  .endif
.endm

//==============================================================================
// XCSR_RENAME_FROM_M — same, but for M-mode code that manipulates another
// mode's CSRs (the prolog and epilog). Only V differs: no S->VS aliasing
// happens from M-mode, so the VS CSRs must be named explicitly.
//==============================================================================

.macro XCSR_RENAME_FROM_M __MODE__
  .ifc   \__MODE__ , V                          // if mode == V (VS-mode)
       _XCSR_RENAME_V_FROM_M                    //   set CSR_X* to explicit VS-mode CSR names
  .else
       XCSR_RENAME \__MODE__                    //   M/S: identical from either context
  .endif
.endm

//==============================================================================
// SECTION 10: T-SBI CONVENIENCE MACROS FOR TESTS
//
// These macros provide a clean test-facing interface for the a0-based T-SBI
// calling convention. Unlike the legacy GOTO_MMODE, these
// set a0 to the operation code and ecall.
//
// Usage in tests:
//   RVTEST_TSBI_GOTO_MMODE              // switch to M-mode, clobbers a0
//   RVTEST_TSBI_GOTO_UMODE              // switch to U-mode, clobbers a0
//   RVTEST_TSBI_ECALL_TEST              // ecall recorded in the trap signature, xEPC in a0
//   RVTEST_TSBI_CSR_ACCESS 0x30002573   // read mstatus into a0
//
// CLOBBERS: a0 (operation code / return value), a1 (CSR_ACCESS argument only)
// PRESERVES: all other registers
// PRECONDITION: a0 must be non-zero (it always is during normal test execution)
//==============================================================================

// Switch to M-mode via T-SBI.
// After this macro, the processor is in M-mode and a0 is undefined.
// The S-mode handler forwards a GOTO_MMODE from U, VS or VU to M-mode and then
// resumes here in M-mode with jr a0, which sets ELP when mseccfg.MLPE=1 (Zicfilp).
// So the instruction after the ecall is a 4-byte-aligned lpad 0, which is a no-op
// when the handler returns here with mret instead.
.macro RVTEST_TSBI_GOTO_MMODE
  .option push
  .p2align 2                                     // align the lpad below (c.nop padding if needed)
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_GOTO_MMODE                      // a0 = 1 (GOTO_MMODE operation code)
  ecall                                          // trap to handler; handler sets MPP=M, mrets
  auipc x0, 0                                    // lpad 0: landing pad for the forwarded jr a0
  .option pop
.endm

// Switch to S-mode via T-SBI.
// After this macro, the processor is in S-mode and a0 is undefined.
.macro RVTEST_TSBI_GOTO_SMODE
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_GOTO_SMODE                      // a0 = 2 (GOTO_SMODE operation code)
  ecall                                          // trap to handler; handler sets MPP=S, mrets
  .option pop
.endm

// Switch to U-mode via T-SBI.
// After this macro, the processor is in U-mode and a0 is undefined.
.macro RVTEST_TSBI_GOTO_UMODE
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_GOTO_UMODE                      // a0 = 3 (GOTO_UMODE operation code)
  ecall                                          // trap to handler; handler sets MPP=U, mrets
  .option pop
.endm

// Test the ecall trap path via T-SBI. The handler records the ecall in the trap
// signature and returns past it. After this macro, a0 contains the address of the
// ecall instruction itself.
.macro RVTEST_TSBI_ECALL_TEST
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_ECALL_TEST                      // a0 = 0x73 (ECALL_TEST operation code)
  ecall                                          // trap to handler; handler records it and reads xEPC into a0
  // a0 now contains the address of the ecall instruction above
  .option pop
.endm

// Execute sfence.vma x0, x0 via T-SBI, for a U-mode test that has set satp through
// TSBI_CSR_WRITE and cannot execute sfence.vma itself. Runs in the S-mode handler when
// one exists, otherwise in the M-mode handler. Clobbers a0.
.macro RVTEST_TSBI_SFENCE_VMA
  .option push
  .option norvc
  li   a0, TSBI_SFENCE_VMA
  ecall
  .option pop
.endm                                         // trap to handler; handler executes sfence.vma
.macro RVTEST_TSBI_LW
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_LW                               // code for lw a0, 0(a1)
  ecall                                          // T-SBI call
  .option pop
.endm

.macro RVTEST_TSBI_LWP4
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_LWP4                             // code for lw a0, 4(a1)
  ecall                                          // T-SBI call
  .option pop
.endm

.macro RVTEST_TSBI_LD
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_LD                               // code for ld a0, 0(a1)
  ecall                                          // T-SBI call
  .option pop
.endm

.macro RVTEST_TSBI_SW
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_SW                               // code for sw a2, 0(a1)
  ecall                                          // T-SBI call
  .option pop
.endm

.macro RVTEST_TSBI_SWP4
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_SWP4                             // code for sw a2, 4(a1)
  ecall                                          // T-SBI call
  .option pop
.endm

.macro RVTEST_TSBI_SD
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_SD                               // code for sd a2, 0(a1)
  ecall                                          // T-SBI call
  .option pop
.endm

// Access a CSR via T-SBI (read, write, or read-modify-write).
//
// Parameters:
//   encoding: the 32-bit RISC-V CSR instruction encoding to execute.
//             The rd field MUST be a0 (x10, register 10) for reads.
//             The rs1 field SHOULD be a1 (x11, register 11) for writes.
//   a1 holds the rs1 value for csrrs/csrrc/csrrw; the caller loads it before the macro.
//
// After this macro, a0 contains the CSR read result (if rd==a0 in encoding).
//
// Example: Read mstatus (CSR 0x300) via csrrs a0, mstatus, x0
//   Encoding: imm[31:20]=0x300, rs1[19:15]=0, funct3[14:12]=010, rd[11:7]=01010, opcode=1110011
//   Binary:   0011_0000_0000_00000_010_01010_1110011 = 0x30002573
//   Usage:    RVTEST_TSBI_CSR_ACCESS 0x30002573
//
// Example: Set mstatus.TVM via csrrs x0, mstatus, a1 (a1 has bit 20 set)
//   Encoding: imm=0x300, rs1=01011(a1), funct3=010, rd=00000(x0), opcode=1110011
//   Binary:   0011_0000_0000_01011_010_00000_1110011 = 0x3005A073
//   Usage:    li a1, (1 << 20)
//             RVTEST_TSBI_CSR_ACCESS 0x3005A073
.macro RVTEST_TSBI_CSR_ACCESS encoding
  .option push
  .option norvc                                  // ensure consistent code size
  li a0, \encoding                               // a0 = CSR instruction encoding (32-bit value)
  ecall                                          // trap to handler; handler executes the matching CSR instr from its table
  // a0 now contains the CSR read result (if rd==a0 in the encoding)
  .option pop
.endm

// CSR access by CSR number: csr is a 12-bit CSR number such as CSR_MIP from encoding.h,
// imm is a constant loaded into a1 with li before the call.
#define RVTEST_TSBI_CSR_SET(csr, imm)    li a1, imm; RVTEST_TSBI_CSR_ACCESS TSBI_CSR_SET(csr)
#define RVTEST_TSBI_CSR_CLEAR(csr, imm)  li a1, imm; RVTEST_TSBI_CSR_ACCESS TSBI_CSR_CLEAR(csr)
#define RVTEST_TSBI_CSR_WRITE(csr, imm)  li a1, imm; RVTEST_TSBI_CSR_ACCESS TSBI_CSR_WRITE(csr)
// write value in a1 to CSR
#define RVTEST_TSBI_CSR_WRITE_A1(csr)       RVTEST_TSBI_CSR_ACCESS TSBI_CSR_WRITE(csr)
// read value from CSR into a0
#define RVTEST_TSBI_CSR_READ(csr)        RVTEST_TSBI_CSR_ACCESS TSBI_CSR_READ(csr)

#ifdef H_SUPPORTED
// Switch to VS-mode via T-SBI. Requires hypervisor extension.
// After this macro, the processor is in VS-mode and a0 is undefined.
.macro RVTEST_TSBI_GOTO_VSMODE
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_GOTO_VSMODE                     // a0 = 4 (GOTO_VSMODE operation code)
  ecall                                          // trap to handler; handler sets MPP=S, MPV=1, mrets
  .option pop
.endm

// Switch to VU-mode via T-SBI. Requires hypervisor extension.
// After this macro, the processor is in VU-mode and a0 is undefined.
.macro RVTEST_TSBI_GOTO_VUMODE
  .option push
  .option norvc                                  // ensure consistent code size
  li   a0, TSBI_GOTO_VUMODE                     // a0 = 5 (GOTO_VUMODE operation code)
  ecall                                          // trap to handler; handler sets MPP=U, MPV=1, mrets
  .option pop
.endm
#endif // H_SUPPORTED

//==============================================================================
// SECTION 11: DEFAULT INTERRUPT MACROS
//
// If the DUT does not define RVMODEL_SET/CLR_xxx_INT macros, these defaults
// are used. The default action is to jump to rvtest_code_end, which terminates
// the test. This ensures that if an unexpected interrupt fires for an
// undefined interrupt type, the test fails cleanly rather than hanging.
//
// DUTs that support specific interrupt types must define the corresponding
// RVMODEL macros in their rvmodel_macros.h to actually set/clear the interrupt.
//==============================================================================

#define RVTEST_DFLT_INT_HNDLR      la T5, unexpected_int_str; la T1, rvtest_code_end; jr T1  // default: abort test on unexpected interrupt

// Trap handler version. The M-mode handler uses rvtest_code_end_mmode: with Smdbltrp,
// mstatus.MDT=1 there and the ecall to switch to M-mode is a double trap. Both versions
// leave unexpected_int_str in T5, so RVTEST_CODE_END reports the abort instead of
// checking the signature counts of a test that did not finish.
.macro RVTEST_DFLT_INT_HNDLR_MODE __MODE__
        LA(     T5, unexpected_int_str)
  .ifc \__MODE__ , M
        LA(     T1, rvtest_code_end_mmode)
  .else
        LA(     T1, rvtest_code_end)
  .endif
        jr      T1
.endm

// M-mode interrupt defaults
#ifndef RVMODEL_SET_MSW_INT
        #define  RVMODEL_SET_MSW_INT(_R1, _R2) RVTEST_DFLT_INT_HNDLR  // M-mode SW interrupt set: abort
#endif
#ifndef RVMODEL_CLR_MSW_INT
        #define  RVMODEL_CLR_MSW_INT(_R1, _R2) RVTEST_DFLT_INT_HNDLR  // M-mode SW interrupt clear: abort
#endif
#ifndef RVMODEL_CLR_MEXT_INT
        #define  RVMODEL_CLR_MEXT_INT(_R1, _R2) RVTEST_DFLT_INT_HNDLR  // M-mode ext interrupt clear: abort
#endif

// The S-mode timer interrupt has no RVMODEL macro: STIP comes from stimecmp or an M-mode write.
// RVMODEL_CLR_SEXT_INT has no default: when undefined, rvtest_clr_sext_int_* clear mip.SEIP instead

// VS-level interrupts have no RVMODEL macros (utils.h raises them through hvip). Guest external
// interrupts use RVMODEL_SET/CLR_GUEST_EXT_INT(_M), which check_defines.h requires when GEILEN > 0.


//==============================================================================
//==============================================================================
//
//  SECTION 12: RVTEST_TRAP_PROLOG
//
//  Per-mode trap handler initialization. Called once per mode during boot.
//  Sets up:
//    - xSCRATCH with pointer to this mode's save area
//    - Timer comparator to max value (prevent premature timer interrupts)
//    - xEDELEG saved and cleared (prevent delegation during init)
//    - xSATP saved and cleared to MODE=Bare (if not M-mode)
//    - xTVEC pointed to trampoline (or trampoline copied to xTVEC target)
//
//  Parameters:
//    __MODE__: M, S, or V
//
//  Register usage: T1..T6 (all available, called during boot in M-mode)
//  Precondition: Running in M-mode, T1..T6 are free
//  Postcondition: xSCRATCH -> save area, xTVEC -> trampoline, CSRs saved
//
//  The prolog handles two cases for xTVEC:
//    Case 1 (writable): Write trampoline address directly to xTVEC. Done.
//    Case 2 (read-only): Save the code at the xTVEC target, copy our
//           trampoline code over it, and use fence.i to sync. On epilog,
//           the original code is restored from the save area.
//
//==============================================================================
//==============================================================================

.macro  RVTEST_TRAP_PROLOG __MODE__
.option push
.option norvc                                    // no compressed instructions in handler code

.global \__MODE__\()trampoline                   // make trampoline label globally visible
        XCSR_RENAME_FROM_M \__MODE__             // set CSR_X* aliases for this mode (prolog runs in M-mode)

        LA(     T1, \__MODE__\()tramptbl_sv)     // T1 = address of this mode's save area in .data
        SREG    zero, tramp_copy_size_off(T1)

//---------- Initialize xSCRATCH ----------
init_\__MODE__\()scratch:
        csrrw   T3, CSR_XSCRATCH, T1    // swap xscratch with save area ptr (will be used by handler)
        SREG    T3, xscr_save_off(T1)   // save old mscratch in xscratch_save
//----------------------------------------------------------------------

#ifdef RVMODEL_MTIMECMP_ADDRESS            // this looks a bit odd to keep it constant size
init_\__MODE__\()timecmp:               // init MTIMECMP to largest value if its address is defined
        LI(  T2,  -1)
        LI_FIXED_LEN(T4, RVMODEL_MTIMECMP_ADDRESS)
        SREG T2,  0(T4)
  .if (UDB_MXLEN==32)
        SREG T2,  4(T4)
  .endif
        nop                                       // padding to keep code size constant vs #else branch
#else
  .if (UDB_MXLEN==32)
        .rept 6                                   // no timer: nops to match the #ifdef branch size
        nop
        .endr
  .else
        .rept 11
        nop
        .endr
  .endif
#endif

//---------- Save and clear exception delegation ----------
init_\__MODE__\()edeleg:
        li      T2, 0                             // T2 = 0 (value to write to xedeleg)
  .ifc \__MODE__ , M
    #ifdef S_SUPPORTED
        csrrw   T2, CSR_XEDELEG, T2              // M-mode: save medeleg, write 0 (no delegation during init)
    #endif
  .endif
  .ifc \__MODE__ , S
    #ifdef H_SUPPORTED
        csrrw   T2, CSR_HEDELEG, T2              // HS-mode: save hedeleg, write 0
    #endif
  .endif
       SREG    T2, xedeleg_sv_off(T1)            // store saved xedeleg in save area
  .ifc \__MODE__ , S
    #ifdef H_SUPPORTED
        li      T2, 0
        csrrw   T2, CSR_HIDELEG, T2              // save hideleg, write 0
        SREG    T2, -1*sv_area_sz+sved_shared_off(T1) // store in the M area's shared slot
    #endif
  .endif

//---------- Save and clear xSATP (non-M-mode only) ----------
// Translation stays off (MODE=Bare) for the duration of the test.  The prolog runs in
// M-mode before rvtest_identity_map has filled rvtest_\__MODE__\()root_pg_tbl, so enabling
// translation here would fault on the first fetch after the boot mret.  Suites that need
// paging (Sv*) program xsatp themselves.
init_\__MODE__\()satp:
.ifnc \__MODE__ , M                      // if HS, S or VS mode
        // Bare with a nonzero PPN is UNSPECIFIED, so write the whole CSR as zero.
        csrrw   T4, CSR_XSATP, x0                 // xSATP = 0, old value in T4
        SREG    T4, xsatp_sv_off(T1)              // save old xSATP in save area
.endif
  .ifc \__MODE__ , S
    #ifdef H_SUPPORTED
        csrrw   T4, CSR_HGATP, x0                 // hgatp = 0, old value in T4
        SREG    T4, sved_shared_off(T1)           // save old hgatp in this area's shared slot
    #endif
  .endif

//---------- Save and set xTVEC ----------
init_\__MODE__\()tvec:
        csrr    T3, CSR_XTVEC                     // T3 = current xTVEC value (address + mode bits)
        SREG    T3, xtvec_sav_off(T1)              // save original xTVEC in save area
        andi    T2, T3, WDBYTMSK                   // T2 = mode bits from original xTVEC (bits 1:0)
// Select the MODE this mode's xTVEC supports: direct (0) when the DUT allows
// it, otherwise vectored (1). mtvec, stvec (also used by HS-mode) and vstvec
// each have their own UDB_*TVEC_MODES_* list.
  .ifc \__MODE__ , M
    #if defined(UDB_MTVEC_MODES_0)
        andi    T2, T2, ~WDBYTMSK                  // direct supported -> force MODE=0 (deterministic; matches reference reset)
    #elif defined(UDB_MTVEC_MODES_1)
        ori     T2, x0, 1                          // no direct -> force vectored MODE=1
    #endif
  .endif
  .ifc \__MODE__ , S
    #if defined(UDB_STVEC_MODES_0)
        andi    T2, T2, ~WDBYTMSK                  // direct supported -> force MODE=0
    #elif defined(UDB_STVEC_MODES_1)
        ori     T2, x0, 1                          // no direct -> force vectored MODE=1
    #endif
  .endif
  .ifc \__MODE__ , V
    #if defined(UDB_VSTVEC_MODES_0)
        andi    T2, T2, ~WDBYTMSK                  // VS-mode uses vstvec
    #elif defined(UDB_VSTVEC_MODES_1)
        ori     T2, x0, 1
    #endif
  .endif
        LREG    T4, tentry_addr_off(T1)            // T4 = common entry point (end of trampoline)
        addi    T4, T4, -actual_tramp_sz           // T4 = start of trampoline (entry point - tramp size)
        mv      T5, T4                             // T5 = handler BASE to install (trampoline by default)
#ifdef RVTEST_USE_FAST_TRAP_HANDLER
        // Fast trap handler (see RVTEST_FAST_TRAP_HANDLER): install it in M/S
        // xTVEC instead of the standard trampoline. It keeps the MODE bits
        // selected above: it only serves synchronous exceptions, which enter at
        // BASE in both direct and vectored mode, and the tests that use it never
        // enable interrupts. T4 still points at the trampoline, which remains the
        // source for the relocation fallback below if xTVEC rejects the write.
        // TODO: Update this to use the trampoline so it works for all xTVEC configs.
  .ifc \__MODE__ , M
        LA(     T5, trap_handler_fastillegalinstr)
  .endif
  #ifdef S_SUPPORTED
    .ifc \__MODE__ , S
        LA(     T5, strap_handler_fastillegalinstr)
    .endif
  #endif
#endif
        // xtvec_new_off holds the BASE only. sv_\__MODE__\()vect subtracts it from the stub
        // return address to find which stub ran, so the MODE bits must not be included.
        SREG    T5, xtvec_new_off(T1)              // save new xTVEC BASE (no MODE bits) in save area
        or      T2, T5, T2                         // T2 = handler BASE + selected mode bits
        csrw    CSR_XTVEC, T2                      // attempt to write handler address to xTVEC

        csrr    T5, CSR_XTVEC                      // read back xTVEC to verify it was written
#ifndef HANDLER_TESTCODE_ONLY
        beq     T5, T2, rvtest_\__MODE__\()prolog_done  // if readback matches, xTVEC is writable. Done!
#endif
        // xTVEC is NOT fully writable — need to copy trampoline to xTVEC target
        csrw    CSR_XTVEC, T3                      // restore original xTVEC (we'll overwrite its target)

//---------- Copy trampoline to fixed xTVEC target ----------
init_\__MODE__\()tramp:
        andi    T2, T3, ~WDBYTMSK                 // T2 = xTVEC target address (clear mode bits)
        SREG    T2, xtvec_new_off(T1)              // update tvec_new with the BASE of the original (now-in-use) xTVEC
        addi    T3, T2, actual_tramp_sz            // T3 = end of target area
        mv      sp, T1                             // sp = save area base (for saving original code)

// Reserve the entire linked image, including framework code, data, and stack.
// A fixed trap vector needs separate space outside [rvtest_entry_point, _end).
        bgeu    T2, T3, overlap_\__MODE__\()tramp  // destination range wraps around XLEN
        LA(     T5, rvtest_entry_point)
        LA(     T6, _end)
        bgeu    T2, T6, ovlpok_\__MODE__\()tramp
        bgeu    T5, T3, ovlpok_\__MODE__\()tramp
overlap_\__MODE__\()tramp:
        LA(     T5, trap_vector_overlap_str)
        j       abort\__MODE__\()test
ovlpok_\__MODE__\()tramp:

overwt_tt_\__MODE__\()loop:
        lw      T6, 0(T2)                          // read original instruction at xTVEC target
        sw      T6, 0(T1)                          // save it in trampoline save area
        addi    T6, T1, WDBYTSZ
        sub     T6, T6, sp
        SREG    T6, tramp_copy_size_off(sp)        // include this word even if the write fails readback
        lw      T5, 0(T4)                          // read our trampoline instruction
        sw      T5, 0(T2)                          // write it to xTVEC target
        lw      T6, 0(T2)                          // read back to verify write succeeded
        bne     T6, T5, endcopy_\__MODE__\()tramp  // if readback failed, target not writable — stop
#ifdef HANDLER_TESTCODE_ONLY
        csrr    T5, CSR_XSCRATCH                   // test-only: check if we've gone too far
        addi    T5, T5,256                          // artificial limit for testing
        bgt     T5, T1, endcopy_\__MODE__\()tramp   // pretend it wasn't writable
#endif
        addi    T2, T2, WDBYTSZ                    // advance xTVEC target pointer
        addi    T1, T1, WDBYTSZ                    // advance save area pointer
        addi    T4, T4, WDBYTSZ                    // advance trampoline source pointer
        bne     T3, T2, overwt_tt_\__MODE__\()loop  // loop until end of trampoline

endcopy_\__MODE__\()tramp:
        RVTEST_FENCEI                              // sync icache: we just wrote code to the xTVEC target
        csrr    T1, CSR_XSCRATCH                    // reload save area ptr from xSCRATCH (may have been modified)
        SREG    T4, tentry_addr_off(T1)              // update common entry point address (may differ if partial copy)
        beq     T3,T2, rvtest_\__MODE__\()prolog_done  // if full copy completed, prolog is done
        LA(     T5, trap_vector_copy_failed_str)
abort\__MODE__\()test:
        LA(     T6, rvtest_trap_prolog_error)
        SREG    T5, 0(T6)
        LI(     T5, 0)                              // mark setup failure as not yet reported
        LA(     T2, exit_\__MODE__\()cleanup)        // load address of cleanup label
        jr      T2                                   // long jump to cleanup; x7 does not set ELP (Zicfilp)

rvtest_\__MODE__\()prolog_done:
        nop                                          // prevent label from collapsing with next section

.option pop
.endm                                               // end of RVTEST_TRAP_PROLOG

//==============================================================================
//==============================================================================
//
//  SECTION 13: RVTEST_TRAP_HANDLER
//
//  The main trap handler macro. This is the heart of the ACT4 framework.
//  One copy is instantiated per supported privilege mode (M, S, H, V).
//
//  STRUCTURE:
//    1. Trampoline table       — UDB_MXLEN jump instructions for vectored entry
//    2. Per-cause stubs        — save sp+T6, jump to common handler
//    3. Common handler         — save T5, restore xSCRATCH, jump to entry
//    4. Common entry           — save T1-T4, read xcause
//    5. T-SBI dispatch (NEW)   — check for ecall + dispatch SBI operations
//    6. Trap signature update  — record trap info in signature region
//    7. Exception handler      — record xEPC, bump past instruction
//    8. Interrupt handler      — clear interrupt source via dispatch table
//    9. Restore and return     — restore T1-T6+sp, xret
//
//  T-SBI DISPATCH (NEW CODE):
//    Inserted between ecall detection and normal trap signature recording.
//    M-mode handler:  full dispatch (ECALL_TEST, CSR_ACCESS, GOTO_xMODE)
//    S-mode handler:  partial dispatch + forwarding to M-mode for privileged ops
//
//  REGISTER STATE AT T-SBI DISPATCH POINT:
//    sp     = pointer to current mode's save area (Xtramptbl_sv)
//    T5     = xcause value (MSB=1 for interrupts)
//    T4     = masked cause (cause[11:0] only, int bit cleared)
//    T3     = available (used in preceding comparisons)
//    T2     = available
//    T1     = saved at trap_sv_off+1*REGWIDTH(sp)
//    T6     = saved at trap_sv_off+6*REGWIDTH(sp)
//    orig sp= saved at trap_sv_off+7*REGWIDTH(sp)
//    a0/a1  = caller's T-SBI operation code / argument, still LIVE in the
//             registers: since T5/T6 are x14/x15 (not a0/a1), the handler
//             never overwrites a0/a1 on entry.
//
//  CALLER'S a0/a1 HANDLING:
//    The handler's temporaries are T1..T6 = x6..x9, x14, x15. a0 and a1 are
//    never used as scratch, so the caller's SBI operation code (a0) and
//    argument (a1) simply remain valid in their registers throughout the
//    handler. Dispatch reads them directly out of a0/a1 (no copy needed).
//    The restore path
//    (resto_Xrtn) does not touch a0/a1 either, which is what allows the
//    T-SBI service routines to return their result by writing a0: the value
//    survives the register restore and the xret back to the caller.
//
//==============================================================================
//==============================================================================

//==============================================================================
// CLR_INT_ENTER / CLR_INT_RETURN
// Bracket a call to an RVTEST_CLR_*_INT_M/_S function inside an interrupt
// clearing routine. Those functions are jal-called and clobber ra and a0-a2,
// which belong to the interrupted test, so they are parked in the save area
// around the call. The return loads the resto_Xrtn address instead of jumping
// directly because .text.rvmodel sits after .data, which can exceed jal range.
//==============================================================================
.macro CLR_INT_ENTER
        SREG    ra, trap_sv_off+0*REGWIDTH(sp)      // slot 0 is the handler's ra scratch
        SREG    a0, int_clr_sv_off+0*REGWIDTH(sp)
        SREG    a1, int_clr_sv_off+1*REGWIDTH(sp)
        SREG    a2, int_clr_sv_off+2*REGWIDTH(sp)
.endm

.macro CLR_INT_RETURN __MODE__
        LREG    a2, int_clr_sv_off+2*REGWIDTH(sp)
        LREG    a1, int_clr_sv_off+1*REGWIDTH(sp)
        LREG    a0, int_clr_sv_off+0*REGWIDTH(sp)
        LREG    ra, trap_sv_off+0*REGWIDTH(sp)
        la      T2, resto_\__MODE__\()rtn
        jr      T2
.endm

.macro RVTEST_TRAP_HANDLER __MODE__
.option push
.option rvc             // temporarily allow compress to allow c.nop alignment
// Ensure that trampoline is on a boundary that satisfies the relevant xTVEC
// WARL BASE alignment. M-mode uses mtvec; S-mode and HS-mode use stvec.
// VS-mode also uses the stvec alignment (vstvec is the VS-mode alias of
// stvec) until UDB exposes a separate vstvec BASE alignment parameter.
.ifc \__MODE__,M
.balign 64
#ifdef UDB_MTVEC_BASE_ALIGNMENT_VECTORED
.balign UDB_MTVEC_BASE_ALIGNMENT_VECTORED
#endif
#ifdef UDB_MTVEC_BASE_ALIGNMENT_DIRECT
.balign UDB_MTVEC_BASE_ALIGNMENT_DIRECT
#endif
.endif
.ifc \__MODE__,S
.balign 64
#ifdef UDB_STVEC_BASE_ALIGNMENT_VECTORED
.balign UDB_STVEC_BASE_ALIGNMENT_VECTORED
#endif
.endif
.ifc \__MODE__,V
.balign 64
#ifdef UDB_STVEC_BASE_ALIGNMENT_VECTORED
.balign UDB_STVEC_BASE_ALIGNMENT_VECTORED
#endif
.endif
.option pop

  /**********************************************************************/
  /**** This is the entry point for all x-modetraps, vectored or not.****/
  /**** xtvec should either point here, or trampoline code does and  ****/
  /**** trampoline code was copied to wherever xtvec pointed to.     ****/
  /**** At entry, xscratch will contain a pointer to a scratch area. ****/
  /**** This is an array of branches at 4B intervals that spreads out****/
  /**** to an array of 12B xhandler stubs for specd int causes, and  ****/
  /**** to a return for anything above that (which causes a mismatch)****/
  /**********************************************************************/

  XCSR_RENAME \__MODE__                          // set CSR_X* aliases for this mode's CSRs

.global \__MODE__\()trampoline                   // make trampoline globally visible (used by prolog)
.global common_\__MODE__\()entry                 // make common entry globally visible
.option push
.option norvc                                    // all handler code must be uncompressed (32-bit instructions)

//---------- Vector Spreader Region ----------
// XLEN jump instructions, one per possible vectored interrupt/exception cause.
// Each jumps to the corresponding per-cause handler stub.
// For causes beyond NUM_SPECD_INTCAUSES, jump to endtest (impossible cause).

\__MODE__\()trampoline:                          // GLOBAL: start of trampoline table
   .set  value, 0                                // offset accumulator for per-cause stubs
  .rept NUM_SPECD_INTCAUSES                      // for each valid interrupt cause (0..23):
        j    trap_\__MODE__\()handler+ value     //   jump to per-cause stub at handler_base + offset
        .set value, value + 12                   //   each stub is 3 instructions = 12 bytes
  .endr

  .rept UDB_MXLEN-NUM_SPECD_INTCAUSES                 // for each impossible cause (24..UDB_MXLEN-1):
        j rvtest_\__MODE__\()endtest             //   jump to end-of-test handler (abort)
  .endr

//---------- Per-Cause Handler Stubs ----------
// 3 instructions per cause, repeated NUM_SPECD_INTCAUSES times.
// Purpose: save minimal state and jump to common handler with vector info.

 trap_\__MODE__\()handler:                       // start of per-cause stub array
  .rept NUM_SPECD_INTCAUSES                      // for each valid cause:
        csrrw   sp, CSR_XSCRATCH, sp            //   swap sp with save area ptr from xSCRATCH
        SREG    T6, trap_sv_off+6*REGWIDTH(sp)  //   save T6 (x15) in handler reg save area
        jal     T6, common_\__MODE__\()handler  //   jump to common handler; T6 = return addr = vector ID
  .endr
//---------- End-of-test trampoline ----------
// Reached for impossible/unhandled interrupt causes.
// Long-jumps to the failure summary entry, which prints the summary and runs the epilogs.

rvtest_\__MODE__\()endtest:                      // impossible cause landed here
.ifc \__MODE__ , M
        LA(     T2, rvtest_fail_summary_mmode)    // M-mode is already in trap context
.else
        LA(     T2, rvtest_fail_summary)          // switch to M-mode before cleanup
.endif
        jr      T2                                // long jump to failure summary and cleanup

//---------- Common Handler ----------
// Entered via jal from per-cause stub. T6 has the stub's return address
// (which encodes the vector offset). This code saves additional state and
// jumps to the common entry point (which may be at a different address if
// the trampoline was relocated).

common_\__MODE__\()handler:                      // entered with T6 = vector addr, sp = save area
        SREG    T5, trap_sv_off+5*REGWIDTH(sp)  // save T5 (x14) in handler reg save area
        csrrw   T5, CSR_XSCRATCH, sp            // T5 = old xSCRATCH value (= orig sp before swap)
        SREG    T5, trap_sv_off+7*REGWIDTH(sp)  // save original sp in handler reg save area
        LREG    T5, tentry_addr_off(sp)          // T5 = common_Xentry address (from save area)
        jr      T5                                // jump to common entry (handles relocated trampoline case)

//---------- Common Entry Point ----------
// Saves remaining handler temporaries and reads xcause.
// After this point:
//   sp     -> save area
//   T5     = xcause
//   T1..T4 saved in save area
//   T5 (x14) saved at trap_sv_off+5*REGWIDTH(sp) (by common_Xhandler above)
//   T6 (x15) saved at trap_sv_off+6*REGWIDTH(sp) (by per-cause stub above)
//   orig sp saved at trap_sv_off+7*REGWIDTH(sp)
//   a0/a1  untouched — they carry the T-SBI operation code/argument (if any)
//
// The jr T5 above is an indirect jump through a register other than x1/x5/x7,
// so when Zicfilp is enabled in this mode it sets ELP=LP_EXPECTED. The entry
// therefore starts with a 4-byte-aligned lpad 0 (auipc x0, 0), which is a
// no-op when Zicfilp is not implemented or not enabled.

        .p2align 2                               // landing pad must be 4-byte aligned
common_\__MODE__\()entry:                       // common entry for all traps in this mode
        auipc   x0, 0                            // lpad 0: landing pad for the jr T5 above
        SREG    T4, trap_sv_off+4*REGWIDTH(sp)  // save T4 (x9)
        SREG    T3, trap_sv_off+3*REGWIDTH(sp)  // save T3 (x8)
        SREG    T2, trap_sv_off+2*REGWIDTH(sp)  // save T2 (x7)
        SREG    T1, trap_sv_off+1*REGWIDTH(sp)  // save T1 (x6)
        csrr    T5, CSR_XCAUSE                  // T5 = xcause

  // Route M-mode illegal instructions to the invisible trap handler. Keep this
  // sequence the same size when emulation is disabled. The Sail signature build
  // disables emulation, and a size change would move later trap-handler labels.
  .ifc \__MODE__ , M
      LI(T4, CAUSE_ILLEGAL_INSTRUCTION)
      bne T5, T4, invisible_Mcontinue
      // Jump through T2 (x7), which was saved above: a jump through x7 does not set
      // ELP, so neither target needs a Zicfilp landing pad.
      #ifdef RVTEST_INVISIBLE_TRAP_HANDLER
          LA(T2, invisible_Mhandler)
      #else
          LA(T2, invisible_Mcontinue)
      #endif
      jr T2
      invisible_Mcontinue:
  .endif

  // A failed self-check jumps to a failure entry (failedtest_*). The entries follow
  // rvtest_code_end, which starts a fresh page so that a test can map its own code for
  // a less-privileged mode while keeping the handlers and failure code out of reach. The
  // jump from that mode then takes a fetch page or access fault at the entry. Run the
  // entry in this handler's mode instead: set xPP to this mode and xret to xEPC with every
  // register restored. A fault taken from this handler's own mode is recorded as usual,
  // because retrying it would loop.
        LI(T4, CAUSE_FETCH_PAGE_FAULT)
        beq     T5, T4, \__MODE__\()fail_fetch_chk
        LI(T4, CAUSE_FETCH_ACCESS)
        bne     T5, T4, \__MODE__\()fail_fetch_done
\__MODE__\()fail_fetch_chk:
        csrr    T4, CSR_XEPC
  #ifdef RVMODEL_VA_OFFSET
    .ifc \__MODE__ , M
        LI_FIXED_LEN(T3, RVMODEL_VA_OFFSET)          // compare physical addresses
        RVTEST_SET_VIEW T4, T3
    .endif
  #endif
        LA(T3, failedtest_x5_x4)
        bltu    T4, T3, \__MODE__\()fail_fetch_done
        LA(T3, failedtest_saveregs)
        bgeu    T4, T3, \__MODE__\()fail_fetch_done
        csrr    T4, CSR_XSTATUS
  .ifc \__MODE__ , M
        LI(T3, MSTATUS_MPP)
        and     T2, T4, T3
        beq     T2, T3, \__MODE__\()fail_fetch_done  // fault from M-mode itself
        LI(T2, MSTATUS_MPIE)
  .else
    .ifc \__MODE__ , S
      #ifdef H_SUPPORTED
        // In HS-mode, a trap from VS or VU (SPV=1) also comes from a less-privileged
        // mode, whatever SPP says. Clear SPV so that sret returns to HS, not VS.
        csrr    T2, CSR_HSTATUS
        andi    T2, T2, HSTATUS_SPV
        beqz    T2, \__MODE__\()fail_fetch_nonguest
        csrc    CSR_HSTATUS, T2                     // SPV = 0
        j       \__MODE__\()fail_fetch_lower
\__MODE__\()fail_fetch_nonguest:
      #endif
    .endif
        LI(T3, SSTATUS_SPP)
        and     T2, T4, T3
        bnez    T2, \__MODE__\()fail_fetch_done      // fault from this handler's own mode
\__MODE__\()fail_fetch_lower:
        // The failure code reads the failed check's instructions from the code that
        // jumped here, which may be on a U-mode page: set SUM so those loads work.
        LI(T3, SSTATUS_SPP | SSTATUS_SUM)
        LI(T2, SSTATUS_SPIE)
  .endif
        csrs    CSR_XSTATUS, T3                     // xPP = this mode (mret with MPP=M also leaves V=0)
        csrc    CSR_XSTATUS, T2                     // report with this mode's interrupts disabled
        j       resto_\__MODE__\()rtn
\__MODE__\()fail_fetch_done:


//==============================================================================
// T-SBI DISPATCH — M-MODE
//
// CONTROL FLOW:
//   1. Check if cause is an ecall (causes 8..11) -> if not, go to normal trap sig
//   2. Dispatch on the caller's a0 (still live — the handler never touches a0/a1):
//      a. a0 in [1..5] -> GOTO_xMODE (set MPP/MPV, bump mepc, mret)
//      b. a0 == 0x73   -> ECALL_TEST (record trap, return xEPC in a0, bump mepc)
//      c. a0[6:0]==0x73 && a0[14:12]!=0 -> CSR_ACCESS (execute dynamic CSR instr)
//      d. Otherwise    -> RESERVED (return -1 in a0)
//   3. If not an SBI call: fall through to normal trap signature recording
//
// REGISTER STATE:
//   T5 = xcause, T4/T3/T2 = available temporaries
//   sp = save area ptr
//   a0 = caller's SBI operation code (live in register)
//   a1 = caller's SBI argument (live in register)
//==============================================================================

  .ifc \__MODE__ ,  M                           // ----- BEGIN M-MODE ONLY SECTION -----

        LI(T4,(1<<(UDB_MXLEN-1))+((1<<12)-1))        // T4 = mask: MSB + cause[11:0] (strips CLIC extension bits)
        and     T4, T4, T5                        // T4 = masked xcause (int bit + cause[11:0] only)
        addi    T3, T4, -CAUSE_USER_ECALL         // T3 = masked_cause - 8 (maps ecall causes 8..11 to 0..3)
        srli    T3, T3, 2                          // T3 = (cause-8) >> 2 (0 only if cause was 8,9,10, or 11)
        bnez    T3, \__MODE__\()trapsig_ptr_upd   // not an ecall -> go to normal trap signature recording

tsbi_\__MODE__\()dispatch:
        // a0 (caller's SBI operation code) is read directly below — it is
        // never clobbered before its last use in this dispatch chain, so no
        // copy into a T-register is needed.

        // --- Check for GOTO_xMODE (a0 == 1..5) ---
        addi    T4, a0, -1                        // T4 = caller_a0 - 1 (maps [1..5] to [0..4])
        li      T2, 5                              // T2 = 5 (upper bound)
        bltu    T4, T2, tsbi_\__MODE__\()goto_mode // if (a0-1) < 5 -> a0 in [1..5] -> GOTO_xMODE dispatch

        // --- Check for ECALL_TEST (a0 == 0x00000073) ---
        LI(     T2, TSBI_ECALL_TEST)              // T2 = 0x73 (ECALL_TEST operation code)
        beq     a0, T2, tsbi_\__MODE__\()ecall_test // if caller_a0 == 0x73 -> ECALL_TEST handler

        // Otherwise consult dispatch table
        j tsbi_\__MODE__\()instr_dispatch

        //--------------------------------------------------------------
        // T-SBI ECALL_TEST handler (M-mode)
        //
        // Records the ecall in the trap signature and returns past it with a0 = mepc.
        //--------------------------------------------------------------
tsbi_\__MODE__\()ecall_test:
        csrr    a0, CSR_XEPC                       // a0 = mepc = ecall address (the record path keeps a0)
        j       \__MODE__\()trapsig_ptr_upd       // record the trap and return past the ecall

        //--------------------------------------------------------------
        // T-SBI GOTO_xMODE handler (M-mode)
        //
        // Purpose: Switch the caller to a different privilege mode.
        // The caller's a0 value (recovered from save area into T3) determines the target:
        //   1 = M-mode    2 = S-mode    3 = U-mode    4 = VS-mode    5 = VU-mode
        //
        // Mechanism: Set mstatus.MPP and optionally mstatus.MPV, bump mepc+4,
        //   then mret. The mret instruction transitions to the mode specified by MPP/MPV
        //   and jumps to mepc (which is now the instruction after the caller's ecall).
        //
        // Note: a test that mapped its code region at a second virtual address for a
        //   U-mode excursion resumes in whichever of the two mappings the target mode
        //   can fetch from; TSBI_RELOCATE_EPC moves mepc between them.
        //--------------------------------------------------------------
tsbi_\__MODE__\()goto_mode:
        // First, bump mepc past the ecall instruction
        csrr    T4, CSR_XEPC                        // T4 = mepc (caller's ecall address)
        addi    T4, T4, 4                            // T4 = mepc + 4 (instruction after ecall)
        csrw    CSR_XEPC, T4                         // mepc = mepc + 4
        TSBI_RELOCATE_EPC \__MODE__                  // move between code region and its alias if needed
        LA(     T4, rvtest_current_mode)
        addi    T2, a0, -TSBI_GOTO_MMODE             // 0 for M-mode, nonzero for lower modes
        SREG    T2, 0(T4)

        // Dispatch based on caller's a0 (still live in a0 from the ecall)
        li      T2, TSBI_GOTO_MMODE                  // T2 = 1
        beq     a0, T2, tsbi_\__MODE__\()goto_m     // a0==1 -> GOTO_MMODE
        li      T2, TSBI_GOTO_SMODE                  // T2 = 2
        beq     a0, T2, tsbi_\__MODE__\()goto_s     // a0==2 -> GOTO_SMODE
        li      T2, TSBI_GOTO_UMODE                  // T2 = 3
        beq     a0, T2, tsbi_\__MODE__\()goto_u     // a0==3 -> GOTO_UMODE
  #ifdef H_SUPPORTED
        li      T2, TSBI_GOTO_VSMODE                 // T2 = 4
        beq     a0, T2, tsbi_\__MODE__\()goto_vs    // a0==4 -> GOTO_VSMODE
        li      T2, TSBI_GOTO_VUMODE                 // T2 = 5
        beq     a0, T2, tsbi_\__MODE__\()goto_vu    // a0==5 -> GOTO_VUMODE
  #endif
        li      a0, TSBI_RESERVED_RET                // shouldn't reach here (range checked above), but return -1
        j       resto_\__MODE__\()rtn               // restore and mret

        //--- GOTO M-mode: set MPP=11 (M), clear MPV ---
tsbi_\__MODE__\()goto_m:
        RVTEST_PREPARE_MEDELEG_FOR_M sp, T2, T4
        LI(     T4, MSTATUS_MPP)                     // T4 = MPP field mask (bits 12:11)
        csrs    CSR_MSTATUS, T4                       // set MPP = 11 (M-mode): sets both bits
  #ifdef H_SUPPORTED
        LI(     T2, (1<<MPV_LSB))                    // T2 = MPV bit mask
    #if (UDB_MXLEN==32)
        #ifdef SM1P12P0_OR_LATER_SUPPORTED
                csrc    CSR_MSTATUSH, T2             // RV32: clear MPV in mstatush (not virtual)
        #endif
    #else
        slli    T2, T2, 32                            // RV64: shift MPV to upper half of mstatus
        csrc    CSR_MSTATUS, T2                       // RV64: clear MPV in mstatus
    #endif
  #endif
        j       resto_\__MODE__\()goto               // restore T1..T6, sp; mret -> returns in M-mode

        //--- GOTO S-mode: set MPP=01 (S), clear MPV ---
tsbi_\__MODE__\()goto_s:
        RVTEST_PREPARE_MEDELEG_FOR_LOWER sp, T2, T4
        LI(     T4, MSTATUS_MPP)                     // T4 = MPP field mask
        csrc    CSR_MSTATUS, T4                       // clear MPP bits first (to 00)
        LI(     T4, MPP_SMODE)                        // T4 = 01 << 11 (S-mode MPP value)
        csrs    CSR_MSTATUS, T4                       // set MPP = 01 (S-mode)
  #ifdef H_SUPPORTED
        LI(     T2, (1<<MPV_LSB))                    // T2 = MPV bit mask
    #if (UDB_MXLEN==32)
        #ifdef SM1P12P0_OR_LATER_SUPPORTED
                csrc    CSR_MSTATUSH, T2             // RV32: clear MPV (not virtual)
        #endif
    #else
        slli    T2, T2, 32                            // RV64: shift to upper half
        csrc    CSR_MSTATUS, T2                       // RV64: clear MPV
    #endif
  #endif
        j       resto_\__MODE__\()goto               // mret -> returns in S-mode at mepc

        //--- GOTO U-mode: set MPP=00 (U), clear MPV ---
tsbi_\__MODE__\()goto_u:
        RVTEST_PREPARE_MEDELEG_FOR_LOWER sp, T2, T4
        LI(     T4, MSTATUS_MPP)                     // T4 = MPP field mask
        csrc    CSR_MSTATUS, T4                       // clear MPP = 00 (U-mode)
  #ifdef H_SUPPORTED
        LI(     T2, (1<<MPV_LSB))                    // T2 = MPV bit mask
    #if (UDB_MXLEN==32)
        #ifdef SM1P12P0_OR_LATER_SUPPORTED
                csrc    CSR_MSTATUSH, T2             // RV32: clear MPV (not virtual)
        #endif
    #else
        slli    T2, T2, 32                            // RV64: shift to upper half
        csrc    CSR_MSTATUS, T2                       // RV64: clear MPV
    #endif
  #endif
        j       resto_\__MODE__\()goto               // mret -> returns in U-mode at mepc

  #ifdef H_SUPPORTED
        //--- GOTO VS-mode: set MPP=01 (S), set MPV=1 (virtual) ---
tsbi_\__MODE__\()goto_vs:
        RVTEST_PREPARE_MEDELEG_FOR_LOWER sp, T2, T4
        LI(     T4, MSTATUS_MPP)                     // T4 = MPP field mask
        csrc    CSR_MSTATUS, T4                       // clear MPP first
        LI(     T4, MPP_SMODE)                        // T4 = S-mode MPP value (VS uses S-mode MPP with MPV=1)
        csrs    CSR_MSTATUS, T4                       // set MPP = 01 (S-mode)
        LI(     T2, (1<<MPV_LSB))                    // T2 = MPV bit mask
    #if (UDB_MXLEN==32)
        #ifdef SM1P12P0_OR_LATER_SUPPORTED
                csrs    CSR_MSTATUSH, T2                      // RV32: set MPV=1 in mstatush (virtualized)
        #endif
    #else
        slli    T2, T2, 32                            // RV64: shift to upper half
        csrs    CSR_MSTATUS, T2                       // RV64: set MPV=1 in mstatus
    #endif
        j       resto_\__MODE__\()goto               // mret -> returns in VS-mode (MPP=S + MPV=1) at mepc

        //--- GOTO VU-mode: set MPP=00 (U), set MPV=1 (virtual) ---
tsbi_\__MODE__\()goto_vu:
        RVTEST_PREPARE_MEDELEG_FOR_LOWER sp, T2, T4
        LI(     T4, MSTATUS_MPP)                     // T4 = MPP field mask
        csrc    CSR_MSTATUS, T4                       // clear MPP = 00 (U-mode)
        LI(     T2, (1<<MPV_LSB))                    // T2 = MPV bit mask
    #if (UDB_MXLEN==32)
        #ifdef SM1P12P0_OR_LATER_SUPPORTED
                csrs    CSR_MSTATUSH, T2             // RV32: set MPV=1 in mstatush (virtualized)
        #endif
    #else
        slli    T2, T2, 32                            // RV64: shift to upper half
        csrs    CSR_MSTATUS, T2                       // RV64: set MPV=1 in mstatus
    #endif
        j       resto_\__MODE__\()goto               // mret -> returns in VU-mode (MPP=U + MPV=1) at mepc
  #endif // H_SUPPORTED
.endif  // --------- END M-MODE T-SBI DISPATCH ---------

//==============================================================================
// T-SBI DISPATCH — S-MODE AND VS-MODE
//
// The S-mode handler receives ecalls delegated from U-mode (when medeleg[8]=1).
// The VS-mode handler receives ecalls from VU-mode delegated to it by
// hedeleg[8]=1. Each implements a subset of T-SBI operations locally and
// forwards the rest to the next more privileged handler by making another ecall.
//
// LOCAL HANDLING (S-mode can service these directly):
//   - ECALL_TEST:  record the trap, return sepc in a0 (sepc = U-mode ecall address)
//   - GOTO_SMODE:  set sstatus.SPP=1 (return to S-mode via sret)
//   - GOTO_UMODE:  set sstatus.SPP=0 (return to U-mode via sret)
//   - CSR_ACCESS for S/U-mode CSRs: execute locally (CSR addr[9:8] != 11)
//
//   - GOTO_VSMODE / GOTO_VUMODE (H only): set sstatus.SPP and hstatus.SPV=1
//
// FORWARDED TO M-MODE (requires M-mode privileges):
//   - GOTO_MMODE:  needs M-mode to set MPP
//   - CSR_ACCESS for M-mode CSRs: needs M-mode privilege (CSR addr[9:8] == 11)
//   - LW/LWP4/LD/SW/SWP4/SD: physical memory-mapped I/O access needs M-mode
//
// VS-MODE HANDLER:
//   - ECALL_TEST, GOTO_VSMODE (vsstatus.SPP=1) and GOTO_VUMODE
//     (vsstatus.SPP=0) are handled locally.
//   - GOTO_MMODE/SMODE/UMODE leave the guest, which only HS-mode can do:
//     tsbi_Vforward_goto makes the call from tsbi_Vforward_goto_ecall, where
//     the HS handler resumes the VU caller.
//   - Everything else is forwarded to HS-mode, which returns to the VS handler.
//
// FORWARDING MECHANISM:
//   The handler restores all handler temporary registers, then executes
//   ecall. This traps to M-mode with cause=CAUSE_SUPERVISOR_ECALL (9), or from
//   VS-mode to HS-mode with cause=CAUSE_VIRTUAL_SUPERVISOR_ECALL (10).
//   The caller's a0/a1/a2 pass through unchanged because:
//   - a0/a1/a2 are never touched by the handler (its temporaries are
//     T1..T6 = x6..x9, x14, x15)
//   The more privileged handler's T-SBI dispatch sees the ecall, detects a0!=0
//   and a0 as a valid SBI op, and handles it directly.
//
// CALLER's a0/a1 HANDLING:
//   Same as M-mode: the caller's a0 (operation code) and a1 (argument) remain
//   live in their registers throughout the handler; dispatch reads them
//   directly and results are returned by writing a0.
//==============================================================================

.ifnc \__MODE__ ,  M                             // ----- BEGIN S-MODE AND VS-MODE SECTION -----

\__MODE__\()goto_schk:                           // ecall check entry
        LI(T4,(1<<(UDB_MXLEN-1))+((1<<12)-1))        // T4 = int_bit + cause[11:0] mask
        and     T4, T4, T5                        // T4 = masked xcause
        addi    T3, T4, -CAUSE_USER_ECALL          // T3 = masked_cause - 8 (U-mode or VU-mode ecall = cause 8)
        beqz    T3, \__MODE__\()tsbi_candidate    // U-mode ecall -> T-SBI candidate
  .ifc \__MODE__ , S
  #ifdef H_SUPPORTED
        // A guest's ecall arrives here as cause 10
        // HS-mode is the execution environment for VS and VU
        addi    T3, T4, -CAUSE_VIRTUAL_SUPERVISOR_ECALL  // VS-mode ecall = cause 10
        bnez    T3, \__MODE__\()trapsig_ptr_upd   // not an ecall we service -> normal trap sig recording
        csrr    T3, CSR_XEPC
        LA(     T2, tsbi_Vforward_goto_ecall)
        bne     T3, T2, \__MODE__\()tsbi_candidate // an ordinary call from VS-mode

        // The VS handler forwarded a VU caller's GOTO_M/S/U: resume that caller at vsepc,
        // and undo the VU->VS trap as the VS handler's sret would have (vsstatus.SIE = SPIE,
        // SPIE = 1, SPP = 0, and SDT = 0 with Ssdbltrp and SPELP = 0 with Zicfilp) and as a
        // VU->HS trap would have left hstatus (SPVP = 0). The caller's ELP, which sret would
        // restore from SPELP, is NO_LP_EXPECTED: it executed an ecall, not a landing pad.
        csrr    T3, CSR_VSEPC
        csrw    CSR_XEPC, T3
        csrr    T3, CSR_VSSTATUS
        andi    T2, T3, SSTATUS_SPIE
        srli    T2, T2, 4                          // SPIE moved to the SIE position
        andi    T3, T3, ~(SSTATUS_SIE | SSTATUS_SPP)
        ori     T3, T3, SSTATUS_SPIE
        or      T3, T3, T2
    #if defined(SSDBLTRP_SUPPORTED) || defined(ZICFILP_SUPPORTED)
        LI(     T2, ~(SSTATUS_SDT | SSTATUS_SPELP))  // read-only zero when not implemented
        and     T3, T3, T2
    #endif
        csrw    CSR_VSSTATUS, T3
        LI(     T3, HSTATUS_SPVP)
        csrc    CSR_HSTATUS, T3
  #else
        j       \__MODE__\()trapsig_ptr_upd       // not an ecall we service -> normal trap sig recording
  #endif
  .else
        j       \__MODE__\()trapsig_ptr_upd       // not an ecall we service -> normal trap sig recording
  .endif
\__MODE__\()tsbi_candidate:
        //--- T-SBI dispatch: caller's a0 is live in its register ---
tsbi_\__MODE__\()dispatch:
        // a0 (caller's SBI operation code) is read directly below — it is
        // never clobbered before its last use in this dispatch chain.

        // Check for GOTO_xMODE (a0 == 1..5)
        addi    T4, a0, -1                         // T4 = a0 - 1
        li      T2, 5                               // T2 = 5
        bltu    T4, T2, tsbi_\__MODE__\()goto_mode // a0 in [1..5] -> GOTO dispatch

        // Check for ECALL_TEST (a0 == 0x73)
        LI(     T2, TSBI_ECALL_TEST)              // T2 = 0x73
        beq     a0, T2, tsbi_\__MODE__\()ecall_test // match -> ECALL_TEST handler

  .ifc \__MODE__ , V
        j       tsbi_\__MODE__\()forward           // everything else is serviced by HS-mode
  .else
        // Check for LOAD/STORE (a0[6:0] == 0?00011): physical memory access needs M-mode
        andi    T2, a0, 0x5F                       // T2 = a0[6:0] ignoring bit 5 (LOAD=0x03, STORE=0x23)
        li      T4, 0x03                            // T4 = LOAD opcode with bit 5 cleared
        beq     T2, T4, tsbi_\__MODE__\()forward   // LOAD/STORE -> forward to M-mode

        // Check for CSR_ACCESS
        andi    T2, a0, 0x7F                       // T2 = a0[6:0]
        LI(     T4, 0x73)                           // T4 = SYSTEM opcode
        bne     T2, T4, tsbi_\__MODE__\()reserved   // not SYSTEM -> reserved
        LI(     T4, TSBI_SFENCE_VMA)                // sfence.vma is legal in S-mode: execute it locally
        beq     a0, T4, tsbi_\__MODE__\()instr_dispatch
        srli    T2, a0, 12                          // T2 = a0[14:12]
        andi    T2, T2, 0x7                         // T2 = funct3
        beqz    T2, tsbi_\__MODE__\()reserved       // funct3==0 -> not CSR -> reserved
        j       tsbi_\__MODE__\()csr_access         // valid CSR encoding -> CSR_ACCESS

tsbi_\__MODE__\()reserved:                        // Unrecognized SBI operation
        li      a0, TSBI_RESERVED_RET              // a0 = -1 (error)
        csrr    T3, CSR_XEPC                        // T3 = sepc
        addi    T3, T3, 4                            // skip ecall
        csrw    CSR_XEPC, T3                         // sepc += 4
        j       resto_\__MODE__\()rtn              // sret to caller with a0 = -1
  .endif

        //--- ECALL_TEST: record it like any other exception ---
tsbi_\__MODE__\()ecall_test:
        csrr    a0, CSR_XEPC                       // a0 = sepc = ecall address (the record path keeps a0)
        j       \__MODE__\()trapsig_ptr_upd       // record the trap and return past the ecall

        //--- S-mode GOTO_xMODE dispatch ---
        // sret target:  SPV=0 SPP=1 -> HS    SPV=1 SPP=1 -> VS
        //               SPV=0 SPP=0 -> U     SPV=1 SPP=0 -> VU
tsbi_\__MODE__\()goto_mode:
  .ifc \__MODE__ , V
        li      T2, TSBI_GOTO_VSMODE
        bltu    a0, T2, tsbi_\__MODE__\()forward_goto // GOTO_M/S/U -> HS-mode resumes the caller
  .endif
        // a0 still holds the caller's operation code
        csrr    T4, CSR_XEPC                        // T4 = sepc (caller's ecall address)
        addi    T4, T4, 4                            // skip ecall
        csrw    CSR_XEPC, T4                         // sepc += 4
  .ifc \__MODE__ , V
        li      T2, TSBI_GOTO_VSMODE                 // GOTO_VSMODE: return to the guest's supervisor mode
        beq     a0, T2, tsbi_\__MODE__\()goto_s
        j       tsbi_\__MODE__\()goto_u              // GOTO_VUMODE: return to the guest's user mode
  .else
        TSBI_RELOCATE_EPC \__MODE__                  // move between code region and its alias if needed

        li      T2, TSBI_GOTO_MMODE                  // can't handle GOTO_MMODE from S-mode
        beq     a0, T2, tsbi_\__MODE__\()forward_goto_m // -> forward to M-mode; caller resumes in M

        li      T2, TSBI_GOTO_SMODE                  // GOTO_SMODE: return to S-mode
        beq     a0, T2, tsbi_\__MODE__\()goto_s

        li      T2, TSBI_GOTO_UMODE                  // GOTO_UMODE: return to U-mode
        beq     a0, T2, tsbi_\__MODE__\()goto_u

    #ifdef H_SUPPORTED
        li      T2, TSBI_GOTO_VSMODE                 // GOTO_VSMODE: return to VS-mode
        beq     a0, T2, tsbi_\__MODE__\()goto_vs
        li      T2, TSBI_GOTO_VUMODE                 // GOTO_VUMODE: return to VU-mode
        beq     a0, T2, tsbi_\__MODE__\()goto_vu
    #endif

        li      a0, TSBI_RESERVED_RET                // shouldn't reach here, return -1
        j       resto_\__MODE__\()rtn
  .endif

tsbi_\__MODE__\()goto_s:                          // Return to HS/S-mode (VS-mode for the VS handler) via sret
        LI(     T3, SSTATUS_SPP)                   // T3 = SPP bit mask (bit 8)
        csrs    CSR_XSTATUS, T3                     // set sstatus.SPP = 1 (sret -> S-mode)
#ifdef H_SUPPORTED
        LI(     T3, HSTATUS_SPV)                    // leave virtual mode
        csrc    CSR_HSTATUS, T3
#endif
        j       resto_\__MODE__\()goto              // sret returns to HS-mode at sepc

tsbi_\__MODE__\()goto_u:                          // Return to U-mode (VU-mode for the VS handler) via sret
        LI(     T3, SSTATUS_SPP)                   // T3 = SPP bit mask
        csrc    CSR_XSTATUS, T3                     // clear sstatus.SPP = 0 (sret -> U-mode)
#ifdef H_SUPPORTED
        LI(     T3, HSTATUS_SPV)                    // leave virtual mode
        csrc    CSR_HSTATUS, T3
#endif
        j       resto_\__MODE__\()goto              // sret returns to U-mode at sepc

  .ifc \__MODE__ , S
  #ifdef H_SUPPORTED
tsbi_\__MODE__\()goto_vs:                         // Return to VS-mode via sret
        LI(     T3, SSTATUS_SPP)                   // T3 = SPP bit mask
        csrs    CSR_XSTATUS, T3                     // set sstatus.SPP = 1 (virtual supervisor)
        LI(     T3, HSTATUS_SPV)                    // enter virtual mode
        csrs    CSR_HSTATUS, T3
        j       resto_\__MODE__\()goto              // sret returns to VS-mode at sepc

tsbi_\__MODE__\()goto_vu:                         // Return to VU-mode via sret
        LI(     T3, SSTATUS_SPP)                   // T3 = SPP bit mask
        csrc    CSR_XSTATUS, T3                     // clear sstatus.SPP = 0 (virtual user)
        LI(     T3, HSTATUS_SPV)                    // enter virtual mode
        csrs    CSR_HSTATUS, T3
        j       resto_\__MODE__\()goto              // sret returns to VU-mode at sepc
  #endif
  .endif

        //--- Forwarding to the next more privileged handler (M-mode, or HS-mode for VS) ---
        // Restore all handler regs and ecall. That handler processes the request.
        // The caller's a0 (SBI opcode) and a1 (SBI argument) are still live in
        // their registers — the handler never modified them — so they pass
        // without any reload.
tsbi_\__MODE__\()forward:
        csrr    T3, CSR_XEPC                        // T3 = sepc (caller's ecall address)
        addi    T3, T3, 4                            // skip past the caller's ecall
        csrw    CSR_XEPC, T3                         // sepc += 4 so the sret below resumes after it
        LREG    T1, trap_sv_off+1*REGWIDTH(sp)    // restore T1 (x6)
        LREG    T2, trap_sv_off+2*REGWIDTH(sp)    // restore T2 (x7)
        LREG    T3, trap_sv_off+3*REGWIDTH(sp)    // restore T3 (x8)
        LREG    T4, trap_sv_off+4*REGWIDTH(sp)    // restore T4 (x9)
        LREG    T5, trap_sv_off+5*REGWIDTH(sp)    // restore T5 (x14)
        LREG    T6, trap_sv_off+6*REGWIDTH(sp)    // restore T6 (x15)
        LREG    sp, trap_sv_off+7*REGWIDTH(sp)    // restore original sp (undo the xSCRATCH swap)
        ecall                                      // trap to M-mode (HS-mode from VS) with a0/a1 intact
        // For CSR_ACCESS: the handler executes the CSR op and returns back here with the
        //   result in a0; sret returns to the caller (sepc was bumped past its ecall already).
        sret                                       // sret back to the caller

  .ifc \__MODE__ , S
  #ifdef RVMODEL_VA_OFFSET
        //--- S-mode forwarding of a satp access to M-mode ---
        // As above, but M-mode moves this handler to the image's new addresses, so the U-mode
        // caller's return address needs the same change. A read returns its value in a0.
tsbi_\__MODE__\()forward_satp:
        csrr    T3, CSR_XEPC
        addi    T3, T3, 4
        csrw    CSR_XEPC, T3
        LREG    T1, trap_sv_off+1*REGWIDTH(sp)
        LREG    T2, trap_sv_off+2*REGWIDTH(sp)
        LREG    T3, trap_sv_off+3*REGWIDTH(sp)
        LREG    T4, trap_sv_off+4*REGWIDTH(sp)
        LREG    T5, trap_sv_off+5*REGWIDTH(sp)
        LREG    T6, trap_sv_off+6*REGWIDTH(sp)
        LREG    sp, trap_sv_off+7*REGWIDTH(sp)
        ecall
        csrrw   sp, CSR_XSCRATCH, sp                // the save area is free again: keep T1 in it
        SREG    T1, trap_sv_off+1*REGWIDTH(sp)
        RVTEST_ATP_VIEW a1, T1, CSR_SATP
        csrr    T1, CSR_XEPC
        RVTEST_SET_VIEW T1, a1
        csrw    CSR_XEPC, T1
        LREG    T1, trap_sv_off+1*REGWIDTH(sp)
        csrrw   sp, CSR_XSCRATCH, sp
        sret
  #endif

        //--- S-mode forwarding of GOTO_MMODE to M-mode ---
        // Same forwarding as above, but the caller must RESUME IN M-MODE, so the plain sret path
        // cannot be used: the M-mode handler sets MPP=M and mrets back to the instruction after
        // our ecall (mepc = this stub, not the caller), leaving us in M-mode here.  sepc still
        // holds the caller's ecall+4 (bumped in tsbi goto_mode before forwarding), so jump there
        // directly, staying in M-mode.  a0 is documented as clobbered by RVTEST_TSBI_GOTO_*.
tsbi_\__MODE__\()forward_goto_m:
        LREG    T1, trap_sv_off+1*REGWIDTH(sp)    // restore T1 (x6)
        LREG    T2, trap_sv_off+2*REGWIDTH(sp)    // restore T2 (x7)
        LREG    T3, trap_sv_off+3*REGWIDTH(sp)    // restore T3 (x8)
        LREG    T4, trap_sv_off+4*REGWIDTH(sp)    // restore T4 (x9)
        LREG    T5, trap_sv_off+5*REGWIDTH(sp)    // restore T5 (x14)
        LREG    T6, trap_sv_off+6*REGWIDTH(sp)    // restore T6 (x15)
        LREG    sp, trap_sv_off+7*REGWIDTH(sp)    // restore original sp (undo the xSCRATCH swap)
        ecall                                      // trap to M-mode; M sets MPP=M and mrets back HERE in M-mode
        csrr    a0, CSR_XEPC                       // caller's ecall+4 (bumped before forwarding)
        jr      a0                                 // continue at the caller, in M-mode, at the lpad 0
                                                   // that RVTEST_TSBI_GOTO_MMODE places after its ecall

        //--- S-mode CSR_ACCESS ---
tsbi_\__MODE__\()csr_access:
        // a0 still holds the caller's CSR instruction encoding
  #ifdef RVMODEL_VA_OFFSET
        srli    T2, a0, 20
        li      T4, CSR_SATP
        beq     T2, T4, tsbi_\__MODE__\()forward_satp
  #endif
        // Check if CSR address indicates M-mode CSR: addr bits [11:10] in encoding bits [31:30]
        srli    T2, a0, 28                          // T2 = encoding[31:28] (top 4 bits)
        andi    T2, T2, 0x3                         // T2 = CSR_addr[11:10] (2 MSBs of CSR address)
        li      T4, 3                               // T4 = 3 (M-mode CSR indicator: addr[11:10]==11)
        bne     T2, T4, 11f                         // S/U CSR -> handle locally below
        j       tsbi_\__MODE__\()forward            // M-mode CSR -> forward to the M-mode handler
11:
        // S-mode or U-mode CSR, or sfence.vma: find and execute the approved instruction locally.
        j       tsbi_\__MODE__\()instr_dispatch
  .else
        //--- VS-mode forwarding of a call that leaves the guest ---
        // The HS handler recognizes an ecall from tsbi_Vforward_goto_ecall and resumes
        // the VU caller (at vsepc, not yet bumped) instead of returning here.
tsbi_\__MODE__\()forward_goto:
        LREG    T1, trap_sv_off+1*REGWIDTH(sp)    // restore T1 (x6)
        LREG    T2, trap_sv_off+2*REGWIDTH(sp)    // restore T2 (x7)
        LREG    T3, trap_sv_off+3*REGWIDTH(sp)    // restore T3 (x8)
        LREG    T4, trap_sv_off+4*REGWIDTH(sp)    // restore T4 (x9)
        LREG    T5, trap_sv_off+5*REGWIDTH(sp)    // restore T5 (x14)
        LREG    T6, trap_sv_off+6*REGWIDTH(sp)    // restore T6 (x15)
        LREG    sp, trap_sv_off+7*REGWIDTH(sp)    // restore original sp (undo the xSCRATCH swap)
tsbi_\__MODE__\()forward_goto_ecall:
        ecall                                      // HS-mode never returns here
  .endif

.endif  // --------- END S-MODE AND VS-MODE T-SBI DISPATCH ---------

//==============================================================================
// M-MODE FORWARDED ECALL HANDLING (TODO)
//
// When M-mode receives an ecall from S-mode (cause 9) with a0!=0,
// it could be the S-mode handler forwarding a T-SBI request.
// The M-mode dispatch code above (tsbi_Mdispatch) handles the a0 value
// regardless of which mode the ecall came from. However, for forwarded
// GOTO operations, mepc points to the S-mode handler's ecall instruction,
// not the original U-mode caller's ecall. This needs special handling:
//
// For forwarded GOTOs: M-mode should set mepc = sepc (the original
// caller's return address, already bumped by the S-mode handler)
// so that mret goes directly to the original caller.
//
// This is currently a TODO — it works correctly when medeleg[8]=0
// (U-mode ecalls go directly to M-mode, so there's no forwarding).
// It will be completed when medeleg is updated to delegate U-mode ecalls.
//==============================================================================

.ifc \__MODE__ , M
tsbi_\__MODE__\()handle_forwarded:
        nop                                        // placeholder for future forwarded ecall handling
.endif

//==============================================================================
// TSBI Instruction Dispatch
//
// The T-SBI dispatch mechanism uses a table of known instructions to avoid self-modifying code.
// It searches the table and jumps to a matching instruction, which is followed by a ret to return to the caller.
// It expects the intended instruction in a0. The instruction can use a1 and a2,
// and return a result in a0. The VS handler forwards every such call to HS-mode.
//
// CSR instructions are found by a binary search over tsbi_csr_table, whose 32-byte groups (one per
// CSR) are sorted by CSR address; the few other instructions are in tsbi_instr_table, searched in order.
//
// REGISTER STATE: uses T1..T5, which common_Xentry saved and resto_Xrtn restores. Nothing after
// this point needs xcause (T5).
//==============================================================================

.ifnc \__MODE__ , V
tsbi_\__MODE__\()instr_dispatch:
        andi    T3, a0, INSN_FIELD_OPCODE            // T3 = opcode
        li      T4, MATCH_CSRRW & INSN_FIELD_OPCODE  // T4 = SYSTEM opcode
        bne     T3, T4, tsbi_\__MODE__\()instr_other // load/store -> tsbi_instr_table
        srli    T3, a0, 12
        andi    T3, T3, INSN_FIELD_FUNCT3 >> 12   // T3 = funct3
        beqz    T3, tsbi_\__MODE__\()instr_other  // sfence.vma -> tsbi_instr_table
        srli    T4, a0, 20                        // T4 = key = CSR address
        li      T3, CSR_MSTATUS                   // mstatus is the most-used T-SBI CSR: go straight to its group
        bne     T4, T3, 6f
        la      T3, tsbi_csr_mstatus
        j       3f
6:
        // Binary search for the CSR's group in [T1, T2); the table is never empty
        la      T1, tsbi_csr_table                // T1 = lo: first group still in range
                                                  // (plain la: handler code is norvc and norelax, so LA's nop padding only costs time)
        la      T2, tsbi_csr_table_end            // T2 = hi: one past the last group in range
1:
        sub     T3, T2, T1                        // T3 = range size in bytes (32 per group)
        srli    T3, T3, 6
        slli    T3, T3, 5                         // T3 = half the groups in the range, in bytes
        add     T3, T1, T3                        // T3 = middle group
        #if (UDB_MXLEN==32)
          lw      T5, 0(T3)                       // T5 = first instruction of the middle group
        #else
          lwu     T5, 0(T3)                       // T5 = first instruction of the middle group
        #endif
        srli    T5, T5, 20                        // T5 = its CSR address
        beq     T5, T4, 3f                        // this CSR: find the instruction in its group
        bltu    T5, T4, 2f                        // middle CSR below the key: search the upper half
        mv      T2, T3                            // key below the middle CSR: hi = middle
        bltu    T1, T2, 1b
        j       tsbi_\__MODE__\()instr_not_found  // range empty: CSR is not in the table
2:
        addi    T1, T3, 32                        // lo = group after the middle
        bltu    T1, T2, 1b
        j       tsbi_\__MODE__\()instr_not_found  // range empty: CSR is not in the table
3:
        mv      T2, T3                            // T2 = first entry of the matching group
        addi    T1, T3, 32                        // T1 = end of the group
4:
        #if (UDB_MXLEN==32)
          lw      T3, 0(T2)                       // T3 = table instruction
        #else
          lwu     T3, 0(T2)                       // T3 = table instruction
        #endif
        beq     T3, a0, tsbi_\__MODE__\()instr_found
        addi    T2, T2, 8                         // skip instruction and ret
        bltu    T2, T1, 4b
        j       tsbi_\__MODE__\()instr_not_found  // CSR is in the table, but not this access

        // Other instructions: search tsbi_instr_table in order
tsbi_\__MODE__\()instr_other:
        la      T2, tsbi_instr_table              // T2 = instruction table base
5:
        #if (UDB_MXLEN==32)
          lw      T3, 0(T2)                       // T3 = table instruction
        #else
          lwu     T3, 0(T2)                       // T3 = table instruction
        #endif
        beq     T3, a0, tsbi_\__MODE__\()instr_found
        beqz    T3, tsbi_\__MODE__\()instr_not_found
        addi    T2, T2, 8                          // skip instruction and ret
        j       5b
tsbi_\__MODE__\()instr_found:
        SREG    ra, trap_sv_off+0*REGWIDTH(sp)  // save caller's ra
        jalr    ra, T2, 0                        // execute table instruction and return
        LREG    ra, trap_sv_off+0*REGWIDTH(sp)  // restore caller's ra
        csrr    T3, CSR_XEPC                     // T3 = xepc
        addi    T3, T3, 4                        // skip past ecall
        csrw    CSR_XEPC, T3                     // xepc += 4
  #if defined(RVMODEL_VA_OFFSET) && defined(S_SUPPORTED)
    .ifc \__MODE__ , M
        lwu     T3, 0(T2)                        // the instruction: a0 may hold its result
        srli    T3, T3, 20
        li      T4, CSR_SATP
        beq     T3, T4, tsbi_\__MODE__\()satp_written
    .endif
  #endif
        j       resto_\__MODE__\()rtn           // restore handler regs and xret
.endif

#if defined(RVMODEL_VA_OFFSET) && defined(S_SUPPORTED)
.ifc \__MODE__ , M
        // The caller accessed satp. Unless the test replaced root entry 0, set it for the new mode:
        // it maps the image in Sv48, in Sv57 and, when the image is in the first GiB, in Sv39.
        // Otherwise Sv39 maps VA 0 to PA 0, as without an offset.
        // Then move the S-mode trap state to the image's new addresses.
  .set sv48_leaf, (RVMODEL_VA_OFFSET >> 2) | 0xCF
  .set sv57_leaf, ((RVMODEL_VA_OFFSET - RVTEST_SV57_VIEW) >> 2) | 0xCF
tsbi_\__MODE__\()satp_written:
        csrr    T4, CSR_SATP
        srli    T4, T4, 60
        beqz    T4, 3f
        LI_FIXED_LEN(T1, sv48_leaf)
        li      T3, SATP_MODE_SV48
        beq     T4, T3, 1f
        RVTEST_VA(T2, rvtest_code_begin)
        srli    T2, T2, 30
        li      T3, SATP_MODE_SV57
        beq     T4, T3, 0f
        beqz    T2, 1f
        li      T1, 0xCF
        j       1f
0:      LI_FIXED_LEN(T1, sv57_leaf)
1:
        LA(     T4, rvtest_Sroot_pg_tbl)
        ld      T3, 0(T4)
        li      T2, 0xCF
        beq     T3, T2, 2f
        LI_FIXED_LEN(T2, sv48_leaf)
        beq     T3, T2, 2f
        LI_FIXED_LEN(T2, sv57_leaf)
        bne     T3, T2, 3f
2:      sd      T1, 0(T4)
        sfence.vma                                   // the next fetch in S- or U-mode uses this entry
3:
        RVTEST_ATP_VIEW T4, T3, CSR_SATP
        RVTEST_MOVE_TRAP_STATE S, CSR_STVEC, CSR_SSCRATCH
        j       resto_\__MODE__\()goto
.endif
#endif

.ifc \__MODE__ , S
tsbi_\__MODE__\()instr_not_found:
        // The epilogs read M-mode CSRs: switch to M-mode first. a1 keeps the encoding.
        mv      a1, a0
        RVTEST_TSBI_GOTO_MMODE
        mv      a0, a1
        j       tsbi_instr_not_found
.endif

.ifc \__MODE__ , M

tsbi_Minstr_not_found:
tsbi_instr_not_found:
        // Requested instruction is not in the table: print the offending encoding and
        // terminate the simulation. Registers may be clobbered freely: this never returns.
        mv      T4, a0                             // save unmatched encoding (io_write_str clobbers T1-T3)
        LA(a0, tsbi_instr_not_found_str)
        call    rvmodel_io_write_str
        mv      a0, T4                             // restore TSBI call code to a0
        li      a1, 32                             // print encoding as 32-bit hex
        jal     failedtest_hex_to_str
        LA(a0, ascii_buffer)
        call    rvmodel_io_write_str
        LA(a0, newlinestr)
        call    rvmodel_io_write_str
        LA(a0, failstr)                         // RVCP-SUMMARY: TEST FAILED line so the harness classifies this run
        call    rvmodel_io_write_str
        LA(     T1, rvtest_fail_epilogs_mmode)
        jr      T1

// Emit the 32-byte group for one CSR: csrr a0 / csrw a1 / csrs a1 / csrc a1, each followed by ret.
// The groups must be in ascending CSR-address order for the binary search, so each use checks that
// its address is above the previous one.
.set tsbi_csr_prev, -1
.macro TSBI_CSR_INSTR_TABLE csr_addr
  .if (\csr_addr) <= tsbi_csr_prev
        .error "T-SBI CSR table must be in ascending address order: TSBI_CSR_INSTR_TABLE\csr_addr is not above the CSR listed before it (list each CSR once, in address order)"
  .endif
  .set tsbi_csr_prev, (\csr_addr)
        .word (\csr_addr << 20) | (0x02573) // csrr a0, csr_addr
        ret
        .word (\csr_addr << 20) | (0x59073) // csrw csr_addr, a1
        ret
        .word (\csr_addr << 20) | (0x5a073) // csrs csr_addr, a1
        ret
        .word (\csr_addr << 20) | (0x5b073) // csrc csr_addr, a1
        ret
.endm

// T-SBI Instruction Table
// This table contains all instructions that the T-SBI knows how to run.
// M-mode and S-mode dispatchers search the table, run a matching instruction, and return.
// Only CSRs that lower-privilege code might be interested in accessing are needed here.
// Each instruction must be followed by a ret to return to the dispatcher.
//
// To add a CSR, insert one TSBI_CSR_INSTR_TABLE line at its place in ascending address order
// (inside #if/#ifdef if it is optional). The assembler stops with an error if a CSR is out of
// order or listed twice. Only TSBI_CSR_INSTR_TABLE lines belong between tsbi_csr_table and
// tsbi_csr_table_end; other instructions go in tsbi_instr_table below.
tsbi_csr_table:
        // S-mode CSRs. S-mode dispatch executes these locally for U-mode calls.
#ifdef S_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0x100) // sstatus
        TSBI_CSR_INSTR_TABLE(0x104) // sie
        //TSBI_CSR_INSTR_TABLE(0x105) // stvec
        TSBI_CSR_INSTR_TABLE(0x106) // scounteren
        TSBI_CSR_INSTR_TABLE(0x10A) // senvcfg
        TSBI_CSR_INSTR_TABLE(0x143) // stval: Sstvala presets it before each trap in U-mode
        TSBI_CSR_INSTR_TABLE(0x144) // sip
        #ifdef SSTC_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0x14D) // stimecmp
        #endif
        #ifdef SSAIA_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0x150) // siselect: IMSIC S-file eip0 via csrind
        TSBI_CSR_INSTR_TABLE(0x151) // sireg
        TSBI_CSR_INSTR_TABLE(0x15C) // stopei
        #endif
        #if (UDB_MXLEN==32) && defined(SSTC_SUPPORTED)
        TSBI_CSR_INSTR_TABLE(0x15D) // stimecmph
        #endif
        TSBI_CSR_INSTR_TABLE(0x180) // satp
#ifdef H_SUPPORTED
        // VS-mode CSRs
        TSBI_CSR_INSTR_TABLE(0x200) // vsstatus
        TSBI_CSR_INSTR_TABLE(0x204) // vsie
        TSBI_CSR_INSTR_TABLE(0x205) // vstvec
        TSBI_CSR_INSTR_TABLE(0x240) // vsscratch
        TSBI_CSR_INSTR_TABLE(0x241) // vsepc
        TSBI_CSR_INSTR_TABLE(0x242) // vscause
        TSBI_CSR_INSTR_TABLE(0x243) // vstval
        TSBI_CSR_INSTR_TABLE(0x244) // vsip
        #ifdef SSTC_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0x24D) // vstimecmp
        #endif
        #ifdef SSAIA_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0x250) // vsiselect: IMSIC VS-file eip0 via csrind
        TSBI_CSR_INSTR_TABLE(0x251) // vsireg
        TSBI_CSR_INSTR_TABLE(0x25C) // vstopei
        #endif
        #if (UDB_MXLEN==32) && defined(SSTC_SUPPORTED)
        TSBI_CSR_INSTR_TABLE(0x25D) // vstimecmph
        #endif
        TSBI_CSR_INSTR_TABLE(0x280) // vsatp
#endif // H_SUPPORTED
#endif // S_SUPPORTED
        // M-mode CSRs
tsbi_csr_mstatus:                                 // dispatcher fast path
        TSBI_CSR_INSTR_TABLE(0x300) // mstatus
        //TSBI_CSR_INSTR_TABLE(0x302) // medeleg - shouldn't be changed below M-mode.
        //TSBI_CSR_INSTR_TABLE(0x303) // mideleg - shouldn't be changed below M-mode.
        TSBI_CSR_INSTR_TABLE(0x304) // mie
        //TSBI_CSR_INSTR_TABLE(0x305) // mtvec
        TSBI_CSR_INSTR_TABLE(0x306) // mcounteren
        TSBI_CSR_INSTR_TABLE(0x30A) // menvcfg
        TSBI_CSR_INSTR_TABLE(0x30C) // mstateen0
        TSBI_CSR_INSTR_TABLE(0x30D) // mstateen1
        TSBI_CSR_INSTR_TABLE(0x30E) // mstateen2
        TSBI_CSR_INSTR_TABLE(0x30F) // mstateen3
        #if (UDB_MXLEN==32)
        TSBI_CSR_INSTR_TABLE(0x31A) // menvcfgh
        TSBI_CSR_INSTR_TABLE(0x31C) // mstateen0h
        TSBI_CSR_INSTR_TABLE(0x31D) // mstateen1h
        TSBI_CSR_INSTR_TABLE(0x31E) // mstateen2h
        TSBI_CSR_INSTR_TABLE(0x31F) // mstateen3h
        #endif
        TSBI_CSR_INSTR_TABLE(0x320) // mcountinhibit
        #ifdef SSCOFPMF_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0x323) // mhpmevent3
        TSBI_CSR_INSTR_TABLE(0x324) // mhpmevent4
        TSBI_CSR_INSTR_TABLE(0x325) // mhpmevent5
        TSBI_CSR_INSTR_TABLE(0x326) // mhpmevent6
        TSBI_CSR_INSTR_TABLE(0x327) // mhpmevent7
        TSBI_CSR_INSTR_TABLE(0x328) // mhpmevent8
        TSBI_CSR_INSTR_TABLE(0x329) // mhpmevent9
        TSBI_CSR_INSTR_TABLE(0x32A) // mhpmevent10
        TSBI_CSR_INSTR_TABLE(0x32B) // mhpmevent11
        TSBI_CSR_INSTR_TABLE(0x32C) // mhpmevent12
        TSBI_CSR_INSTR_TABLE(0x32D) // mhpmevent13
        TSBI_CSR_INSTR_TABLE(0x32E) // mhpmevent14
        TSBI_CSR_INSTR_TABLE(0x32F) // mhpmevent15
        TSBI_CSR_INSTR_TABLE(0x330) // mhpmevent16
        TSBI_CSR_INSTR_TABLE(0x331) // mhpmevent17
        TSBI_CSR_INSTR_TABLE(0x332) // mhpmevent18
        TSBI_CSR_INSTR_TABLE(0x333) // mhpmevent19
        TSBI_CSR_INSTR_TABLE(0x334) // mhpmevent20
        TSBI_CSR_INSTR_TABLE(0x335) // mhpmevent21
        TSBI_CSR_INSTR_TABLE(0x336) // mhpmevent22
        TSBI_CSR_INSTR_TABLE(0x337) // mhpmevent23
        TSBI_CSR_INSTR_TABLE(0x338) // mhpmevent24
        TSBI_CSR_INSTR_TABLE(0x339) // mhpmevent25
        TSBI_CSR_INSTR_TABLE(0x33A) // mhpmevent26
        TSBI_CSR_INSTR_TABLE(0x33B) // mhpmevent27
        TSBI_CSR_INSTR_TABLE(0x33C) // mhpmevent28
        TSBI_CSR_INSTR_TABLE(0x33D) // mhpmevent29
        TSBI_CSR_INSTR_TABLE(0x33E) // mhpmevent30
        TSBI_CSR_INSTR_TABLE(0x33F) // mhpmevent31
        #endif  // SSCOFPMF_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0x344) // mip
        TSBI_CSR_INSTR_TABLE(0x350) // miselect
        TSBI_CSR_INSTR_TABLE(0x351) // mireg
        TSBI_CSR_INSTR_TABLE(0x35C) // mtopei
        TSBI_CSR_INSTR_TABLE(0x5A8) // scontext
#ifdef H_SUPPORTED
        // Hypervisor CSRs
        TSBI_CSR_INSTR_TABLE(0x600) // hstatus
        TSBI_CSR_INSTR_TABLE(0x602) // hedeleg
        TSBI_CSR_INSTR_TABLE(0x603) // hideleg
        TSBI_CSR_INSTR_TABLE(0x604) // hie
        TSBI_CSR_INSTR_TABLE(0x605) // htimedelta
        TSBI_CSR_INSTR_TABLE(0x606) // hcounteren
        TSBI_CSR_INSTR_TABLE(0x607) // hgeie
        TSBI_CSR_INSTR_TABLE(0x608) // hvien
        TSBI_CSR_INSTR_TABLE(0x609) // hvictl
        TSBI_CSR_INSTR_TABLE(0x60A) // henvcfg
        TSBI_CSR_INSTR_TABLE(0x60C) // hstateen0
        #if (UDB_MXLEN==32)
        TSBI_CSR_INSTR_TABLE(0x612) // hedelegh
        TSBI_CSR_INSTR_TABLE(0x615) // htimedeltah
        TSBI_CSR_INSTR_TABLE(0x618) // hvienh
        TSBI_CSR_INSTR_TABLE(0x61A) // henvcfgh
        TSBI_CSR_INSTR_TABLE(0x61C) // hstateen0h
        #endif
        TSBI_CSR_INSTR_TABLE(0x643) // htval
        TSBI_CSR_INSTR_TABLE(0x644) // hip
        TSBI_CSR_INSTR_TABLE(0x645) // hvip
        TSBI_CSR_INSTR_TABLE(0x646) // hviprio1
        TSBI_CSR_INSTR_TABLE(0x647) // hviprio2
        TSBI_CSR_INSTR_TABLE(0x64A) // htinst
        #if (UDB_MXLEN==32)
        TSBI_CSR_INSTR_TABLE(0x655) // hviph
        TSBI_CSR_INSTR_TABLE(0x656) // hviprio1h
        TSBI_CSR_INSTR_TABLE(0x657) // hviprio2h
        #endif
        TSBI_CSR_INSTR_TABLE(0x680) // hgatp
#endif // H_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0x6A8) // hcontext
        #if defined(SSCOFPMF_SUPPORTED) && (UDB_MXLEN==32)
        TSBI_CSR_INSTR_TABLE(0x723) // mhpmevent3h
        TSBI_CSR_INSTR_TABLE(0x724) // mhpmevent4h
        TSBI_CSR_INSTR_TABLE(0x725) // mhpmevent5h
        TSBI_CSR_INSTR_TABLE(0x726) // mhpmevent6h
        TSBI_CSR_INSTR_TABLE(0x727) // mhpmevent7h
        TSBI_CSR_INSTR_TABLE(0x728) // mhpmevent8h
        TSBI_CSR_INSTR_TABLE(0x729) // mhpmevent9h
        TSBI_CSR_INSTR_TABLE(0x72A) // mhpmevent10h
        TSBI_CSR_INSTR_TABLE(0x72B) // mhpmevent11h
        TSBI_CSR_INSTR_TABLE(0x72C) // mhpmevent12h
        TSBI_CSR_INSTR_TABLE(0x72D) // mhpmevent13h
        TSBI_CSR_INSTR_TABLE(0x72E) // mhpmevent14h
        TSBI_CSR_INSTR_TABLE(0x72F) // mhpmevent15h
        TSBI_CSR_INSTR_TABLE(0x730) // mhpmevent16h
        TSBI_CSR_INSTR_TABLE(0x731) // mhpmevent17h
        TSBI_CSR_INSTR_TABLE(0x732) // mhpmevent18h
        TSBI_CSR_INSTR_TABLE(0x733) // mhpmevent19h
        TSBI_CSR_INSTR_TABLE(0x734) // mhpmevent20h
        TSBI_CSR_INSTR_TABLE(0x735) // mhpmevent21h
        TSBI_CSR_INSTR_TABLE(0x736) // mhpmevent22h
        TSBI_CSR_INSTR_TABLE(0x737) // mhpmevent23h
        TSBI_CSR_INSTR_TABLE(0x738) // mhpmevent24h
        TSBI_CSR_INSTR_TABLE(0x739) // mhpmevent25h
        TSBI_CSR_INSTR_TABLE(0x73A) // mhpmevent26h
        TSBI_CSR_INSTR_TABLE(0x73B) // mhpmevent27h
        TSBI_CSR_INSTR_TABLE(0x73C) // mhpmevent28h
        TSBI_CSR_INSTR_TABLE(0x73D) // mhpmevent29h
        TSBI_CSR_INSTR_TABLE(0x73E) // mhpmevent30h
        TSBI_CSR_INSTR_TABLE(0x73F) // mhpmevent31h
        #endif
        TSBI_CSR_INSTR_TABLE(0x747) // mseccfg
        // Sdtrig CSRs
        #ifdef SDTRIG_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0x7A0) // tselect
        TSBI_CSR_INSTR_TABLE(0x7A1) // tdata1
        TSBI_CSR_INSTR_TABLE(0x7A2) // tdata2
        TSBI_CSR_INSTR_TABLE(0x7A3) // tdata3
        TSBI_CSR_INSTR_TABLE(0x7A4) // tinfo
        TSBI_CSR_INSTR_TABLE(0x7A5) // tcontrol
        TSBI_CSR_INSTR_TABLE(0x7A8) // mcontext
        TSBI_CSR_INSTR_TABLE(0x7AA) // mscontext
        #endif
        //TSBI_CSR_INSTR_TABLE(0xB00) // mcycle - shouldn't be changed below M-mode
        //TSBI_CSR_INSTR_TABLE(0xB02) // minstret - shouldn't be changed below M-mode
        #ifdef SSCOFPMF_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0xB03) // mhpmcounter3
        TSBI_CSR_INSTR_TABLE(0xB04) // mhpmcounter4
        TSBI_CSR_INSTR_TABLE(0xB05) // mhpmcounter5
        TSBI_CSR_INSTR_TABLE(0xB06) // mhpmcounter6
        TSBI_CSR_INSTR_TABLE(0xB07) // mhpmcounter7
        TSBI_CSR_INSTR_TABLE(0xB08) // mhpmcounter8
        TSBI_CSR_INSTR_TABLE(0xB09) // mhpmcounter9
        TSBI_CSR_INSTR_TABLE(0xB0A) // mhpmcounter10
        TSBI_CSR_INSTR_TABLE(0xB0B) // mhpmcounter11
        TSBI_CSR_INSTR_TABLE(0xB0C) // mhpmcounter12
        TSBI_CSR_INSTR_TABLE(0xB0D) // mhpmcounter13
        TSBI_CSR_INSTR_TABLE(0xB0E) // mhpmcounter14
        TSBI_CSR_INSTR_TABLE(0xB0F) // mhpmcounter15
        TSBI_CSR_INSTR_TABLE(0xB10) // mhpmcounter16
        TSBI_CSR_INSTR_TABLE(0xB11) // mhpmcounter17
        TSBI_CSR_INSTR_TABLE(0xB12) // mhpmcounter18
        TSBI_CSR_INSTR_TABLE(0xB13) // mhpmcounter19
        TSBI_CSR_INSTR_TABLE(0xB14) // mhpmcounter20
        TSBI_CSR_INSTR_TABLE(0xB15) // mhpmcounter21
        TSBI_CSR_INSTR_TABLE(0xB16) // mhpmcounter22
        TSBI_CSR_INSTR_TABLE(0xB17) // mhpmcounter23
        TSBI_CSR_INSTR_TABLE(0xB18) // mhpmcounter24
        TSBI_CSR_INSTR_TABLE(0xB19) // mhpmcounter25
        TSBI_CSR_INSTR_TABLE(0xB1A) // mhpmcounter26
        TSBI_CSR_INSTR_TABLE(0xB1B) // mhpmcounter27
        TSBI_CSR_INSTR_TABLE(0xB1C) // mhpmcounter28
        TSBI_CSR_INSTR_TABLE(0xB1D) // mhpmcounter29
        TSBI_CSR_INSTR_TABLE(0xB1E) // mhpmcounter30
        TSBI_CSR_INSTR_TABLE(0xB1F) // mhpmcounter31
        #if (UDB_MXLEN==32)
        TSBI_CSR_INSTR_TABLE(0xB83) // mhpmcounter3h
        TSBI_CSR_INSTR_TABLE(0xB84) // mhpmcounter4h
        TSBI_CSR_INSTR_TABLE(0xB85) // mhpmcounter5h
        TSBI_CSR_INSTR_TABLE(0xB86) // mhpmcounter6h
        TSBI_CSR_INSTR_TABLE(0xB87) // mhpmcounter7h
        TSBI_CSR_INSTR_TABLE(0xB88) // mhpmcounter8h
        TSBI_CSR_INSTR_TABLE(0xB89) // mhpmcounter9h
        TSBI_CSR_INSTR_TABLE(0xB8A) // mhpmcounter10h
        TSBI_CSR_INSTR_TABLE(0xB8B) // mhpmcounter11h
        TSBI_CSR_INSTR_TABLE(0xB8C) // mhpmcounter12h
        TSBI_CSR_INSTR_TABLE(0xB8D) // mhpmcounter13h
        TSBI_CSR_INSTR_TABLE(0xB8E) // mhpmcounter14h
        TSBI_CSR_INSTR_TABLE(0xB8F) // mhpmcounter15h
        TSBI_CSR_INSTR_TABLE(0xB90) // mhpmcounter16h
        TSBI_CSR_INSTR_TABLE(0xB91) // mhpmcounter17h
        TSBI_CSR_INSTR_TABLE(0xB92) // mhpmcounter18h
        TSBI_CSR_INSTR_TABLE(0xB93) // mhpmcounter19h
        TSBI_CSR_INSTR_TABLE(0xB94) // mhpmcounter20h
        TSBI_CSR_INSTR_TABLE(0xB95) // mhpmcounter21h
        TSBI_CSR_INSTR_TABLE(0xB96) // mhpmcounter22h
        TSBI_CSR_INSTR_TABLE(0xB97) // mhpmcounter23h
        TSBI_CSR_INSTR_TABLE(0xB98) // mhpmcounter24h
        TSBI_CSR_INSTR_TABLE(0xB99) // mhpmcounter25h
        TSBI_CSR_INSTR_TABLE(0xB9A) // mhpmcounter26h
        TSBI_CSR_INSTR_TABLE(0xB9B) // mhpmcounter27h
        TSBI_CSR_INSTR_TABLE(0xB9C) // mhpmcounter28h
        TSBI_CSR_INSTR_TABLE(0xB9D) // mhpmcounter29h
        TSBI_CSR_INSTR_TABLE(0xB9E) // mhpmcounter30h
        TSBI_CSR_INSTR_TABLE(0xB9F) // mhpmcounter31h
        #endif
        TSBI_CSR_INSTR_TABLE(0xDA0) // scountovf
        #endif  // SSCOFPMF_SUPPORTED
#ifdef H_SUPPORTED
        TSBI_CSR_INSTR_TABLE(0xE12) // hgeip
#endif
        TSBI_CSR_INSTR_TABLE(0xF14) // mhartid
tsbi_csr_table_end:

// Instructions other than CSR accesses, searched in order up to the sentinel.
tsbi_instr_table:
        // loads and stores (these must not fault; the recursive trap handler may not save registers correctly)
        lw a0, 0(a1)
        ret
        lw a0, 4(a1)
        ret
        sw a2, 0(a1)
        ret
        sw a2, 4(a1)
        ret
        #if (UDB_MXLEN==64) // additional calls for RV64 only
                ld a0, 0(a1)
                ret
                sd a2, 0(a1)
                ret
        #endif  // RV64
        #ifdef S_SUPPORTED
                sfence.vma                       // TSBI_SFENCE_VMA
                ret
        #endif  // S_SUPPORTED
        .word 0 // sentinel to mark end of table

.endif

//==============================================================================
// NORMAL TRAP HANDLING
//
// Reached when the trap is NOT a T-SBI call (either not an ecall,
// or an ecall with a0==0 that was already handled by the legacy path,
// or a genuine ecall exception that should be recorded in the signature).
//
// This section:
//   1. Calculates the trap signature entry size (4, or 6 words for M and HS with H)
//   2. Pre-increments the trap signature pointer and checks for overrun
//   3. Records: vect+mode word, xcause, xepc/xip, xtval (with H, second trap value and xtinst)
//   4. For exceptions: records xEPC and bumps past the trapping instruction
//   5. For interrupts: dispatches to interrupt clearing routines
//   6. Restores registers and returns via xret
//==============================================================================

\__MODE__\()trapsig_ptr_upd:                      // pre-update trap signature pointer
        LA(     T1, rvtest_trap_count)            // T1 = address of trap_count
        LREG    T2, 0(T1)                         // T2 = current count
        addi    T2, T2, 1                         // count++
        SREG    T2, 0(T1)                         // store back
        li      T2, 4*REGWIDTH                    // T2 = entry size (4 words)

\__MODE__\()trap_sig_sz:                          // check for hypervisor (6-word entry)
// M and HS entries add mtval2/htval and mtinst/htinst when H is supported.
.ifc \__MODE__ , M
#ifdef H_SUPPORTED
        li      T2, 6*REGWIDTH                  // hypervisor build: 6-word entries
#endif
.else
  .ifc \__MODE__ , V
        // VS-mode entries keep 4 words
  .else
#ifdef H_SUPPORTED
        li      T2, 6*REGWIDTH                    // S/HS on a hypervisor build: 6-word entries
#endif
  .endif
.endif

\__MODE__\()trap_sig_sv:                          // compute pointer offset to M-mode's shared trap_sigptr
        .set sv_area_off, (+1*sv_area_sz)          // default: M-mode (1 area offset from sp)
.ifc \__MODE__ , S
        .set sv_area_off, ( 0*sv_area_sz)          // S/HS: 0 areas offset
.else
   .ifc \__MODE__ , V
        .set sv_area_off, (-1*sv_area_sz)          // VS: -1 area offset
   .endif
.endif
        addi    sp, sp, -1*sv_area_sz              // temporarily adjust sp to avoid large offset overflow
        LREG    T1, trapsig_ptr_off+sv_area_off(sp) // T1 = current trap sig write pointer (from M-mode area)
        add     T4, T1, T2                          // T4 = T1 + entry_size (new pointer after this entry)
        SREG    T4, trapsig_ptr_off+sv_area_off(sp) // store updated pointer back (atomic pre-increment)
        LREG    T3, sig_bgn_off+sv_area_off(sp)    // T3 = M-mode signature begin address
        sub     T1, T1, T3                          // T1 = offset from M-mode sig begin to current ptr
        addi    sp, sp, 1*sv_area_sz               // undo sp adjustment
        LREG    T3, sig_bgn_off+          0(sp)    // T3 = this mode's signature begin address
        add     T1, T1, T3                          // T1 = this mode's current trap sig write address

        // Snapshot xEPC/xCAUSE/xTVAL/xSTATUS to the saved_x* slots before the
        // first TRAP_SIGUPD so failedtest_print_csr_context reports THIS trap's
        // CSRs on any word's mismatch.  They must be captured here rather than
        // at reporter entry for two reasons:
        //  1. The exception path rewrites the live xEPC CSR
        //     (adj_\__MODE__\()epc_rtn) after word 2, so the live value can be
        //     stale by reporting time.
        //  2. Only the handler expansion knows its own privilege mode.  The
        //     reporter used to read mcause/mtval/mstatus directly, which is an
        //     illegal instruction when the failing handler runs in S/VS-mode:
        //     the resulting trap re-entered the handler, mismatched again, and
        //     livelocked (watchdog "trapped N times in a row").  The CSR_X*
        //     aliases here resolve to this mode's CSRs.
        // T3 and T4 are dead here (both rewritten in sv_\__MODE__\()vect before
        // use); T5 has held xcause since handler entry.
        csrr    T3, CSR_XEPC
        LA(T4, saved_xepc)
        SREG    T3, 0(T4)
        SREG    T5, 8(T4)
        csrr    T3, CSR_XTVAL
        SREG    T3, 16(T4)
        csrr    T3, CSR_XSTATUS
        SREG    T3, 24(T4)

        // Check before any trap signature stores. The end canary immediately follows
        // trap_sigptr's allocated space, so the updated write pointer may equal
        // sig_end_canary but must never pass it.
        LA(     T3, sig_end_canary)
        add     T4, T1, T2                          // T4 = this mode's updated trap sig write pointer
  .ifc \__MODE__ , M
        bgtu    T4, T3, trap_sig_overflow_mmode     // overrun -> fail before corrupting the signature/tohost
  .else
        bgtu    T4, T3, trap_sig_overflow
  .endif

//---------- Trap Signature Word 0: vect+mode+status ----------
// Packed format:
//   bits  1: 0 = mode (MMODE_SIG=3, SMODE_SIG=1, VMODE_SIG=2)
//   bits  5: 2 = entry size in bytes (bits 1:0 of the size are zero)
//   bits 10: 6 = vector number (compressed from 12*N to 5 bits)
//   bit    11 = xIE[cause] (interrupt enable for this cause)
//   bit    12 = xIP[cause] (interrupt pending for this cause)
//   bits 30:13 = xstatus[17:0] (filtered: XS,FS,VS and WPRI bits 4,2,0 cleared)
//              = GVA/MPV/SPVP in place of xstatus[16:14] on M-mode and HS-mode traps
// A hypervisor build adds two more words to an M-mode or HS-mode exception entry:
// word 4 is the second trap value (mtval2 / htval) and word 5 is xtinst.

sv_\__MODE__\()vect:
        LREG    T3, xtvec_new_off(sp)              // T3 = actual trampoline table address (BASE, no MODE bits)
        sub     T6, T6, T3                          // T6 = vector stub address - trampoline base = spreader offset
        slli    T4, T6, 1                           // T4 = offset * 2 (part of compression: multiply by 3)
        add     T6, T6, T4                          // T6 = offset * 3
        srli    T6, T6, 5                           // T6 = (offset*3) >> 5 (compress to ~5 bits)
        slli    T6, T6, 6                           // T6 = compressed_vector << 6 (position in bits 10:6)
        or      T6, T6, T2                          // merge entry_size into bits 5:2
        addi    T6, T6, \__MODE__\()MODE_SIG       // merge mode into bits 1:0

        bgez    T5, 1f                              // if exception (MSB=0) -> skip IE/IP extraction
        li      T3, 0xf                             // T3 = mask for cause[3:0]
        and     T3, T5, T3                          // T3 = cause number (low 4 bits)
        csrr    T4, CSR_XIE                         // T4 = xIE register
  .ifc \__MODE__ , S
    #ifdef H_SUPPORTED
        csrr    T2, CSR_HIE                         // the VS-level and SGEI enables are in hie,
        or      T4, T4, T2                          //   which never shares a bit with sie
    #endif
  .endif
        srl     T4, T4, T3                          // shift xIE so cause bit is at position 0
        andi    T4, T4, 1                           // T4 = xIE[cause] (0 or 1)
        slli    T4, T4, 11                          // position at bit 11
        or      T6, T6, T4                          // merge xIE bit

        csrr    T4, CSR_XIP                         // T4 = xIP register
  .ifc \__MODE__ , S
    #ifdef H_SUPPORTED
        csrr    T2, CSR_HIP                         // the VS-level and SGEI pending bits are in hip
        or      T4, T4, T2
    #endif
  .endif
        srl     T4, T4, T3                          // shift xIP so cause bit is at position 0
        andi    T4, T4, 1                           // T4 = xIP[cause] (0 or 1)
        slli    T4, T4, 12                          // position at bit 12
        or      T6, T6, T4                          // merge xIP bit

        1:
        csrr    T2, CSR_XSTATUS                 // T2 = xstatus, kept for the GVA/MPV/SPVP overlay below
        LI(     T3, 0x1E615)                    // clear 16:13 (XS,FS) 10:9 (VS) and unused bits 4,2,0
        xori    T3, T3, -1
        and     T3, T2, T3                      // filter xstatus before depositing it
        slli    T3, T3, UDB_MXLEN-18            // deposit xstatus(17:0) into [30:13]
        srli    T3, T3, UDB_MXLEN-18-13
        or      T3, T6, T3                      // merge with other bits

//if  MMode and RV32 move mstatush[ 7: 6] into xstatus bits 15:14
//if  MMode and RV64 move mstatus [39:38] into xstatus bits 15:14
//if HSMode          move hstatus [ 8: 6] into xstatus bits 16:14
.ifc \__MODE__ , M
  #if (UDB_MXLEN==64)
        srli    T4, T2, UDB_MXLEN-32                 // align mstatus[63:32] to mstatush
  #else
        #ifdef SM1P12P0_OR_LATER_SUPPORTED
          csrr    T4, CSR_MSTATUSH
        #else
          li      T4, 0                   // no H: GVA/MPV/xPV always 0
        #endif
  #endif
.else
  .ifc \__MODE__ , V
        li      T4, 0                                // VS-mode cannot read hstatus
  .else
  #ifdef H_SUPPORTED
        csrr    T4, CSR_HSTATUS                      // S/HS handler: hstatus SPVP, SPV, GVA
  #else
        li      T4, 0                                // no H: nothing to overlay
  #endif
  .endif
.endif
        andi    T4, T4, 0x1C0                        // extract bits 8:6 (SPVP, MPV, GVA)
        slli    T4, T4, 13+14-6                      // position at word 0 bits 29:27 (xstatus 16:14)
        or      T3, T3, T4                           // merge into word 0
        TRAP_SIGUPD(T4, T3, 0, sv_\__MODE__\()vect, sv_\__MODE__\()vect_str, \__MODE__\()trap_mismatch) // write word 0 to trap sig

//---------- Trap Signature Word 1: xcause ----------
sv_\__MODE__\()cause:
        mv      T3, T5                               // T3 = xcause (for TRAP_SIGUPD)
        TRAP_SIGUPD(T4, T3, 1, sv_\__MODE__\()cause, sv_\__MODE__\()cause_str, \__MODE__\()trap_mismatch) // write word 1

        bltz    T5, common_\__MODE__\()int_handler   // if MSB=1 -> interrupt -> branch to int handler

//==============================================================================
// EXCEPTION HANDLER
// Records xEPC and xtval, then bumps past the trapping instruction.
//==============================================================================

common_\__MODE__\()excpt_handler:
        csrr    T3, CSR_XEPC                         // T3 = xEPC (faulting instruction address)

sv_\__MODE__\()epc:
#ifdef SDTRIG_IMPRECISE_XEPC
        // Tests that arm mcontrol6 triggers define SDTRIG_IMPRECISE_XEPC: the spec only suggests where those
        // fire, so DUTs take the breakpoint at different instructions and xEPC is not recorded for cause 3
        csrr    T2, CSR_XCAUSE
        LI(     T6, CAUSE_BREAKPOINT)
        beq     T2, T6, skpsv_\__MODE__\()epc
#endif
        TRAP_SIGUPD_ADDR(T4, T3, 2, sv_\__MODE__\()epc, sv_\__MODE__\()epc_str, \__MODE__\()trap_mismatch) // write word 2: xEPC
skpsv_\__MODE__\()epc:
        csrr    T3, CSR_XEPC                          // reload xEPC (TRAP_SIGUPD may clobber T3 on its failure path)

        csrr    T2, CSR_XCAUSE
        LI(     T6, CAUSE_FETCH_PAGE_FAULT)
        beq     T2, T6, 1f
        LI(     T6, CAUSE_FETCH_ACCESS)
        beq     T2, T6, 1f
        LI(     T6, CAUSE_FETCH_GUEST_PAGE_FAULT)
        bne     T2, T6, adj_\__MODE__\()epc_rtn
1:      csrw    CSR_XEPC, ra
        j skp_adj_\__MODE__\()epc

adj_\__MODE__\()epc_rtn:
#if defined(SDTRIG_XEPC_IN_VECTOR) && defined(S_SUPPORTED)
  .ifc \__MODE__ , M
        // An itrigger or etrigger on a trap delegated to S fires after that trap is taken and before
        // the first S handler instruction, so xEPC is inside the S trap vector: return there without
        // advancing. A real ebreak lives in test code.
        csrr    T2, CSR_XCAUSE
        LI(     T6, CAUSE_BREAKPOINT)
        bne     T2, T6, 3f
        csrr    T2, CSR_STVEC
        andi    T2, T2, -4                           // stvec BASE (clear MODE)
        sub     T2, T3, T2                           // xEPC - BASE (T3 = xEPC)
        LI(     T6, 4*UDB_MXLEN)                     // size of the spreader jump table
        bltu    T2, T6, skp_adj_\__MODE__\()epc      // inside the vector -> trigger breakpoint, no advance
3:
  .endif
#endif
#ifdef ZCA_SUPPORTED
        // Advance xEPC past the trapping instruction by its true width.
        // Read the low halfword of the instruction at xEPC (T3), in the
        // addressing/permission context of the code that trapped, then
        // advance 4 (bits[1:0]==0b11) or 2 (compressed).
        // xEPC is >=2-byte aligned, so lhu cannot misalign-fault.
  .ifc \__MODE__ , M
        // M-mode has no translation of its own. Use MPRV so the load is
        // performed with MPP's privilege + translation (resolves a virtual
        // xEPC). SUM lets an effective-S load reach U pages; MXR lets the
        // load read execute-only (R=0,X=1) pages. Relies on mstatus.MPP
        // still holding the trapped privilege (don't write MPP before here).
        csrr    T6, CSR_MSTATUS                      // save full mstatus
        li      T2, (1 << MPRV_LSB) | (1 << SUM_LSB) | (1 << MXR_LSB)
        csrs    CSR_MSTATUS, T2
        lhu     T2, 0(T3)                            // fetch via trapped context
        csrw    CSR_MSTATUS, T6                      // restore mstatus verbatim
  .else
        // Below M: the load already runs in the trapped privilege with the
        // active satp, so no MPRV. Still need SUM (read U pages) and MXR
        // (read execute-only pages).
        csrr    T6, CSR_SSTATUS                      // save full sstatus
        li      T2, (1 << SUM_LSB) | (1 << MXR_LSB)
        csrs    CSR_SSTATUS, T2
#if defined(H_SUPPORTED)
  .ifnc \__MODE__ , V
        csrr    T2, CSR_HSTATUS
        slli    T2, T2, UDB_MXLEN-MPV_LSB-1          // hstatus.SPV into the sign bit
        bgez    T2, 2f                               // SPV=0 -> ordinary S/HS trap -> plain lhu
        .option push                                 // h may not be in the test's march
        .option arch, +h
        hlvx.hu T2, (T3)                             // fetch through the guest's translation
        .option pop
        j       4f
2:
  .endif
#endif
        lhu     T2, 0(T3)
#if defined(H_SUPPORTED)
  .ifnc \__MODE__ , V
4:
  .endif
#endif
        csrw    CSR_SSTATUS, T6                      // restore sstatus verbatim
  .endif
        andi    T2, T2, 3                            // bits[1:0]
        addi    T2, T2, 1                            // ==4 iff bits were 0b11
        srli    T2, T2, 2                            // 1 if 32-bit, 0 if compressed
        addi    T2, T2, 1                            // 2 (32-bit) or 1 (compressed)
        slli    T2, T2, 1                            // advance = 4 or 2
#else
        li      T2, 4                                // IALIGN=32 requires a 4-byte advance
#endif
        add     T3, T3, T2                           // next instruction (raw xEPC + width)
        csrw    CSR_XEPC, T3

skp_adj_\__MODE__\()epc:
// Words 3-5 are also recorded for interrupts, which write zero to xtval
// (norm:mtval_other_traps_zero) and, with H, to the second trap value and
// xtinst (norm:H_trap_xtinst_interrupt).
sv_\__MODE__\()tval_words:
        csrr    T3, CSR_XTVAL                         // T3 = xtval (trap value: faulting addr or instruction)

sv_\__MODE__\()tval:
        TRAP_SIGUPD_ADDR(T4, T3, 3, sv_\__MODE__\()tval, sv_\__MODE__\()tval_str, \__MODE__\()trap_mismatch) // write word 3: xtval

skp_\__MODE__\()tval:

// --- Hypervisor-specific fields: second trap value (word 4) and trap instruction (word 5) ---
// This must match the entry width chosen in \__MODE__\()trap_sig_sz above:
// reserving six words and writing fewer leaves a word of the trap signature
// unwritten, which reads back as the fill pattern and mismatches.
  .ifnc \__MODE__ , V
    #ifdef H_SUPPORTED
      .ifc \__MODE__ , M
        sv_\__MODE__\()Mtval2:
        csrr    T3, CSR_MTVAL2
        LI(     T2, 1)                               // zero is always legal in mtval2
      .else
        sv_\__MODE__\()Htval2:
        csrr    T3, CSR_HTVAL
        #ifdef SHTVALA_SUPPORTED
        LI(     T2, 0xB00000)                        // Shtvala: a guest-page fault (20, 21, 23)
        srl     T2, T2, T5                           // must write the guest physical address
        andi    T2, T2, 1
        xori    T2, T2, 1
        #else
        LI(     T2, 1)                               // zero is always legal in htval
        #endif
      .endif
      .ifc \__MODE__ , M
        TRAP_SIGUPD_ZERO(T4, T3, 4, T2, sv_\__MODE__\()Mtval2, sv_Mtval2_str, \__MODE__\()trap_mismatch) // write word 4: mtval2
        csrr    T3, CSR_MTINST
      .else
        TRAP_SIGUPD_ZERO(T4, T3, 4, T2, sv_\__MODE__\()Htval2, sv_Htval2_str, \__MODE__\()trap_mismatch) // write word 4: htval
        csrr    T3, CSR_HTINST
      .endif
        // Word 5: xtinst. Sail writes the transformed instruction for a load, store, AMO, HLV/HSV or
        // CBO fault on each cause its sail.json enables in extensions.H.transformed_instruction,
        // the pseudoinstruction for a guest-page fault on an implicit VS-stage page-table access,
        // and zero otherwise. A hart may write the same value, or zero unless a pseudoinstruction
        // is required: the reference wrote one (bits 1:0 = 00, nonzero) and the hart's
        // mtval2/htval is nonzero. T2 = 1 where zero is allowed. The ACT configs enable every
        // transformed_instruction option, so harts that write zero or the transformation both pass.
        LREG    T2, 5*REGWIDTH(T1)                   // the reference's xtinst (self-checking build)
        andi    T2, T2, 3
        snez    T2, T2                               // 1: not a pseudoinstruction
      .ifc \__MODE__ , M
        csrr    T4, CSR_MTVAL2
      .else
        csrr    T4, CSR_HTVAL
      .endif
        seqz    T4, T4                               // 1: mtval2/htval is zero
        or      T2, T2, T4
        sv_\__MODE__\()tinst:
      .ifc \__MODE__ , M
        TRAP_SIGUPD_ZERO(T4, T3, 5, T2, sv_\__MODE__\()tinst, sv_Mtinst_str, \__MODE__\()trap_mismatch) // write word 5: mtinst
      .else
        TRAP_SIGUPD_ZERO(T4, T3, 5, T2, sv_\__MODE__\()tinst, sv_Htinst_str, \__MODE__\()trap_mismatch) // write word 5: htinst
      .endif
    #endif
  .endif

1:
        bltz    T5, dispatch_\__MODE__\()int_handler  // interrupt -> clear its source
// --- Dispatch special exception handlers ---
dispatch_\__MODE__\()spcl_excpt_handler:
        li      T2, int_hndlr_tblsz                // T2 = offset to exception dispatch table
        j       spcl_\__MODE__\()handler           // jump to special handler dispatcher

//==============================================================================
// RESTORE AND RETURN
// Restores T1-T6 and sp from the save area, then xret to resume execution.
// a0/a1 are deliberately NOT restored here: the handler never uses them as
// temporaries, and a0 may carry a T-SBI return value that must reach the caller.
//==============================================================================

// T-SBI calls that change the caller's mode or its translation return here.
resto_\__MODE__\()goto:
#ifdef RVMODEL_VA_OFFSET
  .ifnc \__MODE__ , V
        // Move the caller's x2 (signature) and x3 (data) to the view it returns to
        RVTEST_RETURN_VIEW \__MODE__, T2, T3
        RVTEST_SET_VIEW x3, T2
        LREG    T3, trap_sv_off+7*REGWIDTH(sp)
        RVTEST_SET_VIEW T3, T2
        SREG    T3, trap_sv_off+7*REGWIDTH(sp)
  #ifdef H_SUPPORTED
        // On entry to a guest, move the VS-mode trap state to the guest's view too
    .ifc \__MODE__ , M
        csrr    T3, CSR_MSTATUS
        srli    T3, T3, 32
    .else
        csrr    T3, CSR_HSTATUS
    .endif
        andi    T3, T3, (1 << MPV_LSB)
        beqz    T3, 1f
        mv      T4, T2
        RVTEST_MOVE_TRAP_STATE V, CSR_VSTVEC, CSR_VSSCRATCH
1:
  #endif
  .endif
#endif

 resto_\__MODE__\()rtn:
#ifdef RVMODEL_VA_OFFSET
  .ifnc \__MODE__ , V
        RVTEST_XEPC_VIEW \__MODE__
  .endif
#endif
        LREG    T1, trap_sv_off+1*REGWIDTH(sp)    // restore T1 (x6)
        LREG    T2, trap_sv_off+2*REGWIDTH(sp)    // restore T2 (x7)
        LREG    T3, trap_sv_off+3*REGWIDTH(sp)    // restore T3 (x8)
        LREG    T4, trap_sv_off+4*REGWIDTH(sp)    // restore T4 (x9)
        LREG    T5, trap_sv_off+5*REGWIDTH(sp)    // restore T5 (x14)
        LREG    T6, trap_sv_off+6*REGWIDTH(sp)    // restore T6 (x15)
        LREG    sp, trap_sv_off+7*REGWIDTH(sp)    // restore original sp (undo xSCRATCH swap)

  .ifc \__MODE__ , M
        mret                                       // return from M-mode trap (uses mepc, restores MPP)
  .else
        sret                                       // return from S/HS/VS-mode trap (uses sepc, restores SPP)
  .endif

//==============================================================================
// INTERRUPT HANDLER
// Records xIP and, through the exception path's word 3-5 code, xtval (and with
// H, the second trap value and xtinst), then clears the interrupt source.
//==============================================================================

common_\__MODE__\()int_handler:
        li      T3, 1                               // T3 = 1 (for creating single-bit mask)
        andi    T2, T5, INT_CAUSE_MSK                // T2 = cause[4:0] (interrupt cause index)
        sll     T3, T3, T2                           // T3 = 1 << cause (bit mask for this interrupt)
        csrrc   T4, CSR_XIE, T3                      // read xIE, then clear this interrupt's enable bit
  .ifc \__MODE__ , S
    #ifdef H_SUPPORTED
        // HS-mode takes the VS-level interrupts that hideleg does not delegate, and SGEI.
        // Their enables and pending bits are in hie and hip, not sie and sip, and only
        // hip.VSSIP (an alias of hvip.VSSIP) is writable.
        csrrc   T4, CSR_HIE, T3
        csrrc   T6, CSR_HIP, T3
        csrrc   T3, CSR_XIP, T3                      // read xIP, then attempt to clear pending bit
        or      T3, T3, T6                           // record sip | hip
    #else
        csrrc   T3, CSR_XIP, T3                      // read xIP, then attempt to clear pending bit
    #endif
  .else
        // mie and mip hold the VS-level bits. In the VS handler, sie and sip are vsie
        // and vsip, where VS-level interrupts are causes 1, 5 and 9 and vsip.SSIP is an
        // alias of hvip.VSSIP.
        csrrc   T3, CSR_XIP, T3                      // read xIP, then attempt to clear pending bit
  .endif
  .ifc \__MODE__ , M
        // Record only the standard interrupt bits 15:0 of mip; bits 16 and up are for platform use
        slli    T3, T3, __riscv_xlen-16
        srli    T3, T3, __riscv_xlen-16
  .endif

sv_\__MODE__\()ip:
        TRAP_SIGUPD(T4, T3, 2, sv_\__MODE__\()ip, sv_\__MODE__\()ip_str, \__MODE__\()trap_mismatch) // write word 2: xIP

// Release an armed wait loop (wait_loop_arm/wait_loop in the test generator). The loop checks
// rvtest_wait_loop's exit before each WFI or WRS and leaves when it is 0, so clearing it ends
// the wait. If the interrupt was taken inside the loop, between that check and the wait
// instruction, returning there would wait for an interrupt that this handler has just
// cleared, so resume at the loop's exit instead. Leaving early is legal: a wait
// instruction may complete at any time.
        LA(     T6, rvtest_wait_loop)
        LREG    T2, REGWIDTH(T6)                     // T2 = loop exit, 0 if no loop is armed
        beqz    T2, nowait_\__MODE__\()int
        SREG    zero, REGWIDTH(T6)                   // release the loop
        LREG    T6, 0(T6)                            // T6 = first instruction of the loop
        csrr    T3, CSR_XEPC
        bltu    T3, T6, nowait_\__MODE__\()int     // interrupted outside the loop: return normally
        bgeu    T3, T2, nowait_\__MODE__\()int
        csrw    CSR_XEPC, T2                         // interrupted inside the loop: resume at its exit
nowait_\__MODE__\()int:
        j       sv_\__MODE__\()tval_words           // words 3-5: xtval and, with H, second trap value and xtinst

dispatch_\__MODE__\()int_handler:
        LI(     T2, 0)                               // T2 = 0 (offset for interrupt dispatch table)

//==============================================================================
// SPECIAL HANDLER DISPATCHER
// Indexes into the interrupt or exception dispatch table and jumps to the
// appropriate clearing/handling routine.
//==============================================================================

spcl_\__MODE__\()handler:
        auipc   T3, 0                               // T3 = PC of this instruction
#ifdef RVMODEL_VA_OFFSET
        addi    T3, T3, 20*4                         // address of clrint_Xtbl (20 instrs ahead)
#else
        addi    T3, T3, 15*4                         // T3 = PC + 60 = address of clrint_Xtbl (15 instrs ahead)
#endif
        add     T3, T3, T2                           // add int/exception table offset
        slli    T2, T5, 3                            // T2 = cause * 8 (dword-aligned index)
        add     T3, T3, T2                           // T3 = table_base + cause*8
        andi    T3, T3, -8                           // align to dword boundary
        LREG    T2, 0(T3)                            // T2 = dispatch table entry (handler addr or special value)

spcl_\__MODE__\()dispatch_handling:
        beqz    T2, 1f                  // if address is 0, this is an error, exit test
        slli    T3, T2, UDB_MXLEN-1     // look at LSB and dispatch if even
        bge     T3, x0, spcl_\__MODE__\()dispatch
        srli    T2, T2,1                //odd entry>0, remove LSB, normalizing to cause range
        beq     T5, T2, resto_\__MODE__\()rtn // case range matches, not an error, just noop
1:
  .ifc \__MODE__ , M
        j       abort_test_mmode
  .else
        j       abort_test
  .endif

// The entry is in T2 (x7) because a jump through x7 does not set ELP (Zicfilp), so the
// handler routines need no landing pad. The offset above counts the instructions
// from the auipc to the table, so keep this sequence the same length.
spcl_\__MODE__\()dispatch:
#ifdef RVMODEL_VA_OFFSET
        srli    T3, sp, 39                           // the table holds physical addresses: use the view in sp
        slli    T3, T3, 39
        RVTEST_SET_VIEW T2, T3
#endif
        jr      T2                                   // jump to handler routine (clr_Msw_int, etc.)

//==============================================================================
// INTERRUPT DISPATCH TABLES
// Two tables of UDB_MXLEN dword entries each:
//   1. clrint_Xtbl:      interrupt clearing routines (indexed by int cause)
//   2. excpt_Xhndlr_tbl: exception handling routines (indexed by exception cause)
//
// Entry encoding:
//   0:            impossible cause -> abort test
//   odd value:    (cause*2+1) -> default (just return, no special handling)
//   even nonzero: address of handler routine -> jump to it
//==============================================================================

        .p2align 3                                     // dword-align the dispatch table

clrint_\__MODE__\()tbl:
#if defined(H_SUPPORTED)
  .ifc \__MODE__ , V
        // VS-mode sees the VS-level interrupts that hideleg delegates as causes 1, 5 and 9
        .dword  0                                    // cause  0: reserved -> abort
        .dword  \__MODE__\()clr_Vsw_int              // cause  1: VS-mode software interrupt
        .dword  0                                    // cause  2: never delegated to VS-mode
        .dword  0                                    // cause  3: never delegated to VS-mode
        .dword  0                                    // cause  4: reserved -> abort
        .dword  \__MODE__\()clr_Vtmr_int             // cause  5: VS-mode timer interrupt
        .dword  0                                    // cause  6: never delegated to VS-mode
        .dword  0                                    // cause  7: never delegated to VS-mode
        .dword  0                                    // cause  8: reserved -> abort
        .dword  \__MODE__\()clr_Vext_int             // cause  9: VS-mode external interrupt
        .dword  0                                    // cause 10: never delegated to VS-mode
        .dword  0                                    // cause 11: never delegated to VS-mode
  .else
        .dword  0                                    // cause  0: reserved -> abort
        .dword  \__MODE__\()clr_Ssw_int              // cause  1: S-mode software interrupt
        .dword  \__MODE__\()clr_Vsw_int              // cause  2: VS-mode software interrupt
        .dword  \__MODE__\()clr_Msw_int              // cause  3: M-mode software interrupt
        .dword  0                                    // cause  4: reserved -> abort
        .dword  \__MODE__\()clr_Stmr_int             // cause  5: S-mode timer interrupt
        .dword  \__MODE__\()clr_Vtmr_int             // cause  6: VS-mode timer interrupt
        .dword  \__MODE__\()clr_Mtmr_int             // cause  7: M-mode timer interrupt
        .dword  0                                    // cause  8: reserved -> abort
        .dword  \__MODE__\()clr_Sext_int             // cause  9: S-mode external interrupt
        .dword  \__MODE__\()clr_Vext_int             // cause 10: VS-mode external interrupt
        .dword  \__MODE__\()clr_Mext_int             // cause 11: M-mode external interrupt
  .endif
#else
  #if defined(S_SUPPORTED)
        .dword  0                                    // cause  0: reserved
        .dword  \__MODE__\()clr_Ssw_int              // cause  1: S-mode SW int
        .dword  1                                    // cause  2: no VS-mode -> default return
        .dword  \__MODE__\()clr_Msw_int              // cause  3: M-mode SW int
        .dword  0                                    // cause  4: reserved
        .dword  \__MODE__\()clr_Stmr_int             // cause  5: S-mode timer int
        .dword  1                                    // cause  6: no VS-mode -> default return
        .dword  \__MODE__\()clr_Mtmr_int             // cause  7: M-mode timer int
        .dword  0                                    // cause  8: reserved
        .dword  \__MODE__\()clr_Sext_int             // cause  9: S-mode ext int
        .dword  1                                    // cause 10: no VS-mode -> default return
        .dword  \__MODE__\()clr_Mext_int             // cause 11: M-mode ext int
  #else
        .dword  0                                    // cause  0: reserved
        .dword  1                                    // cause  1: no S-mode
        .dword  1                                    // cause  2: no VS-mode
        .dword  \__MODE__\()clr_Msw_int              // cause  3: M-mode SW int
        .dword  0                                    // cause  4: reserved
        .dword  1                                    // cause  5: no S-mode
        .dword  1                                    // cause  6: no VS-mode
        .dword  \__MODE__\()clr_Mtmr_int             // cause  7: M-mode timer int
        .dword  0                                    // cause  8: reserved
        .dword  1                                    // cause  9: no S-mode
        .dword  1                                    // cause 10: no VS-mode
        .dword  \__MODE__\()clr_Mext_int             // cause 11: M-mode ext int
  #endif
#endif

#if defined(H_SUPPORTED)
        .dword  \__MODE__\()clr_Sgei_int             // cause 12: supervisor guest external interrupt
#else
        .dword  1                                    // cause 12: SGEI -> default return
#endif
        .dword  \__MODE__\()clr_Lcof_int             // cause 13: local counter overflow interrupt
 .rept NUM_SPECD_INTCAUSES-0xE
        .dword  1                                    // causes 14..23: reserved -> default return
 .endr
 .rept UDB_MXLEN-NUM_SPECD_INTCAUSES
        .dword  0                       // impossible, quit test by jumping to  epilogs
 .endr

excpt_\__MODE__\()hndlr_tbl:
 .set causeidx, 0
 .rept NUM_SPECD_EXCPTCAUSES
        .dword  causeidx*2+1                         // default: (cause*2+1) -> just return
        .set    causeidx, causeidx+1
 .endr
 .rept UDB_MXLEN-NUM_SPECD_EXCPTCAUSES
        .dword  0                       // impossible, quit test by jumping to epilogs
 .endr

//==============================================================================
// INTERRUPT CLEARING ROUTINES (in .text.rvmodel section)
// Placed in .text.rvmodel so RVMODEL macro size differences between DUT and
// reference don't affect .text.rvtest size.
//==============================================================================

.pushsection .text.rvmodel, "ax"

// These routines are placed after .data, which can be larger than the jal range
// in PMP tests with large granularity. Load the restore routine address instead
// of using direct jumps.

// Each routine below clears its interrupt source through the RVTEST_CLR_*_INT
// flavor for the mode this handler runs in: _M performs the operation directly,
// _S (S/HS handlers) goes through T-SBI. Both flavors live in rvtest_setup.h.
// Without a standard M-mode these handlers are not emitted.
#ifdef STANDARD_SM_SUPPORTED

\__MODE__\()clr_Msw_int:                             // M-mode software interrupt
        CLR_INT_ENTER
  .ifc \__MODE__ , M
        RVTEST_CLR_MSW_INT_M
  .else
        RVTEST_CLR_MSW_INT_S
  .endif
        CLR_INT_RETURN \__MODE__

\__MODE__\()clr_Mtmr_int:                            // M-mode timer interrupt
        CLR_INT_ENTER
  .ifc \__MODE__ , M
        RVTEST_CLR_MTIME_INT_M
  .else
        RVTEST_CLR_MTIME_INT_S
  .endif
        CLR_INT_RETURN \__MODE__

\__MODE__\()clr_Mext_int:                            // M-mode external interrupt
        CLR_INT_ENTER
  .ifc \__MODE__ , M
        RVTEST_CLR_MEXT_INT_M
  .else
        RVTEST_CLR_MEXT_INT_S
  .endif
        CLR_INT_RETURN \__MODE__

#ifdef S_SUPPORTED
\__MODE__\()clr_Ssw_int:                             // S-mode software interrupt
        CLR_INT_ENTER
  .ifc \__MODE__ , M
        RVTEST_CLR_SSW_INT_M
  .else
        RVTEST_CLR_SSW_INT_S
  .endif
        CLR_INT_RETURN \__MODE__
#else
\__MODE__\()clr_Ssw_int:
        RVTEST_DFLT_INT_HNDLR_MODE \__MODE__
#endif

#ifdef S_SUPPORTED
\__MODE__\()clr_Stmr_int:                            // S-mode timer interrupt: STIP comes from stimecmp or
        la      T2, resto_\__MODE__\()rtn            //   an M-mode mip write, which the test clears;
        jr      T2                                   //   the handler has masked STIE

\__MODE__\()clr_Sext_int:                            // S-mode external interrupt
        CLR_INT_ENTER
        // A PLIC may drive the M and S external contexts from one source, so
        // completing the S-context claim while MEIP is pending would also drop
        // MEIP. In that case only mip.SEIP is cleared.
  .ifc \__MODE__ , M
        csrr    T3, CSR_MIP
        srli    T3, T3, 11
        andi    T3, T3, 1                            // T3 = mip.MEIP
        bnez    T3, 1f
        RVTEST_CLR_SEXT_INT_M
        j       2f
1:      li      T3, 0x200
        csrc    CSR_MIP, T3
  .else
        RVTEST_TSBI_CSR_READ(CSR_MIP)                // a0 = mip
        srli    T3, a0, 11
        andi    T3, T3, 1                            // T3 = mip.MEIP
        bnez    T3, 1f
        RVTEST_CLR_SEXT_INT_S
        j       2f
1:      RVTEST_TSBI_CSR_CLEAR(CSR_MIP, 1<<9)
  .endif
2:      CLR_INT_RETURN \__MODE__
#else
\__MODE__\()clr_Stmr_int:
        RVTEST_DFLT_INT_HNDLR_MODE \__MODE__
\__MODE__\()clr_Sext_int:
        RVTEST_DFLT_INT_HNDLR_MODE \__MODE__
#endif

#else

\__MODE__\()clr_Msw_int:
\__MODE__\()clr_Mtmr_int:
\__MODE__\()clr_Mext_int:
\__MODE__\()clr_Ssw_int:
\__MODE__\()clr_Sext_int:
        RVTEST_DFLT_INT_HNDLR_MODE \__MODE__

\__MODE__\()clr_Stmr_int:                            // S-mode timer interrupt: STIP comes from stimecmp or
        la      T2, resto_\__MODE__\()rtn            //   an M-mode mip write, which the test clears;
        jr      T2                                   //   the handler has masked STIE

#endif

#ifdef H_SUPPORTED
// VS-level interrupts are raised through hvip, which M-mode and HS-mode clear
// directly and the VS handler clears through T-SBI. A VS-level timer interrupt
// from vstimecmp stays pending; the handler has already masked it in hie (vsie).
\__MODE__\()clr_Vsw_int:                             // VS-level software interrupt: hvip.VSSIP
        CLR_INT_ENTER
  .ifc \__MODE__ , V
        RVTEST_CLR_VSSW_INT_U
  .else
        RVTEST_CLR_VSSW_INT_M
  .endif
        CLR_INT_RETURN \__MODE__

\__MODE__\()clr_Vtmr_int:                            // VS-level timer interrupt: hvip.VSTIP
        CLR_INT_ENTER
  .ifc \__MODE__ , V
        RVTEST_CLR_VSTIME_INT_U
  .else
        RVTEST_CLR_VSTIME_INT_M
  .endif
        CLR_INT_RETURN \__MODE__

\__MODE__\()clr_Vext_int:                            // VS-level external interrupt: hvip.VSEIP
        CLR_INT_ENTER
  .ifc \__MODE__ , V
        RVTEST_CLR_VSEXT_INT_U
  .else
        RVTEST_CLR_VSEXT_INT_M
  .endif
        CLR_INT_RETURN \__MODE__

// A guest external interrupt is pending while any bit of hgeip & hgeie is set. hgeip is
// read-only, so each pending guest interrupt is cleared through the platform. SGEI is
// never delegated to VS-mode.
#ifdef RVTEST_SGEI_INTR_IMPL
\__MODE__\()clr_Sgei_int:                            // supervisor guest external interrupt
  .ifc \__MODE__ , V
        RVTEST_DFLT_INT_HNDLR_MODE \__MODE__
  .else
        CLR_INT_ENTER
        csrr    T3, CSR_HGEIP                        // T3 = pending guest external interrupts
        li      T4, 0                                // T4 = guest external interrupt number
1:      srli    T3, T3, 1                            // bit 0 is read-only zero
        addi    T4, T4, 1
        beqz    T3, 3f                               // no more pending
        andi    T2, T3, 1
        beqz    T2, 1b
        mv      a0, T4                               // clear guest external interrupt T4
    .ifc \__MODE__ , M
        jal     rvtest_clr_guest_ext_int_m
    .else
        jal     rvtest_clr_guest_ext_int_su
    .endif
        j       1b
3:
        CLR_INT_RETURN \__MODE__
  .endif
#else
\__MODE__\()clr_Sgei_int:                            // no guest interrupt files: hgeip is always 0
        RVTEST_DFLT_INT_HNDLR_MODE \__MODE__
#endif
#endif

\__MODE__\()clr_Lcof_int:                            // local counter overflow interrupt
        LI(     T2, MIP_LCOFIP)
        csrc    CSR_XIP, T2                           // xIP.LCOFIP is writable in mip and sip
        LA(     T2, resto_\__MODE__\()rtn)
        jr      T2

.popsection                                          // end of .text.rvmodel section

// Mismatch failure exit (also used by the fast M handler). It leaves the handler without an
// xRET, so an M-mode handler clears MDT first. x7 = return address; T4 is free.
\__MODE__\()trap_mismatch:
  .ifc \__MODE__ , M
        RVTEST_CLEAR_MDT T4
  .endif
        j       failedtest_trap_x7_x9

.option pop
.endm                                                 // end of RVTEST_TRAP_HANDLER

//==============================================================================
//==============================================================================
//
//  SECTION 13B: RVTEST_FAST_TRAP_HANDLER
//
//  Minimal-overhead illegal-instruction trap handler for test suites that
//  generate very large numbers of illegal-instruction traps (e.g. the
//  Ssstrict CSR and instruction-encoding sweeps, 150k+ traps). The standard
//  RVTEST_TRAP_HANDLER records several words per trap into the dedicated
//  trap-signature region, which those sweeps would overflow. This handler
//  records three words (xcause, xepc, xtval) per illegal-instruction trap in
//  the regular test signature (x2), advances xEPC past the trapping
//  instruction, and returns. In self-check mode, each word is compared before
//  x2 advances.
//
//  Enabled with:    #define RVTEST_USE_FAST_TRAP_HANDLER   (in the test file)
//  Instantiated by: RVTEST_CODE_END, alongside the standard trap handlers
//  Installed by:    RVTEST_TRAP_PROLOG — when RVTEST_USE_FAST_TRAP_HANDLER is
//                   defined, the M-mode prolog installs
//                   trap_handler_fastillegalinstr in mtvec and the S-mode
//                   prolog installs strap_handler_fastillegalinstr in stvec
//                   with the selected xTVEC mode, instead of the standard
//                   trampolines. In vectored mode, synchronous exceptions
//                   still enter at the handler BASE; these tests do not enable
//                   interrupts.
//
//  M-mode handler (mtvec): handles illegal-instruction traps taken in (or not
//  delegated from) M-mode. Any other cause is forwarded to Mtrampoline, the
//  standard framework handler, so T-SBI calls, fetch faults, and the
//  RVTEST_CODE_END ecall all still work.
//
//  S-mode handler (stvec, S_SUPPORTED only): handles illegal-instruction
//  traps delegated to S-mode via medeleg[2] (set by RVTEST_BOOT_TO_SMODE).
//  With H, it also handles the virtual-instruction traps from VS and VU
//  delegated to HS-mode via medeleg[22] (hedeleg = 0). It records an illegal-
//  or virtual-instruction trap from V=1 (hstatus.SPV) with cause 2, and sret
//  returns to the virtual mode. Any other S-mode trap is
//  forwarded to Strampoline.
//
//  Assumptions:
//    - The tests do not enable interrupts when the handler uses vectored mode.
//      Synchronous exceptions enter at the handler BASE in both supported
//      modes. If xTVEC does not accept the handler address, the prolog uses
//      the standard trampoline relocation fallback instead of the fast handler.
//    - The hart has read access to the trapping instruction (PMP/physical
//      memory allows instruction reads at the faulting PC) and address
//      translation is disabled, so the handler can read the instruction word
//      directly from xEPC without manipulating mstatus.MPRV.
//
//  Instruction-width detection reads bits[1:0] of the trapping instruction:
//    bits[1:0] == 0b11 (uncompressed) -> advance xEPC by 4
//    bits[1:0] != 0b11 (compressed)   -> advance xEPC by 2
//  lhu (not lw) is used because xEPC is only guaranteed 2-byte aligned; a
//  4-byte lw at a 2 mod 4 address would misalign on cores without hardware
//  misaligned-load support. bits[1:0] fit in the loaded 16 bits.
//  Without Zca, IALIGN=32 and xEPC[1] is always zero, so the handler always
//  advances by 4; advancing by 2 would return to the same instruction.
//
//  Register usage:
//    a0, a1 (x10, x11) — the ONLY scratch registers (CSR reads, instruction
//              word, advance amount). These are the framework's designated
//              clobber registers: the priv test generator never allocates them
//              to tests, so clobbering them here without save/restore is safe.
//==============================================================================
//==============================================================================

// RVTEST_FAST_TRAP_FAILURE(epc, cause, tval, status, check, description, failure)
// Reports a fast-trap field mismatch. This path is cold, so it can use extra
// registers to snapshot the trapping CSRs for the normal trap diagnostics.
#define RVTEST_FAST_TRAP_FAILURE(_EPC, _CAUSE, _TVAL, _STATUS, _CHECK, _DESCRIPTION, _FAIL) \
        csrr x9, _EPC                                      ;\
        LA(x7, saved_xepc)                                 ;\
        SREG x9, 0(x7)                                     ;\
        csrr x9, _CAUSE                                    ;\
        SREG x9, 8(x7)                                     ;\
        csrr x9, _TVAL                                     ;\
        SREG x9, 16(x7)                                    ;\
        csrr x9, _STATUS                                   ;\
        SREG x9, 24(x7)                                    ;\
        mv x6, a0                                          ;\
        mv x4, a1                                          ;\
        jal x7, _FAIL                                      ;\
        RVTEST_WORD_PTR _CHECK                             ;\
        RVTEST_WORD_PTR _DESCRIPTION                       ;\
        .word _EPC

.macro RVTEST_FAST_TRAP_HANDLER
.option push
.option norvc                                    // all handler code must be uncompressed

// ── Fast M-mode handler (mtvec) ─────────────────────────────────────────────
// Align to the core's WARL mtvec BASE boundary so the prolog's write of the
// handler address into mtvec survives.
.balign 64
#ifdef UDB_MTVEC_BASE_ALIGNMENT_VECTORED
.balign UDB_MTVEC_BASE_ALIGNMENT_VECTORED
#endif
#ifdef UDB_MTVEC_BASE_ALIGNMENT_DIRECT
.balign UDB_MTVEC_BASE_ALIGNMENT_DIRECT
#endif
// ENTRY PROTOCOL: the caller's a0/a1 MUST survive the forward path — the
// standard handler dispatches on the caller's a0 (a0==0 is the GOTO signal;
// T-SBI ops are a0 values). Clobbering a0 before `j Mtrampoline` breaks every
// ecall that arrives through this handler.
trap_handler_fastillegalinstr:
        csrrw a0, CSR_MSCRATCH, a0      // a0 = M save-area ptr; mscratch = caller's a0
        SREG a1, rvmodel_sv_off+2*REGWIDTH(a0)  // stash caller's a1 (rvmodel_sv slot 2 is free)
        csrr a1, mcause                 // read trap cause
        xori a1, a1, 2                  // a1 = 0 iff cause == 2 (illegal instruction)
        bnez a1, fast_Mothertrap        // not illegal — restore regs and use regular handler
        // Only traps taken in the test body may use the fast path. It signature-updates
        // through x2, which RVTEST_INIT_REGS does not load until the end of boot, so a
        // trap taken earlier — e.g. a boot-time CSR write that the reference model does
        // not implement — would write through an uninitialized register. Forward those to
        // the standard handler, which works off mscratch and records nothing in the
        // signature (so the reference model taking such a trap does not diverge from a DUT
        // that does not). Ask whether xEPC is in the test code segment rather than
        // inferring it from x2's contents. This compares unrelocated addresses, which is
        // already the fast path's assumption: RVTEST_SIGUPD_FAST_TRAP writes through x2 raw.
        SREG a2, rvmodel_sv_off+3*REGWIDTH(a0)  // stash caller's a2 (rvmodel_sv slot 3 is free)
        csrr a1, mepc
        LREG a2, code_bgn_off(a0)       // a2 = rvtest_code_begin
        sub  a1, a1, a2                 // a1 = mepc - code_begin (wraps if mepc is below it)
        LREG a2, code_seg_siz(a0)       // a2 = code segment size
        bgeu a1, a2, fast_Mboot_trap    // outside the test code — use the standard handler
#ifdef RVTEST_INVISIBLE_TRAP_HANDLER
        // Let the invisible handler try emulation before recording this trap.
        li   a1, 1
        SREG a1, rvmodel_sv_off(a0)     // Mark a declined M-mode trap for the fast path.
        j    fast_Mboot_trap            // Restore a2, which the range check clobbered.
#else
        // Match the three-instruction invisible-trap path. The code must be the same
        // length so the addresses are the same in the DUT and Sail signature builds.
        nop
        nop
        nop
#endif
        LREG a2, rvmodel_sv_off+3*REGWIDTH(a0)  // restore caller's a2
        LREG a1, rvmodel_sv_off+2*REGWIDTH(a0)  // restore caller's a1
        csrrw a0, CSR_MSCRATCH, a0      // restore mscratch = save ptr; a0 = caller's a0
fast_Millegalinstruction:
        RVTEST_SIGUPD_FAST_TRAP(x2, a1, a0, CSR_MCAUSE, 0, fast_Mcause_mismatch)
        RVTEST_SIGUPD_FAST_TRAP(x2, a1, a0, CSR_MEPC, SIG_STRIDE, fast_Mepc_mismatch)
        RVTEST_SIGUPD_FAST_TRAP(x2, a1, a0, CSR_MTVAL, 2*SIG_STRIDE, fast_Mtval_mismatch)
        addi x2, x2, 3*SIG_STRIDE
#ifdef ZCA_SUPPORTED
        // mepc advance using only a0 — reads bits[1:0] from *mepc using lhu
        // (lhu because mepc is only guaranteed 2-byte aligned).
        csrr a0, mepc
        lhu  a0, 0(a0)                  // load lower 16 bits from *mepc
        andi a0, a0, 3                  // a0 = bits[1:0]
        xori a0, a0, 3                  // a0 = 0 iff bits[1:0]==0b11 (uncompressed)
        beqz a0, fast_Muncompressed
fast_Mcompressed:
        csrr a0, mepc
        addi a0, a0, 2                  // 16-bit instruction: advance mepc by 2
        j    fast_Mdone
#endif
fast_Muncompressed:
        csrr a0, mepc
        addi a0, a0, 4                  // 32-bit instruction: advance mepc by 4
fast_Mdone:
        csrw mepc, a0
        mret

fast_Mboot_trap:
        LREG a2, rvmodel_sv_off+3*REGWIDTH(a0)  // restore caller's a2, then fall through
fast_Mothertrap:
        LREG a1, rvmodel_sv_off+2*REGWIDTH(a0)  // restore caller's a1
        csrrw a0, CSR_MSCRATCH, a0      // restore mscratch = save ptr; a0 = caller's a0
        j    Mtrampoline                // hand off all non-illegal-instruction traps

fast_Mcause_mismatch:
        RVTEST_FAST_TRAP_FAILURE(CSR_MEPC, CSR_MCAUSE, CSR_MTVAL, CSR_MSTATUS, fast_Mcause_mismatch, sv_Mcause_str, Mtrap_mismatch)
fast_Mepc_mismatch:
        RVTEST_FAST_TRAP_FAILURE(CSR_MEPC, CSR_MCAUSE, CSR_MTVAL, CSR_MSTATUS, fast_Mepc_mismatch, sv_Mepc_str, Mtrap_mismatch)
fast_Mtval_mismatch:
        RVTEST_FAST_TRAP_FAILURE(CSR_MEPC, CSR_MCAUSE, CSR_MTVAL, CSR_MSTATUS, fast_Mtval_mismatch, sv_Mtval_str, Mtrap_mismatch)

#ifdef S_SUPPORTED
// ── Fast S-mode handler (stvec) ─────────────────────────────────────────────
// Align to the core's WARL stvec BASE boundary so the prolog's write of the
// handler address into stvec survives.
.balign 64
#ifdef UDB_STVEC_BASE_ALIGNMENT_VECTORED
.balign UDB_STVEC_BASE_ALIGNMENT_VECTORED
#endif
// Same entry protocol as the M handler: preserve the caller's a0/a1 across the
// forward path (the S standard handler dispatches delegated U-ecalls on the
// caller's a0), stashing a0 in sscratch and a1 in the S save-area's free
// rvmodel_sv slot 2 during the cause check.
strap_handler_fastillegalinstr:
        csrrw a0, CSR_SSCRATCH, a0      // a0 = S save-area ptr; sscratch = caller's a0
        SREG a1, rvmodel_sv_off+2*REGWIDTH(a0)  // stash caller's a1
        csrr a1, scause
        xori a1, a1, 2                  // a1 = 0 iff scause == 2 (illegal instruction)
#ifdef H_SUPPORTED
        beqz a1, fast_Shandled_cause
        xori a1, a1, 2 ^ 22             // a1 = 0 iff scause == 22 (virtual instruction, from VS or VU)
#endif
        bnez a1, fast_Sothertrap        // not illegal (or virtual) instruction — restore regs and use the S
                                        // framework handler (NOT fast_Mothertrap: the M trampoline's mscratch
                                        // access is itself illegal from S-mode and creates a trap loop)
fast_Shandled_cause:
        // Same test-body check as the M handler: only traps taken in the test code segment
        // may use the fast path, because it signature-updates through x2, which is not
        // loaded until the end of boot. See the M handler for the full rationale.
        SREG a2, rvmodel_sv_off+3*REGWIDTH(a0)  // stash caller's a2 (rvmodel_sv slot 3 is free)
        csrr a1, sepc
        LREG a2, code_bgn_off(a0)       // a2 = rvtest_code_begin
        sub  a1, a1, a2                 // a1 = sepc - code_begin (wraps if sepc is below it)
        LREG a2, code_seg_siz(a0)       // a2 = code segment size
        bgeu a1, a2, fast_Sboot_trap    // outside the test code — use the S framework handler
        LREG a2, rvmodel_sv_off+3*REGWIDTH(a0)  // restore caller's a2
        LREG a1, rvmodel_sv_off+2*REGWIDTH(a0)  // restore caller's a1
        csrrw a0, CSR_SSCRATCH, a0      // restore sscratch = save ptr; a0 = caller's a0
fast_Sillegalinstruction:
        csrr a0, CSR_SCAUSE
#ifdef H_SUPPORTED
        // From VS or VU, record either cause as illegal instruction: an encoding or CSR the hart
        // does not implement raises illegal instruction, and one it implements but forbids when
        // V=1 raises virtual instruction. The sweeps do not know which the hart implements.
        // From HS or U, record scause as is, so a virtual-instruction trap there fails.
        csrr a1, CSR_HSTATUS
        andi a1, a1, HSTATUS_SPV
        beqz a1, fast_Scause_recorded   // trap from V=0
        li   a0, CAUSE_ILLEGAL_INSTRUCTION
fast_Scause_recorded:
#endif
        RVTEST_SIGUPD_FAST_TRAP_REG(x2, a1, a0, 0, fast_Scause_mismatch)
        RVTEST_SIGUPD_FAST_TRAP(x2, a1, a0, CSR_SEPC, SIG_STRIDE, fast_Sepc_mismatch)
        RVTEST_SIGUPD_FAST_TRAP(x2, a1, a0, CSR_STVAL, 2*SIG_STRIDE, fast_Stval_mismatch)
        addi x2, x2, 3*SIG_STRIDE
#ifdef ZCA_SUPPORTED
        // Width detection: lhu at sepc (2-byte aligned -> no misalign trap).
        csrr a0, sepc
        lhu  a0, 0(a0)                  // load lower 16 bits of faulting instruction
        andi a0, a0, 3
        xori a0, a0, 3                  // a0 = 0 iff bits[1:0]==0b11 (uncompressed)
        beqz a0, fast_Suncompressed
fast_Scompressed:
        csrr a0, sepc
        addi a0, a0, 2                  // 16-bit instruction: advance sepc by 2
        j    fast_Sdone
#endif
fast_Suncompressed:
        csrr a0, sepc
        addi a0, a0, 4                  // 32-bit instruction: advance sepc by 4
fast_Sdone:
        csrw sepc, a0
        sret                            // MUST be sret: this handler runs in S-mode — an mret here
                                        // is itself an illegal instruction and re-enters this
                                        // handler forever

fast_Sboot_trap:
        LREG a2, rvmodel_sv_off+3*REGWIDTH(a0)  // restore caller's a2, then fall through
fast_Sothertrap:
        LREG a1, rvmodel_sv_off+2*REGWIDTH(a0)  // restore caller's a1
        csrrw a0, CSR_SSCRATCH, a0      // restore sscratch = save ptr; a0 = caller's a0
        j    Strampoline                // hand off all non-illegal-instruction traps

fast_Scause_mismatch:
        RVTEST_FAST_TRAP_FAILURE(CSR_SEPC, CSR_SCAUSE, CSR_STVAL, CSR_SSTATUS, fast_Scause_mismatch, sv_Scause_str, failedtest_trap_x7_x9)
fast_Sepc_mismatch:
        RVTEST_FAST_TRAP_FAILURE(CSR_SEPC, CSR_SCAUSE, CSR_STVAL, CSR_SSTATUS, fast_Sepc_mismatch, sv_Sepc_str, failedtest_trap_x7_x9)
fast_Stval_mismatch:
        RVTEST_FAST_TRAP_FAILURE(CSR_SEPC, CSR_SCAUSE, CSR_STVAL, CSR_SSTATUS, fast_Stval_mismatch, sv_Stval_str, failedtest_trap_x7_x9)
#endif // S_SUPPORTED

.option pop
.endm                                            // end of RVTEST_FAST_TRAP_HANDLER

//==============================================================================
//==============================================================================
//
//  SECTION 14: RVTEST_TRAP_EPILOG
//
//  Per-mode cleanup, run after test completion.
//  Restores xEDELEG, xSATP, xSCRATCH, xTVEC, and any relocated trampoline code.
//
//  Parameters: __MODE__ (M, S, or V)
//  Precondition: running in M-mode.
//    The epilogs are only emitted for STANDARD_SM_SUPPORTED; a platform with
//    a custom (non-standard) M-mode compiles them out entirely and is
//    responsible for its own cleanup.
//  Uses: T1..T4, T6 (T5 is preserved:
//    it carries the abort_test 0xBAD0DEAD marker across the epilogs)
//
//==============================================================================
//==============================================================================

.macro RVTEST_TRAP_EPILOG __MODE__
.option push
.option norvc

        XCSR_RENAME_FROM_M \__MODE__              // set CSR aliases for this mode (epilog runs in M-mode)
exit_\__MODE__\()cleanup:                         // entry point (also used by abort path)
        LA(     T1, \__MODE__\()tramptbl_sv)

// --- Restore xEDELEG ---
resto_\__MODE__\()edeleg:
        LREG    T2,   xedeleg_sv_off(T1)          // load saved xedeleg
#if (UDB_MXLEN==32)
        LREG    T4, 4+xedeleg_sv_off(T1)          // RV32: load upper half
#endif
.ifc \__MODE__ , S
  #ifdef H_SUPPORTED
        csrw    CSR_HEDELEG,  T2                  // HS-mode: restore hedeleg
  #endif
.endif
.ifnc \__MODE__ , S
  .ifnc \__MODE__ , V
#ifdef S_SUPPORTED
        csrw    CSR_XEDELEG,  T2
    .ifc \_MODE__ , M   // TODO: Remove this .ifc when sail supports hedelegh (if Smstateen is supported, set mstateen0.P1P13)
      #if (UDB_MXLEN==32)
        csrw    CSR_XEDELEGH, T4
      #endif
    .endif
#endif
  .endif
.endif

// --- Restore xSATP ---
resto_\__MODE__\()satp:
        LREG    T2, xsatp_sv_off(T1)              // load saved xsatp
.ifc \__MODE__ , S
        csrw    CSR_SATP,   T2                     // S: restore satp
  #ifdef H_SUPPORTED
        LREG    T2, sved_shared_off(T1)            // HS-mode: restore hgatp
        csrw    CSR_HGATP,  T2
        LREG    T2, -1*sv_area_sz+sved_shared_off(T1) // HS-mode: restore hideleg
        csrw    CSR_HIDELEG, T2
  #endif
.endif

// --- Restore xSCRATCH ---
resto_\__MODE__\()scratch:
        LREG    T4, xscr_save_off(T1)             // load saved xscratch
        csrw    CSR_XSCRATCH, T4                    // restore xscratch

// --- Restore xTVEC (and original trampoline code if it was overwritten) ---
resto_\__MODE__\()xtvec:
        LREG    T4, xtvec_sav_off(T1)             // T4 = saved original xtvec
        csrw    CSR_XTVEC, T4                     // restore xtvec independently of relocation progress
        andi    T2, T4, ~WDBYTMSK                 // destination BASE used by the prolog
        LREG    T3, tramp_copy_size_off(T1)
        beqz    T3, 1f                            // no saved bytes, including aborts before the first copy

resto_\__MODE__\()tramp:
        addi    T4, T1, tramp_sv_off               // T4 = saved trampoline code in save area

resto_\__MODE__\()loop:
        lw      T6, 0(T4)                          // read saved original instruction
        sw      T6, 0(T2)                          // write it back to xtvec target
        addi    T2, T2, WDBYTSZ                    // advance target pointer
        addi    T4, T4, WDBYTSZ                    // advance source pointer
        addi    T3, T3, -WDBYTSZ
        bnez    T3, resto_\__MODE__\()loop
        SREG    zero, tramp_copy_size_off(T1)
  1:
        RVTEST_FENCEI                              // sync icache after restoring code

.global rvtest_\__MODE__\()end                     // make end label globally visible
rvtest_\__MODE__\()end:                            // epilog is done for this mode

#ifdef HANDLER_TESTCODE_ONLY
#endif
 .option pop
 .endm                                             // end of RVTEST_TRAP_EPILOG

//==============================================================================
//==============================================================================
//
//  SECTION 15: RVTEST_TRAP_SAVEAREA
//
//  Allocates and initializes the per-mode save area in the .data section.
//  One copy per supported mode (M, S/HS, VS), instantiated by
//  INSTANTIATE_MODE_MACRO RVTEST_TRAP_SAVEAREA.
//
//  Layout: See SAVE AREA OFFSET DEFINITIONS (Section 8) for the full structure.
//
//  The rvmodel_sv area has eight REGWIDTH entries at rvmodel_sv_off:
//    - Slot 0 is the fast-handler invisible-trap handoff marker.
//    - Slots 2-3 save a1 and a2 in the fast trap handlers.
//  The whole scratch space is also available for RVMODEL macros that need temporary storage.
//  These uses never overlap, so reusing the same space is safe.
//
//==============================================================================
//==============================================================================

.macro RVTEST_TRAP_SAVEAREA __MODE__

.option push
.option norvc
.global \__MODE__\()tramptbl_sv                    // make save area label global

\__MODE__\()tramptbl_sv:                           // TOP OF SAVE AREA — stored in xSCRATCH
.rept (tramp_sz>>2)                                // trampoline save: space for original code (if xTVEC fixed)
        j       .+0                                // initialized with prototype jump instructions
.endr

\__MODE__\()save_area:                             // start of pointer/metadata section
\__MODE__\()code_bgn_ptr:  .dword rvtest_code_begin                          // code segment begin address
\__MODE__\()code_seg_sz:   .dword rvtest_code_end-rvtest_code_begin          // code segment size
\__MODE__\()data_bgn_ptr:  .dword rvtest_data_begin                          // data segment begin address
\__MODE__\()data_seg_sz:   .dword rvtest_data_end-rvtest_data_begin          // data segment size
\__MODE__\()sig_bgn_ptr:   .dword rvtest_sig_begin                           // signature begin address
\__MODE__\()sig_seg_sz:    .dword rvtest_sig_end-rvtest_sig_begin            // signature segment size
\__MODE__\()vmem_bgn_ptr:  .dword rvtest_code_begin                          // vmem begin (default=code begin)
\__MODE__\()vmem_seg_sz:   .dword rvtest_code_end-rvtest_code_begin          // vmem size (default=code size)

\__MODE__\()trap_sig:      .dword  trap_sigptr                               // current trap signature write ptr
\__MODE__\()satp_sv:       .dword 0                                          // saved xSATP value
\__MODE__\()sved_shared:   .dword  0                                         // see sved_shared_off
\__MODE__\()tentry_sv:     .dword  \__MODE__\()trampoline + actual_tramp_sz  // common entry point addr
\__MODE__\()edeleg_sv:     .dword  0                                         // saved xEDELEG
\__MODE__\()tvec_new:      .dword  0                                         // current xTVEC value (trampoline)
\__MODE__\()tvec_save:     .dword  0                                         // original xTVEC before prolog
\__MODE__\()scratch_save:  .dword  0                                         // original xSCRATCH before prolog
\__MODE__\()medeleg_illegal_sv: .dword 0                                     // logical medeleg[2] value
\__MODE__\()tramp_copy_size: .dword 0                                       // bytes saved for trampoline relocation
\__MODE__\()trapreg_sv:    .fill   8, REGWIDTH, 0xdeadbeef                   // handler reg save: ra scratch (slot 0), T1..T6 (1-6), sp (7)

// rvmodel_sv is shared scratch space. The fast trap handlers use slot 0 as the
// invisible-trap handoff marker and slots 2-3 to save a1 and a2.
\__MODE__\()rvmodel_sv:    .fill   8, REGWIDTH, 0xdeadbeef                   // RVMODEL/T-SBI scratch area
\__MODE__\()int_clr_sv:    .fill   4, REGWIDTH, 0xdeadbeef                   // a0-a2 save across interrupt clearing
\__MODE__\()sv_area_end:                           // end marker (used for size calculation assertions)

.option pop
.endm                                              // end of RVTEST_TRAP_SAVEAREA
