// Page Table Macros

/* Set up the Page table entry for Sv32 Translation scheme
    Arguments:
    _PAR: Register containing Physical Address
    _PR: Register containing Permissions for Leaf PTE.
        (Note: No-leaf PTE (if-any) has only valid permission (pte.v) set)
    _TR0, _TR1, _TR2: Temporary registers used and modified by function
    VA: Virtual address
    level: Level at which PTE would be setup
        0: Two level translation
        1: Superpage
*/

#define LEVEL0 0x00
#define LEVEL1 0x01
#define LEVEL2 0x02
#define LEVEL3 0x03
#define LEVEL4 0x04

// Selector tags for the S-stage/VS-stage translation modes. They are only ever
// compared for equality, so the values are arbitrary; sv32 is appended rather
// than placed in order so the RV64 modes keep the values the Sv suite uses.
#define sv39 0x00
#define sv48 0x01
#define sv57 0x02
#define sv32 0x03

#define CODE code_bgn_off
#define DATA data_bgn_off
#define SIG  sig_bgn_off
#define VMEM vmem_bgn_off


// On a DUT whose RAM is above the Sv39 or Sv48 virtual address range, rvmodel_macros.h defines
// RVMODEL_VA_OFFSET, a multiple of 2^39, as the RAM base address with bits 38:0 cleared. An image
// address then has views that differ only above bit 38: the physical address, in Bare, its low 39
// bits, in Sv39 and Sv48, and its low 48 bits, in Sv57, whose root superpages span 2^48 bytes.
#ifdef RVMODEL_VA_OFFSET
  #define RVTEST_SV57_VIEW (RVMODEL_VA_OFFSET & ((1 << 48) - 1))

  // Replace bits 63:39 of an image address with those of _VIEW, whose low 39 bits are zero.
  .macro RVTEST_SET_VIEW _R, _VIEW
    slli \_R, \_R, 25
    srli \_R, \_R, 25
    or   \_R, \_R, \_VIEW
  .endm

  // _R = bits 63:39 of image addresses under the translation mode in _ATP (satp, vsatp or hgatp).
  .macro RVTEST_ATP_VIEW _R, _T, _ATP
    csrr  \_T, \_ATP
    srli  \_T, \_T, 60
    LI_FIXED_LEN(\_R, RVMODEL_VA_OFFSET)
    beqz  \_T, .Latp_view_\@
    addi  \_T, \_T, -SATP_MODE_SV57
    LI_FIXED_LEN(\_R, RVTEST_SV57_VIEW)
    beqz  \_T, .Latp_view_\@
    li    \_R, 0
  .Latp_view_\@:
  .endm

  // The linked address is the physical address. LA is PC-relative, so it gives the current view.
  .macro RVTEST_LOAD_PA _R, _LABEL
    .pushsection .data, 1
    .p2align 3
    .Lrvtest_pa_\@: .dword \_LABEL
    .popsection
    LA(\_R, .Lrvtest_pa_\@)
    ld \_R, 0(\_R)
  .endm

  #define RVTEST_PA(reg, label) RVTEST_LOAD_PA reg, #label
  #define RVTEST_VA(reg, label) LA(reg, label); RVTEST_SET_VIEW reg, x0
  #define RVTEST_VA_SV57(reg, label) RVTEST_PA(reg, label); slli reg, reg, 16; srli reg, reg, 16

  // hgatp must already hold the mode that the guest will use.
  .macro RVTEST_LOAD_GPA _R, _T, _LABEL
    csrr  \_T, hgatp
    srli  \_T, \_T, 60
    beqz  \_T, .Lgpa_bare_\@
    addi  \_T, \_T, -SATP_MODE_SV57
    beqz  \_T, .Lgpa_sv57_\@
    RVTEST_VA(\_R, \_LABEL)
    j     .Lgpa_done_\@
  .Lgpa_sv57_\@:
    RVTEST_VA_SV57(\_R, \_LABEL)
    j     .Lgpa_done_\@
  .Lgpa_bare_\@:
    RVTEST_PA(\_R, \_LABEL)
  .Lgpa_done_\@:
  .endm
  #define RVTEST_GPA(reg, tmp, label) RVTEST_LOAD_GPA reg, tmp, #label

  // The next fetch is in the other view, so M-mode writes satp and moves the return address,
  // x2, x3 and the S-mode trap state through T-SBI. Clobbers a0 and a1.
  #define RVTEST_SATP_WRITE(reg) mv a1, reg; RVTEST_TSBI_CSR_ACCESS TSBI_CSR_WRITE(CSR_SATP)
#else
  // Load the physical address of a label in the test image, for a PTE, satp or hgatp.
  #define RVTEST_PA(reg, label) LA(reg, label)

  // Load the virtual address of a label in the test image in Sv32, Sv39 and Sv48.
  #define RVTEST_VA(reg, label) LA(reg, label)

  // Load the virtual address of a label in the test image in Sv57.
  #define RVTEST_VA_SV57(reg, label) LA(reg, label)

  // Load the guest physical address of a label in the test image, for a VS-stage PTE or vsatp.
  #define RVTEST_GPA(reg, tmp, label) LA(reg, label)

  // Write satp to turn address translation on or off, or to change its mode.
  #define RVTEST_SATP_WRITE(reg) csrw satp, reg
#endif

//****NOTE: label `rvtest_Sroot_pg_tbl` must be declared after RVTEST_DATA_END
//          in the test aligned at 4kiB (use .p2align 12)
#define PTE_SETUP_COMMON(_PAR, _PR, _TR0, _TR1, _VAR, level)      ;\
    srli _VAR, _VAR, (RISCV_PGLEVEL_BITS * level + RISCV_PGSHIFT) ;\
    srli _PAR, _PAR, (RISCV_PGLEVEL_BITS * level + RISCV_PGSHIFT) ;\
    slli _PAR, _PAR, (RISCV_PGLEVEL_BITS * level + RISCV_PGSHIFT) ;\
    LI(_TR0, ((1 << RISCV_PGLEVEL_BITS) - 1))                     ;\
    and _VAR, _VAR, _TR0                                          ;\
    slli _VAR, _VAR, ((UDB_MXLEN >> 5)+1)                         ;\
    add _TR1, _TR1, _VAR                                          ;\
    srli _PAR, _PAR, 12                                           ;\
    slli _PAR, _PAR, 10                                           ;\
    or _PAR, _PAR, _PR                                            ;\
    SREG _PAR, 0(_TR1);

// Replaces page offset of VA with PA page offset (depending on
// the PAGE_LEVEL) and stores it to S save area. a0 must
// point to M save area. t0 and t1 are clobbered
#define SAVE_AREA_SETUP(VA, PA_LBL, _REG_NAME, PAGE_LEVEL)      ;\
    .if (__riscv_xlen == 32)                                    ;\
        .set PAGE_OFFSET_SHIFT, (PAGE_LEVEL*10)+12              ;\
    .else                                                       ;\
        .set PAGE_OFFSET_SHIFT, (PAGE_LEVEL*9)+12               ;\
    .endif                                                      ;\
    LI(  t0, VA)                                                ;\
    srli t0, t0, PAGE_OFFSET_SHIFT                              ;\
    slli t0, t0, PAGE_OFFSET_SHIFT                              ;\
    LA(  t1, PA_LBL)                                            ;\
    slli t1, t1, __riscv_xlen-PAGE_OFFSET_SHIFT                 ;\
    srli t1, t1, __riscv_xlen-PAGE_OFFSET_SHIFT                 ;\
    or   t0, t0, t1                                             ;\
    SREG t0, _REG_NAME##_bgn_off+1*sv_area_sz(a0)               ;

#define PTE_SETUP_RV32(_PAR, _PR, _TR0, _TR1, VA, level)        ;\
    srli _PAR, _PAR, 12                                         ;\
    slli _PAR, _PAR, 10                                         ;\
    or _PAR, _PAR, _PR                                          ;\
    .if (level==1)                                              ;\
        LA(_TR1, rvtest_Sroot_pg_tbl)                           ;\
        LI(_TR0, ((VA>>22)&0x3FF)<<2)                           ;\
    .endif                                                      ;\
    .if (level==0)                                              ;\
        LA(_TR1, rvtest_slvl0_pg_tbl)                           ;\
        LI(_TR0, ((VA>>12)&0x3FF)<<2)                           ;\
    .endif                                                      ;\
    add _TR1, _TR1, _TR0                                        ;\
    SREG _PAR, 0(_TR1)                                          ;

// The PPN holds a 56-bit physical address, so PA bits 63:56 are dropped. Kept, they would set reserved PTE
// bits 61:54 for an address above 2^56, such as an RVMODEL_ACCESS_FAULT_ADDRESS with its upper bits set.
#define PTE_SETUP_RV64(_PAR, _PR, _TR0, _TR1, VA, level, mode)  ;\
    slli _PAR, _PAR, 8                                          ;\
    srli _PAR, _PAR, 20                                         ;\
    slli _PAR, _PAR, 10                                         ;\
    or _PAR, _PAR, _PR                                          ;\
    .if (mode == sv39)                                          ;\
        .if (level == 2)                                        ;\
            LA(_TR1, rvtest_Sroot_pg_tbl)                       ;\
            .set vpn, ((VA >> 30) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
        .if (level == 1)                                        ;\
            LA(_TR1, rvtest_slvl1_pg_tbl)                       ;\
            .set vpn, ((VA >> 21) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
        .if (level == 0)                                        ;\
            LA(_TR1, rvtest_slvl0_pg_tbl)                       ;\
            .set vpn, ((VA >> 12) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
    .endif                                                      ;\
    .if (mode == sv48)                                          ;\
        .if (level == 3)                                        ;\
            LA(_TR1, rvtest_Sroot_pg_tbl)                       ;\
            .set vpn, ((VA >> 39) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
        .if (level == 2)                                        ;\
            LA(_TR1, rvtest_slvl2_pg_tbl)                       ;\
            .set vpn, ((VA >> 30) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
        .if (level == 1)                                        ;\
            LA(_TR1, rvtest_slvl1_pg_tbl)                       ;\
            .set vpn, ((VA >> 21) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
        .if (level == 0)                                        ;\
            LA(_TR1, rvtest_slvl0_pg_tbl)                       ;\
            .set vpn, ((VA >> 12) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
    .endif                                                      ;\
    .if (mode == sv57)                                          ;\
        .if (level == 4)                                        ;\
            LA(_TR1, rvtest_Sroot_pg_tbl)                       ;\
            .set vpn, ((VA >> 48) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
        .if (level == 3)                                        ;\
            LA(_TR1, rvtest_slvl3_pg_tbl)                       ;\
            .set vpn, ((VA >> 39) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
        .if (level == 2)                                        ;\
            LA(_TR1, rvtest_slvl2_pg_tbl)                       ;\
            .set vpn, ((VA >> 30) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
        .if (level == 1)                                        ;\
            LA(_TR1, rvtest_slvl1_pg_tbl)                       ;\
            .set vpn, ((VA >> 21) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
        .if (level == 0)                                        ;\
            LA(_TR1, rvtest_slvl0_pg_tbl)                       ;\
            .set vpn, ((VA >> 12) & 0x1FF) << 3                 ;\
        .endif                                                  ;\
    .endif                                                      ;\
    LI(_TR0, vpn)                                               ;\
    add _TR1, _TR1, _TR0                                        ;\
    SREG _PAR, 0(_TR1)                                          ;

// The PTE_SETUP_SV* and SUPERPAGE_PTE_SETUP_SV* macros load PA_LBL with RVTEST_PA. Their _FIXED variants load PA with
// LI_FIXED_LEN, for an RVMODEL_* address that LA cannot reach and whose code size must not depend on the DUT.
#define _PTE_SETUP_SV32(LOAD, PA, PERMS, VA, level)             ;\
    LOAD(a0, PA)                                                ;\
    LI(a1, PERMS)                                               ;\
    PTE_SETUP_RV32(a0, a1, t0, t1, VA, level)                   ;
#define PTE_SETUP_SV32(PA_LBL, PERMS, VA, level)       _PTE_SETUP_SV32(RVTEST_PA, PA_LBL, PERMS, VA, level)
#define PTE_SETUP_SV32_FIXED(PA, PERMS, VA, level)     _PTE_SETUP_SV32(LI_FIXED_LEN, PA, PERMS, VA, level)

#define _SUPERPAGE_PTE_SETUP_SV32(LOAD, PA, PERMS, VA, level)   ;\
    LOAD(a0, (PA))                                              ;\
    srli a0, a0, 22                                             ;\
    slli a0, a0, 22                                             ;\
    LI(a1, PERMS)                                               ;\
    PTE_SETUP_RV32(a0, a1, t0, t1, VA, level)                   ;
#define SUPERPAGE_PTE_SETUP_SV32(PA_LBL, PERMS, VA, level)   _SUPERPAGE_PTE_SETUP_SV32(RVTEST_PA, PA_LBL, PERMS, VA, level)
#define SUPERPAGE_PTE_SETUP_SV32_FIXED(PA, PERMS, VA, level) _SUPERPAGE_PTE_SETUP_SV32(LI_FIXED_LEN, PA, PERMS, VA, level)

#define _PTE_SETUP_SV39(LOAD, PA, PERMS, VA, level)             ;\
    LOAD(a0, PA)                                                ;\
    LI(a1, PERMS)                                               ;\
    PTE_SETUP_RV64(a0, a1, t0, t1, VA, level, sv39)             ;
#define PTE_SETUP_SV39(PA_LBL, PERMS, VA, level)       _PTE_SETUP_SV39(RVTEST_PA, PA_LBL, PERMS, VA, level)
#define PTE_SETUP_SV39_FIXED(PA, PERMS, VA, level)     _PTE_SETUP_SV39(LI_FIXED_LEN, PA, PERMS, VA, level)

#define _SUPERPAGE_PTE_SETUP_SV39(LOAD, PA, PERMS, VA, level)   ;\
    .set PA_SHIFT, (level*9)+12                                 ;\
    LOAD(a0, (PA))                                              ;\
    srli a0, a0, PA_SHIFT                                       ;\
    slli a0, a0, PA_SHIFT                                       ;\
    LI(a1, PERMS)                                               ;\
    PTE_SETUP_RV64(a0, a1, t0, t1, VA, level, sv39)             ;
#define SUPERPAGE_PTE_SETUP_SV39(PA_LBL, PERMS, VA, level)   _SUPERPAGE_PTE_SETUP_SV39(RVTEST_PA, PA_LBL, PERMS, VA, level)
#define SUPERPAGE_PTE_SETUP_SV39_FIXED(PA, PERMS, VA, level) _SUPERPAGE_PTE_SETUP_SV39(LI_FIXED_LEN, PA, PERMS, VA, level)

#define _PTE_SETUP_SV48(LOAD, PA, PERMS, VA, level)             ;\
    LOAD(a0, PA)                                                ;\
    LI(a1, PERMS)                                               ;\
    PTE_SETUP_RV64(a0, a1, t0, t1, VA, level, sv48)             ;
#define PTE_SETUP_SV48(PA_LBL, PERMS, VA, level)       _PTE_SETUP_SV48(RVTEST_PA, PA_LBL, PERMS, VA, level)
#define PTE_SETUP_SV48_FIXED(PA, PERMS, VA, level)     _PTE_SETUP_SV48(LI_FIXED_LEN, PA, PERMS, VA, level)

#define _SUPERPAGE_PTE_SETUP_SV48(LOAD, PA, PERMS, VA, level)   ;\
    .set PA_SHIFT, (level*9)+12                                 ;\
    LOAD(a0, (PA))                                              ;\
    srli a0, a0, PA_SHIFT                                       ;\
    slli a0, a0, PA_SHIFT                                       ;\
    LI(a1, PERMS)                                               ;\
    PTE_SETUP_RV64(a0, a1, t0, t1, VA, level, sv48)             ;
#define SUPERPAGE_PTE_SETUP_SV48(PA_LBL, PERMS, VA, level)   _SUPERPAGE_PTE_SETUP_SV48(RVTEST_PA, PA_LBL, PERMS, VA, level)
#define SUPERPAGE_PTE_SETUP_SV48_FIXED(PA, PERMS, VA, level) _SUPERPAGE_PTE_SETUP_SV48(LI_FIXED_LEN, PA, PERMS, VA, level)

#define _PTE_SETUP_SV57(LOAD, PA, PERMS, VA, level)             ;\
    LOAD(a0, PA)                                                ;\
    LI(a1, PERMS)                                               ;\
    PTE_SETUP_RV64(a0, a1, t0, t1, VA, level, sv57)             ;
#define PTE_SETUP_SV57(PA_LBL, PERMS, VA, level)       _PTE_SETUP_SV57(RVTEST_PA, PA_LBL, PERMS, VA, level)
#define PTE_SETUP_SV57_FIXED(PA, PERMS, VA, level)     _PTE_SETUP_SV57(LI_FIXED_LEN, PA, PERMS, VA, level)

#define _SUPERPAGE_PTE_SETUP_SV57(LOAD, PA, PERMS, VA, level)   ;\
    .set PA_SHIFT, (level*9)+12                                 ;\
    LOAD(a0, (PA))                                              ;\
    srli a0, a0, PA_SHIFT                                       ;\
    slli a0, a0, PA_SHIFT                                       ;\
    LI(a1, PERMS)                                               ;\
    PTE_SETUP_RV64(a0, a1, t0, t1, VA, level, sv57)             ;
#define SUPERPAGE_PTE_SETUP_SV57(PA_LBL, PERMS, VA, level)   _SUPERPAGE_PTE_SETUP_SV57(RVTEST_PA, PA_LBL, PERMS, VA, level)
#define SUPERPAGE_PTE_SETUP_SV57_FIXED(PA, PERMS, VA, level) _SUPERPAGE_PTE_SETUP_SV57(LI_FIXED_LEN, PA, PERMS, VA, level)

#define PTE_PERMUPD_RV32(_PR, _TR0, _TR1, VA, level)            ;\
    .if (level==1)                                              ;\
        LA(_TR1, rvtest_Sroot_pg_tbl)                           ;\
        .set vpn, ((VA>>22)&0x3FF)<<2                           ;\
    .endif                                                      ;\
    .if (level==0)                                              ;\
        LA(_TR1, rvtest_slvl1_pg_tbl)                           ;\
        .set vpn, ((VA>>12)&0x3FF)<<2                           ;\
    .endif                                                      ;\
    LI(_TR0, vpn)                                               ;\
    add _TR1, _TR1, _TR0                                        ;\
    LREG _TR0, 0(_TR1)                                          ;\
    srli _TR0, _TR0, 10                                         ;\
    slli _TR0, _TR0, 10                                         ;\
    or _TR0, _TR0, _PR                                          ;\
    SREG _TR0, 0(_TR1)                                          ;

// Turn on translation in MODE (sv32, sv39, sv48 or sv57) with the framework root table.
#define RVTEST_SATP(MODE)                                       ;\
    RVTEST_PA(t6, rvtest_Sroot_pg_tbl)                          ;\
    .if (MODE == sv32)                                          ;\
    LI(t5, SATP32_MODE)                                         ;\
    .endif                                                      ;\
    .if (MODE == sv39)                                          ;\
    LI(t5, (SATP64_MODE) & (SATP_MODE_SV39 << 60))              ;\
    .endif                                                      ;\
    .if (MODE == sv48)                                          ;\
    LI(t5, (SATP64_MODE) & (SATP_MODE_SV48 << 60))              ;\
    .endif                                                      ;\
    .if (MODE == sv57)                                          ;\
    LI(t5, (SATP64_MODE) & (SATP_MODE_SV57 << 60))              ;\
    .endif                                                      ;\
    srli t6, t6, 12                                             ;\
    or t6, t6, t5                                               ;\
    RVTEST_SATP_WRITE(t6)                                       ;
