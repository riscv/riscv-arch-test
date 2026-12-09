///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage Covergroups
//
// Written: Corey Hickson chickson@hmc.edu 23 March 2025
//
// Copyright (C) 2024 Harvey Mudd College, 10x Engineers, UET Lahore, Habib University
//
// SPDX-License-Identifier: Apache-2.0
//
////////////////////////////////////////////////////////////////////////////////////////////////

`define COVER_SSSTRICT

`ifndef EXCLUDE_SM
covergroup Ssstrict_Sm_mcsr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    nonzerord: coverpoint ins.current.insn[11:7] {
        type_option.weight = 0;
        bins nonzero = { [1:$] }; // rd != 0
    }
    csrr: coverpoint ins.current.insn  {
        wildcard bins csrr = {CSRR};
    }
    csrrw: coverpoint ins.current.insn {
        wildcard bins csrrw = {CSRRW};
    }
    csr: coverpoint ins.current.insn[31:20]  {
        ignore_bins mscratch = {CSR_MSCRATCH}; // mscratch accesses may corrupt the trap stack and cause unpredictable side effects
        ignore_bins mtvec = {CSR_MTVEC}; // mtvec accesses breaks the trap handler
        ignore_bins mseccfg = {CSR_MSECCFG}; // enables features that hang spike if not configured properly
        bins user_std0[] = {[12'h000:12'h0FF]};
        bins super_std0[] = {[12'h100:12'h1FF]};
        bins hyper_std0[] = {[12'h200:12'h2FF]};
        bins mach_std0[] = {[12'h300:12'h3FF]};
        ignore_bins PMP_regs = {[12'h3A0:12'h3EF]};
        bins user_std1[] = {[12'h400:12'h4FF]};
        bins super_std1[] = {[12'h500:12'h5BF]};
        ignore_bins super_custom1 = {[12'h5C0:12'h5FF]};
        // with H, htimedelta and htimedeltah need exist only if the time CSR does (norm:time_htimedelta_req), so
        // the sweep leaves them out without it; htimedeltah never exists on RV64
        bins hyper_std1a[] = {[12'h600:12'h604]};
        bins hyper_std1b[] = {[12'h606:12'h614]};
        bins hyper_std1c[] = {[12'h616:12'h6BF]};
        `ifndef H_SUPPORTED
            bins htimedelta  = {CSR_HTIMEDELTA};
            bins htimedeltah = {CSR_HTIMEDELTAH};
        `elsif UDB_TIME_CSR_IMPLEMENTED
            bins htimedelta  = {CSR_HTIMEDELTA};
            bins htimedeltah = {CSR_HTIMEDELTAH};
        `elsif UDB_MXLEN_64
            bins htimedeltah = {CSR_HTIMEDELTAH};
        `endif
        ignore_bins hyper_custom1 = {[12'h6C0:12'h6FF]};
        bins mach_std1[] = {[12'h700:12'h7AF]};
        ignore_bins mach_debug = {[12'h7A0:12'h7AF]};
        bins debug_only[] = {[12'h7B0:12'h7BF]};
        ignore_bins mach_custom1 = {[12'h7C0:12'h7FF]};
        ignore_bins user_custom2 = {[12'h800:12'h8FF]};
        bins super_std2[] = {[12'h900:12'h9BF]};
        ignore_bins super_custom22 = {[12'h9C0:12'h9FF]};
        bins hyper_std2[] = {[12'hA00:12'hABF]};
        ignore_bins hyper_custom22 = {[12'hAC0:12'hAFF]};
        bins mach_std2[] = {[12'hB00:12'hBBF]};
        ignore_bins mach_custom2 = {[12'hBC0:12'hBFF]};
        bins user_std3[] = {[12'hC00:12'hCBF]};
        ignore_bins user_custom3 = {[12'hCC0:12'hCFF]};
        bins super_std3[] = {[12'hD00:12'hDBF]};
        ignore_bins super_custom3 = {[12'hDC0:12'hDFF]};
        bins hyper_std3[] = {[12'hE00:12'hEBF]};
        ignore_bins hyper_custom3 = {[12'hEC0:12'hEFF]};
        ignore_bins mach_std3_readonly = {[12'hF00:12'hFBF]}; // Read-only M-mode CSRs, not testable
        ignore_bins mach_custom3 = {[12'hFC0:12'hFFF]};
    }
    rs1_ones: coverpoint ins.current.rs1_val {
        bins ones = {'1};
    }
    rs1_edges: coverpoint ins.current.rs1_val {
        bins zero = {0};
        bins ones = {'1};
    }

    csrop: coverpoint ins.current.insn {
        wildcard bins csrrs = {CSRRS};
        wildcard bins csrrc = {CSRRC};
    }

    // main coverpoints
    cp_csrr:         cross priv_mode_m, csrr,     csr,   nonzerord;
    cp_csrw_edges:   cross priv_mode_m, csrrw,    csr,   rs1_edges;
    cp_csrcs:        cross priv_mode_m, csrop,    csr,   rs1_ones;
endgroup


covergroup Ssstrict_Sm_instr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_instr.svh"
    `include "general/RISCV_coverage_vect_instr.svh"

    // ── Scalar illegal instruction coverpoints ───────────────────────

    cp_illegal:           cross priv_mode_m, illegal;
    cp_load:              cross priv_mode_m, load;
    cp_fload:             cross priv_mode_m, fload;
    cp_fence_cbo:         cross priv_mode_m, fence_cbo;
    cp_cbo_immediate:     cross priv_mode_m, cbo_immediate;
    cp_cbo_rd:            cross priv_mode_m, cbo_rd;
    cp_Itype:             cross priv_mode_m, Itype;
    cp_Itypef3:           cross priv_mode_m, Itypef3;
    cp_aes64ks1i:         cross priv_mode_m, aes64ks1i;
    cp_IWtype:            cross priv_mode_m, IWtype;
    cp_IWshift:           cross priv_mode_m, IWshift;
    cp_store:             cross priv_mode_m, store;
    cp_fstore:            cross priv_mode_m, fstore;
    cp_atomic_funct3:     cross priv_mode_m, atomic_funct3;
    cp_atomic_funct7:     cross priv_mode_m, atomic_funct7;
    cp_lrsc:              cross priv_mode_m, lrsc;
    cp_Rtype:             cross priv_mode_m, Rtype;
    cp_RWtype:            cross priv_mode_m, RWtype;
    cp_Ftype:             cross priv_mode_m, Ftype;
    cp_fsqrt:             cross priv_mode_m, fsqrt;
    cp_fclass:            cross priv_mode_m, fclass;
    cp_fcvtif:            cross priv_mode_m, fcvtif;
    cp_fcvtif_fmt:        cross priv_mode_m, fcvtif_fmt;
    cp_fcvtfi:            cross priv_mode_m, fcvtfi;
    cp_fcvtfi_fmt:        cross priv_mode_m, fcvtfi_fmt;
    cp_fcvtff:            cross priv_mode_m, fcvtff;
    cp_fcvtff_fmt:        cross priv_mode_m, fcvtff_fmt;
    cp_fmvif:             cross priv_mode_m, fmvif;
    cp_fmvfi:             cross priv_mode_m, fmvfi;
    cp_fli:               cross priv_mode_m, fli;
    cp_fmvh:              cross priv_mode_m, fmvh;
    cp_fmvp:              cross priv_mode_m, fmvp;
    cp_cvtmodwd:          cross priv_mode_m, cvtmodwd;
    cp_cvtmodwdfrm:       cross priv_mode_m, cvtmodwdfrm;
    cp_branch:            cross priv_mode_m, branch;
    cp_jalr:              cross priv_mode_m, jalr;
    cp_privileged_funct3: cross priv_mode_m, privileged_funct3;
    cp_privileged_000:    cross priv_mode_m, privileged_000;
    cp_privileged_rd:     cross priv_mode_m, privileged_rd;
    cp_privileged_rs2:    cross priv_mode_m, privileged_rs2;
    cp_reserved:          cross priv_mode_m, reserved;
    cp_upperreg_rs1:      cross priv_mode_m, upper_reg_instrs, rs1_16_31, rd_1_15, rs2_1_15;
    cp_upperreg_rs2:      cross priv_mode_m, upper_reg_instrs, rs2_16_31, rs1_1_15, rd_1_15;
    cp_upperreg_rd:       cross priv_mode_m, upper_reg_instrs, rd_16_31, rs1_1_15, rs2_1_15;
    cp_upperreg_imm_rd:   cross priv_mode_m, upper_reg_addi, imm_0s_1s, rd_16_31, rs1_1_15;
    cp_upperreg_imm_rs1:  cross priv_mode_m, upper_reg_addi, imm_0s_1s, rs1_16_31, rd_1_15;
    cp_upperreg_fmv_rs1 : cross priv_mode_m, upper_reg_fmv, rs1_16_31, rd_1_15;
    cp_upperreg_fmv_rd :  cross priv_mode_m, upper_reg_fmv, rd_16_31, rs1_1_15;
    cp_amocas_odd :       cross priv_mode_m, amocas_odd;

    // ── Vector coverpoints crossed with priv_mode_m ──────────────────
    // Definitions are in RISCV_coverage_vect_instr.svh; only the cross
    // with privilege mode belongs here.

    // vset* reserved encodings
    cp_v_vsetvl:          cross priv_mode_m, v_vsetvl;
    cp_v_vsetvli_sew:     cross priv_mode_m, v_vsetvli_sew;
    cp_v_vsetvli_res:     cross priv_mode_m, v_vsetvli_res;
    cp_v_vsetivli_sew:    cross priv_mode_m, v_vsetivli_sew;
    cp_v_vsetivli_res:    cross priv_mode_m, v_vsetivli_res;

    // Vector load/store reserved encodings
    cp_vl_width:          cross priv_mode_m, vl_width;
    cp_vl_lumop:          cross priv_mode_m, vl_lumop;
    cp_vs_width:          cross priv_mode_m, vs_width;
    cp_vs_sumop:          cross priv_mode_m, vs_sumop;

    // The following vector tests are presently checked for every SEW.
    // However, an instruction that is legal for some SEWs does not have
    // to trap if reserved for other SEW, per Andrew Waterman and
    // careful reading for the Ssstrict extension definition.  Therefore,
    // these tests may need to be relaxed.

    // Vector arithmetic funct6 × SEW
    cp_v_IVV_f6:          cross priv_mode_m, v_IVV_f6, current_vsew;
    cp_v_FVV_f6:          cross priv_mode_m, v_FVV_f6, current_vsew;
    cp_v_MVV_f6:          cross priv_mode_m, v_MVV_f6, current_vsew;
    cp_v_IVI_f6:          cross priv_mode_m, v_IVI_f6, current_vsew;
    cp_v_IVX_f6:          cross priv_mode_m, v_IVX_f6, current_vsew;
    cp_v_FVF_f6:          cross priv_mode_m, v_FVF_f6, current_vsew;
    cp_v_MVX_f6:          cross priv_mode_m, v_MVX_f6, current_vsew;

    // Vector unary instructions
    cp_v_VWRXUNARY0:      cross priv_mode_m, v_VWRXUNARY0, current_vsew;
    cp_v_VRXUNARY0:       cross priv_mode_m, v_VRXUNARY0, current_vsew;
    cp_v_VXUNARY0:        cross priv_mode_m, v_VXUNARY0, current_vsew;
    cp_v_VMUNARY0:        cross priv_mode_m, v_VMUNARY0, current_vsew;
    cp_v_VWFUNARY0:       cross priv_mode_m, v_VWFUNARY0, current_vsew;
    cp_v_VRFUNARY0:       cross priv_mode_m, v_VRFUNARY0, current_vsew;
    cp_v_VFUNARY0:        cross priv_mode_m, v_VFUNARY0, current_vsew;
    cp_v_VFUNARY1:        cross priv_mode_m, v_VFUNARY1, current_vsew;

    // Vector crypto
    cp_vopve:             cross priv_mode_m, v_vopve,  current_vsew;
    cp_v_vaesvv:          cross priv_mode_m, v_vaesvv, current_vsew;
    cp_v_vaesvs:          cross priv_mode_m, v_vaesvs, current_vsew;

endgroup

covergroup Ssstrict_Sm_comp_instr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_comp_instr.svh"

    cp_compressed00: cross priv_mode_m, compressed00;
    cp_compressed01: cross priv_mode_m, compressed01;
    cp_compressed10: cross priv_mode_m, compressed10;
endgroup

`endif

covergroup Ssstrict_S_scsr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    nonzerord: coverpoint ins.current.insn[11:7] {
        type_option.weight = 0;
        bins nonzero = { [1:$] }; // rd != 0
    }
    csrr: coverpoint ins.current.insn  {
        wildcard bins csrr = {CSRR};
    }
    csrrw: coverpoint ins.current.insn {
        wildcard bins csrrw = {CSRRW};
    }
    // csr is similar to in Sm, but only exercise supervisor/hyper and user CSRs.  Insufficient permission CSRs tested in S_coverage.
    csr: coverpoint ins.current.insn[31:20]  {
        bins user_std0[] = {[12'h000:12'h0FF]};
        bins super_std0[] = {[12'h100:12'h17F]};
        ignore_bins satp = {CSR_SATP}; // satp accesses may cause complex side effects
        ignore_bins stvec = {CSR_STVEC}; // stvec accesses may cause complex side effects
        ignore_bins sscratch = {CSR_SSCRATCH}; // sscratch accesses may cause complex side effects
        bins super_std02[] = {[12'h181:12'h1FF]};
        bins hyper_std0[] = {[12'h200:12'h2FF]};
        ignore_bins mach_std0 = {[12'h300:12'h3FF]};
        bins user_std1[] = {[12'h400:12'h4FF]};
        bins super_std1[] = {[12'h500:12'h5BF]};
        ignore_bins super_custom1 = {[12'h5C0:12'h5FF]};
        // with H, htimedelta and htimedeltah need exist only if the time CSR does (norm:time_htimedelta_req), so
        // the sweep leaves them out without it; htimedeltah never exists on RV64
        bins hyper_std1a[] = {[12'h600:12'h604]};
        bins hyper_std1b[] = {[12'h606:12'h614]};
        bins hyper_std1c[] = {[12'h616:12'h6BF]};
        `ifndef H_SUPPORTED
            bins htimedelta  = {CSR_HTIMEDELTA};
            bins htimedeltah = {CSR_HTIMEDELTAH};
        `elsif UDB_TIME_CSR_IMPLEMENTED
            bins htimedelta  = {CSR_HTIMEDELTA};
            bins htimedeltah = {CSR_HTIMEDELTAH};
        `elsif UDB_MXLEN_64
            bins htimedeltah = {CSR_HTIMEDELTAH};
        `endif
        ignore_bins hyper_custom1 = {[12'h6C0:12'h6FF]};
        ignore_bins mach_std1 = {[12'h700:12'h7AF]};
        ignore_bins mach_debug = {[12'h7A0:12'h7AF]};
        ignore_bins debug_only = {[12'h7B0:12'h7BF]};
        ignore_bins mach_custom1 = {[12'h7C0:12'h7FF]};
        ignore_bins user_custom2 = {[12'h800:12'h8FF]};
        bins super_std2[] = {[12'h900:12'h9BF]};
        ignore_bins super_custom22 = {[12'h9C0:12'h9FF]};
        bins hyper_std2[] = {[12'hA00:12'hABF]};
        ignore_bins hyper_custom22 = {[12'hAC0:12'hAFF]};
        ignore_bins mach_std2 = {[12'hB00:12'hBBF]};
        ignore_bins mach_custom2 = {[12'hBC0:12'hBFF]};
        bins user_std3[] = {[12'hC00:12'hCBF]};
        ignore_bins user_custom3 = {[12'hCC0:12'hCFF]};
        bins super_std3[] = {[12'hD00:12'hDBF]};
        ignore_bins super_custom3 = {[12'hDC0:12'hDFF]};
        bins hyper_std3[] = {[12'hE00:12'hEBF]};
        ignore_bins hyper_custom3 = {[12'hEC0:12'hEFF]};
        ignore_bins mach_std3 = {[12'hF00:12'hFBF]};
        ignore_bins mach_custom3 = {[12'hFC0:12'hFFF]};
    }
    rs1_ones: coverpoint ins.current.rs1_val {
        bins ones = {'1};
    }
    rs1_edges: coverpoint ins.current.rs1_val {
        bins zero = {0};
        bins ones = {'1};
    }
    csrop: coverpoint ins.current.insn {
        wildcard bins csrrs = {CSRRS};
        wildcard bins csrrc = {CSRRC};
    }
    mcsrs: coverpoint ins.current.insn[31:20] {
        bins mstatus = {CSR_MSTATUS};
        bins mie     = {CSR_MIE};
        bins mip     = {CSR_MIP};
    }
    scsrs: coverpoint ins.current.insn[31:20] {
        bins sstatus = {CSR_SSTATUS};
        bins sie     = {CSR_SIE};
        bins sip     = {CSR_SIP};
    }

    // main coverpoints
    cp_csrr:       cross csrr,  csr,   priv_mode_s, nonzerord;
    cp_csrw_edges: cross csrrw, csr,   priv_mode_s, rs1_edges;
    cp_csrcs:      cross csrop, csr,   priv_mode_s, rs1_ones;
endgroup

covergroup Ssstrict_S_instr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_instr.svh"
    `include "general/RISCV_coverage_vect_instr.svh"

    // main coverpoints
    cp_illegal:           cross priv_mode_s, illegal;
    cp_load:              cross priv_mode_s, load;
    cp_fload:             cross priv_mode_s, fload;
    cp_fence_cbo:         cross priv_mode_s, fence_cbo;
    cp_cbo_immediate:     cross priv_mode_s, cbo_immediate;
    cp_cbo_rd:            cross priv_mode_s, cbo_rd;
    cp_Itype:             cross priv_mode_s, Itype;
    cp_Itypef3:           cross priv_mode_s, Itypef3;
    cp_aes64ks1i:         cross priv_mode_s, aes64ks1i;
    cp_IWtype:            cross priv_mode_s, IWtype;
    cp_IWshift:           cross priv_mode_s, IWshift;
    cp_store:             cross priv_mode_s, store;
    cp_fstore:            cross priv_mode_s, fstore;
    cp_atomic_funct3:     cross priv_mode_s, atomic_funct3;
    cp_atomic_funct7:     cross priv_mode_s, atomic_funct7;
    cp_lrsc:              cross priv_mode_s, lrsc;
    cp_Rtype:             cross priv_mode_s, Rtype;
    cp_RWtype:            cross priv_mode_s, RWtype;
    cp_Ftype:             cross priv_mode_s, Ftype;
    cp_fsqrt:             cross priv_mode_s, fsqrt;
    cp_fclass:            cross priv_mode_s, fclass;
    cp_fcvtif:            cross priv_mode_s, fcvtif;
    cp_fcvtif_fmt:        cross priv_mode_s, fcvtif_fmt;
    cp_fcvtfi:            cross priv_mode_s, fcvtfi;
    cp_fcvtfi_fmt:        cross priv_mode_s, fcvtfi_fmt;
    cp_fcvtff:            cross priv_mode_s, fcvtff;
    cp_fcvtff_fmt:        cross priv_mode_s, fcvtff_fmt;
    cp_fmvif:             cross priv_mode_s, fmvif;
    cp_fmvfi:             cross priv_mode_s, fmvfi;
    cp_fli:               cross priv_mode_s, fli;
    cp_fmvh:              cross priv_mode_s, fmvh;
    cp_fmvp:              cross priv_mode_s, fmvp;
    cp_cvtmodwd:          cross priv_mode_s, cvtmodwd;
    cp_cvtmodwdfrm:       cross priv_mode_s, cvtmodwdfrm;
    cp_branch:            cross priv_mode_s, branch;
    cp_jalr:              cross priv_mode_s, jalr;
    cp_privileged_funct3: cross priv_mode_s, privileged_funct3;
    cp_privileged_000:    cross priv_mode_s, privileged_000;
    cp_privileged_rd:     cross priv_mode_s, privileged_rd;
    cp_privileged_rs2:    cross priv_mode_s, privileged_rs2;
    cp_reserved:          cross priv_mode_s, reserved;
    cp_upperreg_rs1:      cross priv_mode_s, upper_reg_instrs, rs1_16_31, rd_1_15, rs2_1_15;
    cp_upperreg_rs2:      cross priv_mode_s, upper_reg_instrs, rs2_16_31, rs1_1_15, rd_1_15;
    cp_upperreg_rd:       cross priv_mode_s, upper_reg_instrs, rd_16_31, rs1_1_15, rs2_1_15;
    cp_upperreg_imm_rd:   cross priv_mode_s, upper_reg_addi, imm_0s_1s, rd_16_31, rs1_1_15;
    cp_upperreg_imm_rs1:  cross priv_mode_s, upper_reg_addi, imm_0s_1s, rs1_16_31, rd_1_15;
    cp_upperreg_fmv_rs1 : cross priv_mode_s, upper_reg_fmv, rs1_16_31, rd_1_15;
    cp_upperreg_fmv_rd :  cross priv_mode_s, upper_reg_fmv, rd_16_31, rs1_1_15;
    cp_amocas_odd :       cross priv_mode_s, amocas_odd;

    // ── Vector coverpoints crossed with priv_mode_s ──────────────────
    // Definitions are in RISCV_coverage_vect_instr.svh; only the cross
    // with privilege mode belongs here.

    // vset* reserved encodings
    cp_v_vsetvl:          cross priv_mode_s, v_vsetvl;
    cp_v_vsetvli_sew:     cross priv_mode_s, v_vsetvli_sew;
    cp_v_vsetvli_res:     cross priv_mode_s, v_vsetvli_res;
    cp_v_vsetivli_sew:    cross priv_mode_s, v_vsetivli_sew;
    cp_v_vsetivli_res:    cross priv_mode_s, v_vsetivli_res;

    // Vector load/store reserved encodings
    cp_vl_width:          cross priv_mode_s, vl_width;
    cp_vl_lumop:          cross priv_mode_s, vl_lumop;
    cp_vs_width:          cross priv_mode_s, vs_width;
    cp_vs_sumop:          cross priv_mode_s, vs_sumop;

    // Vector arithmetic funct6 × SEW
    cp_v_IVV_f6:          cross priv_mode_s, v_IVV_f6, current_vsew;
    cp_v_FVV_f6:          cross priv_mode_s, v_FVV_f6, current_vsew;
    cp_v_MVV_f6:          cross priv_mode_s, v_MVV_f6, current_vsew;
    cp_v_IVI_f6:          cross priv_mode_s, v_IVI_f6, current_vsew;
    cp_v_IVX_f6:          cross priv_mode_s, v_IVX_f6, current_vsew;
    cp_v_FVF_f6:          cross priv_mode_s, v_FVF_f6, current_vsew;
    cp_v_MVX_f6:          cross priv_mode_s, v_MVX_f6, current_vsew;

    // Vector unary instructions
    cp_v_VWRXUNARY0:      cross priv_mode_s, v_VWRXUNARY0, current_vsew;
    cp_v_VRXUNARY0:       cross priv_mode_s, v_VRXUNARY0, current_vsew;
    cp_v_VXUNARY0:        cross priv_mode_s, v_VXUNARY0, current_vsew;
    cp_v_VMUNARY0:        cross priv_mode_s, v_VMUNARY0, current_vsew;
    cp_v_VWFUNARY0:       cross priv_mode_s, v_VWFUNARY0, current_vsew;
    cp_v_VRFUNARY0:       cross priv_mode_s, v_VRFUNARY0, current_vsew;
    cp_v_VFUNARY0:        cross priv_mode_s, v_VFUNARY0, current_vsew;
    cp_v_VFUNARY1:        cross priv_mode_s, v_VFUNARY1, current_vsew;

    // Vector crypto
    cp_vopve:             cross priv_mode_s, v_vopve, current_vsew;
    cp_v_vaesvv:          cross priv_mode_s, v_vaesvv, current_vsew;
    cp_v_vaesvs:          cross priv_mode_s, v_vaesvs, current_vsew;

endgroup

covergroup Ssstrict_S_comp_instr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_comp_instr.svh"

    // main coverpoints
    cp_compressed00: cross priv_mode_s, compressed00;
    cp_compressed01: cross priv_mode_s, compressed01;
    cp_compressed10: cross priv_mode_s, compressed10;
endgroup

covergroup Ssstrict_U_ucsr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    nonzerord: coverpoint ins.current.insn[11:7] {
        type_option.weight = 0;
        bins nonzero = { [1:$] }; // rd != 0
    }
    csrr: coverpoint ins.current.insn  {
        wildcard bins csrr = {CSRR};
    }
    csrrw: coverpoint ins.current.insn {
        wildcard bins csrrw = {CSRRW};
    }
    // Similar to SsstrictSm/S, but exercises all user CSRs except user custom. Insufficient permission CSRs tested in U_coverage.
    csr: coverpoint ins.current.insn[31:20]  {
        bins user_std0[] = {[12'h000:12'h0FF]};
        ignore_bins super_std0 = {[12'h100:12'h17F]};
        ignore_bins super_std02 = {[12'h180:12'h1FF]};
        ignore_bins hyper_std0 = {[12'h200:12'h2FF]};
        ignore_bins mach_std0 = {[12'h300:12'h3FF]};
        bins user_std1[] = {[12'h400:12'h4FF]};
        ignore_bins super_std1 = {[12'h500:12'h5BF]};
        ignore_bins super_custom1 = {[12'h5C0:12'h5FF]};
        ignore_bins hyper_std1 = {[12'h600:12'h6BF]};
        ignore_bins hyper_custom1 = {[12'h6C0:12'h6FF]};
        ignore_bins mach_std1 = {[12'h700:12'h7AF]};
        ignore_bins mach_debug = {[12'h7A0:12'h7AF]};
        ignore_bins debug_only = {[12'h7B0:12'h7BF]};
        ignore_bins mach_custom1 = {[12'h7C0:12'h7FF]};
        ignore_bins user_custom2 = {[12'h800:12'h8FF]};
        ignore_bins super_std2 = {[12'h900:12'h9BF]};
        ignore_bins super_custom22 = {[12'h9C0:12'h9FF]};
        ignore_bins hyper_std2 = {[12'hA00:12'hABF]};
        ignore_bins hyper_custom22 = {[12'hAC0:12'hAFF]};
        ignore_bins mach_std2 = {[12'hB00:12'hBBF]};
        ignore_bins mach_custom2 = {[12'hBC0:12'hBFF]};
        bins user_std3[] = {[12'hC00:12'hCBF]};
        ignore_bins user_custom3 = {[12'hCC0:12'hCFF]};
        ignore_bins super_std3 = {[12'hD00:12'hDBF]};
        ignore_bins super_custom3 = {[12'hDC0:12'hDFF]};
        ignore_bins hyper_std3 = {[12'hE00:12'hEBF]};
        ignore_bins hyper_custom3 = {[12'hEC0:12'hEFF]};
        ignore_bins mach_std3 = {[12'hF00:12'hFBF]};
        ignore_bins mach_custom3 = {[12'hFC0:12'hFFF]};
    }
    rs1_ones: coverpoint ins.current.rs1_val {
        bins ones = {'1};
    }
    rs1_edges: coverpoint ins.current.rs1_val {
        bins zero = {0};
        bins ones = {'1};
    }
    csrop: coverpoint ins.current.insn {
        wildcard bins csrrs = {CSRRS};
        wildcard bins csrrc = {CSRRC};
    }

    // main coverpoints
    cp_csrr:       cross csrr,  csr,   priv_mode_u, nonzerord;
    cp_csrw_edges: cross csrrw, csr,   priv_mode_u, rs1_edges;
    cp_csrcs:      cross csrop, csr,   priv_mode_u, rs1_ones;
endgroup

covergroup Ssstrict_U_instr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_instr.svh"
    `include "general/RISCV_coverage_vect_instr.svh"

    // main coverpoints
    cp_illegal:           cross priv_mode_u, illegal;
    cp_load:              cross priv_mode_u, load;
    cp_fload:             cross priv_mode_u, fload;
    cp_fence_cbo:         cross priv_mode_u, fence_cbo;
    cp_cbo_immediate:     cross priv_mode_u, cbo_immediate;
    cp_cbo_rd:            cross priv_mode_u, cbo_rd;
    cp_Itype:             cross priv_mode_u, Itype;
    cp_Itypef3:           cross priv_mode_u, Itypef3;
    cp_aes64ks1i:         cross priv_mode_u, aes64ks1i;
    cp_IWtype:            cross priv_mode_u, IWtype;
    cp_IWshift:           cross priv_mode_u, IWshift;
    cp_store:             cross priv_mode_u, store;
    cp_fstore:            cross priv_mode_u, fstore;
    cp_atomic_funct3:     cross priv_mode_u, atomic_funct3;
    cp_atomic_funct7:     cross priv_mode_u, atomic_funct7;
    cp_lrsc:              cross priv_mode_u, lrsc;
    cp_Rtype:             cross priv_mode_u, Rtype;
    cp_RWtype:            cross priv_mode_u, RWtype;
    cp_Ftype:             cross priv_mode_u, Ftype;
    cp_fsqrt:             cross priv_mode_u, fsqrt;
    cp_fclass:            cross priv_mode_u, fclass;
    cp_fcvtif:            cross priv_mode_u, fcvtif;
    cp_fcvtif_fmt:        cross priv_mode_u, fcvtif_fmt;
    cp_fcvtfi:            cross priv_mode_u, fcvtfi;
    cp_fcvtfi_fmt:        cross priv_mode_u, fcvtfi_fmt;
    cp_fcvtff:            cross priv_mode_u, fcvtff;
    cp_fcvtff_fmt:        cross priv_mode_u, fcvtff_fmt;
    cp_fmvif:             cross priv_mode_u, fmvif;
    cp_fmvfi:             cross priv_mode_u, fmvfi;
    cp_fli:               cross priv_mode_u, fli;
    cp_fmvh:              cross priv_mode_u, fmvh;
    cp_fmvp:              cross priv_mode_u, fmvp;
    cp_cvtmodwd:          cross priv_mode_u, cvtmodwd;
    cp_cvtmodwdfrm:       cross priv_mode_u, cvtmodwdfrm;
    cp_branch:            cross priv_mode_u, branch;
    cp_jalr:              cross priv_mode_u, jalr;
    cp_privileged_funct3: cross priv_mode_u, privileged_funct3;
    cp_privileged_000:    cross priv_mode_u, privileged_000;
    cp_privileged_rd:     cross priv_mode_u, privileged_rd;
    cp_privileged_rs2:    cross priv_mode_u, privileged_rs2;
    cp_reserved:          cross priv_mode_u, reserved;
    cp_upperreg_rs1:      cross priv_mode_u, upper_reg_instrs, rs1_16_31, rd_1_15, rs2_1_15;
    cp_upperreg_rs2:      cross priv_mode_u, upper_reg_instrs, rs2_16_31, rs1_1_15, rd_1_15;
    cp_upperreg_rd:       cross priv_mode_u, upper_reg_instrs, rd_16_31, rs1_1_15, rs2_1_15;
    cp_upperreg_imm_rd:   cross priv_mode_u, upper_reg_addi, imm_0s_1s, rd_16_31, rs1_1_15;
    cp_upperreg_imm_rs1:  cross priv_mode_u, upper_reg_addi, imm_0s_1s, rs1_16_31, rd_1_15;
    cp_upperreg_fmv_rs1 : cross priv_mode_u, upper_reg_fmv, rs1_16_31, rd_1_15;
    cp_upperreg_fmv_rd :  cross priv_mode_u, upper_reg_fmv, rd_16_31, rs1_1_15;
    cp_amocas_odd :       cross priv_mode_u, amocas_odd;

    // ── Vector coverpoints crossed with priv_mode_u ──────────────────
    // Definitions are in RISCV_coverage_vect_instr.svh; only the cross
    // with privilege mode belongs here.

    // vset* reserved encodings
    cp_v_vsetvl:          cross priv_mode_u, v_vsetvl;
    cp_v_vsetvli_sew:     cross priv_mode_u, v_vsetvli_sew;
    cp_v_vsetvli_res:     cross priv_mode_u, v_vsetvli_res;
    cp_v_vsetivli_sew:    cross priv_mode_u, v_vsetivli_sew;
    cp_v_vsetivli_res:    cross priv_mode_u, v_vsetivli_res;

    // Vector load/store reserved encodings
    cp_vl_width:          cross priv_mode_u, vl_width;
    cp_vl_lumop:          cross priv_mode_u, vl_lumop;
    cp_vs_width:          cross priv_mode_u, vs_width;
    cp_vs_sumop:          cross priv_mode_u, vs_sumop;

    // Vector arithmetic funct6 × SEW
    cp_v_IVV_f6:          cross priv_mode_u, v_IVV_f6, current_vsew;
    cp_v_FVV_f6:          cross priv_mode_u, v_FVV_f6, current_vsew;
    cp_v_MVV_f6:          cross priv_mode_u, v_MVV_f6, current_vsew;
    cp_v_IVI_f6:          cross priv_mode_u, v_IVI_f6, current_vsew;
    cp_v_IVX_f6:          cross priv_mode_u, v_IVX_f6, current_vsew;
    cp_v_FVF_f6:          cross priv_mode_u, v_FVF_f6, current_vsew;
    cp_v_MVX_f6:          cross priv_mode_u, v_MVX_f6, current_vsew;

    // Vector unary instructions
    cp_v_VWRXUNARY0:      cross priv_mode_u, v_VWRXUNARY0, current_vsew;
    cp_v_VRXUNARY0:       cross priv_mode_u, v_VRXUNARY0, current_vsew;
    cp_v_VXUNARY0:        cross priv_mode_u, v_VXUNARY0, current_vsew;
    cp_v_VMUNARY0:        cross priv_mode_u, v_VMUNARY0, current_vsew;
    cp_v_VWFUNARY0:       cross priv_mode_u, v_VWFUNARY0, current_vsew;
    cp_v_VRFUNARY0:       cross priv_mode_u, v_VRFUNARY0, current_vsew;
    cp_v_VFUNARY0:        cross priv_mode_u, v_VFUNARY0, current_vsew;
    cp_v_VFUNARY1:        cross priv_mode_u, v_VFUNARY1, current_vsew;

    // Vector crypto
    cp_vopve:             cross priv_mode_u, v_vopve, current_vsew;
    cp_v_vaesvv:          cross priv_mode_u, v_vaesvv, current_vsew;
    cp_v_vaesvs:          cross priv_mode_u, v_vaesvs, current_vsew;

endgroup

covergroup Ssstrict_U_comp_instr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_comp_instr.svh"

    // main coverpoints
    cp_compressed00: cross priv_mode_u, compressed00;
    cp_compressed01: cross priv_mode_u, compressed01;
    cp_compressed10: cross priv_mode_u, compressed10;
endgroup


`ifdef H_SUPPORTED
// The S and U sweeps from VS-mode and VU-mode
covergroup Ssstrict_H_vscsr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    nonzerord: coverpoint ins.current.insn[11:7] {
        type_option.weight = 0;
        bins nonzero = { [1:$] }; // rd != 0
    }
    csrr: coverpoint ins.current.insn  {
        wildcard bins csrr = {CSRR};
    }
    csrrw: coverpoint ins.current.insn {
        wildcard bins csrrw = {CSRRW};
    }
    // Same CSRs as Ssstrict_S_scsr_cg, from VS-mode: S CSR numbers reach the VS replicas (vsatp must stay Bare), and
    // hypervisor and VS CSR numbers raise virtual instruction.  Insufficient permission CSRs tested in H_coverage.
    csr: coverpoint ins.current.insn[31:20]  {
        bins user_std0[] = {[12'h000:12'h0FF]};
        bins super_std0[] = {[12'h100:12'h17F]};
        ignore_bins satp = {CSR_SATP}; // satp accesses may cause complex side effects
        ignore_bins stvec = {CSR_STVEC}; // stvec accesses may cause complex side effects
        ignore_bins sscratch = {CSR_SSCRATCH}; // sscratch accesses may cause complex side effects
        bins super_std02[] = {[12'h181:12'h1FF]};
        bins hyper_std0[] = {[12'h200:12'h2FF]};
        ignore_bins mach_std0 = {[12'h300:12'h3FF]};
        bins user_std1[] = {[12'h400:12'h4FF]};
        bins super_std1[] = {[12'h500:12'h5BF]};
        ignore_bins super_custom1 = {[12'h5C0:12'h5FF]};
        // with H, htimedelta and htimedeltah need exist only if the time CSR does (norm:time_htimedelta_req), so
        // the sweep leaves them out without it; htimedeltah never exists on RV64
        bins hyper_std1a[] = {[12'h600:12'h604]};
        bins hyper_std1b[] = {[12'h606:12'h614]};
        bins hyper_std1c[] = {[12'h616:12'h6BF]};
        `ifndef H_SUPPORTED
            bins htimedelta  = {CSR_HTIMEDELTA};
            bins htimedeltah = {CSR_HTIMEDELTAH};
        `elsif UDB_TIME_CSR_IMPLEMENTED
            bins htimedelta  = {CSR_HTIMEDELTA};
            bins htimedeltah = {CSR_HTIMEDELTAH};
        `elsif UDB_MXLEN_64
            bins htimedeltah = {CSR_HTIMEDELTAH};
        `endif
        ignore_bins hyper_custom1 = {[12'h6C0:12'h6FF]};
        ignore_bins mach_std1 = {[12'h700:12'h7AF]};
        ignore_bins mach_debug = {[12'h7A0:12'h7AF]};
        ignore_bins debug_only = {[12'h7B0:12'h7BF]};
        ignore_bins mach_custom1 = {[12'h7C0:12'h7FF]};
        ignore_bins user_custom2 = {[12'h800:12'h8FF]};
        bins super_std2[] = {[12'h900:12'h9BF]};
        ignore_bins super_custom22 = {[12'h9C0:12'h9FF]};
        bins hyper_std2[] = {[12'hA00:12'hABF]};
        ignore_bins hyper_custom22 = {[12'hAC0:12'hAFF]};
        ignore_bins mach_std2 = {[12'hB00:12'hBBF]};
        ignore_bins mach_custom2 = {[12'hBC0:12'hBFF]};
        bins user_std3[] = {[12'hC00:12'hCBF]};
        ignore_bins user_custom3 = {[12'hCC0:12'hCFF]};
        bins super_std3[] = {[12'hD00:12'hDBF]};
        ignore_bins super_custom3 = {[12'hDC0:12'hDFF]};
        bins hyper_std3[] = {[12'hE00:12'hEBF]};
        ignore_bins hyper_custom3 = {[12'hEC0:12'hEFF]};
        ignore_bins mach_std3 = {[12'hF00:12'hFBF]};
        ignore_bins mach_custom3 = {[12'hFC0:12'hFFF]};
    }
    rs1_ones: coverpoint ins.current.rs1_val {
        bins ones = {'1};
    }
    rs1_edges: coverpoint ins.current.rs1_val {
        bins zero = {0};
        bins ones = {'1};
    }
    csrop: coverpoint ins.current.insn {
        wildcard bins csrrs = {CSRRS};
        wildcard bins csrrc = {CSRRC};
    }

    // main coverpoints
    cp_csrr:       cross csrr,  csr,   priv_mode_vs, nonzerord;
    cp_csrw_edges: cross csrrw, csr,   priv_mode_vs, rs1_edges;
    cp_csrcs:      cross csrop, csr,   priv_mode_vs, rs1_ones;
endgroup

covergroup Ssstrict_H_vucsr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    nonzerord: coverpoint ins.current.insn[11:7] {
        type_option.weight = 0;
        bins nonzero = { [1:$] }; // rd != 0
    }
    csrr: coverpoint ins.current.insn  {
        wildcard bins csrr = {CSRR};
    }
    csrrw: coverpoint ins.current.insn {
        wildcard bins csrrw = {CSRRW};
    }
    // Same CSRs as Ssstrict_U_ucsr_cg, from VU-mode.  Insufficient permission CSRs tested in H_coverage.
    csr: coverpoint ins.current.insn[31:20]  {
        bins user_std0[] = {[12'h000:12'h0FF]};
        ignore_bins super_std0 = {[12'h100:12'h17F]};
        ignore_bins super_std02 = {[12'h180:12'h1FF]};
        ignore_bins hyper_std0 = {[12'h200:12'h2FF]};
        ignore_bins mach_std0 = {[12'h300:12'h3FF]};
        bins user_std1[] = {[12'h400:12'h4FF]};
        ignore_bins super_std1 = {[12'h500:12'h5BF]};
        ignore_bins super_custom1 = {[12'h5C0:12'h5FF]};
        ignore_bins hyper_std1 = {[12'h600:12'h6BF]};
        ignore_bins hyper_custom1 = {[12'h6C0:12'h6FF]};
        ignore_bins mach_std1 = {[12'h700:12'h7AF]};
        ignore_bins mach_debug = {[12'h7A0:12'h7AF]};
        ignore_bins debug_only = {[12'h7B0:12'h7BF]};
        ignore_bins mach_custom1 = {[12'h7C0:12'h7FF]};
        ignore_bins user_custom2 = {[12'h800:12'h8FF]};
        ignore_bins super_std2 = {[12'h900:12'h9BF]};
        ignore_bins super_custom22 = {[12'h9C0:12'h9FF]};
        ignore_bins hyper_std2 = {[12'hA00:12'hABF]};
        ignore_bins hyper_custom22 = {[12'hAC0:12'hAFF]};
        ignore_bins mach_std2 = {[12'hB00:12'hBBF]};
        ignore_bins mach_custom2 = {[12'hBC0:12'hBFF]};
        bins user_std3[] = {[12'hC00:12'hCBF]};
        ignore_bins user_custom3 = {[12'hCC0:12'hCFF]};
        ignore_bins super_std3 = {[12'hD00:12'hDBF]};
        ignore_bins super_custom3 = {[12'hDC0:12'hDFF]};
        ignore_bins hyper_std3 = {[12'hE00:12'hEBF]};
        ignore_bins hyper_custom3 = {[12'hEC0:12'hEFF]};
        ignore_bins mach_std3 = {[12'hF00:12'hFBF]};
        ignore_bins mach_custom3 = {[12'hFC0:12'hFFF]};
    }
    rs1_ones: coverpoint ins.current.rs1_val {
        bins ones = {'1};
    }
    rs1_edges: coverpoint ins.current.rs1_val {
        bins zero = {0};
        bins ones = {'1};
    }
    csrop: coverpoint ins.current.insn {
        wildcard bins csrrs = {CSRRS};
        wildcard bins csrrc = {CSRRC};
    }

    // main coverpoints
    cp_csrr:       cross csrr,  csr,   priv_mode_vu, nonzerord;
    cp_csrw_edges: cross csrrw, csr,   priv_mode_vu, rs1_edges;
    cp_csrcs:      cross csrop, csr,   priv_mode_vu, rs1_ones;
endgroup

covergroup Ssstrict_H_instr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_instr.svh"
    `include "general/RISCV_coverage_vect_instr.svh"

    // main coverpoints
    cp_illegal:           cross priv_mode_vs_vu, illegal;
    cp_load:              cross priv_mode_vs_vu, load;
    cp_fload:             cross priv_mode_vs_vu, fload;
    cp_fence_cbo:         cross priv_mode_vs_vu, fence_cbo;
    cp_cbo_immediate:     cross priv_mode_vs_vu, cbo_immediate;
    cp_cbo_rd:            cross priv_mode_vs_vu, cbo_rd;
    cp_Itype:             cross priv_mode_vs_vu, Itype;
    cp_Itypef3:           cross priv_mode_vs_vu, Itypef3;
    cp_aes64ks1i:         cross priv_mode_vs_vu, aes64ks1i;
    cp_IWtype:            cross priv_mode_vs_vu, IWtype;
    cp_IWshift:           cross priv_mode_vs_vu, IWshift;
    cp_store:             cross priv_mode_vs_vu, store;
    cp_fstore:            cross priv_mode_vs_vu, fstore;
    cp_atomic_funct3:     cross priv_mode_vs_vu, atomic_funct3;
    cp_atomic_funct7:     cross priv_mode_vs_vu, atomic_funct7;
    cp_lrsc:              cross priv_mode_vs_vu, lrsc;
    cp_Rtype:             cross priv_mode_vs_vu, Rtype;
    cp_RWtype:            cross priv_mode_vs_vu, RWtype;
    cp_Ftype:             cross priv_mode_vs_vu, Ftype;
    cp_fsqrt:             cross priv_mode_vs_vu, fsqrt;
    cp_fclass:            cross priv_mode_vs_vu, fclass;
    cp_fcvtif:            cross priv_mode_vs_vu, fcvtif;
    cp_fcvtif_fmt:        cross priv_mode_vs_vu, fcvtif_fmt;
    cp_fcvtfi:            cross priv_mode_vs_vu, fcvtfi;
    cp_fcvtfi_fmt:        cross priv_mode_vs_vu, fcvtfi_fmt;
    cp_fcvtff:            cross priv_mode_vs_vu, fcvtff;
    cp_fcvtff_fmt:        cross priv_mode_vs_vu, fcvtff_fmt;
    cp_fmvif:             cross priv_mode_vs_vu, fmvif;
    cp_fmvfi:             cross priv_mode_vs_vu, fmvfi;
    cp_fli:               cross priv_mode_vs_vu, fli;
    cp_fmvh:              cross priv_mode_vs_vu, fmvh;
    cp_fmvp:              cross priv_mode_vs_vu, fmvp;
    cp_cvtmodwd:          cross priv_mode_vs_vu, cvtmodwd;
    cp_cvtmodwdfrm:       cross priv_mode_vs_vu, cvtmodwdfrm;
    cp_branch:            cross priv_mode_vs_vu, branch;
    cp_jalr:              cross priv_mode_vs_vu, jalr;
    cp_privileged_funct3: cross priv_mode_vs_vu, privileged_funct3;
    cp_privileged_000:    cross priv_mode_vs_vu, privileged_000;
    cp_privileged_rd:     cross priv_mode_vs_vu, privileged_rd;
    cp_privileged_rs2:    cross priv_mode_vs_vu, privileged_rs2;
    cp_reserved:          cross priv_mode_vs_vu, reserved;
    cp_upperreg_rs1:      cross priv_mode_vs_vu, upper_reg_instrs, rs1_16_31, rd_1_15, rs2_1_15;
    cp_upperreg_rs2:      cross priv_mode_vs_vu, upper_reg_instrs, rs2_16_31, rs1_1_15, rd_1_15;
    cp_upperreg_rd:       cross priv_mode_vs_vu, upper_reg_instrs, rd_16_31, rs1_1_15, rs2_1_15;
    cp_upperreg_imm_rd:   cross priv_mode_vs_vu, upper_reg_addi, imm_0s_1s, rd_16_31, rs1_1_15;
    cp_upperreg_imm_rs1:  cross priv_mode_vs_vu, upper_reg_addi, imm_0s_1s, rs1_16_31, rd_1_15;
    cp_upperreg_fmv_rs1 : cross priv_mode_vs_vu, upper_reg_fmv, rs1_16_31, rd_1_15;
    cp_upperreg_fmv_rd :  cross priv_mode_vs_vu, upper_reg_fmv, rd_16_31, rs1_1_15;
    cp_amocas_odd :       cross priv_mode_vs_vu, amocas_odd;

    // ── Vector coverpoints crossed with priv_mode_vs_vu ───────────────
    // Definitions are in RISCV_coverage_vect_instr.svh; only the cross
    // with privilege mode belongs here.

    // vset* reserved encodings
    cp_v_vsetvl:          cross priv_mode_vs_vu, v_vsetvl;
    cp_v_vsetvli_sew:     cross priv_mode_vs_vu, v_vsetvli_sew;
    cp_v_vsetvli_res:     cross priv_mode_vs_vu, v_vsetvli_res;
    cp_v_vsetivli_sew:    cross priv_mode_vs_vu, v_vsetivli_sew;
    cp_v_vsetivli_res:    cross priv_mode_vs_vu, v_vsetivli_res;

    // Vector load/store reserved encodings
    cp_vl_width:          cross priv_mode_vs_vu, vl_width;
    cp_vl_lumop:          cross priv_mode_vs_vu, vl_lumop;
    cp_vs_width:          cross priv_mode_vs_vu, vs_width;
    cp_vs_sumop:          cross priv_mode_vs_vu, vs_sumop;

    // Vector arithmetic funct6 × SEW
    cp_v_IVV_f6:          cross priv_mode_vs_vu, v_IVV_f6, current_vsew;
    cp_v_FVV_f6:          cross priv_mode_vs_vu, v_FVV_f6, current_vsew;
    cp_v_MVV_f6:          cross priv_mode_vs_vu, v_MVV_f6, current_vsew;
    cp_v_IVI_f6:          cross priv_mode_vs_vu, v_IVI_f6, current_vsew;
    cp_v_IVX_f6:          cross priv_mode_vs_vu, v_IVX_f6, current_vsew;
    cp_v_FVF_f6:          cross priv_mode_vs_vu, v_FVF_f6, current_vsew;
    cp_v_MVX_f6:          cross priv_mode_vs_vu, v_MVX_f6, current_vsew;

    // Vector unary instructions
    cp_v_VWRXUNARY0:      cross priv_mode_vs_vu, v_VWRXUNARY0, current_vsew;
    cp_v_VRXUNARY0:       cross priv_mode_vs_vu, v_VRXUNARY0, current_vsew;
    cp_v_VXUNARY0:        cross priv_mode_vs_vu, v_VXUNARY0, current_vsew;
    cp_v_VMUNARY0:        cross priv_mode_vs_vu, v_VMUNARY0, current_vsew;
    cp_v_VWFUNARY0:       cross priv_mode_vs_vu, v_VWFUNARY0, current_vsew;
    cp_v_VRFUNARY0:       cross priv_mode_vs_vu, v_VRFUNARY0, current_vsew;
    cp_v_VFUNARY0:        cross priv_mode_vs_vu, v_VFUNARY0, current_vsew;
    cp_v_VFUNARY1:        cross priv_mode_vs_vu, v_VFUNARY1, current_vsew;

    // Vector crypto
    cp_vopve:             cross priv_mode_vs_vu, v_vopve, current_vsew;
    cp_v_vaesvv:          cross priv_mode_vs_vu, v_vaesvv, current_vsew;
    cp_v_vaesvs:          cross priv_mode_vs_vu, v_vaesvs, current_vsew;

endgroup

covergroup Ssstrict_H_comp_instr_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_comp_instr.svh"

    // main coverpoints
    cp_compressed00: cross priv_mode_vs_vu, compressed00;
    cp_compressed01: cross priv_mode_vs_vu, compressed01;
    cp_compressed10: cross priv_mode_vs_vu, compressed10;
endgroup
`endif // H_SUPPORTED

`ifdef ZILX_SUPPORTED
covergroup Ssstrict_Zilx_cg with function sample(ins_t ins);
    option.per_instance = 0;
    illegal_instruction: coverpoint (
        `ifdef S_SUPPORTED
            ins.current.csr_wb[CSR_SCAUSE] ?
                get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code") :
        `endif
        get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE, "code")
    ) iff (ins.trap) {
        type_option.weight = 0;
        bins illegal = {ILLEGAL_INSTRUCTION};
    }
    reserved_funct3: coverpoint ins.current.insn[31:27]
        iff (ins.current.insn[6:0] == 7'b0101111 && ins.current.insn[26:25] == 0 &&
             ins.current.insn[14:12] == 3'b111) {
        type_option.weight = 0;
        bins unscaled = {5'b10010};
        bins scaled = {5'b11010};
        bins unsigned_word_index = {5'b11110};
    }
    unscaled_byte: coverpoint ins.current.insn[14:12]
        iff (ins.current.insn[6:0] == 7'b0101111 && ins.current.insn[31:25] == 7'b1001000) {
        type_option.weight = 0;
        bins signed_byte = {3'b000};
        bins unsigned_byte = {3'b100};
    }
    cp_funct3_rsv: cross reserved_funct3, illegal_instruction;
    cp_unscaled_byte_rsv: cross unscaled_byte, illegal_instruction;
    `ifdef UDB_MXLEN_32
        rv32_reserved: coverpoint {ins.current.insn[31:27], ins.current.insn[14:12]}
            iff (ins.current.insn[6:0] == 7'b0101111 && ins.current.insn[26:25] == 0) {
            type_option.weight = 0;
            bins unscaled_double = {8'b10010_011};
            bins unscaled_unsigned_word = {8'b10010_110};
            bins scaled_double = {8'b11010_011};
            bins scaled_unsigned_word = {8'b11010_110};
            bins unsigned_word_index[] = {[8'b11110_000:8'b11110_111]};
        }
        cp_rv32_rsv: cross rv32_reserved, illegal_instruction;
    `endif
endgroup
`endif

function void ssstrict_sample(int hart, int issue, ins_t ins);
    `ifdef ZILX_SUPPORTED
    Ssstrict_Zilx_cg.sample(ins);
    `endif
    `ifndef EXCLUDE_SM
    Ssstrict_Sm_mcsr_cg.sample(ins);
    Ssstrict_Sm_instr_cg.sample(ins);
    Ssstrict_Sm_comp_instr_cg.sample(ins);
    `endif
    Ssstrict_S_scsr_cg.sample(ins);
    Ssstrict_S_instr_cg.sample(ins);
    Ssstrict_S_comp_instr_cg.sample(ins);
    Ssstrict_U_ucsr_cg.sample(ins);
    Ssstrict_U_instr_cg.sample(ins);
    Ssstrict_U_comp_instr_cg.sample(ins);
    `ifdef H_SUPPORTED
    Ssstrict_H_vscsr_cg.sample(ins);
    Ssstrict_H_vucsr_cg.sample(ins);
    Ssstrict_H_instr_cg.sample(ins);
    Ssstrict_H_comp_instr_cg.sample(ins);
    `endif
endfunction
