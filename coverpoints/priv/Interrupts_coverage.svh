///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage Covergroups
//
// Written: Ellen Yu ellyu@hmc.edu September 2026
//
// Copyright (C) 2024 Harvey Mudd College, 10x Engineers, UET Lahore, Habib University
//
// SPDX-License-Identifier: Apache-2.0
//
////////////////////////////////////////////////////////////////////////////////////////////////

`define COVER_INTERRUPTS

// The Interrupts suite has one covergroup per group of test files:
//   Interrupts_cg                 boots to S-mode (Interrupts_<topic>_<mode> files)
//   Interrupts_Sm_cg              boots to M-mode (Interrupts_Sm_*)
//   Interrupts_Sgei_cg            guest external interrupts, boots to S-mode (Interrupts_Sgei_*)
//   Interrupts_SgeiSm_cg          guest external interrupts with mideleg = 0, boots to M-mode
//   Interrupts_Shlcofideleg_cg    LCOFI delegated to VS-mode, boots to S-mode
//   Interrupts_SmShlcofideleg_cg  LCOFI with mideleg[13] = 0, boots to M-mode

// MPV is mstatus bit 39, which lands in mstatush when MXLEN is 32. It reads 0 without H.
`ifdef UDB_MXLEN_64
    `define INT_MPV get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpv")[0]
`else
    `define INT_MPV get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUSH, "mpv")[0]
`endif
// A pending VS-level interrupt that hideleg delegates to VS-mode
`ifdef H_SUPPORTED
    `define INT_TO_VS ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & \
                       get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HIDELEG)[15:0] & 16'h0444) != 16'h0)
`else
    `define INT_TO_VS 1'b0
`endif

`ifdef S_SUPPORTED

// Interrupts_cg boots to S-mode with mideleg delegating every S-level interrupt (set once at boot
// and never changed), so every interrupt here traps to S. With H, the coverpoints also include
// VS and VU modes and the VSEI, VSTI, and VSSI interrupts, as Interrupts_Sm_cg does.

covergroup Interrupts_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints

    // Status fields use SAMPLE_BEFORE: the CSR values after an instruction include the updates of a
    // trap taken on it. mip uses SAMPLE_AFTER: the instruction that raises an interrupt shows the new
    // pending bit only in its after values. mstatus is read only for TW and
    // MPP, which sstatus does not have.
    sstatus_sie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "sie")[0] {
        // autofill 0/1
    }
    sstatus_sie_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "sie")[0] {
        bins one = {1};
    }
    sstatus_sie_zero: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "sie")[0] {
        bins zero = {0};
    }
    sstatus_spie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "spie")[0] {
        // autofill 0/1
    }
    mstatus_tw_zero: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tw")[0] {
        bins zero = {0}; // WFI is permitted in S-mode
    }
    mstatus_tw_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tw")[0] {
        bins one = {1}; // WFI in S/U traps after the implementation-defined timeout
    }
    mstatus_tw: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tw")[0] {
        // autofill 0/1
    }
    `ifdef H_SUPPORTED
        // hstatus.VTW: with mstatus.TW = 0, VS-mode WFI raises virtual instruction after a bounded time when set
        hstatus_vtw: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtw")[0] {
            // autofill 0/1
        }
        hstatus_vtw_zero: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtw")[0] {
            bins zero = {0};
        }
        hstatus_vtw_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtw")[0] {
            bins one = {1};
        }
        vsstatus_sie_on: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[1] {
            bins one = {1};
        }
    `endif

    // mideleg delegates every S-level interrupt, as it does from boot. Bits outside INTR_S_LEVEL are
    // don't care: the tests never delegate M-level interrupts, and H hardwires the VS bits to 1.
    mideleg_s_ones: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIDELEG)[15:0] & `INTR_S_LEVEL) == `INTR_S_LEVEL) {
        bins ones = {1'b1};
    }

    // sie written all 1s: every S-level enable is set.
    sie_ones: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_S_LEVEL) == `INTR_S_LEVEL) {
        bins ones = {1'b1};
    }

    sie_stie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE, "stie")[0] {
        bins zero = {1'b0};
        `ifdef UDB_STI_INTR_IMPL
            bins one = {1'b1}; // STIE is read-only zero without STI
        `endif
    }
    `ifdef UDB_STI_INTR_IMPL
        sie_stie_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE, "stie")[0] {
            bins one = {1'b1};
        }
    `endif

    // Exactly one interrupt in INTR_BELOW_M enabled. M-level enables are not touched by writes to sie
    // or hie, so they are masked off.
    walking_sie_one: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_BELOW_M) {
        `ifdef UDB_SEI_INTR_IMPL
            bins seie = {16'h0200};
        `endif
        `ifdef UDB_STI_INTR_IMPL
            bins stie = {16'h0020};
        `endif
        `ifdef UDB_SSI_INTR_IMPL
            bins ssie = {16'h0002};
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            bins lcofie = {16'h2000};
        `endif
        `ifdef H_SUPPORTED
            bins vseie = {16'h0400};
            bins vstie = {16'h0040};
            bins vssie = {16'h0004};
        `endif
    }

    // Every interrupt in INTR_BELOW_M enabled except one
    walking_sie_zero: coverpoint ((~get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0]) & `INTR_BELOW_M) {
        `ifdef UDB_SEI_INTR_IMPL
            bins seie = {16'h0200};
        `endif
        `ifdef UDB_STI_INTR_IMPL
            bins stie = {16'h0020};
        `endif
        `ifdef UDB_SSI_INTR_IMPL
            bins ssie = {16'h0002};
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            bins lcofie = {16'h2000};
        `endif
        `ifdef H_SUPPORTED
            bins vseie = {16'h0400};
            bins vstie = {16'h0040};
            bins vssie = {16'h0004};
        `endif
    }

    // The single enabled interrupt in walking_sie_one is pending
    sip_matches_sie_one: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_BELOW_M) != 16'h0) {
        bins pending = {1'b1};
    }

    // The single disabled interrupt in walking_sie_zero is pending
    sip_matches_sie_zero: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & ~get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_BELOW_M) != 16'h0) {
        bins pending = {1'b1};
    }

    // Exactly two interrupts in INTR_BELOW_M enabled. One bin per pair: 3 for S, 6 for S+Sscofpmf,
    // 15 for S+H, and 21 for S+H+Sscofpmf.
    sie_pairs: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_BELOW_M) {
        // The second term keeps only pairs of implemented interrupts
        bins pairs[] = {[0:$]} with ($countones(item) == 2 && (item & ~`INTR_BELOW_M) == 0);
    }

    // With H, the S-level enables are in sie and the VS-level enables are in hie. ONE_CSR_PAIR is true
    // when both enables of a pair are in the same CSR. For a split pair, S-mode cannot enable both with
    // one write, so a T-SBI call writes mie and the interrupt is taken on the mret. Without H, every
    // pair is in sie.
    `define ONE_CSR_PAIR(item) ((item & `INTR_S_LEVEL) == 0 || (item & 16'h0444) == 0)
    sie_pairs_one_csr: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_BELOW_M) {
        bins pairs[] = {[0:$]} with ($countones(item) == 2 && (item & ~`INTR_BELOW_M) == 0 && `ONE_CSR_PAIR(item));
    }
    `ifdef H_SUPPORTED
        sie_pairs_split: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_BELOW_M) {
            bins pairs[] = {[0:$]} with ($countones(item) == 2 && (item & ~`INTR_BELOW_M) == 0 && !`ONE_CSR_PAIR(item));
        }
    `endif

    // One interrupt in INTR_BELOW_M pending at a time.
    sip_walking: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_BELOW_M) {
        `ifdef UDB_SEI_INTR_IMPL
            bins seip = {16'h0200};
        `endif
        `ifdef UDB_STI_INTR_IMPL
            bins stip = {16'h0020};
        `endif
        `ifdef UDB_SSI_INTR_IMPL
            bins ssip = {16'h0002};
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            bins lcofip = {16'h2000};
        `endif
        `ifdef H_SUPPORTED
            bins vseip = {16'h0400};
            bins vstip = {16'h0040};
            bins vssip = {16'h0004};
        `endif
    }

    // Two interrupts in INTR_BELOW_M pending at once. With H, a pending VS-level interrupt traps to
    // VS-mode if hideleg delegates it and to HS-mode if not, so the value also records delegation:
    // for each delegated VS-level member, S_PAIR sets the bit one above it (VSEI 10 -> 11,
    // VSTI 6 -> 7, VSSI 2 -> 3). Those are M-level bits, never in INTR_BELOW_M. A pair with k
    // VS-level members has 2^k bins: 3 bins for S, 6 for S+Sscofpmf, 33 for S+H, and 42 for
    // S+H+Sscofpmf.
    `ifdef H_SUPPORTED
        `define S_PAIR(mip, hideleg) ((mip & `INTR_BELOW_M) | ((mip & hideleg & 16'h0444) << 1))
        `define S_PAIR_OK(item) ($countones(item & `INTR_BELOW_M) == 2 && (item & ~(`INTR_BELOW_M | 16'h0888)) == 0 && \
                                 ((item >> 1) & 16'h0444 & ~item) == 0)
    `else
        `define S_PAIR(mip, hideleg) (mip & `INTR_BELOW_M)
        `define S_PAIR_OK(item) ($countones(item) == 2 && (item & ~`INTR_BELOW_M) == 0)
    `endif
    `define S_PAIR_NOW `S_PAIR(get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0], get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HIDELEG)[15:0])
    sip_pairs: coverpoint `S_PAIR_NOW {
        bins pairs[] = {[0:$]} with (`S_PAIR_OK(item));
    }
    // The pairs held in one enable CSR and the split ones, as for sie_pairs_one_csr and sie_pairs_split
    sip_pairs_one_csr: coverpoint `S_PAIR_NOW {
        bins pairs[] = {[0:$]} with (`S_PAIR_OK(item) && `ONE_CSR_PAIR((item & `INTR_BELOW_M)));
    }
    `ifdef H_SUPPORTED
        sip_pairs_split: coverpoint `S_PAIR_NOW {
            bins pairs[] = {[0:$]} with (`S_PAIR_OK(item) && !`ONE_CSR_PAIR((item & `INTR_BELOW_M)));
        }
    `endif

    // Every S-level interrupt pending at once.
    sip_all_ones: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_S_LEVEL) == `INTR_S_LEVEL) {
        bins ones = {1'b1};
    }

    stvec_both: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STVEC, "mode")[1:0] {
        `ifdef UDB_STVEC_MODES_0
            bins direct = {2'b00};
        `endif
        `ifdef UDB_STVEC_MODES_1
            bins vector = {2'b01};
        `endif
    }

    // sip_walking split by the mode that takes the interrupt. The value is {INT_TO_VS, pending bits}.
    // sip_walking_hs has the interrupts that go to HS-mode. With H, sip_walking_vs has the VS-level
    // interrupts that hideleg delegates to VS-mode. cp_trigger_vs and cp_trigger_tsbi_vs cross them with
    // vsstatus.SIE and vstvec.MODE. HS-mode and U-mode do not take them. VS-mode takes them when
    // vsstatus.SIE = 1, and VU-mode always takes them.
    sip_walking_hs: coverpoint {`INT_TO_VS, get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_BELOW_M} {
        `ifdef UDB_SEI_INTR_IMPL
            bins seip = {17'h00200};
        `endif
        `ifdef UDB_STI_INTR_IMPL
            bins stip = {17'h00020};
        `endif
        `ifdef UDB_SSI_INTR_IMPL
            bins ssip = {17'h00002};
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            bins lcofip = {17'h02000};
        `endif
        `ifdef H_SUPPORTED
            bins vseip = {17'h00400};
            bins vstip = {17'h00040};
            bins vssip = {17'h00004};
        `endif
    }
    `ifdef H_SUPPORTED
        sip_walking_vs: coverpoint {`INT_TO_VS, get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_BELOW_M} {
            bins vseip_vs = {17'h10400};
            bins vstip_vs = {17'h10040};
            bins vssip_vs = {17'h10004};
        }
        vsstatus_sie: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[1] {
            // autofill 0/1
        }
        vstvec_both: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTVEC)[1:0] {
            `ifdef UDB_VSTVEC_MODES_0
                bins direct = {2'b00};
            `endif
            `ifdef UDB_VSTVEC_MODES_1
                bins vector = {2'b01};
            `endif
        }
    `endif

    // Interrupts raised through T-SBI fire on the xret that returns to the test, before any test
    // instruction retires, so they are recorded on that xret:
    //   S-mode test: S ecall -> M handler -> mret to S (MPP = S). The interrupt is taken if SIE = 1.
    //   U-mode test: U ecall -> S handler (-> M handler -> mret back to the S handler) -> sret to
    //                U (SPP = U). The S handler runs with SIE = 0, so the interrupt waits for the sret.
    //   VS/VU-mode test: as for U, but the sret returns to VS or VU (hstatus.SPV = 1, SPP = S or U).
    // The mret back into the S handler also has MPP = S, but with SIE = 0, which is why the crosses
    // below that need SIE = 1 do not pick it up.
    `ifdef H_SUPPORTED
        `define S_SPV get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "spv")[0]
    `else
        `define S_SPV 1'b0
    `endif
    `define S_SRET_TO ((ins.current.insn == SRET) ? {1'b1, `S_SPV, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "spp")[0]} : 3'b000)
    tsbi_return: coverpoint (((ins.current.insn == MRET) && (get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0] == 2'b01)) ? 3'b001 : `S_SRET_TO) {
        bins S_mode = {3'b001};
        bins U_mode = {3'b100}; // sret, SPV = 0, SPP = U
        `ifdef H_SUPPORTED
            bins VS_mode = {3'b111}; // sret, SPV = 1, SPP = S
            bins VU_mode = {3'b110}; // sret, SPV = 1, SPP = U
        `endif
    }
    // The mret at the end of a T-SBI call from an S-mode test
    tsbi_return_mret: coverpoint ((ins.current.insn == MRET) && (get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0] == 2'b01)) {
        bins S_mode = {1'b1};
    }
    // The sret at the end of a T-SBI call from a U, VS, or VU-mode test
    tsbi_return_sret: coverpoint `S_SRET_TO {
        bins U_mode = {3'b100};
        `ifdef H_SUPPORTED
            bins VS_mode = {3'b111};
            bins VU_mode = {3'b110};
        `endif
    }
    // sstatus.SIE the test runs with after the xret: mret leaves SIE alone, sret restores it from SPIE
    sstatus_sie_on_return: coverpoint ((ins.current.insn == SRET) ? get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "spie")[0] :
                                                                    get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "sie")[0]) {
        // autofill 0/1
    }
    // cp_priority_sstatus: a csrsi that sets sstatus.SIE
    csrsi_sstatus_sie: coverpoint ins.current.insn {
        wildcard bins csrsi = {CSRRSI} iff (ins.current.insn[31:20] == CSR_SSTATUS && ins.current.insn[16]);
    }
    // Two interrupts pending that are adjacent among the types the test raises, in priority order: SEI, SSI,
    // STI, VSEI, VSSI, VSTI, LCOFI. LCOFI also follows STI, for configurations without H.
    sip_adjacent_pairs: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_BELOW_M) {
        bins pairs[] = {16'h0202, 16'h0022, 16'h0420, 16'h0404, 16'h0044, 16'h2040, 16'h2020} with ((item & ~`INTR_BELOW_M) == 0);
    }
    // cp_xret_same_mode: sret from HS-mode back to HS-mode (SPV = 0, SPP = S)
    sret_to_hs: coverpoint `S_SRET_TO {
        bins HS_mode = {3'b101};
    }
    `ifdef H_SUPPORTED
        // cp_undeleg_hideleg: a write that clears the hideleg bit of a pending VS-level interrupt.
        // The bin names that interrupt.
        hideleg_undelegates_pending: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[15:0] &
                                                 ~get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HIDELEG)[15:0] &
                                                 get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & 16'h0444) {
            bins vseip = {16'h0400};
            bins vstip = {16'h0040};
            bins vssip = {16'h0004};
        }
        // hie written all 1s: the VS-level enables, which share their mie bit positions
        hie_ones: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & 16'h0444) == 16'h0444) {
            bins ones = {1'b1};
        }
    `endif
    sstatus_sie_on_return_one: coverpoint ((ins.current.insn == SRET) ? get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "spie")[0] :
                                                                        get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "sie")[0]) {
        bins one = {1};
    }

    // Building blocks for the software writes to mip.SSIP, mip.SEIP, and sip.SSIP
    csrrs: coverpoint ins.current.insn {
        wildcard bins csrrs = {CSRRS};
    }
    csr_mip: coverpoint ins.current.insn[31:20] {
        bins mip = {CSR_MIP};
    }
    csr_sip: coverpoint ins.current.insn[31:20] {
        bins sip = {CSR_SIP};
    }
    // S-mode writes sip.SSIP with csrsi, which puts the value in insn[19:15] instead of rs1.
    // The T-SBI handler writes it with csrs on behalf of U-mode.
    csrrs_csrrsi: coverpoint ins.current.insn {
        wildcard bins csrrs_csrrsi = {CSRRS, CSRRSI};
    }
    rs1_ssip: coverpoint (ins.current.insn[14] ? XLEN'(ins.current.insn[19:15]) : ins.current.rs1_val) {
        bins ssip = {'h2};
    }
    rs1_seip: coverpoint ins.current.rs1_val {
        bins seip = {'h200};
    }

    // Building blocks for the Sstc crosses
    `ifdef SSTC_SUPPORTED
        // STCE is menvcfg bit 63, which lands in the high half of the CSR when MXLEN is 32
        `ifdef UDB_MXLEN_64
            menvcfg_stce_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "stce")[0] {
                bins one = {1};
            }
            menvcfg_stce: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "stce")[0] {
                // autofill 0/1
            }
        `else
            menvcfg_stce_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFGH, "stce")[0] {
                bins one = {1};
            }
            menvcfg_stce: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFGH, "stce")[0] {
                // autofill 0/1
            }
        `endif

        // stimecmp written to its minimum or maximum. csr elements are XLEN wide, so on RV32 the
        // 64 bit value is the high and low halves concatenated.
        `ifdef UDB_MXLEN_64
            stimecmp_max_min: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STIMECMP) {
                bins min = {'0};
                bins max = {'1};
            }
            stimecmp_min: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STIMECMP) {
                bins min = {'0};
            }
        `else
            stimecmp_max_min: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STIMECMPH), get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STIMECMP)} {
                bins min = {'0};
                bins max = {'1};
            }
            stimecmp_min: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STIMECMPH), get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STIMECMP)} {
                bins min = {'0};
            }
        `endif
        // cp_trigger_vsti_sstc: vstimecmp written to its minimum, as stimecmp_min, with henvcfg.STCE = 1,
        // hie.VSTIE = 1 and hideleg.VSTI = 0/1
        `ifdef H_SUPPORTED
            // In VS-mode, a write of stimecmp writes vstimecmp. The interrupt is taken right after the write,
            // and the trace records the trap with the write, so this matches the csrw instruction and not
            // the vstimecmp value.
            csrw_stimecmp_zero: coverpoint ins.current.insn {
                wildcard bins zero = {CSRRW} iff (ins.current.insn[31:20] == CSR_STIMECMP && ins.current.rs1_val == 0);
            }
            // U-mode and VU-mode cannot write vstimecmp. HS-mode writes it, then a T-SBI call enters U or VU
            // with an mret. MPV is mstatus bit 39, which is in mstatush when MXLEN is 32.
            `ifdef UDB_MXLEN_64
                mret_to_u_vu: coverpoint {ins.current.insn == MRET, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpv")[0],
                                          get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]} {
                    bins U_mode  = {4'b1000};
                    bins VU_mode = {4'b1100};
                }
            `else
                mret_to_u_vu: coverpoint {ins.current.insn == MRET, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUSH, "mpv")[0],
                                          get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]} {
                    bins U_mode  = {4'b1000};
                    bins VU_mode = {4'b1100};
                }
            `endif
            `ifdef UDB_MXLEN_64
                vstimecmp_min: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTIMECMP) {
                    bins min = {'0};
                }
            `else
                vstimecmp_min: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTIMECMPH), get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTIMECMP)} {
                    bins min = {'0};
                }
            `endif
            // cp_trigger_vsti_htimedelta: {htimedelta, vstimecmp} pairs that make VSTI pending only because
            // htimedelta is not zero. This is true while time < 2^60.
            `ifdef UDB_MXLEN_64
                htimedelta_vstimecmp: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HTIMEDELTA),
                                                  get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSTIMECMP)} {
                    bins pos = {128'h1000000000000000_1000000000000000};
                    bins neg = {128'hF000000000000000_8000000000000000};
                }
            `else
                htimedelta_vstimecmp: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HTIMEDELTAH),
                                                  get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HTIMEDELTA),
                                                  get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSTIMECMPH),
                                                  get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSTIMECMP)} {
                    bins pos = {128'h1000000000000000_1000000000000000};
                    bins neg = {128'hF000000000000000_8000000000000000};
                }
            `endif
            `ifdef UDB_MXLEN_64
                henvcfg_stce_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HENVCFG, "stce")[0] {
                    bins one = {1};
                }
            `else
                henvcfg_stce_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HENVCFGH, "stce")[0] {
                    bins one = {1};
                }
            `endif
            hideleg_vstip: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG, "vstip")[0] {
                // autofill 0/1
            }
            hie_vstie_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIE, "vstie")[0] {
                bins one = {1};
            }
        `endif
    `endif

    wfi: coverpoint ins.current.insn {
        bins wfi = {WFI};
    }

    // main coverpoints

    cp_trigger:                 cross priv_mode_s_maybevs_u_maybevu, sip_walking_hs, sstatus_sie, mideleg_s_ones, sie_ones, stvec_both {
        // An interrupt that the test mode cannot raise itself is raised through T-SBI. It is taken on
        // the xret back to the test, before a test instruction retires, so cp_trigger_tsbi covers it.
        // S-mode can raise SSI and LCOFI through sip, STI through stimecmp (with Sstc), and SSI and SEI
        // through the platform interrupt controller. U-mode can use only the interrupt controller.
        `ifdef UDB_STI_INTR_IMPL
            ignore_bins u_sti_tsbi = binsof(priv_mode_s_maybevs_u_maybevu) intersect {3'b000, 3'b101, 3'b100} && binsof(sip_walking_hs.stip);
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            // U-mode has no sip, so U-mode LCOFI is raised through T-SBI (cp_trigger_tsbi)
            ignore_bins u_lcofi_tsbi = binsof(priv_mode_s_maybevs_u_maybevu) intersect {3'b000, 3'b101, 3'b100} && binsof(sip_walking_hs.lcofip);
        `endif
        `ifdef H_SUPPORTED
            // VS-mode and VU-mode are like U-mode: in VS-mode, sip and stimecmp are vsip and vstimecmp.
            // Only HS-mode writes hvip, so below HS-mode the VS-level interrupts are raised through T-SBI
            // and taken on the sret.
            ignore_bins vs_ints_tsbi = binsof(priv_mode_s_maybevs_u_maybevu) intersect {3'b000, 3'b101, 3'b100} &&
                                       (binsof(sip_walking_hs.vseip) || binsof(sip_walking_hs.vstip) || binsof(sip_walking_hs.vssip));
        `endif
        `ifndef SSTC_SUPPORTED
            `ifdef UDB_STI_INTR_IMPL
                // Without Sstc, STI is raised only by an M-mode write to mip.STIP. With SIE = 0 it stays
                // pending in S and is recorded here; with SIE = 1 it is taken on the mret.
                ignore_bins s_sti_tsbi = binsof(priv_mode_s_maybevs_u_maybevu.S_mode) && binsof(sip_walking_hs.stip) &&
                                         binsof(sstatus_sie) intersect {1};
            `endif
        `endif
    }
    // HS-mode with a pending VS-level interrupt that hideleg delegates. HS-mode does not take it. Below
    // HS-mode, the interrupt is raised through T-SBI (cp_trigger_tsbi_vs).
    `ifdef H_SUPPORTED
        cp_trigger_vs:          cross priv_mode_s, sip_walking_vs, vsstatus_sie, mideleg_s_ones, sie_ones, vstvec_both;
    `endif
    // T-SBI can raise every S-level interrupt: M-mode writes mip.STIP, mip.SSIP, mip.SEIP, or
    // mip.LCOFIP, and the S-mode handler writes sip.SSIP for U-mode. HS-mode writes hvip itself, so
    // T-SBI raises VS-level interrupts only for tests below HS-mode.
    cp_trigger_tsbi:            cross tsbi_return, sip_walking_hs, sstatus_sie_on_return, mideleg_s_ones, sie_ones, stvec_both {
        `ifdef H_SUPPORTED
            ignore_bins s_writes_hvip = binsof(tsbi_return.S_mode) &&
                                        (binsof(sip_walking_hs.vseip) || binsof(sip_walking_hs.vstip) || binsof(sip_walking_hs.vssip));
        `endif
    }
    // The xret does not change vsstatus.SIE. S-mode writes hvip itself, so only the sret at the end of a
    // T-SBI call raises a delegated VS-level interrupt.
    `ifdef H_SUPPORTED
        cp_trigger_tsbi_vs:     cross tsbi_return_sret, sip_walking_vs, vsstatus_sie, mideleg_s_ones, sie_ones, vstvec_both;
    `endif
    // In VS-mode and VU-mode, the SIE bit of the mode that does not take a VS-level interrupt has no effect.
    // When HS-mode takes the interrupt, this bit is vsstatus.SIE. When hideleg delegates the interrupt to VS-mode,
    // this bit is sstatus.SIE. The crosses cover all four values of the two SIE bits for each VS-level interrupt.
    // They sample on the sret into the mode. The sret sets sstatus.SIE to sstatus.SPIE.
    `ifdef H_SUPPORTED
        tsbi_return_virt: coverpoint `S_SRET_TO {
            bins VS_mode = {3'b111};
            bins VU_mode = {3'b110};
        }
        sip_walking_vsi_hs: coverpoint {`INT_TO_VS, get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_BELOW_M} {
            bins vseip = {17'h00400};
            bins vstip = {17'h00040};
            bins vssip = {17'h00004};
        }
        cp_trigger_tsbi_other_sie:      cross tsbi_return_virt, sip_walking_vsi_hs, sstatus_sie_on_return, vsstatus_sie;
        cp_trigger_tsbi_vs_other_sie:   cross tsbi_return_virt, sip_walking_vs, vsstatus_sie, sstatus_sie_on_return;
    `endif
    // Every interrupt taken into HS-mode from HS-mode writes htinst = 0. The trigger cases preload htinst
    // with a nonzero value, and the trap record checks it afterwards. Below HS-mode the T-SBI calls that
    // enter the mode or raise the interrupt write htinst themselves, so only HS-mode is crossed. Without
    // Sstc, HS-mode STI is raised through T-SBI and taken on the mret.
    `ifdef H_SUPPORTED
        htinst_nonzero: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HTINST) != 0) {
            bins nonzero = {1};
        }
        cp_trigger_htinst:      cross priv_mode_hs, sip_walking, sstatus_sie_one, htinst_nonzero {
            `ifndef SSTC_SUPPORTED
                `ifdef UDB_STI_INTR_IMPL
                    ignore_bins sti_tsbi = binsof(sip_walking.stip);
                `endif
            `endif
        }
    `endif

    // mip is an M-mode CSR, so S-mode and U-mode write it through T-SBI, and the write occurs in M-mode.
    // S-mode writes sip.SSIP directly. For U-mode, the S-mode T-SBI handler writes it.
    // cp_trigger and cp_trigger_tsbi check that the write raises the interrupt.
    `ifdef UDB_SSI_INTR_IMPL
        cp_trigger_reg_mip_ssip: cross csrrs,        csr_mip, rs1_ssip, sstatus_sie, mideleg_s_ones, sie_ones, stvec_both;
        cp_trigger_reg_sip_ssip: cross csrrs_csrrsi, csr_sip, rs1_ssip, sstatus_sie, mideleg_s_ones, sie_ones, stvec_both;
    `endif
    `ifdef UDB_SEI_INTR_IMPL
        cp_trigger_reg_mip_seip: cross csrrs,        csr_mip, rs1_seip, sstatus_sie, mideleg_s_ones, sie_ones, stvec_both;
    `endif

    `ifdef SSTC_SUPPORTED
        cp_trigger_sti_sstc:    cross priv_mode_s_maybevs_u_maybevu, menvcfg_stce, sstatus_sie, sie_ones, mideleg_s_ones, stvec_both, stimecmp_max_min {
            // U-mode cannot write stimecmp. With STCE = 1 the S handler writes it on U's behalf and
            // STI is taken on the sret, so only cp_trigger_sti_sstc_tsbi records it.
            // With STCE = 0 the S handler cannot write stimecmp either (it is not accessible in S),
            // so the generator skips U-mode STCE = 0; Interrupts_Sm_cg covers it from M-mode.
            ignore_bins u_min = binsof(priv_mode_s_maybevs_u_maybevu) intersect {3'b000, 3'b101, 3'b100} && binsof(stimecmp_max_min.min);
        }
        cp_trigger_sti_sstc_tsbi: cross tsbi_return_sret, menvcfg_stce_one, stimecmp_min, sstatus_sie_on_return, sie_ones, mideleg_s_ones, stvec_both;
        `ifdef H_SUPPORTED
            // vstimecmp = 0 raises VSTI in HS-mode or, delegated by hideleg, STI in VS-mode
            cp_trigger_vsti_sstc:      cross priv_mode_hs, vstimecmp_min, menvcfg_stce_one, henvcfg_stce_one, hie_vstie_one, hideleg_vstip;
            cp_trigger_vsti_sstc_vs:   cross priv_mode_vs, csrw_stimecmp_zero, menvcfg_stce_one, henvcfg_stce_one, hie_vstie_one, hideleg_vstip;
            // Taken on the mret into U-mode or VU-mode. U-mode does not take VSTI when hideleg delegates it.
            cp_trigger_vsti_sstc_tsbi: cross mret_to_u_vu, vstimecmp_min, menvcfg_stce_one, henvcfg_stce_one, hie_vstie_one, hideleg_vstip;
            // time + htimedelta reaches a nonzero vstimecmp. HS-mode takes VSTI (pos, hideleg.VSTI = 0), or VS-mode
            // takes STI (neg, hideleg.VSTI = 1).
            cp_trigger_vsti_htimedelta: cross priv_mode_hs, htimedelta_vstimecmp, menvcfg_stce_one, henvcfg_stce_one, hie_vstie_one;
        `endif
    `endif

    // One interrupt enabled, and that interrupt pending
    cp_enable_one:              cross priv_mode_s_maybevs_u_maybevu, mideleg_s_ones, sstatus_sie_one, walking_sie_one, sip_matches_sie_one {
        // STI and LCOFI are raised through T-SBI by RVTEST_SET_STIME_INT and RVTEST_SET_LCOFI_INT,
        // so with their enable set they are taken on the xret and covered by cp_enable_one_tsbi
        `ifdef UDB_STI_INTR_IMPL
            ignore_bins sti_tsbi = binsof(walking_sie_one.stie); // taken on the T-SBI xret: cp_enable_one_tsbi
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            ignore_bins lcofi_tsbi = binsof(walking_sie_one.lcofie); // taken on the T-SBI xret: cp_enable_one_tsbi
        `endif
        `ifdef H_SUPPORTED
            // Below HS the VS-level interrupts are raised through T-SBI (hvip): cp_enable_one_tsbi
            ignore_bins vs_ints_tsbi = binsof(priv_mode_s_maybevs_u_maybevu) intersect {3'b000, 3'b101, 3'b100} &&
                                       (binsof(walking_sie_one.vseie) || binsof(walking_sie_one.vstie) || binsof(walking_sie_one.vssie));
        `endif
    }
    // sstatus_sie_on_return_one also keeps out the U-mode path's mret into the S handler, which
    // runs with SIE = 0.
    cp_enable_one_tsbi:         cross tsbi_return, mideleg_s_ones, sstatus_sie_on_return_one, walking_sie_one, sip_matches_sie_one {
        // SSI and SEI come from the platform interrupt controller, written from the test mode itself
        `ifdef UDB_SSI_INTR_IMPL
            ignore_bins platform_ssi = binsof(walking_sie_one.ssie);
        `endif
        `ifdef UDB_SEI_INTR_IMPL
            ignore_bins platform_sei = binsof(walking_sie_one.seie);
        `endif
        `ifdef H_SUPPORTED
            // S writes hvip directly, so its VS-level interrupts are taken in S (cp_enable_one)
            ignore_bins s_writes_hvip = binsof(tsbi_return.S_mode) &&
                                        (binsof(walking_sie_one.vseie) || binsof(walking_sie_one.vstie) || binsof(walking_sie_one.vssie));
        `endif
    }

    cp_enable_zero:             cross priv_mode_s_maybevs_u_maybevu, mideleg_s_ones, sstatus_sie_one, walking_sie_zero, sip_matches_sie_zero;
    // In VS-mode and VU-mode, hideleg delegates a VS-level interrupt, vsstatus.SIE = 1, and the vsie (hie) bit of
    // the interrupt is clear. The interrupt is not taken. Bins: {delegated, disabled interrupt}
    `ifdef H_SUPPORTED
        walking_sie_zero_vs: coverpoint {(((~get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0]) & get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HIDELEG)[15:0] & 16'h0444) != 16'h0),
                                         ((~get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0]) & `INTR_BELOW_M)} {
            bins vseie = {17'h10400};
            bins vstie = {17'h10040};
            bins vssie = {17'h10004};
        }
        cp_enable_zero_vs:      cross priv_mode_vs_vu, mideleg_s_ones, vsstatus_sie_on, walking_sie_zero_vs, sip_matches_sie_zero;
    `endif

    // The pair is raised with sie = 0, then sie is written. S writes sie directly, so the higher
    // priority interrupt is taken on that csrw. U writes sie through T-SBI, so it is taken on the
    // sret out of the S handler and recorded by the _tsbi crosses.
    cp_priority_sip:            cross priv_mode_s_maybevs_u_maybevu, sstatus_sie_one, mideleg_s_ones, sie_ones, sip_pairs_one_csr {
        // U, VS, and VU write sie through T-SBI: cp_priority_sip_tsbi
        ignore_bins tsbi = binsof(priv_mode_s_maybevs_u_maybevu) intersect {3'b000, 3'b101, 3'b100};
    }
    cp_priority_sie:            cross priv_mode_s_maybevs_u_maybevu, sstatus_sie_one, mideleg_s_ones, sip_all_ones, sie_pairs_one_csr {
        // U, VS, and VU write sie through T-SBI: cp_priority_sie_tsbi
        ignore_bins tsbi = binsof(priv_mode_s_maybevs_u_maybevu) intersect {3'b000, 3'b101, 3'b100};
    }
    cp_priority_sip_tsbi:       cross tsbi_return_sret, mideleg_s_ones, sie_ones, sip_pairs;
    cp_priority_sie_tsbi:       cross tsbi_return_sret, mideleg_s_ones, sip_all_ones, sie_pairs;
    // S-mode enables a split pair with a T-SBI write of mie, so the interrupt is taken on the mret.
    // SIE = 1 excludes the mret into the S-mode handler for U, VS, and VU tests, which has SIE = 0.
    `ifdef H_SUPPORTED
        cp_priority_sip_split_tsbi: cross tsbi_return_mret, sstatus_sie_on_return_one, mideleg_s_ones, sie_ones, sip_pairs_split;
        cp_priority_sie_split_tsbi: cross tsbi_return_mret, sstatus_sie_on_return_one, mideleg_s_ones, sip_all_ones, sie_pairs_split;
    `endif
    // One interrupt pending and enabled in sie (or hie) but masked by SIE = 0. An sret to HS-mode with
    // SPIE = 1 enables it, so it is taken on the sret; with SPIE = 0 it stays masked.
    cp_xret_same_mode:          cross priv_mode_hs, sret_to_hs, sstatus_sie_zero, sstatus_spie, mideleg_s_ones, walking_sie_one, sip_matches_sie_one;
    // Two interrupts pending and enabled in sie (or hie) but masked by SIE = 0, which a csrsi then sets
    cp_priority_sstatus:        cross priv_mode_hs, csrsi_sstatus_sie, sstatus_sie_zero, mideleg_s_ones, sie_ones, sip_adjacent_pairs;
    // With SIE = 1 and hie = 1s, a VS-level interrupt pending but delegated to VS is taken in HS-mode on
    // the write that clears its hideleg bit
    `ifdef H_SUPPORTED
        cp_undeleg_hideleg:     cross priv_mode_hs, sstatus_sie_one, hie_ones, hideleg_undelegates_pending;
    `endif
    // cp_vs_enable_immediate: VS-mode's own instruction enables a pending VS-level interrupt that hideleg delegates.
    // The trace logs VS-mode CSR accesses under the S-level numbers, so vsstatus and mie hold HS-mode's writes.
    `ifdef H_SUPPORTED
        `define VS_SIE_BEFORE get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[1]
        `define VS_PENDING (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & \
                            get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HIDELEG)[15:0] & 16'h0444)
        vs_enable_insn: coverpoint ins.current.insn {
            wildcard bins csrs_sstatus_sie = {CSRRS} iff (ins.current.insn[31:20] == CSR_SSTATUS && ins.current.rs1_val[1] &&
                                                          !`VS_SIE_BEFORE);
            // The vsie bit written, one below its hie bit, enables the pending delegated interrupt
            wildcard bins csrs_sie = {CSRRS} iff (ins.current.insn[31:20] == CSR_SIE && `VS_SIE_BEFORE &&
                                                  ((ins.current.rs1_val[15:0] << 1) & ~get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIE)[15:0] &
                                                   `VS_PENDING) != 0);
            // sret to the next instruction in VS-mode (SPP = S) with SIE = 0, SPIE = 1 and the interrupt enabled in hie.
            // Trap handlers' srets return elsewhere.
            bins sret_spie = {SRET} iff (!`VS_SIE_BEFORE && get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[5] &&
                                         get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[8] &&
                                         get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SEPC) == ins.current.pc_rdata + 4 &&
                                         (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIE)[15:0] & `VS_PENDING) != 0);
        }
        vsstatus_sie_one: coverpoint `VS_SIE_BEFORE {
            bins one = {1};
        }
        `undef VS_SIE_BEFORE
        `undef VS_PENDING
        // hideleg delegates VSSI and hie.VSSIE (vsie.SSIE) is set
        vssi_delegated_enabled: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[2] &
                                            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIE)[2]) {
            bins one = {1};
        }
        cp_vs_enable_immediate:     cross priv_mode_vs, vs_enable_insn, sip_walking_vs;
        // VS-mode sets sip.SSIP (hvip.VSSIP) with VSSI delegated and enabled and vsstatus.SIE = 1: a self-IPI
        cp_vs_enable_immediate_sip: cross priv_mode_vs, csrrs_csrrsi, csr_sip, rs1_ssip, vsstatus_sie_one, vssi_delegated_enabled;
    `endif

    // WFI wakes on the Sstc supervisor timer whether or not SIE is set. Not tested in U-mode: with
    // S-mode implemented, U-mode WFI traps after a bounded time (cp_wfi_timeout). VS-mode WFI waits
    // only with hstatus.VTW = 0; VU-mode WFI never waits.
    `ifdef SSTC_SUPPORTED
        cp_wfi:                 cross priv_mode_s, sstatus_sie, sie_stie_one, mstatus_tw_zero, menvcfg_stce_one, mideleg_s_ones, wfi;
        `ifdef H_SUPPORTED
            cp_wfi_vs:          cross priv_mode_vs, sstatus_sie, sie_stie_one, mstatus_tw_zero, hstatus_vtw_zero, menvcfg_stce_one, mideleg_s_ones, wfi;
            // WFI also wakes up for VSTI (from vstimecmp) when hie.VSTIE = 1. This is true for all values of
            // hideleg.VSTI and of the global interrupt enable of the waiting mode.
            cp_wfi_vsti:        cross priv_mode_hs, sstatus_sie, hideleg_vstip, hie_vstie_one, mstatus_tw_zero, menvcfg_stce_one, henvcfg_stce_one, wfi;
            cp_wfi_vsti_vs:     cross priv_mode_vs, vsstatus_sie, hideleg_vstip, hie_vstie_one, mstatus_tw_zero, hstatus_vtw_zero, menvcfg_stce_one, henvcfg_stce_one, wfi;
        `endif
    `endif

    // mstatus.TW = 1 traps WFI in S and U. U-mode WFI also times out with TW = 0 because S exists.
    cp_wfi_timeout:             cross priv_mode_s_u, sstatus_sie, sie_stie, mstatus_tw_one, wfi;
    cp_wfi_timeout_tw_zero:     cross priv_mode_u, sstatus_sie, sie_stie, mstatus_tw_zero, wfi;
    // In VS-mode, TW = 1 raises illegal instruction whatever VTW is, and TW = 0 with VTW = 1 raises
    // virtual instruction. In VU-mode, TW = 0 raises virtual instruction whatever VTW is.
    `ifdef H_SUPPORTED
        cp_wfi_timeout_vs:          cross priv_mode_vs, sstatus_sie, sie_stie, mstatus_tw_one, hstatus_vtw, wfi;
        cp_wfi_timeout_vs_vtw_one:  cross priv_mode_vs, sstatus_sie, sie_stie, mstatus_tw_zero, hstatus_vtw_one, wfi;
        cp_wfi_timeout_vu:          cross priv_mode_vu, sstatus_sie, sie_stie, mstatus_tw, hstatus_vtw, wfi;
        // Every TW and VTW in VS-mode: the WFI waits with TW = VTW = 0 (cp_wfi_vs, which needs Sstc) and times
        // out otherwise
        `ifdef SSTC_SUPPORTED
            cp_wfi_vs_tw_vtw:       cross priv_mode_vs, sstatus_sie, mstatus_tw, hstatus_vtw, wfi;
        `endif
    `endif

    // Hypervisor interrupt CSRs, sampled in HS-mode, and sip in VS-mode
    `ifdef H_SUPPORTED
        csrr: coverpoint ins.current.insn {
            wildcard bins csrr = {CSRR};
        }
        csrrw: coverpoint ins.current.insn {
            wildcard bins csrrw = {CSRRW};
        }
        csr_hip: coverpoint ins.current.insn[31:20] {
            bins hip = {CSR_HIP};
        }
        csr_hie: coverpoint ins.current.insn[31:20] {
            bins hie = {CSR_HIE};
        }
        // csrw (csrrw) and csrr (csrrs with rs1 = x0)
        csr_rw: coverpoint ins.current.insn[14:12] {
            bins csrrw = {3'b001};
            bins csrrs = {3'b010};
        }
        csr_vsie_vsip: coverpoint ins.current.insn[31:20] {
            bins vsie = {CSR_VSIE};
            bins vsip = {CSR_VSIP};
        }
        // VS-level bits {VSEI, VSTI, VSSI} of hideleg, one bin per combination
        hideleg_vs: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[10],
                                get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[6],
                                get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[2]};
        hideleg_vs_all: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[10],
                                    get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[6],
                                    get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[2]} {
            bins all = {3'b111};
        }
        hip_write: coverpoint ins.current.rs1_val {
            bins ones  = {16'hFFFF};
            bins zeros = {0};
        }
        // mie written 0x444, or 0x1444 when GEILEN > 0 (SGEIE is implementation-defined otherwise)
        mie_444: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIE)[12:0] {
            bins vs = {13'h0444};
            `ifdef RVTEST_SGEI_INTR_IMPL
                bins sgei_vs = {13'h1444};
            `endif
        }
        // cp_sip_vs reads sip with vsstatus.SIE = 0. With SIE = 1, the pending VSSI is taken when VS-mode is
        // entered, and the handler clears vsip.SSIP before the read. cp_trigger_tsbi_vs covers both SIE values.
        vsstatus_sie_zero: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[1] {
            bins zero = {0};
        }
        hvip_vssip: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HVIP)[2] {
            // autofill 0/1
        }
        mip_ssip_one: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIP)[1] {
            bins one = {1};
        }

        // Only hip.VSSIP is writable, and it is an alias of hvip.VSSIP
        cp_hip_write:   cross priv_mode_hs, csrrw, csr_hip, hip_write;
        // hie is a view of mie, including SGEIE when GEILEN > 0
        cp_hie:         cross priv_mode_hs, csrr, csr_hie, mie_444;
        // vsie and vsip: reads and writes for each combination of hideleg.VS*I
        cp_vsip_vsie:   cross priv_mode_hs, csr_rw, csr_vsie_vsip, hideleg_vs;
        // In VS-mode, sip is vsip: it shows hvip.VSSIP when delegated and never the HS-level sip.SSIP
        `ifdef UDB_SSI_INTR_IMPL
            cp_sip_vs:      cross priv_mode_vs, csrr, csr_sip, vsstatus_sie_zero, hvip_vssip, mip_ssip_one, hideleg_vs_all;
        `endif
    `endif

endgroup

`undef S_SPV
`undef S_SRET_TO
`undef ONE_CSR_PAIR
`undef S_PAIR
`undef S_PAIR_OK
`undef S_PAIR_NOW

`endif // S_SUPPORTED

`ifndef EXCLUDE_SM

// Classify mideleg for mideleg_both: 1 when every implemented S-level interrupt is delegated, 0 when
// no S- or M-level interrupt is, and 2 otherwise. H hardwires the VS bits to 1, so they are not checked.
function automatic logic [1:0] interrupts_mideleg_class(logic [15:0] mideleg);
    if ((mideleg & `INTR_S_LEVEL) == `INTR_S_LEVEL) return 2'd1;
    if ((mideleg & (`INTR_S_LEVEL | 16'h0888)) == 16'h0) return 2'd0;
    return 2'd2;
endfunction

covergroup Interrupts_Sm_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints

    // Status fields use SAMPLE_BEFORE: the CSR values after an instruction include the updates of a
    // trap taken on it. mip uses SAMPLE_AFTER: the instruction that raises an interrupt shows the new
    // pending bit only in its after values.
    mstatus_mie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mie")[0] {
        // autofill 0/1
    }
    mstatus_mie_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mie")[0] {
        bins one = {1};
    }
    mstatus_mie_zero: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mie")[0] {
        bins zero = {0};
    }
    mstatus_sie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "sie")[0] {
        bins zero = {0};
        `ifdef S_SUPPORTED
            bins one = {1}; // SIE is read-only zero without S
        `endif
    }
    mstatus_tw: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tw")[0] {
        bins zero = {0};
        `ifdef U_SUPPORTED
            bins one = {1}; // TW is read-only zero without a mode below M
        `endif
    }
    mstatus_tw_zero: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tw")[0] {
        bins zero = {0}; // WFI is permitted outside M-mode
    }
    `ifdef U_SUPPORTED
        mstatus_tw_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tw")[0] {
            bins one = {1}; // WFI outside M-mode traps after the implementation-defined timeout
        }
    `endif
    `ifdef H_SUPPORTED
        // hstatus.VTW: with mstatus.TW = 0, VS-mode WFI raises virtual instruction after a bounded time when set
        hstatus_vtw: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtw")[0] {
            // autofill 0/1
        }
        hstatus_vtw_zero: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtw")[0] {
            bins zero = {0};
        }
        hstatus_vtw_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtw")[0] {
            bins one = {1};
        }
    `endif

    // mideleg written all 0s or all 1s in every delegable field.
    // Without S, mideleg does not exist. The coverpoint then has one bin that is always hit, so the
    // crosses below do not change.
    `ifdef S_SUPPORTED
        // Sail does not let M-level interrupts be delegated (mideleg MEI, MTI, and MSI stay 0),
        // so bits 11, 7, and 3 are don't care in ones.
        mideleg_both: coverpoint interrupts_mideleg_class(get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIDELEG)[15:0]) {
            bins ones  = {2'd1}; // every implemented S-level interrupt (LCOFI, SEI, STI, SSI) delegated
            bins zeros = {2'd0};
        }
    `else
        mideleg_both: coverpoint 1'b1 {
            bins no_mideleg = {1'b1};
        }
    `endif

    // mideleg written all 0s. Bits 12, 10, 6, and 2 are don't care because H hardwires them to 1.
    // Without S, mideleg does not exist. The coverpoint then has one bin that is always hit, so the
    // crosses below do not change.
    `ifdef S_SUPPORTED
        mideleg_zeros: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIDELEG)[15:0] {
            wildcard bins zeros = {16'b??0?0?0?0?0?0?0?};
        }
    `else
        mideleg_zeros: coverpoint 1'b1 {
            bins no_mideleg = {1'b1};
        }
    `endif

    // mideleg delegates exactly one interrupt of the pending mip pair and nothing else.
    // x & -x keeps the lowest set bit; x & (x-1) clears it, leaving the higher bit of the pair.
    `ifdef S_SUPPORTED
        mideleg_one_of_mip_pair: coverpoint
            (((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIDELEG)[15:0] & `INTR_S_LEVEL) ==
              ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_S_LEVEL) & -(get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_S_LEVEL))) ? 2'd1 :
             ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIDELEG)[15:0] & `INTR_S_LEVEL) ==
              ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_S_LEVEL) & ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_S_LEVEL) - 16'd1))) ? 2'd2 : 2'd0) {
            bins lower_delegated  = {2'd1};
            bins higher_delegated = {2'd2};
        }
    `endif

    // mie written all 1s: every enable bit the config supports is set
    mie_ones: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_ALL) == `INTR_ALL) {
        bins ones = {1'b1};
    }

    mie_mtie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE, "mtie")[0] {
        bins zero = {1'b0};
        `ifdef UDB_MTI_INTR_IMPL
            bins one = {1'b1}; // MTIE is read-only zero without MTI
        `endif
    }

    `ifdef UDB_MTI_INTR_IMPL
        mie_mtie_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE, "mtie")[0] {
            bins one = {1'b1};
        }
    `endif

    // Exactly one interrupt enabled. Each bin requires mie[15:0] to contain exactly one supported
    // interrupt-enable bit and no other set bits.
    walking_mie_one: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] {
        `ifdef UDB_MEI_INTR_IMPL
            bins meie = {16'h0800};
        `endif
        `ifdef UDB_MTI_INTR_IMPL
            bins mtie = {16'h0080};
        `endif
        `ifdef UDB_MSI_INTR_IMPL
            bins msie = {16'h0008};
        `endif
        `ifdef S_SUPPORTED
            `ifdef UDB_SEI_INTR_IMPL
                bins seie = {16'h0200};
            `endif
            `ifdef UDB_STI_INTR_IMPL
                bins stie = {16'h0020};
            `endif
            `ifdef UDB_SSI_INTR_IMPL
                bins ssie = {16'h0002};
            `endif
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            bins lcofie = {16'h2000};
        `endif
        `ifdef H_SUPPORTED
            bins vseie = {16'h0400};
            bins vstie = {16'h0040};
            bins vssie = {16'h0004};
        `endif
    }

    // Every interrupt enabled except one: the complement of mie, masked to the bits this config
    // supports, is one-hot. The bin names the single interrupt left disabled.
    walking_mie_zero: coverpoint ((~get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0]) & `INTR_ALL) {
        `ifdef UDB_MEI_INTR_IMPL
            bins meie = {16'h0800};
        `endif
        `ifdef UDB_MTI_INTR_IMPL
            bins mtie = {16'h0080};
        `endif
        `ifdef UDB_MSI_INTR_IMPL
            bins msie = {16'h0008};
        `endif
        `ifdef S_SUPPORTED
            `ifdef UDB_SEI_INTR_IMPL
                bins seie = {16'h0200};
            `endif
            `ifdef UDB_STI_INTR_IMPL
                bins stie = {16'h0020};
            `endif
            `ifdef UDB_SSI_INTR_IMPL
                bins ssie = {16'h0002};
            `endif
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            bins lcofie = {16'h2000};
        `endif
        `ifdef H_SUPPORTED
            bins vseie = {16'h0400};
            bins vstie = {16'h0040};
            bins vssie = {16'h0004};
        `endif
    }

    // The single enabled interrupt in walking_mie_one is pending
    mip_matches_mie_one: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0]) != 16'h0) {
        bins pending = {1'b1};
    }

    // The single disabled interrupt in walking_mie_zero is pending
    mip_matches_mie_zero: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & ~get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_ALL) != 16'h0) {
        bins pending = {1'b1};
    }

    // Exactly two interrupts enabled: mie masked to the bits this config supports has exactly two
    // bits set. One bin per pair of supported interrupt bits: 3 for M only, 15 for M+S,
    // 21 for M+S+Sscofpmf, 36 for M+S+H, and 45 for M+S+H+Sscofpmf.
    mie_pairs: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] & `INTR_ALL) {
        // The second term keeps only pairs of implemented interrupts
        bins pairs[] = {[0:$]} with ($countones(item) == 2 && (item & ~`INTR_ALL) == 0);
    }

    // One interrupt pending at a time. Bits 15:14, 12, 8, 4, and 0 are don't care because they are
    // either tied to zero or driven by the platform (SGEIP) rather than by the test.
    mip_walking: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] {
        `ifdef UDB_MEI_INTR_IMPL
            wildcard bins meip = {16'b??0?100?000?000?};
        `endif
        `ifdef UDB_MTI_INTR_IMPL
            wildcard bins mtip = {16'b??0?000?100?000?};
        `endif
        `ifdef UDB_MSI_INTR_IMPL
            wildcard bins msip = {16'b??0?000?000?100?};
        `endif
        `ifdef S_SUPPORTED
            `ifdef UDB_SEI_INTR_IMPL
                wildcard bins seip = {16'b??0?001?000?000?};
            `endif
            `ifdef UDB_STI_INTR_IMPL
                wildcard bins stip = {16'b??0?000?001?000?};
            `endif
            `ifdef UDB_SSI_INTR_IMPL
                wildcard bins ssip = {16'b??0?000?000?001?};
            `endif
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            wildcard bins lcofip = {16'b??1?000?000?000?};
        `endif
        `ifdef H_SUPPORTED
            wildcard bins vseip = {16'b??0?010?000?000?};
            wildcard bins vstip = {16'b??0?000?010?000?};
            wildcard bins vssip = {16'b??0?000?000?010?};
        `endif
    }

    // mip_walking split by the mode that takes the interrupt. The value is {INT_TO_VS, mip}.
    // mip_walking_hs has the interrupts that do not go to VS-mode. With H, mip_walking_vs has the VS-level
    // interrupts that hideleg delegates to VS-mode. cp_trigger_vs and cp_trigger_tsbi_vs cross them with
    // vsstatus.SIE and vstvec.MODE. Only VS-mode (with vsstatus.SIE = 1) and VU-mode take them.
    mip_walking_hs: coverpoint {`INT_TO_VS, get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0]} {
        `ifdef UDB_MEI_INTR_IMPL
            wildcard bins meip = {17'b0_??0?100?000?000?};
        `endif
        `ifdef UDB_MTI_INTR_IMPL
            wildcard bins mtip = {17'b0_??0?000?100?000?};
        `endif
        `ifdef UDB_MSI_INTR_IMPL
            wildcard bins msip = {17'b0_??0?000?000?100?};
        `endif
        `ifdef S_SUPPORTED
            `ifdef UDB_SEI_INTR_IMPL
                wildcard bins seip = {17'b0_??0?001?000?000?};
            `endif
            `ifdef UDB_STI_INTR_IMPL
                wildcard bins stip = {17'b0_??0?000?001?000?};
            `endif
            `ifdef UDB_SSI_INTR_IMPL
                wildcard bins ssip = {17'b0_??0?000?000?001?};
            `endif
        `endif
        `ifdef SSCOFPMF_SUPPORTED
            wildcard bins lcofip = {17'b0_??1?000?000?000?};
        `endif
        `ifdef H_SUPPORTED
            wildcard bins vseip = {17'b0_??0?010?000?000?};
            wildcard bins vstip = {17'b0_??0?000?010?000?};
            wildcard bins vssip = {17'b0_??0?000?000?010?};
        `endif
    }
    `ifdef H_SUPPORTED
        mip_walking_vs: coverpoint {`INT_TO_VS, get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0]} {
            wildcard bins vseip_vs = {17'b1_??0?010?000?000?};
            wildcard bins vstip_vs = {17'b1_??0?000?010?000?};
            wildcard bins vssip_vs = {17'b1_??0?000?000?010?};
        }
        vsstatus_sie: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[1] {
            // autofill 0/1
        }
        vstvec_both: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTVEC)[1:0] {
            `ifdef UDB_VSTVEC_MODES_0
                bins direct = {2'b00};
            `endif
            `ifdef UDB_VSTVEC_MODES_1
                bins vector = {2'b01};
            `endif
        }
    `endif

    // Two interrupts pending at once: mip masked to the bits this config supports has exactly two
    // bits set. One bin per pair of supported interrupt bits: 3 for M only, 15 for M+S,
    // 21 for M+S+Sscofpmf, 36 for M+S+H, and 45 for M+S+H+Sscofpmf.
    mip_pairs: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_ALL) {
        // The second term keeps only pairs of implemented interrupts
        bins pairs[] = {[0:$]} with ($countones(item) == 2 && (item & ~`INTR_ALL) == 0);
    }

    // Exactly two S-level interrupts pending, and no M-level or VS-level interrupts
    `ifdef S_SUPPORTED
        mip_pairs_noh: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_S_LEVEL) {
            bins pairs[] = {[0:$]} with ($countones(item) == 2 && (item & ~`INTR_S_LEVEL) == 0);
        }
    `endif

    // Every interrupt pending at once: every pending bit the config supports is set
    mip_all_ones: coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_ALL) == `INTR_ALL) {
        bins ones = {1'b1};
    }

    mtvec_both: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MTVEC, "mode")[1:0] {
        `ifdef UDB_MTVEC_MODES_0
            bins direct = {2'b00};
        `endif
        `ifdef UDB_MTVEC_MODES_1
            bins vector = {2'b01};
        `endif
    }

    csrrs: coverpoint ins.current.insn {
        wildcard bins csrrs = {CSRRS};
    }
    csrrc: coverpoint ins.current.insn {
        wildcard bins csrrc = {CSRRC};
    }

    // Building blocks for the software writes to mip.SSIP, mip.SEIP, and sip.SSIP
    `ifdef S_SUPPORTED
        csr_mip: coverpoint ins.current.insn[31:20] {
            bins mip = {CSR_MIP};
        }
        csr_sip: coverpoint ins.current.insn[31:20] {
            bins sip = {CSR_SIP};
        }
        // SSIP fits in the 5-bit immediate, so csrrsi writes the value in insn[19:15] instead of rs1
        csrrs_csrrsi: coverpoint ins.current.insn {
            wildcard bins csrrs_csrrsi = {CSRRS, CSRRSI};
        }
        rs1_ssip: coverpoint (ins.current.insn[14] ? XLEN'(ins.current.insn[19:15]) : ins.current.rs1_val) {
            bins ssip = {'h2};
        }
        rs1_seip: coverpoint ins.current.rs1_val {
            bins seip = {'h200};
        }
        // sip.SSIP is read-only zero unless SSI is delegated
        `ifdef UDB_SSI_INTR_IMPL
            mideleg_ssi_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIDELEG, "ssip")[0] {
                bins one = {1'b1};
            }
        `endif
    `endif

    // Building blocks for the Sstc crosses, which check writes to mip.STIP
    `ifdef SSTC_SUPPORTED
        // STCE set, so stimecmp drives STIP and writes to mip.STIP are ignored
        // STCE is menvcfg bit 63, which lands in the high half of the CSR when MXLEN is 32
        `ifdef UDB_MXLEN_64
            menvcfg_stce_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "stce")[0] {
                bins one = {1};
            }
            menvcfg_stce: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "stce")[0] {
                // autofill 0/1
            }
        `else
            menvcfg_stce_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFGH, "stce")[0] {
                bins one = {1};
            }
            menvcfg_stce: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFGH, "stce")[0] {
                // autofill 0/1
            }
        `endif

        // stimecmp written to its minimum or maximum. csr elements are XLEN wide, so on RV32 the
        // 64 bit value is the high and low halves concatenated.
        `ifdef UDB_MXLEN_64
            stimecmp_max_min: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STIMECMP) {
                bins min = {'0};
                bins max = {'1};
            }
        `else
            stimecmp_max_min: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STIMECMPH), get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STIMECMP)} {
                bins min = {'0};
                bins max = {'1};
            }
        `endif
        write_mip: coverpoint ins.current.insn[31:20] {
            bins write_STIP = {CSR_MIP};
        }
        rs1_STIP: coverpoint ins.current.rs1_val {
            bins stip = {'h20};
        }

        // cp_trigger_vsti_sstc: vstimecmp written to its minimum, as stimecmp_min, with henvcfg.STCE = 1,
        // hie.VSTIE = 1 and hideleg.VSTI = 0/1
        `ifdef H_SUPPORTED
            `ifdef UDB_MXLEN_64
                vstimecmp_min: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTIMECMP) {
                    bins min = {'0};
                }
            `else
                vstimecmp_min: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTIMECMPH), get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTIMECMP)} {
                    bins min = {'0};
                }
            `endif
            `ifdef UDB_MXLEN_64
                henvcfg_stce_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HENVCFG, "stce")[0] {
                    bins one = {1};
                }
            `else
                henvcfg_stce_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HENVCFGH, "stce")[0] {
                    bins one = {1};
                }
            `endif
            hideleg_vstip: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG, "vstip")[0] {
                // autofill 0/1
            }
            hie_vstie_one: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIE, "vstie")[0] {
                bins one = {1};
            }
        `endif

    `endif
    mie_zeros: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIE)[15:0] {
        wildcard bins zeros = {16'b????0?0?0?0?0?0?};
    }
    wfi: coverpoint ins.current.insn {
        bins wfi = {WFI};
    }

    // Interrupts raised through T-SBI fire right after the mret back to S/U/VS/VU, so they are recorded
    // on the mret. Before the mret, MPP (and with H, MPV) holds the mode it returns to and MPIE the MIE
    // it restores.
    mret_insn: coverpoint ins.current.insn {
        bins mret = {MRET};
    }
    `ifdef U_SUPPORTED
        mstatus_mpv_mpp: coverpoint {`INT_MPV, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]} {
            `ifdef S_SUPPORTED
                bins S_mode = {3'b001};
            `endif
            bins U_mode = {3'b000};
            `ifdef H_SUPPORTED
                bins VS_mode = {3'b101};
                bins VU_mode = {3'b100};
            `endif
        }
    `endif
    mstatus_mpie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpie")[0] {
        // autofill 0/1
    }
    // cp_xret_same_mode: mret back to M-mode, which restores MIE from MPIE
    mstatus_mpp_m: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0] {
        bins M_mode = {2'b11};
    }
    // cp_priority_mstatus: a csrsi that sets mstatus.MIE
    csrsi_mstatus_mie: coverpoint ins.current.insn {
        wildcard bins csrsi = {CSRRSI} iff (ins.current.insn[31:20] == CSR_MSTATUS && ins.current.insn[18]);
    }
    // Two interrupts pending that are adjacent among the types the test raises, in the order M-mode takes them:
    // MEI, MSI, MTI, SEI, SSI, STI, LCOFI
    mip_adjacent_pairs: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_ALL) {
        bins pairs[] = {16'h0808, 16'h0088, 16'h0280, 16'h0202, 16'h0022, 16'h2020} with ((item & ~`INTR_ALL) == 0);
    }
    // cp_undeleg_mideleg: a write that clears the mideleg bit of a pending S-level interrupt.
    // The bin names that interrupt.
    `ifdef S_SUPPORTED
        mideleg_undelegates_pending: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIDELEG)[15:0] &
                                                 ~get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIDELEG)[15:0] &
                                                 get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0] & `INTR_S_LEVEL) {
            `ifdef UDB_MIDELEG_DELEGATABLE_9
                bins seip = {16'h0200};
            `endif
            `ifdef UDB_MIDELEG_DELEGATABLE_5
                bins stip = {16'h0020};
            `endif
            `ifdef UDB_MIDELEG_DELEGATABLE_1
                bins ssip = {16'h0002};
            `endif
            `ifdef UDB_MIDELEG_DELEGATABLE_13
                bins lcofip = {16'h2000};
            `endif
        }
    `endif

    // main coverpoints

    cp_trigger:                 cross priv_mode_m_maybes_maybevs_maybeu_maybevu, mip_walking_hs, mstatus_mie, mstatus_sie, mideleg_both, mie_ones, mtvec_both {
        // Below M-mode, an interrupt that the mode cannot raise itself is raised through T-SBI. It is
        // taken on the mret at the end of the T-SBI call, before a test instruction retires, so
        // cp_trigger_tsbi covers it. No mode below M can raise MSI or MTI. They go to M-mode, which is
        // always enabled below M. S-mode can raise SSI and LCOFI through sip, STI through stimecmp
        // when menvcfg.STCE = 1, and MEI and SEI through the interrupt controller. VS-mode and VU-mode
        // are like U-mode.
        ignore_bins tsbi = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b001, 3'b000, 3'b101, 3'b100} &&
                           binsof(mip_walking_hs) intersect {17'h00008, 17'h00080};
        // The bins below name S-level interrupts, so they need S.
        `ifdef S_SUPPORTED
            `ifdef SSCOFPMF_SUPPORTED
                // U-mode has no sip, and in VS-mode sip is vsip, so U, VS, and VU raise LCOFI through T-SBI.
                // sip.LCOFIP is an alias of mip.LCOFIP only when mideleg.LCOFI = 1, so S-mode cannot raise
                // an LCOFI that is not delegated.
                ignore_bins lcofi_u_has_no_sip = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b000, 3'b101, 3'b100} &&
                                                 binsof(mip_walking_hs.lcofip);
                ignore_bins lcofi_needs_mideleg = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b001} &&
                                                  binsof(mip_walking_hs.lcofip) && binsof(mideleg_both.zeros);
            `endif
            // sip.STIP is read-only and U-mode cannot write stimecmp, so U, VS, and VU raise STI through T-SBI
            `ifdef UDB_STI_INTR_IMPL
                ignore_bins u_cannot_raise_sti = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b000, 3'b101, 3'b100} &&
                                                 binsof(mip_walking_hs.stip);
            `endif
        `endif
        `ifdef H_SUPPORTED
            // Only M-mode and HS-mode can write hvip. Below HS-mode, the VS-level interrupts are raised
            // through T-SBI and taken on the mret.
            ignore_bins vs_ints_tsbi = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b000, 3'b101, 3'b100} &&
                                       (binsof(mip_walking_hs.vseip) || binsof(mip_walking_hs.vstip) || binsof(mip_walking_hs.vssip));
        `endif
    }
    // M-mode or HS-mode with a pending VS-level interrupt that hideleg delegates. Neither mode takes it.
    // Below HS-mode, the interrupt is raised through T-SBI (cp_trigger_tsbi_vs).
    `ifdef H_SUPPORTED
        cp_trigger_vs:          cross priv_mode_m_s, mip_walking_vs, mstatus_mie, vsstatus_sie, mideleg_both, mie_ones, vstvec_both;
    `endif
    // In VS-mode and VU-mode, the SIE bit of the mode that does not take a VS-level interrupt has no effect.
    // When HS-mode takes the interrupt, this bit is vsstatus.SIE. When hideleg delegates the interrupt to VS-mode,
    // this bit is mstatus.SIE. The crosses cover all four values of the two SIE bits for each VS-level interrupt.
    // They sample on the mret into the mode. The mret does not change either bit.
    `ifdef H_SUPPORTED
        mstatus_mpv_mpp_virt: coverpoint {`INT_MPV, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]} {
            bins VS_mode = {3'b101};
            bins VU_mode = {3'b100};
        }
        mip_walking_vsi_hs: coverpoint {`INT_TO_VS, get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[15:0]} {
            wildcard bins vseip = {17'b0_??0?010?000?000?};
            wildcard bins vstip = {17'b0_??0?000?010?000?};
            wildcard bins vssip = {17'b0_??0?000?000?010?};
        }
        cp_trigger_tsbi_other_sie:      cross priv_mode_m, mret_insn, mstatus_mpv_mpp_virt, mip_walking_vsi_hs, mstatus_sie, vsstatus_sie;
        cp_trigger_tsbi_vs_other_sie:   cross priv_mode_m, mret_insn, mstatus_mpv_mpp_virt, mip_walking_vs, vsstatus_sie, mstatus_sie;
    `endif
    // Every interrupt taken into M-mode from M-mode writes mtinst = 0. The trigger cases preload mtinst with a
    // nonzero value, and the trap record checks it afterwards. Below M-mode the T-SBI ecall that enters the
    // mode writes mtinst itself, so only M-mode is crossed.
    `ifdef H_SUPPORTED
        mtinst_nonzero: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MTINST) != 0) {
            bins nonzero = {1};
        }
        cp_trigger_mtinst:      cross priv_mode_m, mip_walking, mstatus_mie_one, mideleg_zeros, mtinst_nonzero;
    `endif
    `ifdef U_SUPPORTED
        cp_trigger_tsbi:        cross priv_mode_m, mret_insn, mstatus_mpv_mpp, mip_walking_hs, mstatus_mpie, mstatus_sie, mideleg_both, mie_ones, mtvec_both {
            `ifdef H_SUPPORTED
                // HS-mode writes hvip itself, so its VS-level interrupts are never pending at an mret
                ignore_bins hs_writes_hvip = binsof(mstatus_mpv_mpp.S_mode) &&
                                             (binsof(mip_walking_hs.vseip) || binsof(mip_walking_hs.vstip) || binsof(mip_walking_hs.vssip));
            `endif
            // T-SBI cannot raise MEI. The test raises it through the interrupt controller in its own
            // mode, so MEI is never pending at an mret. T-SBI can raise every other interrupt for both
            // mideleg values. It writes mip for SEI, LCOFI, and SSI when the DUT does not define
            // RVMODEL_SET_SSW_INT. cp_trigger covers SSI and LCOFI that S-mode raises itself.
            ignore_bins mei_has_no_mip_write = binsof(mip_walking_hs) intersect {17'h00800};
        }
        // The mret does not change vsstatus.SIE. HS-mode writes hvip itself, so only U, VS, and VU tests
        // raise a delegated VS-level interrupt through T-SBI.
        `ifdef H_SUPPORTED
            mstatus_mpv_mpp_below_hs: coverpoint {`INT_MPV, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]} {
                bins U_mode = {3'b000};
                bins VS_mode = {3'b101};
                bins VU_mode = {3'b100};
            }
            cp_trigger_tsbi_vs: cross priv_mode_m, mret_insn, mstatus_mpv_mpp_below_hs, mip_walking_vs, mstatus_mpie, vsstatus_sie, mideleg_both, mie_ones, vstvec_both;
        `endif
    `endif

    // Writes of S-level pending bits, so they need S. M-mode writes mip directly, and lower modes write
    // it through T-SBI. cp_trigger_reg_sip_ssip is an S-mode write of sip.SSIP, which is writable only
    // when mideleg.SSI = 1. mstatus.MIE has no effect in S-mode, so it is not crossed.
    `ifdef S_SUPPORTED
        `ifdef UDB_SSI_INTR_IMPL
            cp_trigger_reg_mip_ssip: cross csrrs_csrrsi, csr_mip, rs1_ssip, mstatus_mie, mstatus_sie, mideleg_both, mie_ones, mtvec_both;
            cp_trigger_reg_sip_ssip: cross csrrs_csrrsi, csr_sip, rs1_ssip, mstatus_sie, mideleg_ssi_one, mie_ones, mtvec_both;
        `endif
        `ifdef UDB_SEI_INTR_IMPL
            cp_trigger_reg_mip_seip: cross csrrs, csr_mip, rs1_seip, mstatus_mie, mstatus_sie, mideleg_both, mie_ones, mtvec_both;
        `endif
    `endif
    `ifdef SSTC_SUPPORTED
        cp_trigger_sti_sstc:    cross priv_mode_m_maybes_maybevs_maybeu_maybevu, menvcfg_stce, mstatus_mie, mstatus_sie, mie_ones, mideleg_both, mtvec_both, stimecmp_max_min {
            // U-mode cannot write stimecmp, so its STCE = 1 STI fires on the T-SBI mret and only
            // cp_trigger_sti_sstc_tsbi records it.
            ignore_bins tsbi = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b000, 3'b101, 3'b100} && binsof(menvcfg_stce) intersect {1} &&
                               binsof(stimecmp_max_min.min);
        }
        `ifdef U_SUPPORTED
            // Overlaps cp_trigger_sti_sstc except for U-mode with STCE = 1 and stimecmp = 0.
            cp_trigger_sti_sstc_tsbi: cross priv_mode_m, mret_insn, mstatus_mpv_mpp, menvcfg_stce, mstatus_mpie, mstatus_sie, mie_ones, mideleg_both, mtvec_both, stimecmp_max_min {
                `ifdef S_SUPPORTED
                    // With STCE = 1, S-mode writes stimecmp itself, so T-SBI does not raise STI for S-mode
                    ignore_bins s_writes_stimecmp = binsof(mstatus_mpv_mpp.S_mode) && binsof(menvcfg_stce) intersect {1} &&
                                                    binsof(stimecmp_max_min.min);
                `endif
            }
        `endif
        `ifdef H_SUPPORTED
            // M-mode writes vstimecmp = 0. This raises VSTI in HS-mode, or in VS-mode when hideleg delegates it.
            cp_trigger_vsti_sstc: cross priv_mode_m, vstimecmp_min, menvcfg_stce_one, henvcfg_stce_one, hie_vstie_one, hideleg_vstip;
        `endif
    `endif
    // One interrupt enabled, and that interrupt pending
    cp_enable_one:              cross priv_mode_m_maybes_maybevs_maybeu_maybevu, mideleg_zeros, mstatus_mie_one, walking_mie_one, mip_matches_mie_one {
        // MSI, MTI, STI, and LCOFI are raised through T-SBI in S/U/VS/VU and covered by cp_enable_one_tsbi
        ignore_bins tsbi = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b001, 3'b000, 3'b101, 3'b100} &&
                           binsof(walking_mie_one) intersect {16'h0008, 16'h0080, 16'h0020, 16'h2000};
        `ifdef H_SUPPORTED
            // so are the VS-level interrupts below HS (hvip)
            ignore_bins vs_ints_tsbi = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b000, 3'b101, 3'b100} &&
                                       binsof(walking_mie_one) intersect {16'h0400, 16'h0040, 16'h0004};
        `endif
    }
    `ifdef U_SUPPORTED
        cp_enable_one_tsbi:     cross priv_mode_m, mret_insn, mstatus_mpv_mpp, mideleg_zeros, walking_mie_one, mip_matches_mie_one {
            // As in cp_trigger_tsbi, MEI has no mip write path, so it never sits pending across an mret.
            ignore_bins mei_has_no_mip_write = binsof(walking_mie_one) intersect {16'h0800};
        }
    `endif
    // No _tsbi twin: cp_enable_zero checks that the disabled interrupt does not fire, so the S/U
    // instruction retires with it pending and is observed directly.
    cp_enable_zero:             cross priv_mode_m_maybes_maybevs_maybeu_maybevu, mideleg_zeros, mstatus_mie_one, walking_mie_zero, mip_matches_mie_zero;
    // In S/U/VS/VU, mie and mideleg are written through T-SBI, so the priority interrupts fire right after
    // the mret and are covered by the _tsbi crosses
    cp_priority_mip:            cross priv_mode_m_maybes_maybevs_maybeu_maybevu, mideleg_zeros, mstatus_mie_one, mie_ones, mip_pairs {
        ignore_bins tsbi = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b001, 3'b000, 3'b101, 3'b100};
    }
    cp_priority_mie:            cross priv_mode_m_maybes_maybevs_maybeu_maybevu, mideleg_zeros, mstatus_mie_one, mip_all_ones, mie_pairs {
        ignore_bins tsbi = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b001, 3'b000, 3'b101, 3'b100};
    }
    `ifdef U_SUPPORTED
        cp_priority_mip_tsbi:   cross priv_mode_m, mret_insn, mstatus_mpv_mpp, mideleg_zeros, mie_ones, mip_pairs;
        cp_priority_mie_tsbi:   cross priv_mode_m, mret_insn, mstatus_mpv_mpp, mideleg_zeros, mip_all_ones, mie_pairs;
    `endif
    `ifdef S_SUPPORTED
        cp_priority_mideleg:        cross priv_mode_m_maybes_maybevs_maybeu_maybevu, mstatus_mie_one, mie_ones, mip_pairs_noh, mideleg_one_of_mip_pair {
            ignore_bins tsbi = binsof(priv_mode_m_maybes_maybevs_maybeu_maybevu) intersect {3'b001, 3'b000, 3'b101, 3'b100};
        }
        cp_priority_mideleg_tsbi:   cross priv_mode_m, mret_insn, mstatus_mpv_mpp, mie_ones, mip_pairs_noh, mideleg_one_of_mip_pair;
    `endif
    // One interrupt pending and enabled in mie but masked by MIE = 0. An mret to M-mode with MPIE = 1
    // enables it, so it is taken on the mret; with MPIE = 0 it stays masked.
    cp_xret_same_mode:          cross priv_mode_m, mret_insn, mstatus_mpp_m, mstatus_mie_zero, mstatus_mpie, mideleg_zeros, walking_mie_one, mip_matches_mie_one;
    // Two interrupts pending and enabled in mie but masked by MIE = 0, which a csrsi then sets
    cp_priority_mstatus:        cross priv_mode_m, csrsi_mstatus_mie, mstatus_mie_zero, mideleg_zeros, mie_ones, mip_adjacent_pairs;
    // With MIE = 1 and mie = 1s, an S-level interrupt pending but delegated to S is taken in M-mode on the
    // write that clears its mideleg bit
    `ifdef S_SUPPORTED
        cp_undeleg_mideleg:     cross priv_mode_m, mstatus_mie_one, mie_ones, mideleg_undelegates_pending;
    `endif
    // cp_wfi_m and cp_wfi wait for the machine timer, so they need MTI
    `ifdef UDB_MTI_INTR_IMPL
        cp_wfi_m:               cross priv_mode_m, mstatus_mie, mstatus_tw, wfi, mideleg_zeros;
    `endif

    // cp_wfi: WFI with TW = 0 in the highest mode below M. SM_WFI_PRIV names that mode. When no mode
    // applies, SM_WFI_PRIV is not defined and cp_wfi is left out. Without S, U-mode WFI waits only when
    // WFI_U_MODE allows it. Otherwise it traps at once.
    `ifdef UDB_MTI_INTR_IMPL
        `ifdef S_SUPPORTED
            `define SM_WFI_PRIV priv_mode_s
        `elsif U_SUPPORTED
            `ifdef UDB_WFI_U_MODE
                `define SM_WFI_PRIV priv_mode_u
            `endif
        `endif
    `endif
    `ifdef SM_WFI_PRIV
        cp_wfi:                 cross `SM_WFI_PRIV, mstatus_mie, mie_mtie_one, mstatus_tw_zero, wfi, mideleg_zeros;
    `endif
    // VS-mode WFI waits only with hstatus.VTW = 0; VU-mode WFI never waits. Like cp_wfi, it waits for
    // the machine timer, so it needs MTI.
    `ifdef H_SUPPORTED
        `ifdef UDB_MTI_INTR_IMPL
            cp_wfi_vs:          cross priv_mode_vs, mstatus_mie, mie_mtie_one, mstatus_tw_zero, hstatus_vtw_zero, wfi, mideleg_zeros;
        `endif
        // WFI in M-mode wakes up for VSTI (from vstimecmp) when hie.VSTIE = 1, but M-mode does not take VSTI.
        // This is true for all values of hideleg.VSTI and mstatus.MIE.
        `ifdef SSTC_SUPPORTED
            cp_wfi_vsti_m:      cross priv_mode_m, mstatus_mie, hideleg_vstip, hie_vstie_one, menvcfg_stce_one, henvcfg_stce_one, wfi;
        `endif
    `endif

    // mstatus.TW = 1 traps WFI in every mode below M. With S, cp_wfi_timeout covers S and U. With U and
    // no S, it covers U. U-mode WFI with TW = 0 also traps after a timeout, but only when S is implemented.
    `ifdef S_SUPPORTED
        cp_wfi_timeout:                     cross priv_mode_s_u, mstatus_mie, mie_mtie, mstatus_tw_one, wfi;
        cp_wfi_timeout_tw_zero:             cross priv_mode_u, mstatus_mie, mie_mtie, mstatus_tw_zero, wfi;
    `elsif U_SUPPORTED
        cp_wfi_timeout:                     cross priv_mode_u, mstatus_mie, mie_mtie, mstatus_tw_one, wfi;
    `endif
    // In VS-mode, TW = 1 raises illegal instruction whatever VTW is, and TW = 0 with VTW = 1 raises
    // virtual instruction. In VU-mode, TW = 0 raises virtual instruction whatever VTW is.
    `ifdef H_SUPPORTED
        cp_wfi_timeout_vs:                  cross priv_mode_vs, mstatus_mie, mie_mtie, mstatus_tw_one, hstatus_vtw, wfi;
        cp_wfi_timeout_vs_vtw_one:          cross priv_mode_vs, mstatus_mie, mie_mtie, mstatus_tw_zero, hstatus_vtw_one, wfi;
        cp_wfi_timeout_vu:                  cross priv_mode_vu, mstatus_mie, mie_mtie, mstatus_tw, hstatus_vtw, wfi;
        // Every TW and VTW in VS-mode: the WFI waits with TW = VTW = 0 (cp_wfi_vs) and times out otherwise
        cp_wfi_vs_tw_vtw:                   cross priv_mode_vs, mstatus_mie, mstatus_tw, hstatus_vtw, wfi;
    `endif

    `ifdef SSTC_SUPPORTED // need to modify this one to check more stuff
        cp_write_stip_sstc_csrrs: cross priv_mode_m, menvcfg_stce_one, stimecmp_max_min, csrrs, write_mip, rs1_STIP, mideleg_zeros, mie_zeros;
        cp_write_stip_sstc_csrrc: cross priv_mode_m, menvcfg_stce_one, stimecmp_max_min, csrrc, write_mip, rs1_STIP, mideleg_zeros, mie_zeros;
    `endif

    // mip.SEIP reads the OR of the software bit and the platform's SEI, and csrrs and csrrc write back only the
    // software bit. Tested only when the platform has a supervisor external interrupt controller.
    `ifdef RVMODEL_SEXT_INT_EXTERNAL
        `ifdef UDB_SEI_INTR_IMPL
            csrrs_csrrc: coverpoint ins.current.insn {
                wildcard bins csrrs = {CSRRS};
                wildcard bins csrrc = {CSRRC};
            }
            rs1_zero_ssip: coverpoint ins.current.rs1_val {
                bins zero = {0};
                bins ssip = {'h2};
            }
            mip_seip_one: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIP)[9] {
                bins one = {1};
            }
            cp_mip_seip:    cross priv_mode_m, csrrs_csrrc, csr_mip, rs1_zero_ssip, mip_seip_one, mideleg_zeros, mie_zeros;
        `endif
    `endif

    // Hypervisor interrupt CSRs from M-mode, and interrupt levels in VS and VU modes
    `ifdef H_SUPPORTED
        csrr: coverpoint ins.current.insn {
            wildcard bins csrr = {CSRR};
        }
        csr_mie_mip: coverpoint ins.current.insn[31:20] {
            bins mie = {CSR_MIE};
            bins mip = {CSR_MIP};
        }
        // {hvip.VS*IP == 0x444, hie[12:0]}: hie = 0x444, hie = 0x1444 (SGEIE is writable when GEILEN > 0 and
        // implementation-defined otherwise), or hvip = 0x444 with hie = 0
        alias_setup: coverpoint {(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HVIP)[15:0] & 16'h0444) == 16'h0444,
                                 get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIE)[12:0]} {
            bins hie_444  = {14'h0444};
            `ifdef RVTEST_SGEI_INTR_IMPL
                bins hie_1444 = {14'h1444};
            `endif
            bins hvip_444 = {14'h2000};
        }
        // mie.VS*IE and mie.SGEIE are aliases of hie, and mip.VS*IP reflect hvip
        cp_mie_mip:     cross priv_mode_m, csrr, csr_mie_mip, alias_setup;

        // Enter VS-mode or VU-mode with two or three of MSI (M-level), SSI (delegated to HS-mode by mideleg) and VSSI
        // (delegated to VS-mode by hideleg) pending and enabled, sampled at the T-SBI call: an ecall with
        // a0 = TSBI_GOTO_VSMODE (4) or TSBI_GOTO_VUMODE (5) (CTP abstraction.adoc)
        ecall: coverpoint ins.current.insn {
            bins ecall = {ECALL};
        }
        tsbi_goto_vs_vu: coverpoint ins.prev.x_wdata[10] {
            bins goto_vs = {4};
            bins goto_vu = {5};
        }
        mip_levels: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIP)[3], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIP)[1],
                                get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HVIP)[2]} {
            `ifdef UDB_MSI_INTR_IMPL
                `ifdef UDB_SSI_INTR_IMPL
                    bins m_hs    = {3'b110};
                    bins m_hs_vs = {3'b111};
                `endif
                bins m_vs = {3'b101};
            `endif
            `ifdef UDB_SSI_INTR_IMPL
                bins hs_vs = {3'b011};
            `endif
        }
        mie_levels: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIE)[3], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIE)[1],
                                get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIE)[2]} {
            bins all = {3'b111};
        }
        mideleg_ssi: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIDELEG)[3], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIDELEG)[1]} {
            bins hs = {2'b01};
        }
        hideleg_vssi: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[2] {
            bins vs = {1};
        }
        vsstatus_sie_one: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[1] {
            bins one = {1};
        }
        cp_priority_levels:    cross priv_mode_m, ecall, tsbi_goto_vs_vu, mip_levels, mie_levels, mideleg_ssi, hideleg_vssi,
                                     mstatus_mie_zero, vsstatus_sie_one;
    `endif

endgroup

`ifdef SM_WFI_PRIV
    `undef SM_WFI_PRIV
`endif

`endif // EXCLUDE_SM

// The mode an instruction runs in, or for an mret the mode it returns to: {mret, V, mode}
`define INT_ENTRY ((ins.current.insn == MRET) ? {1'b1, `INT_MPV, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]} : \
                                                {1'b0, ins.prev.mode_virt, ins.prev.mode})

// Guest external interrupts exist when H is implemented with GEILEN > 0 (RVTEST_SGEI_INTR_IMPL, derived_config.svh);
// the DUT then provides RVMODEL_SET/CLR_GUEST_EXT_INT to raise them
`ifdef RVTEST_SGEI_INTR_IMPL

// {old VGEIN == 0, hgeip[old VGEIN], new VGEIN == 0, hgeip[new VGEIN]} for a write of hstatus
`define VGEIN_SWITCH {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS)[17:12] == 0, \
                      ((get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIP) >> get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS)[17:12]) & 1) != 0, \
                      get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HSTATUS)[17:12] == 0, \
                      ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HGEIP) >> get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HSTATUS)[17:12]) & 1) != 0}

// Guest external interrupts taken from HS, U, VS and VU modes, and hgeip, hgeie, hip.SGEIP, hstatus.VGEIN and the SGEI
// priority, sampled in HS-mode
covergroup Interrupts_Sgei_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    csrr : coverpoint ins.current.insn {
        wildcard bins csrr = {CSRR};
    }
    csrrw : coverpoint ins.current.insn {
        wildcard bins csrrw = {CSRRW};
    }
    // csrsi sstatus, SSTATUS_SIE
    set_sie : coverpoint ins.current.insn[31:20] iff (ins.current.insn ==? CSRSI && ins.current.insn[19:15] == 5'd2) {
        bins sstatus = {CSR_SSTATUS};
    }
    hip : coverpoint ins.current.insn[31:20] {
        bins hip = {CSR_HIP};
    }
    hie : coverpoint ins.current.insn[31:20] {
        bins hie = {CSR_HIE};
    }
    sstatus_sie : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS)[1];
    hvip_all : coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HVIP)[10], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HVIP)[6], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HVIP)[2]} {
        bins all = {3'b111};
    }
    hideleg_none : coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[10], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[6], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[2]} {
        bins none = {3'b000};
    }
    sie_ones : coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIE)[9], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIE)[5], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIE)[1]} {
        bins ones = {3'b111};
    }

    sgei_pending : coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIP) & get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIE)) != 0) {
        bins pending = {1};
    }
    hie_write_sgeie : coverpoint ins.current.rs1_val[12];
    hie_1444 : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIE)[12:0] {
        bins sgei_vs = {13'h1444};
    }
    sip_s : coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIP)[9], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIP)[5], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIP)[1]} {
        bins none = {3'b000};
        bins sei  = {3'b100};
        bins sti  = {3'b010};
        bins ssi  = {3'b001};
    }
    mstatus_mpv_mpp_lower : coverpoint {`INT_MPV, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]} {
        bins U_mode  = {3'b000};
        bins VS_mode = {3'b101};
        bins VU_mode = {3'b100};
    }
    // SGEI goes to HS-mode. Sampled at the csrw hie in HS-mode, or at the mret into U-mode, VS-mode or VU-mode.
    cp_trigger_sgei:       cross priv_mode_hs, csrrw, hie, hie_write_sgeie, sstatus_sie, sgei_pending;
    mret_insn : coverpoint ins.current.insn {
        bins mret = {MRET};
    }
    hie_sgeie : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIE)[12];
    cp_trigger_sgei_lower: cross priv_mode_m, mret_insn, mstatus_mpv_mpp_lower, hie_sgeie, sgei_pending;
    // A pending S-level interrupt, or none, is taken before SGEI, which is taken before the VS-level interrupts
    cp_priority_sgei:      cross priv_mode_hs, set_sie, sgei_pending, hie_1444, sie_ones, sip_s, hvip_all, hideleg_none;
    `ifdef SSCOFPMF_SUPPORTED
        sie_lcofie_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIE)[13] {
            bins one = {1};
        }
        // LCOFI is the only S-level interrupt pending
        sip_lcofi : coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIP)[13], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIP)[9],
                                get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIP)[5], get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SIP)[1]} {
            bins lcofi = {4'b1000};
        }
        // SGEI and the VS-level interrupts are taken before LCOFI
        cp_priority_sgei_lcofi: cross priv_mode_hs, set_sie, sgei_pending, hie_1444, sie_lcofie_one, sip_lcofi, hvip_all, hideleg_none;
    `endif

    // Each guest external interrupt i enabled alone, with hgeip = 0, bit i or every implemented bit
    hgeie_bit : coverpoint $clog2(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIE)) iff ($onehot(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIE))) {
        bins b[] = {[1:`UDB_NUM_EXTERNAL_GUEST_INTERRUPTS]};
    }
    // With GEILEN = 1, every implemented bit is bit i, so "all" is the same case as "i"
    hgeip_vs_hgeie : coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIP) == 0 ? 0 : get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIP) == get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIE) ? 1 : 2) {
        bins none = {0};
        bins i    = {1};
        `ifndef UDB_NUM_EXTERNAL_GUEST_INTERRUPTS_1
            bins all = {2};
        `endif
    }
    cp_hgeie: cross priv_mode_hs, csrr, hip, hgeie_bit, hgeip_vs_hgeie;

    // hstatus.VGEIN = i selects hgeip bit i into hip.VSEIP, whatever hgeie holds
    // VGEIN = 0 selects no guest external interrupt: hip.VSEIP = 0 with every implemented hgeip bit set
    vgein : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS)[17:12] {
        bins zero = {0};
        bins b[] = {[1:`UDB_NUM_EXTERNAL_GUEST_INTERRUPTS]};
    }
    hgeip_vs_vgein : coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIP) == 0 ? 0 :
                                 get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIP) == (1 << get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS)[17:12]) ? 1 :
                                 ((get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIP) >> get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS)[17:12]) & 1) != 0 ? 3 : 2) {
        bins none   = {0};
        bins i      = {1};
        bins others = {2};
    }
    // A shift, not a bit select: VGEIN is 6 bits, but hgeie is only 32 bits on RV32
    hgeie_vgein : coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIE) >> get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS)[17:12]) & 1) {
        bins zero = {0};
        bins one  = {1};
    }
    // With VGEIN = 0, hgeip bit 0 is read-only zero, so every pending bit is one of the "others"
    cp_trigger_vsei_hgeip: cross priv_mode_hs, csrr, hip, vgein, hgeip_vs_vgein, hgeie_vgein {
        ignore_bins vgein_zero = binsof(vgein.zero) && (binsof(hgeip_vs_vgein.none) || binsof(hgeip_vs_vgein.i) ||
                                                        binsof(hgeie_vgein) intersect {1});
        // With GEILEN = 1 there is no implemented bit other than i, so "others" is the same case as "none"
        `ifdef UDB_NUM_EXTERNAL_GUEST_INTERRUPTS_1
            ignore_bins no_others = !binsof(vgein.zero) && binsof(hgeip_vs_vgein.others);
        `endif
    }

    // VSEI that only hgeip[VGEIN] makes pending (hvip.VSEIP = 0) is taken like any other VS-level interrupt.
    // When hideleg[10] = 0, HS-mode takes it. In HS-mode, it is taken on the csrw that sets hie.VSEIE, with
    // sstatus.SIE = 1. When hideleg[10] = 1, VS-mode and VU-mode take it through vstvec. hgeie has no effect.
    // The crosses sample on the csrw of hie in HS-mode, or on the mret into U-mode, VS-mode or VU-mode.
    vseip_from_hgeip : coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS)[17:12] != 0 &&
                                   ((get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIP) >> get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS)[17:12]) & 1) != 0 &&
                                   get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HVIP)[10] == 0) {
        bins pending = {1};
    }
    hie_write_vseie_one : coverpoint ins.current.rs1_val[10] {
        bins one = {1};
    }
    hie_vseie_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIE)[10] {
        bins one = {1};
    }
    sstatus_sie_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS)[1] {
        bins one = {1};
    }
    hideleg_vsei : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[10];
    hideleg_vsei_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[10] {
        bins one = {1};
    }
    mstatus_mpv_mpp_virt : coverpoint {`INT_MPV, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]} {
        bins VS_mode = {3'b101};
        bins VU_mode = {3'b100};
    }
    vsstatus_sie_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[1] {
        bins one = {1};
    }
    vstvec_mode : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSTVEC)[1:0] {
        `ifdef UDB_VSTVEC_MODES_0
            bins direct = {2'b00};
        `endif
        `ifdef UDB_VSTVEC_MODES_1
            bins vector = {2'b01};
        `endif
    }
    cp_trigger_vsei_hgeip_taken:       cross priv_mode_hs, csrrw, hie, hie_write_vseie_one, sstatus_sie_one, vseip_from_hgeip, hideleg_vsei, hgeie_vgein;
    cp_trigger_vsei_hgeip_taken_lower: cross priv_mode_m, mret_insn, mstatus_mpv_mpp_lower, hie_vseie_one, vseip_from_hgeip, hideleg_vsei;
    cp_trigger_vsei_hgeip_taken_vs:    cross priv_mode_m, mret_insn, mstatus_mpv_mpp_virt, hie_vseie_one, vseip_from_hgeip, hideleg_vsei_one, vsstatus_sie_one, vstvec_mode;

    // SGEI through a vectored stvec, at BASE + 48. It is taken on the csrw of hie in HS-mode, or on the mret
    // into VS-mode.
    `ifdef UDB_STVEC_MODES_1
        stvec_vectored : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_STVEC)[1:0] {
            bins vector = {2'b01};
        }
        hie_write_sgeie_one : coverpoint ins.current.rs1_val[12] {
            bins one = {1};
        }
        hie_sgeie_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIE)[12] {
            bins one = {1};
        }
        mstatus_mpv_mpp_vs : coverpoint {`INT_MPV, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]} {
            bins VS_mode = {3'b101};
        }
        cp_trigger_sgei_vectored:       cross priv_mode_hs, csrrw, hie, hie_write_sgeie_one, sstatus_sie_one, sgei_pending, stvec_vectored;
        cp_trigger_sgei_lower_vectored: cross priv_mode_m, mret_insn, mstatus_mpv_mpp_vs, hie_sgeie_one, sgei_pending, stvec_vectored;
    `endif

    // A csrrw, csrrs or csrrc of hstatus that moves VGEIN, after which the test reads hip.VSEIP:
    // {old VGEIN == 0, hgeip[old VGEIN], new VGEIN == 0, hgeip[new VGEIN]}, where hgeip bit 0 reads 0.
    // csrrs cannot reach VGEIN = 0 and csrrc cannot leave it, so each form has the transitions it can make.
    hstatus_csr : coverpoint ins.current.insn[31:20] {
        bins hstatus = {CSR_HSTATUS};
    }
    csrrs : coverpoint ins.current.insn {
        wildcard bins csrrs = {CSRRS};
    }
    csrrc : coverpoint ins.current.insn {
        wildcard bins csrrc = {CSRRC};
    }
    vgein_switch_rw : coverpoint `VGEIN_SWITCH {
        bins pending_to_zero = {4'b0110};
        bins pending_to_idle = {4'b0100};
        bins zero_to_pending = {4'b1001};
        bins idle_to_pending = {4'b0001};
    }
    vgein_switch_set : coverpoint `VGEIN_SWITCH {
        bins pending_to_idle = {4'b0100};
        bins zero_to_pending = {4'b1001};
        bins idle_to_pending = {4'b0001};
    }
    vgein_switch_clear : coverpoint `VGEIN_SWITCH {
        bins pending_to_zero = {4'b0110};
        bins pending_to_idle = {4'b0100};
        bins idle_to_pending = {4'b0001};
    }
    cp_vgein_switch_csrrw: cross priv_mode_hs, csrrw, hstatus_csr, vgein_switch_rw;
    cp_vgein_switch_csrrs: cross priv_mode_hs, csrrs, hstatus_csr, vgein_switch_set;
    cp_vgein_switch_csrrc: cross priv_mode_hs, csrrc, hstatus_csr, vgein_switch_clear;
endgroup

`ifndef EXCLUDE_SM
// With mideleg = 0, SGEI still goes to HS-mode because mideleg[12] is read-only one. Sampled at an M-mode
// instruction, with mstatus.MIE = 0/1, or at the mret into HS-mode, U-mode, VS-mode or VU-mode.
covergroup Interrupts_SgeiSm_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // mstatus.MIE matters only for an M-mode instruction; the mret into another mode replaces it with MPIE
    sgei_mode : coverpoint {`INT_ENTRY, (ins.current.insn == MRET) ? 1'b0 : get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mie")[0]} {
        bins M_mie0  = {5'b00110};
        bins M_mie1  = {5'b00111};
        bins HS_mode = {5'b10010};
        bins U_mode  = {5'b10000};
        bins VS_mode = {5'b11010};
        bins VU_mode = {5'b11000};
    }
    mstatus_sie : coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "sie")[0] {
        // autofill 0/1
    }
    hie_sgeie : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIE)[12];
    sgei_pending : coverpoint ((get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIP) & get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGEIE)) != 0) {
        bins pending = {1};
    }
    mideleg_zeros : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIDELEG)[15:0] {
        wildcard bins zeros = {16'b??0?0?0?0?0?0?0?};
    }
    cp_trigger_sgei: cross sgei_mode, mstatus_sie, hie_sgeie, sgei_pending, mideleg_zeros;
endgroup
`endif // EXCLUDE_SM

`undef VGEIN_SWITCH

`endif // RVTEST_SGEI_INTR_IMPL

`ifdef SHLCOFIDELEG_SUPPORTED

// hideleg[13] = 1 delegates LCOFI to VS-mode. LCOFI is raised through T-SBI, so it is sampled on the xret
// back to the test: the mret to an HS-mode test, or the sret to a U-mode, VS-mode or VU-mode test. The HS-mode
// test runs with sstatus.SIE = 1; a T-SBI call from U-mode, VS-mode or VU-mode also does an mret to HS-mode, but
// in the HS-mode handler, where SIE = 0.
covergroup Interrupts_Shlcofideleg_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    tsbi_return : coverpoint (((ins.current.insn == MRET) && (get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0] == 2'b01) &&
                               !`INT_MPV && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "sie")[0]) ? 3'b001 :
                              (ins.current.insn == SRET) ? {1'b1, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "spv")[0],
                                                           get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SSTATUS, "spp")[0]} : 3'b000) {
        bins HS_mode = {3'b001};
        bins U_mode  = {3'b100};
        bins VS_mode = {3'b111};
        bins VU_mode = {3'b110};
    }
    vsstatus_sie : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS)[1] {
        // autofill 0/1
    }
    hideleg_lcofi : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[13] {
        // autofill 0/1
    }
    hideleg_lcofi_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[13] {
        bins one = {1};
    }
    sie_lcofie_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIE)[13] {
        bins one = {1};
    }
    mip_lcofip_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[13] {
        bins one = {1};
    }
    csr_rw : coverpoint ins.current.insn[14:12] {
        bins csrrw = {3'b001};
        bins csrrs = {3'b010};
    }
    csr_vsie_vsip : coverpoint ins.current.insn[31:20] {
        bins vsie = {CSR_VSIE};
        bins vsip = {CSR_VSIP};
    }
    // HS-mode (with sstatus.SIE = 1) and U-mode never take LCOFI; VS-mode takes it when vsstatus.SIE = 1 and VU-mode
    // always does
    cp_trigger_lcofi_vs: cross tsbi_return, vsstatus_sie, hideleg_lcofi_one, sie_lcofie_one, mip_lcofip_one;
    // vsip.LCOFIP and vsie.LCOFIE alias sip.LCOFIP and sie.LCOFIE when hideleg[13] = 1 and read zero otherwise
    cp_vsip_vsie_lcofi:  cross priv_mode_hs, csr_rw, csr_vsie_vsip, hideleg_lcofi;
endgroup

`ifndef EXCLUDE_SM
// With mideleg[13] = 0, hideleg[13] is read-only zero and LCOFI goes to M-mode from every mode. Sampled at the
// M-mode instruction that raises it, or at the mret into HS-mode, U-mode, VS-mode or VU-mode.
covergroup Interrupts_SmShlcofideleg_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    lcofi_mode : coverpoint {`INT_ENTRY, (ins.current.insn == MRET) ? 1'b0 : get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mie")[0]} {
        bins M_mie0  = {5'b00110};
        bins M_mie1  = {5'b00111};
        bins HS_mode = {5'b10010};
        bins U_mode  = {5'b10000};
        bins VS_mode = {5'b11010};
        bins VU_mode = {5'b11000};
    }
    mideleg_lcofi_zero : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIDELEG)[13] {
        bins zero = {0};
    }
    hideleg_lcofi_zero : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HIDELEG)[13] {
        bins zero = {0};
    }
    mie_lcofie_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MIE)[13] {
        bins one = {1};
    }
    mip_lcofip_one : coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MIP)[13] {
        bins one = {1};
    }
    cp_trigger_lcofi_m: cross lcofi_mode, mideleg_lcofi_zero, hideleg_lcofi_zero, mie_lcofie_one, mip_lcofip_one;
endgroup
`endif // EXCLUDE_SM

`endif // SHLCOFIDELEG_SUPPORTED

`undef INT_MPV
`undef INT_TO_VS
`undef INT_ENTRY

function void interrupts_sample(int hart, int issue, ins_t ins);
    `ifdef S_SUPPORTED
        Interrupts_cg.sample(ins);
    `endif
    `ifndef EXCLUDE_SM
        Interrupts_Sm_cg.sample(ins);
    `endif
    `ifdef RVTEST_SGEI_INTR_IMPL
        Interrupts_Sgei_cg.sample(ins);
        `ifndef EXCLUDE_SM
            Interrupts_SgeiSm_cg.sample(ins);
        `endif
    `endif
    `ifdef SHLCOFIDELEG_SUPPORTED
        Interrupts_Shlcofideleg_cg.sample(ins);
        `ifndef EXCLUDE_SM
            Interrupts_SmShlcofideleg_cg.sample(ins);
        `endif
    `endif
endfunction
