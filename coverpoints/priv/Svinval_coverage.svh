///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage Covergroups
// Written: Umer Shahid umer@riscv.org September 2026
//
// Copyright (C) 2024 Harvey Mudd College, 10x Engineers, UET Lahore, Habib University
//
// SPDX-License-Identifier: Apache-2.0
//
////////////////////////////////////////////////////////////////////////////////////////////////

`define COVER_SVINVAL
covergroup Svinval_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include  "general/RISCV_coverage_standard_coverpoints.svh"

    cp_instr : coverpoint ins.current.insn {
        wildcard bins sfence_inval_ir = {SFENCE_INVAL_IR};
        wildcard bins sfence_w_inval  = {SFENCE_W_INVAL};
        wildcard bins sinval_vma      = {SINVAL_VMA};
        wildcard bins sfence_vma      = {SFENCE_VMA}; // not essential, but might as well cross it
    }
    cp_tvm : coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tvm")[0] {
        bins zero = {0};
    }
    cp_svinval : cross cp_instr, priv_mode_s_u, cp_tvm {
        // each instruction executed in S and U mode with TVM clear
    }

    // The SFENCE.W.INVAL, SINVAL.VMA, SFENCE.INVAL.IR sequence in S-mode after a leaf change, with x0 or a register
    // in rs1 and rs2.  The test checks that the next access uses the new leaf.
    sinval_vma : coverpoint ins.current.insn {
        wildcard bins sinval_vma = {SINVAL_VMA};
    }
    rs1 : coverpoint ins.get_gpr_reg(ins.current.rs1) iff (ins.ins_str inside {"sinval.vma"}) {
        bins x0       = {x0};
        bins register = {[x1:x31]};
    }
    rs2 : coverpoint ins.get_gpr_reg(ins.current.rs2) iff (ins.ins_str inside {"sinval.vma"}) {
        bins x0       = {x0};
        bins register = {[x1:x31]};
    }
    satp_paged : coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SATP, "mode") {
        bins paged = {[1:15]};
    }
    cp_sinval_vma : cross priv_mode_s, sinval_vma, satp_paged, rs1, rs2;
endgroup

// Sm tests are not part of a certificate without Sm (EXCLUDE_SM), so neither is their covergroup
`ifndef EXCLUDE_SM
covergroup Svinval_Sm_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include  "general/RISCV_coverage_standard_coverpoints.svh"

    cp_instr : coverpoint ins.current.insn {
        wildcard bins sfence_inval_ir = {SFENCE_INVAL_IR};
        wildcard bins sfence_w_inval  = {SFENCE_W_INVAL};
        wildcard bins sinval_vma      = {SINVAL_VMA};
        wildcard bins sfence_vma      = {SFENCE_VMA}; // not essential, but might as well cross it
    }
    cp_tvm : coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tvm")[0] {}
    cp_svinval : cross cp_instr, priv_mode_m_s_u, cp_tvm {
        // each instruction executed in every mode with mstatus.TVM clear and set
    }
 endgroup
`endif

// H tests need the hypervisor extension, so their covergroups are only in a configuration with H
`ifdef H_SUPPORTED
// H_TWO_STAGE: two-stage translation, for the invalidation tests
`include "general/RISCV_coverage_hypervisor.svh"

// Svinval instructions in HS, VS, U and VU modes with mstatus.TVM = 0 and hstatus.VTVM = 0, 1, and
// invalidation of changed VS-stage and G-stage leaves.
// Written: Julia Gong jgong@g.hmc.edu November 10, 2025
covergroup Svinval_H_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    svinval: coverpoint ins.current.insn {
        wildcard bins sfence_w_inval  = {SFENCE_W_INVAL};
        wildcard bins sinval_vma      = {SINVAL_VMA};
        wildcard bins sfence_inval_ir = {SFENCE_INVAL_IR};
        wildcard bins hinval_vvma     = {HINVAL_VVMA};
        wildcard bins hinval_gvma     = {HINVAL_GVMA};
    }
    mstatus_tvm: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tvm") {
        bins off = {0};
    }
    hstatus_vtvm: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtvm")[0] {}

    // mstatus.TVM = 1 and M-mode are in Svinval_SmH_cg
    cp_svinval: cross priv_mode_hs_vs_u_vu, svinval, mstatus_tvm, hstatus_vtvm;

    // The SFENCE.W.INVAL, HINVAL.VVMA or HINVAL.GVMA (or SINVAL.VMA in VS-mode), SFENCE.INVAL.IR sequence after a
    // VS-stage or G-stage leaf change, with x0 or a register in rs1 and rs2, with both stages paged or, for the
    // VS-stage, with hgatp = Bare.  The test checks that the next guest access uses the new leaf.
    hinval_vvma : coverpoint ins.current.insn {
        wildcard bins hinval_vvma = {HINVAL_VVMA};
    }
    sinval_vma : coverpoint ins.current.insn {
        wildcard bins sinval_vma = {SINVAL_VMA};
    }
    rs1 : coverpoint ins.get_gpr_reg(ins.current.rs1) iff (ins.ins_str inside {"sinval.vma", "hinval.vvma", "hinval.gvma"}) {
        bins x0       = {x0};
        bins register = {[x1:x31]};
    }
    rs2 : coverpoint ins.get_gpr_reg(ins.current.rs2) iff (ins.ins_str inside {"sinval.vma", "hinval.vvma", "hinval.gvma"}) {
        bins x0       = {x0};
        bins register = {[x1:x31]};
    }
    // VS-stage Sv39 (RV64) or Sv32 (RV32) with hgatp = Bare
    vs_only : coverpoint {get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSATP, "mode")[3:0],
                          get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGATP, "mode")[3:0]} {
        `ifdef UDB_SV39_VSMODE_TRANSLATION
            bins sv39_bare = {8'h80};
        `endif
        `ifdef UDB_SV32_VSMODE_TRANSLATION
            bins sv32_bare = {8'h10};
        `endif
    }

    cp_vsatp_hinval_vvma   : cross priv_mode_hs, hinval_vvma, vs_only, rs1, rs2;
    cp_vsatp_sinval_vma_vs : cross priv_mode_vs, sinval_vma, vs_only, rs1, rs2;
    `ifdef H_TWO_STAGE
        hinval_gvma : coverpoint ins.current.insn {
            wildcard bins hinval_gvma = {HINVAL_GVMA};
        }
        vsatp_paged : coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSATP, "mode") {
            bins paged = {[1:15]};
        }
        hgatp_paged : coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGATP, "mode") {
            bins paged = {[1:15]};
        }

        cp_hinval_vvma   : cross priv_mode_hs, hinval_vvma, vsatp_paged, hgatp_paged, rs1, rs2;
        cp_hinval_gvma   : cross priv_mode_hs, hinval_gvma, vsatp_paged, hgatp_paged, rs1, rs2;
        cp_sinval_vma_vs : cross priv_mode_vs, sinval_vma, vsatp_paged, hgatp_paged, rs1, rs2;

        // A guest physical address >> 2 in rs1 whose top two bits (33:32 for Sv32x4, 40:39 for Sv39x4) are 01, 10
        // or 11
        rs1_gpa_x4 : coverpoint x4_gpa_bits(ins, ins.current.rs1_val, 2) iff (ins.current.insn[19:15] != 0) {
            `ifdef UDB_MXLEN_64
                bins sv39x4_01 = {8'h81}; bins sv39x4_10 = {8'h82}; bins sv39x4_11 = {8'h83};
            `else
                bins sv32x4_01 = {8'h11}; bins sv32x4_10 = {8'h12}; bins sv32x4_11 = {8'h13};
            `endif
        }
        cp_hinval_gvma_x4 : cross priv_mode_hs, hinval_gvma, vsatp_paged, hgatp_paged, rs1_gpa_x4, rs2;
    `endif
endgroup

`ifndef EXCLUDE_SM
// Svinval instructions in M-mode with mstatus.TVM = 0, 1, and in HS, VS, U and VU modes with
// mstatus.TVM = 1, each with hstatus.VTVM = 0, 1.
// Written: David_Harris@hmc.edu 24 September 2026
covergroup Svinval_SmH_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    svinval: coverpoint ins.current.insn {
        wildcard bins sfence_w_inval  = {SFENCE_W_INVAL};
        wildcard bins sinval_vma      = {SINVAL_VMA};
        wildcard bins sfence_inval_ir = {SFENCE_INVAL_IR};
        wildcard bins hinval_vvma     = {HINVAL_VVMA};
        wildcard bins hinval_gvma     = {HINVAL_GVMA};
    }
    mstatus_tvm: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tvm")[0] {}
    mstatus_tvm_on: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tvm") {
        bins on = {1};
    }
    hstatus_vtvm: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtvm")[0] {}

    // Svinval_H_cg covers the lower modes with mstatus.TVM = 0
    cp_svinval_m:   cross priv_mode_m, svinval, mstatus_tvm, hstatus_vtvm;
    cp_svinval_tvm: cross priv_mode_hs_vs_u_vu, svinval, mstatus_tvm_on, hstatus_vtvm;
endgroup
`endif
`endif

// ---------------------
function void svinval_sample(int hart, int issue, ins_t ins);

    Svinval_cg.sample(ins);
    `ifndef EXCLUDE_SM
        Svinval_Sm_cg.sample(ins);
    `endif
    `ifdef H_SUPPORTED
        Svinval_H_cg.sample(ins);
        `ifndef EXCLUDE_SM
            Svinval_SmH_cg.sample(ins);
        `endif
    `endif
endfunction
