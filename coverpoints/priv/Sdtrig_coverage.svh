///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage Covergroups
//
// Written: Angela Zheng, angela20061015@gmail.com, 10 September 2026
//
// Copyright (C) 2026 Harvey Mudd College, 10x Engineers, UET Lahore, Habib University
//
// SPDX-License-Identifier: Apache-2.0
//
////////////////////////////////////////////////////////////////////////////////////////////////
`define COVER_SDTRIG
`include "general/RISCV_coverage_sdtrig_derived.svh"
`include "general/RISCV_coverage_sdtrig_functions.svh"

`ifndef EXCLUDE_SM
// group-local defines for the shared coverpoints, undefined at the end of the group
`define SDTRIG_SUITE_SM           // the tests run in M-mode
`define SDTRIG_ICOUNT_MODE_BIT 9  // icount tdata1.m: the tests count in M-mode

// An optional trigger CSR that this hart does not implement (cp_csr_unimplemented)
`ifndef UDB_TDATA2_IMPLEMENTED
    `define SDTRIG_CSR_UNIMPLEMENTED
`endif
`ifndef UDB_TDATA3_IMPLEMENTED
    `define SDTRIG_CSR_UNIMPLEMENTED
`endif
`ifndef UDB_TCONTROL_IMPLEMENTED
    `define SDTRIG_CSR_UNIMPLEMENTED
`endif
`ifndef UDB_MCONTEXT_IMPLEMENTED
    `define SDTRIG_CSR_UNIMPLEMENTED
`endif
`ifndef UDB_SCONTEXT_IMPLEMENTED
    `define SDTRIG_CSR_UNIMPLEMENTED
`endif
`ifndef UDB_HCONTEXT_IMPLEMENTED
    `define SDTRIG_CSR_UNIMPLEMENTED
`endif

covergroup Sdtrig_Sm_trig_module_reg_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_reg_coverpoints.svh"

    `ifdef SDTRIG_CSR_UNIMPLEMENTED
        csr_unimplemented: coverpoint ins.current.insn[31:20] {
            type_option.weight = 0;
            `ifndef UDB_TDATA2_IMPLEMENTED
                bins tdata2 = {CSR_TDATA2};
            `endif
            `ifndef UDB_TDATA3_IMPLEMENTED
                bins tdata3 = {CSR_TDATA3};
            `endif
            `ifndef UDB_TCONTROL_IMPLEMENTED
                bins tcontrol = {CSR_TCONTROL};
            `endif
            `ifndef UDB_MCONTEXT_IMPLEMENTED
                bins mcontext = {CSR_MCONTEXT};
            `endif
            `ifndef UDB_SCONTEXT_IMPLEMENTED
                bins scontext = {CSR_SCONTEXT};
            `endif
            `ifndef UDB_HCONTEXT_IMPLEMENTED
                bins hcontext = {CSR_HCONTEXT};
            `endif
        }
    `endif

    // main coverpoints
    cp_tdata_write:           cross priv_mode_m, triggernum, type_disabled, csr_tdata, csr_access;          // NTRIG * 3 CSRs * 2 values
    cp_csr_access_global:     cross priv_mode_m, csr_global_reg, csr_access;                                // implemented global CSRs * 2 values
    cp_csr_access_local:      cross priv_mode_m, triggernum, csr_local_reg, csr_access;                     // NTRIG * 4 CSRs * 2 values
    cp_tselect_trigs:         cross priv_mode_m, triggernum, csrr, csr_tinfo, tinfo_exists, tinfo_version;  // NTRIG
    cp_tselect_nonexistent:   cross priv_mode_m, csrw, csr_tselect, tselect_past_last;                      // 1
    `ifdef SDTRIG_MCONTROL6_ANY
        cp_tdata1_mode_hardwired: cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_type_six, priv_bits;  // mcontrol6 triggers
    `endif
    cp_tinfo_read_only:       cross priv_mode_m, triggernum, csr_tinfo, csr_access;                         // NTRIG
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_M_WRITABLE  // the mcontrol6 case writes m = 1
        cp_tdata1_dmode_mcontrol6: cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_write_mcontrol6, dmode_written, dmode_after;  // mcontrol6 triggers
    `endif
    `endif
    `ifdef SDTRIG_ICOUNT_ANY
        cp_tdata1_dmode_icount:    cross priv_mode_m, triggernum_icount, csrw, csr_tdata1, tdata1_write_icount, dmode_written, dmode_after;        // icount triggers
    `endif
    `ifdef SDTRIG_CSR_UNIMPLEMENTED
        cp_csr_unimplemented: cross priv_mode_m, csr_unimplemented, csr_read_write, illegal_insn_trap;     // unimplemented optional CSRs * 2 accesses
    `endif
endgroup

`ifdef UDB_TCONTROL_IMPLEMENTED
// cp_tcontrol_enable, for add x0, x1, x2 watched by an M-mode execute trigger: 1 = it ran with tcontrol.mte = 0 and
// nothing fired; 2 = with mte = 1 the trigger fired on it (mepc = tdata2); 0 = anything else
function automatic logic [1:0] sdtrig_tcontrol_exec_outcome(ins_t ins);
    logic mte = get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TCONTROL, "mte")[0];
    if (sdtrig_exec_fired(ins) &&
        get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MEPC) ==
        get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_TDATA2))
        return mte ? 2'd2 : 2'd0;
    if (ins.current.insn == 32'h00208033 &&
        ins.current.pc_rdata == get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_TDATA2))
        return mte ? 2'd0 : 2'd1;
    return 2'd0;
endfunction

covergroup Sdtrig_Sm_tcontrol_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"

    mte: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TCONTROL, "mte")[0] {}
    mpte: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TCONTROL, "mpte")[0] {}
    tcontrol_exec_outcome: coverpoint sdtrig_tcontrol_exec_outcome(ins) {
        bins mte_0_not_fired = {2'd1};
        bins mte_1_fired     = {2'd2};
    }

    // main coverpoints
    `ifdef UDB_SDTRIG_BREAKPOINT_REENTRANCY_USE_TCONTROL
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_M_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE
        cp_tcontrol_enable: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_execute_on, tdata1_select_adr, tdata1_action_breakpoint, tdata1_chain_disabled, tcontrol_exec_outcome;  // NTRIG * 2 mte
    `endif
    `endif
    `endif
    `endif
    cp_tcontrol_mtrap:      cross priv_mode_m, mte, mpte, illegal_insn_trap;                                                  // 2 mte * 2 mpte
    cp_tcontrol_mret:       cross priv_mode_m, mte, mpte, mret;                                                               // 2 mte * 2 mpte
endgroup
`endif

covergroup Sdtrig_Sm_access_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_access_coverpoints.svh"

    // main coverpoints
    // each trigger with each type it supports * implemented CSRs (4-8) * 5 accesses
    cp_csr_access_common_disabled:      cross priv_mode_m, triggernum, access_disabled, csr_common_reg, csr_access_common;
    `ifdef SDTRIG_ICOUNT_ANY
        cp_csr_access_common_icount:    cross priv_mode_m, triggernum_icount, access_icount, csr_common_reg, csr_access_common;
    `endif
    `ifdef SDTRIG_ITRIGGER_ANY
        cp_csr_access_common_itrigger:  cross priv_mode_m, triggernum_itrigger, access_itrigger, csr_common_reg, csr_access_common;
    `endif
    `ifdef SDTRIG_ETRIGGER_ANY
        cp_csr_access_common_etrigger:  cross priv_mode_m, triggernum_etrigger, access_etrigger, csr_common_reg, csr_access_common;
    `endif
    `ifdef SDTRIG_MCONTROL6_ANY
        cp_csr_access_common_mcontrol6: cross priv_mode_m, triggernum_mcontrol6, access_mcontrol6, csr_common_reg, csr_access_common;
    `endif
endgroup

`ifdef SDTRIG_ICOUNT_ANY
`ifdef UDB_SDTRIG_M_WRITABLE  // the icount tests count in M-mode
covergroup Sdtrig_Sm_icount_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_icount_coverpoints.svh"

    `ifndef UDB_SDTRIG_ICOUNT_COUNT_HARDWIRED_1
        // cp_icount_self_write: csrw tdata1 = icount with count = 100 on an icount trigger armed with count = 1, m = 1
        icount_self_write: coverpoint {sdtrig_icount_count(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1)) == 1,
                                       get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1)[9],
                                       ins.current.rs1_val[XLEN-1:XLEN-4] == 4'd3, sdtrig_icount_count(ins.current.rs1_val) == 100} {
            type_option.weight = 0;
            bins count_one_rewritten = {4'b1111};
        }
    `endif

    // main coverpoints
    `ifdef UDB_SDTRIG_ICOUNT_COUNT_HARDWIRED_1
        cp_icount_hardwired: cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_hardwired, hardwired_result;  // NTRIG
    `else
        cp_icount_instr:      cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_gt1, icount_count_result;  // NTRIG * 2 m
        cp_icount_instr_fire: cross priv_mode_m, triggernum_icount, icount_fired, fired_gt1_mode;                                          // NTRIG
        cp_icount_eq0:        cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_zero_mode, icount_eq0_result; // NTRIG * 2 pending
        cp_icount_eq0_fire:   cross priv_mode_m, triggernum_icount, icount_fired, fired_zero_pending, csrw, csr_tdata1;                // NTRIG; the tdata1 write that arms the pending trigger: it fires before the next instruction
        cp_icount_self_write: cross priv_mode_m, triggernum_icount, csrw, csr_tdata1, icount_self_write;                               // NTRIG
    `endif
    cp_icount_trap:           cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_one, icount_count_result;   // NTRIG * 2 m
    cp_icount_trap_fire:      cross priv_mode_m, triggernum_icount, icount_fired, fired_one_mode, mret;                                     // NTRIG
endgroup
`endif
`endif

`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_M_WRITABLE  // the tests enable the triggers in M-mode
`ifdef SDTRIG_LRSC_OR_AMO
covergroup Sdtrig_Sm_a_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_a_coverpoints.svh"

    // main coverpoints
    `ifdef ZALRSC_SUPPORTED
        cp_lrsc_addr: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_select_adr, tdata2_rs1, tdata1_xsl_one, lrsc_op, a_outcome;        // NTRIG * 2 tdata2 * 3 xsl * 2 (RV64 4) ops
        `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE
            cp_lrsc_data: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_select_data, a_tdata2_data, tdata1_xsl_one, lrsc_op_xlen, a_outcome; // NTRIG * 2 tdata2 * 3 xsl * 2 ops
        `endif
    `endif
    `ifdef ZAAMO_SUPPORTED
        cp_amo:       cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_select_adr, tdata2_rs1, tdata1_xsl_one, amo_op, a_outcome;         // NTRIG * 2 tdata2 * 3 xsl * 9 (RV64 18) ops
    `endif
endgroup
`endif
`endif
`endif

`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_M_WRITABLE  // the tests enable the triggers in M-mode
`ifdef SDTRIG_CBO_OR_PREFETCH
covergroup Sdtrig_Sm_cache_operations_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_cache_coverpoints.svh"

    // main coverpoints
    `ifdef ZICBOM_SUPPORTED
        cp_cache_zicbom: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, cbo_tdata2, cbo_select, tdata1_size, tdata1_xsl_one, cbom_op, cbo_outcome;                  // NTRIG * 4 tdata2 * 2 select * sizes * 3 xsl * 3 ops
    `endif
    `ifdef ZICBOZ_SUPPORTED
        cp_cache_zicboz: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, cbo_tdata2, cbo_select, tdata1_size, tdata1_xsl_one, cboz_op, cbo_outcome;                  // NTRIG * 4 tdata2 * 2 select * sizes * 3 xsl
    `endif
    `ifdef ZICBOP_SUPPORTED
    `ifdef UDB_SDTRIG_MCONTROL6_LOAD_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_cache_zicbop: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata2_rs1, cbo_select, tdata1_size_any, tdata1_xsl_load_store, prefetch_op, cbo_outcome; // NTRIG * 2 tdata2 * 2 select * 3 ops
    `endif
    `endif
    `endif
endgroup
`endif
`endif
`endif

`ifdef ZVL32B_SUPPORTED
`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_M_WRITABLE  // the tests enable the triggers in M-mode
covergroup Sdtrig_Sm_combined_accesses_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_vector_coverpoints.svh"

    // main coverpoints
    cp_vector_load_store: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_select_adr, tdata2_rs1, tdata1_size, vec_vl_one, vec_unmasked, vec_access, vec_xsl, vec_outcome;  // NTRIG * 2 tdata2 * sizes * 6 (Zve64x 8) accesses
    cp_vector_accesses:   cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_select_adr, vec_tdata2, tdata1_size_any, vec_vl, vec_unmasked, vec_access, vec_xsl, vec_outcome;    // NTRIG * 3 tdata2 * 2 vl * 6 (8) accesses
    cp_vector_mask:       cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_select_adr, vec_tdata2_plus_8, tdata1_size_any, vec_vl_reaches_8, vec_masked, vec_element_8, vec_access, vec_xsl, vec_outcome; // NTRIG * 2 mask states * 6 (8) accesses
endgroup
`endif
`endif
`endif

`ifdef SDTRIG_ITRIGGER_ANY
covergroup Sdtrig_Sm_itrigger_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_trap_coverpoints.svh"

    // interrupts taken in M from M
    itrigger_code_m: coverpoint sdtrig_trap_cause(ins)[7:0] {
        type_option.weight = 0;
        `ifdef UDB_MSI_INTR_IMPL
            `ifdef UDB_SDTRIG_ITRIGGER_SUPPORTED_INTERRUPTS_3 bins msi = {8'd3}; `endif
        `endif
        `ifdef UDB_MTI_INTR_IMPL
            `ifdef UDB_SDTRIG_ITRIGGER_SUPPORTED_INTERRUPTS_7 bins mti = {8'd7}; `endif
        `endif
        `ifdef UDB_MEI_INTR_IMPL
            `ifdef UDB_SDTRIG_ITRIGGER_SUPPORTED_INTERRUPTS_11 bins mei = {8'd11}; `endif
        `endif
        `ifdef S_SUPPORTED
            `ifdef UDB_SSI_INTR_IMPL
                `ifdef UDB_SDTRIG_ITRIGGER_SUPPORTED_INTERRUPTS_1 bins ssi = {8'd1}; `endif
            `endif
            `ifdef UDB_STI_INTR_IMPL
                `ifdef UDB_SDTRIG_ITRIGGER_SUPPORTED_INTERRUPTS_5 bins sti = {8'd5}; `endif
            `endif
            `ifdef UDB_SEI_INTR_IMPL
                `ifdef UDB_SDTRIG_ITRIGGER_SUPPORTED_INTERRUPTS_9 bins sei = {8'd9}; `endif
            `endif
            `ifdef SSCOFPMF_SUPPORTED
                `ifdef UDB_SDTRIG_ITRIGGER_SUPPORTED_INTERRUPTS_13 bins lcofi = {8'd13}; `endif
            `endif
        `endif
    }

    // main coverpoints: each origin needs its mode bit writable
    `ifdef UDB_SDTRIG_M_WRITABLE
        cp_itrigger_m:           cross exec_mode_m, triggernum_itrigger, itrigger_interrupt, itrigger_code_m, trap_not_delegated, trap_selected, trap_result_m;           // NTRIG * interrupts * 2 m
        cp_itrigger_m_other:     cross exec_mode_m, triggernum_itrigger, itrigger_interrupt, trap_not_delegated, trap_not_selected, trap_result_m;                         // NTRIG * 2 m
    `endif
    `ifdef S_SUPPORTED
    `ifdef UDB_SDTRIG_S_WRITABLE
        cp_itrigger_s:       cross exec_mode_s, triggernum_itrigger, itrigger_interrupt, itrigger_code_s, trap_delegated, trap_selected, trap_result_s;               // NTRIG * S interrupts * 2 s
        cp_itrigger_s_other: cross exec_mode_s, triggernum_itrigger, itrigger_interrupt, trap_delegated, trap_not_selected, trap_result_s_other;                       // NTRIG * 2 s
    `endif
    `ifdef UDB_SDTRIG_U_WRITABLE
        cp_itrigger_u:       cross exec_mode_u, triggernum_itrigger, itrigger_interrupt, itrigger_code_s, trap_delegated, trap_selected, trap_result_s;           // NTRIG * S interrupts * 2 u
        cp_itrigger_u_other: cross exec_mode_u, triggernum_itrigger, itrigger_interrupt, trap_delegated, trap_not_selected, trap_result_s_other;                   // NTRIG * 2 u
    `endif
    `endif
endgroup
`endif

`ifdef SDTRIG_ETRIGGER_ANY
covergroup Sdtrig_Sm_etrigger_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_trap_coverpoints.svh"

    // exceptions raised in M. Page faults come from loads and stores with MPRV = 1, MPP = U.
    etrigger_code_m: coverpoint sdtrig_trap_cause(ins)[7:0] {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_1 bins iacc = {8'd1}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_2 bins ill  = {8'd2}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_5 bins lacc = {8'd5}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_7 bins sacc = {8'd7}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_11 bins ecm  = {8'd11}; `endif
        `ifdef UDB_MXLEN_64
            `ifdef SV39_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `else
            `ifdef SV32_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `endif
    }
    // exceptions raised in S, handled in M
    etrigger_code_s: coverpoint sdtrig_trap_cause(ins)[7:0] {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_1 bins iacc = {8'd1}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_2 bins ill  = {8'd2}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_5 bins lacc = {8'd5}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_7 bins sacc = {8'd7}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_9 bins ecs  = {8'd9}; `endif
        `ifdef UDB_MXLEN_64
            `ifdef SV39_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_12 bins ipf = {8'd12}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `else
            `ifdef SV32_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_12 bins ipf = {8'd12}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `endif
    }
    // exceptions raised in U, handled in M
    etrigger_code_u: coverpoint sdtrig_trap_cause(ins)[7:0] {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_1 bins iacc = {8'd1}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_2 bins ill  = {8'd2}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_5 bins lacc = {8'd5}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_7 bins sacc = {8'd7}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_8 bins ecu  = {8'd8}; `endif
        `ifdef UDB_MXLEN_64
            `ifdef SV39_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_12 bins ipf = {8'd12}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `else
            `ifdef SV32_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_12 bins ipf = {8'd12}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `endif
    }
    // exceptions raised in S and delegated to S. ecall from S is not: the T-SBI return to M is itself one.
    // A delegated illegal instruction is not either: a DUT that emulates the time CSR forwards it in software.
    etrigger_code_s_deleg: coverpoint sdtrig_trap_cause(ins)[7:0] {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_1 bins iacc = {8'd1}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_5 bins lacc = {8'd5}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_7 bins sacc = {8'd7}; `endif
        `ifdef UDB_MXLEN_64
            `ifdef SV39_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_12 bins ipf = {8'd12}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `else
            `ifdef SV32_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_12 bins ipf = {8'd12}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `endif
    }
    // exceptions raised in U and delegated to S
    etrigger_code_u_deleg: coverpoint sdtrig_trap_cause(ins)[7:0] {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_1 bins iacc = {8'd1}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_5 bins lacc = {8'd5}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_7 bins sacc = {8'd7}; `endif
        `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_8 bins ecu  = {8'd8}; `endif
        `ifdef UDB_MXLEN_64
            `ifdef SV39_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_12 bins ipf = {8'd12}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `else
            `ifdef SV32_SUPPORTED
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_12 bins ipf = {8'd12}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_13 bins lpf = {8'd13}; `endif
                `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_15 bins spf = {8'd15}; `endif
            `endif
        `endif
    }

    // main coverpoints: each origin needs its mode bit writable
    `ifdef UDB_SDTRIG_M_WRITABLE
        cp_etrigger_m:               cross exec_mode_m, triggernum_etrigger, etrigger_exception, etrigger_code_m, trap_selected, trap_result_m;                             // NTRIG * M exceptions * 2 m
        cp_etrigger_m_other:         cross exec_mode_m, triggernum_etrigger, etrigger_exception, trap_not_selected, trap_result_m;                                           // NTRIG * 2 m
    `endif
    `ifdef S_SUPPORTED
    `ifdef UDB_SDTRIG_S_WRITABLE
        cp_etrigger_s:           cross exec_mode_s, triggernum_etrigger, etrigger_exception, etrigger_code_s, trap_not_delegated, trap_selected, trap_result_m;         // NTRIG * S exceptions * 2 s
        cp_etrigger_s_deleg:     cross exec_mode_s, triggernum_etrigger, etrigger_exception, etrigger_code_s_deleg, trap_delegated, trap_selected, trap_result_s;       // NTRIG * delegated S exceptions * 2 s
        cp_etrigger_s_other:     cross exec_mode_s, triggernum_etrigger, etrigger_exception, trap_not_delegated, trap_not_selected, trap_result_m;                       // NTRIG * 2 s
    `endif
    `ifdef UDB_SDTRIG_U_WRITABLE
        cp_etrigger_u:       cross exec_mode_u, triggernum_etrigger, etrigger_exception, etrigger_code_u, trap_not_delegated, trap_selected, trap_result_m;     // NTRIG * U exceptions * 2 u
        cp_etrigger_u_deleg: cross exec_mode_u, triggernum_etrigger, etrigger_exception, etrigger_code_u_deleg, trap_delegated, trap_selected, trap_result_s;   // NTRIG * delegated U exceptions * 2 u
        cp_etrigger_u_other: cross exec_mode_u, triggernum_etrigger, etrigger_exception, trap_not_delegated, trap_not_selected, trap_result_m;                   // NTRIG * 2 u
    `endif
    `endif
endgroup
`endif

`ifdef SDTRIG_MCONTROL6_ANY
covergroup Sdtrig_Sm_mcontrol6_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_mcontrol6_coverpoints.svh"

    // main coverpoints
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE  // the m = 1 bins need a writable m bit (tdata1_m)
        cp_mcontrol6_priv_mode: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_adr, tdata1_xsl_store, tdata2_adr, sw { // NTRIG * 2 m modes
            ignore_bins no_match = binsof(tdata2_adr.zero);
        }
    `endif
    `ifdef SDTRIG_MATCH_NAPOT
        cp_mcontrol6_napot_allones: cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata2, tdata1_type_mcontrol6, tdata1_match_napot, tdata2_write_ones; // NTRIG * 2 match
    `endif
    `ifdef UDB_SDTRIG_M_WRITABLE
        cp_mcontrol6_execute_adr:     cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_adr, tdata1_xsl, exec_adr_target;                                                             // NTRIG * 8 xsl * 2 tdata2
        cp_mcontrol6_load_store_adr:  cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_adr, tdata1_xsl, tdata2_ls_adr, store_offset, lw_sw;                                    // NTRIG * 8 xsl * 3 tdata2 * 2 offsets * 2 instrs
    `ifdef SDTRIG_EXEC_ADR_SIZE
    `ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE
        cp_mcontrol6_execute_adr_size: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_select_adr, tdata1_execute_on, exec_adr_size_case; // NTRIG * legal (size, instruction) pairs (up to 8)
    `endif
    `endif
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_LOAD_WRITABLE
        cp_mcontrol6_load_store_size: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_select_adr, tdata1_xsl_load_store, tdata1_size_ls, tdata2_adr, load_store_instr;               // NTRIG * 5 sizes * 2 tdata2 * instrs
    `endif
    `endif
    `ifdef SDTRIG_MATCH_SIZE_STORE
        cp_mcontrol6_match_size_store:   cross priv_mode_m, triggernum_mcontrol6, ms_match, tdata1_size_data, ms_store_case;  // NTRIG * legal matches * legal sizes * 3
    `endif
    `ifdef SDTRIG_MATCH_SIZE_LOAD
        cp_mcontrol6_match_size_load:    cross priv_mode_m, triggernum_mcontrol6, ms_match, tdata1_size_data, ms_load_case;   // NTRIG * legal matches * legal sizes * 3
    `endif
    `ifdef SDTRIG_MATCH_SIZE_EXEC
        cp_mcontrol6_match_size_execute: cross priv_mode_m, triggernum_mcontrol6, ms_match_exec, ms_size_exec, ms_exec_case; // NTRIG * legal matches * sizes 2/3 * 2
    `endif
    `ifdef SDTRIG_MATCH_SIZE_EXEC16
        cp_mcontrol6_match_size_execute_other: cross priv_mode_m, triggernum_mcontrol6, ms_match_exec, ms_size_exec16, ms_exec_other; // NTRIG * legal matches (RV64: but 5, 13)
    `endif
    `ifdef SDTRIG_CHAIN_3
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_mcontrol6_chain_long: cross priv_mode_m, triggernum_chain_end, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_select_adr, tdata1_size_any, tdata1_xsl_store, store_xlen, chain_store_x0, chain_store_adr, chain_fired; // chain lengths * 2
    `endif
    `endif
    `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE  // select = 1 (data)
        cp_mcontrol6_execute_data:    cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_data, tdata1_xsl, exec_data_target;                                                     // NTRIG * 8 xsl * 2 tdata2
        cp_mcontrol6_load_store_data: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_data, tdata1_xsl, load_store_xlen;                                                            // NTRIG * 8 xsl * 2 instrs
    `ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_LOAD_WRITABLE
        cp_mcontrol6_execute_size:    cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_select_data, tdata1_xsl_load_store_execute, tdata1_size, tdata2_exec_size, exec_size_target;              // NTRIG * 7 sizes * 2 tdata2 * 2 instrs
    `endif
    `endif
    `endif
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_mcontrol6_match:           cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_size_any, tdata1_select_data, tdata1_xsl_store, tdata1_match_cmp, store_data_cmp, store_xlen;                   // NTRIG * 4 match * 5 values
    `ifdef SDTRIG_MATCH_NAPOT
        cp_mcontrol6_match_napot: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_size_any, tdata1_select_data, tdata1_xsl_store, tdata1_match_napot, tdata2_napot, store_data_napot, store_xlen; // NTRIG * 2 match * min(maskmax6, XLEN-1) tdata2 * 3 values
    `endif
    `ifdef SDTRIG_MATCH_MASK
        cp_mcontrol6_match_mask:  cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_size_any, tdata1_select_data, tdata1_xsl_store, tdata1_match_mask, store_data_mask, store_xlen;                 // NTRIG * 4 match * 11 values
    `endif
    `ifdef SDTRIG_SIZE_DATA
        cp_mcontrol6_size_data: cross priv_mode_m, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_m_on, tdata1_chain_disabled, tdata1_select_data, tdata1_xsl_store, tdata1_size_data, size_data_case, size_data_outcome; // NTRIG * sizes * 3
    `endif
    `ifdef SDTRIG_CHAIN_ANY_PAIR
        cp_mcontrol6_chain_adr:       cross priv_mode_m, triggernum_chain, tdata1_type_mcontrol6, tdata1_m_on, tdata1_select_data, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_xsl_store, store_data_chain, store_offset, store_xlen;                    // (NTRIG-1) * 2 data * 2 adr
    `endif
    `endif
    `endif
    `endif
endgroup
`endif

`ifdef UDB_TDATA3_IMPLEMENTED
covergroup Sdtrig_Sm_textra_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_textra_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_trap_coverpoints.svh"

    // itrigger/etrigger textra: the trap the trigger watches, handled in S, fired into M iff the context matches
    textra_trap_mcontext: coverpoint sdtrig_textra_trap_outcome(ins) {
        type_option.weight = 0;
        bins mismatch_suppressed = {3'b01_0};
        bins match_fired         = {3'b01_1};
    }
    textra_trap_scontext: coverpoint sdtrig_textra_trap_outcome(ins) {
        type_option.weight = 0;
        bins mismatch_suppressed = {3'b10_0};
        bins match_fired         = {3'b10_1};
    }

    // main coverpoints
    // icount triggers enabled in M-mode
    `ifdef SDTRIG_ICOUNT_ANY
    `ifdef UDB_SDTRIG_M_WRITABLE
    `ifdef SDTRIG_TEXTRA_MCONTEXT
        cp_textra_mcontext_icount:          cross priv_mode_m, triggernum_icount, csrw, csr_tdata1, tdata1_write_icount, mhselect_mcontext, sselect_ignore, mcontext_match;  // icount triggers * 2
    `endif
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_scontext_icount:          cross priv_mode_m, triggernum_icount, csrw, csr_tdata1, tdata1_write_icount, sselect_scontext, sbytemask, scontext_match;  // icount triggers * 5 (RV32 3) masks * 2
        cp_textra_scontext_all_icount:      cross priv_mode_m, triggernum_icount, csrw, csr_tdata1, tdata1_write_icount, sselect_scontext, sbytemask_all, scontext_match_only;  // icount triggers
    `endif
    `ifdef SDTRIG_TEXTRA_MCONTEXT
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_double_context_icount:    cross priv_mode_m, triggernum_icount, csrw, csr_tdata1, tdata1_write_icount, mhselect, sselect, mcontext_match, scontext_match;  // icount triggers * 16
    `endif
    `endif
    `ifdef S_SUPPORTED
    `ifdef UDB_SDTRIG_TEXTRA_SSELECT_ASID_MATCH
        cp_textra_asid_icount:              cross priv_mode_m, triggernum_icount, csrw, csr_tdata1, tdata1_write_icount, mhselect_ignore, sselect_asid, asid_match;  // icount triggers * 2
        cp_textra_asid_sbytemask_icount:    cross priv_mode_m, triggernum_icount, csrw, csr_tdata1, tdata1_write_icount, mhselect_ignore, sselect_asid, sbytemask_all, asid_match;  // icount triggers * 2
    `endif
    `endif
    `endif
    `endif
    // mcontrol6 triggers enabled in M-mode with store data matching
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_M_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
    `ifdef SDTRIG_TEXTRA_MCONTEXT
        cp_textra_mcontext_mcontrol6:       cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_write_mcontrol6, mhselect_mcontext, sselect_ignore, mcontext_match;  // mcontrol6 triggers * 2
    `endif
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_scontext_mcontrol6:       cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_write_mcontrol6, sselect_scontext, sbytemask, scontext_match;  // mcontrol6 triggers * 5 (RV32 3) masks * 2
        cp_textra_scontext_all_mcontrol6:   cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_write_mcontrol6, sselect_scontext, sbytemask_all, scontext_match_only;  // mcontrol6 triggers
    `endif
    `ifdef SDTRIG_TEXTRA_MCONTEXT
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_double_context_mcontrol6: cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_write_mcontrol6, mhselect, sselect, mcontext_match, scontext_match;  // mcontrol6 triggers * 16
    `endif
    `endif
    `ifdef S_SUPPORTED
    `ifdef UDB_SDTRIG_TEXTRA_SSELECT_ASID_MATCH
        cp_textra_asid_mcontrol6:           cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_write_mcontrol6, mhselect_ignore, sselect_asid, asid_match;  // mcontrol6 triggers * 2
        cp_textra_asid_sbytemask_mcontrol6: cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_write_mcontrol6, mhselect_ignore, sselect_asid, sbytemask_all, asid_match;  // mcontrol6 triggers * 2
    `endif
    `endif
    `endif
    `endif
    `endif
    `endif
    `ifndef H_SUPPORTED
    `ifdef SDTRIG_ICOUNT_ANY
        cp_textra_mhselect_no_h_icount:    cross priv_mode_m, triggernum_icount, csrw, csr_tdata3, armed_icount, mhselect_written, mhselect_legal;  // icount triggers * 6
    `endif
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE
        cp_textra_mhselect_no_h_mcontrol6: cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata3, armed_mcontrol6, mhselect_written, mhselect_legal;  // mcontrol6 triggers * 6
    `endif
    `endif
    `endif
    `ifdef S_SUPPORTED
    `ifdef UDB_SDTRIG_S_WRITABLE
    `ifdef SDTRIG_TEXTRA_MCONTEXT
    `ifdef SDTRIG_ITRIGGER_ANY
        cp_textra_itrigger_mcontext: cross exec_mode_s, triggernum_itrigger, itrigger_interrupt, trap_delegated, trap_selected, textra_trap_mcontext;  // NTRIG * 2
    `endif
    `endif
    `ifdef SDTRIG_TEXTRA_MCONTEXT
    `ifdef SDTRIG_ETRIGGER_ANY
        cp_textra_etrigger_mcontext: cross exec_mode_s, triggernum_etrigger, etrigger_exception, trap_delegated, trap_selected, textra_trap_mcontext;  // NTRIG * 2
    `endif
    `endif
    `ifdef SDTRIG_TEXTRA_SCONTEXT
    `ifdef SDTRIG_ITRIGGER_ANY
        cp_textra_itrigger_scontext: cross exec_mode_s, triggernum_itrigger, itrigger_interrupt, trap_delegated, trap_selected, textra_trap_scontext;  // NTRIG * 2
    `endif
    `endif
    `ifdef SDTRIG_TEXTRA_SCONTEXT
    `ifdef SDTRIG_ETRIGGER_ANY
        cp_textra_etrigger_scontext: cross exec_mode_s, triggernum_etrigger, etrigger_exception, trap_delegated, trap_selected, textra_trap_scontext;  // NTRIG * 2
    `endif
    `endif
    `endif
    `endif
endgroup
`endif

`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE  // the tests use execute address triggers
covergroup Sdtrig_Sm_address_matches_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_xlate_coverpoints.svh"

    // main coverpoints
    cp_tdata2_translate:          cross priv_mode_m, triggernum_mcontrol6, csrr, csr_tdata2, tdata1_type_mcontrol6, tdata1_select_adr, tdata2_xlate_value;                       // NTRIG * (2 * VA modes + 1)
    `ifdef S_SUPPORTED
    `ifdef UDB_SDTRIG_S_WRITABLE
        cp_tdata2_translate_exec: cross priv_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_select_adr, tdata1_execute_on, satp_xlate_mode, tdata2_xlate_exec; // NTRIG * VA modes * 2
    `endif
    `endif
endgroup
`endif
`endif

`undef SDTRIG_SUITE_SM
`undef SDTRIG_ICOUNT_MODE_BIT
`endif

`ifdef S_SUPPORTED
// group-local defines for the shared coverpoints, undefined at the end of the group
`define SDTRIG_SUITE_S               // the tests run in S-mode
`define SDTRIG_ICOUNT_MODE_BIT 7     // icount tdata1.s: the tests count in S-mode
`define SDTRIG_MCONTROL6_MODE_BIT 4  // mcontrol6 tdata1.s

`ifdef UDB_SDTRIG_S_WRITABLE  // the tests enable the triggers in S-mode
`ifdef SDTRIG_BREAKPOINT_ANY
covergroup Sdtrig_S_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_bp_coverpoints.svh"

    // main coverpoints: breakpoints taken from S-mode, handled in S (medeleg[3] = 1) or M (tcontrol)
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_mcontrol6_breakpoint_s: cross priv_mode_s, triggernum_mcontrol6, bp_mcontrol6;              // mcontrol6 triggers
        cp_mcontrol6_delegate_s:   cross priv_mode_s, triggernum_mcontrol6, bp_mcontrol6, bp_routing;  // mcontrol6 triggers * 2 (medeleg[3] = 0 into M, 1 into S)
    `endif
    `endif
    `ifdef SDTRIG_ICOUNT_ANY
        cp_icount_breakpoint_s:    cross priv_mode_s, triggernum_icount, bp_icount;                    // icount triggers
        cp_icount_delegate_s:      cross priv_mode_s, triggernum_icount, bp_icount, bp_routing;        // icount triggers * 2 (medeleg[3] = 0 into M, 1 into S)
    `endif
endgroup
`endif
`endif

covergroup Sdtrig_S_access_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_access_coverpoints.svh"

    // main coverpoints
    cp_csr_access_trap_s: cross priv_mode_s, csr_read_write, csr_trigger_mlevel, illegal_insn_trap;  // 2 accesses * implemented M-level trigger CSRs (5-7)
endgroup

covergroup Sdtrig_S_trig_module_reg_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_reg_coverpoints.svh"

    // main coverpoints: the accesses run in M-mode through T-SBI
    cp_tdata_write:           cross priv_mode_m, triggernum, type_disabled, csr_tdata, csr_access;          // NTRIG * 3 CSRs * 2 values
    cp_csr_access_global:     cross priv_mode_m, csr_global_reg, csr_access;                                // implemented global CSRs * 2 values
    cp_csr_access_local:      cross priv_mode_m, triggernum, csr_local_reg, csr_access;                     // NTRIG * 4 CSRs * 2 values
    cp_tselect_trigs:         cross priv_mode_m, triggernum, csrr, csr_tinfo, tinfo_exists, tinfo_version;  // NTRIG
    `ifdef SDTRIG_MCONTROL6_ANY
        cp_tdata1_mode_hardwired: cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_type_six, priv_bits;  // mcontrol6 triggers
    `endif
    cp_tinfo_read_only:       cross priv_mode_m, triggernum, csr_tinfo, csr_access;                         // NTRIG
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_M_WRITABLE  // the mcontrol6 case writes m = 1
        cp_tdata1_dmode_mcontrol6: cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata1, tdata1_write_mcontrol6, dmode_written, dmode_after;  // mcontrol6 triggers
    `endif
    `endif
    `ifdef SDTRIG_ICOUNT_ANY
        cp_tdata1_dmode_icount:    cross priv_mode_m, triggernum_icount, csrw, csr_tdata1, tdata1_write_icount, dmode_written, dmode_after;        // icount triggers
    `endif
endgroup

`ifdef SDTRIG_ICOUNT_ANY
`ifdef UDB_SDTRIG_S_WRITABLE  // the icount tests count in S-mode
covergroup Sdtrig_S_icount_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_icount_coverpoints.svh"

    // main coverpoints: the readbacks (csrr tdata1) run in M-mode through T-SBI; the fires are taken from S-mode
    `ifdef UDB_SDTRIG_ICOUNT_COUNT_HARDWIRED_1
        cp_icount_hardwired: cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_hardwired, hardwired_result;  // NTRIG
    `else
        cp_icount_instr:      cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_gt1, icount_count_result;  // NTRIG * 2 s
        cp_icount_instr_fire: cross exec_mode_s, triggernum_icount, icount_fired, fired_gt1_mode;                                         // NTRIG
        cp_icount_eq0:        cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_zero_mode, icount_eq0_result; // NTRIG * 2 pending
        cp_icount_eq0_fire:   cross exec_mode_s, triggernum_icount, icount_fired, fired_zero_pending;                                     // NTRIG
    `endif
    cp_icount_trap:           cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_one, icount_count_result;   // NTRIG * 2 s
    cp_icount_trap_fire:      cross exec_mode_s, triggernum_icount, icount_fired, fired_one_mode;                                          // NTRIG
endgroup
`endif
`endif

`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_S_WRITABLE  // the tests enable the triggers in S-mode
`ifdef SDTRIG_LRSC_OR_AMO
covergroup Sdtrig_S_a_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_a_coverpoints.svh"

    // main coverpoints
    `ifdef ZALRSC_SUPPORTED
        cp_lrsc_addr: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_select_adr, tdata2_rs1, tdata1_xsl_one, lrsc_op, a_outcome;        // NTRIG * 2 tdata2 * 3 xsl * 2 (RV64 4) ops
        `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE
            cp_lrsc_data: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_select_data, a_tdata2_data, tdata1_xsl_one, lrsc_op_xlen, a_outcome; // NTRIG * 2 tdata2 * 3 xsl * 2 ops
        `endif
    `endif
    `ifdef ZAAMO_SUPPORTED
        cp_amo:       cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_select_adr, tdata2_rs1, tdata1_xsl_one, amo_op, a_outcome;         // NTRIG * 2 tdata2 * 3 xsl * 9 (RV64 18) ops
    `endif
endgroup
`endif
`endif
`endif

`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_S_WRITABLE  // the tests enable the triggers in S-mode
`ifdef SDTRIG_CBO_OR_PREFETCH
covergroup Sdtrig_S_cache_operations_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_cache_coverpoints.svh"

    // main coverpoints
    `ifdef ZICBOM_SUPPORTED
        cp_cache_zicbom: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, cbo_tdata2, cbo_select, tdata1_size, tdata1_xsl_one, cbom_op, cbo_outcome;                  // NTRIG * 4 tdata2 * 2 select * sizes * 3 xsl * 3 ops
    `endif
    `ifdef ZICBOZ_SUPPORTED
        cp_cache_zicboz: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, cbo_tdata2, cbo_select, tdata1_size, tdata1_xsl_one, cboz_op, cbo_outcome;                  // NTRIG * 4 tdata2 * 2 select * sizes * 3 xsl
    `endif
    `ifdef ZICBOP_SUPPORTED
    `ifdef UDB_SDTRIG_MCONTROL6_LOAD_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_cache_zicbop: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata2_rs1, cbo_select, tdata1_size_any, tdata1_xsl_load_store, prefetch_op, cbo_outcome; // NTRIG * 2 tdata2 * 2 select * 3 ops
    `endif
    `endif
    `endif
endgroup
`endif
`endif
`endif

`ifdef ZVL32B_SUPPORTED
`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_S_WRITABLE  // the tests enable the triggers in S-mode
covergroup Sdtrig_S_combined_accesses_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_vector_coverpoints.svh"

    // main coverpoints
    cp_vector_load_store: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_select_adr, tdata2_rs1, tdata1_size, vec_vl_one, vec_unmasked, vec_access, vec_xsl, vec_outcome;  // NTRIG * 2 tdata2 * sizes * 6 (Zve64x 8) accesses
    cp_vector_accesses:   cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_select_adr, vec_tdata2, tdata1_size_any, vec_vl, vec_unmasked, vec_access, vec_xsl, vec_outcome;    // NTRIG * 3 tdata2 * 2 vl * 6 (8) accesses
    cp_vector_mask:       cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_select_adr, vec_tdata2_plus_8, tdata1_size_any, vec_vl_reaches_8, vec_masked, vec_element_8, vec_access, vec_xsl, vec_outcome; // NTRIG * 2 mask states * 6 (8) accesses
endgroup
`endif
`endif
`endif

`ifdef SDTRIG_ITRIGGER_ANY
`ifdef UDB_SDTRIG_S_WRITABLE  // the tests enable the triggers in S-mode
covergroup Sdtrig_S_itrigger_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_trap_coverpoints.svh"

    // main coverpoints: S-level interrupts taken from S-mode and delegated to S
    cp_itrigger_s:       cross exec_mode_s, triggernum_itrigger, itrigger_interrupt, itrigger_code_s, trap_delegated, trap_selected, trap_handled_s;   // NTRIG * S interrupts * 2 s
    cp_itrigger_s_other: cross exec_mode_s, triggernum_itrigger, itrigger_interrupt, trap_delegated, trap_not_selected, trap_result_s_other;    // NTRIG * 2 s
endgroup
`endif
`endif

`ifdef SDTRIG_ETRIGGER_ANY
`ifdef UDB_SDTRIG_S_WRITABLE  // the tests enable the triggers in S-mode
covergroup Sdtrig_S_etrigger_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_trap_coverpoints.svh"

    // main coverpoints: exceptions raised in S-mode (etrigger_route)
    cp_etrigger_s:       cross exec_mode_s, triggernum_etrigger, etrigger_exception, trap_selected, etrigger_route, trap_priv;  // NTRIG * S exceptions * 2 s
    cp_etrigger_s_other: cross exec_mode_s, triggernum_etrigger, etrigger_exception, trap_not_selected, trap_result_other;     // NTRIG * 2 s
endgroup
`endif
`endif

`ifdef SDTRIG_MCONTROL6_ANY
covergroup Sdtrig_S_mcontrol6_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_mcontrol6_coverpoints.svh"

    // main coverpoints
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE  // own_fired needs a writable mode bit (priv_bits_outcome)
        cp_mcontrol6_priv_bits_s:    cross priv_mode_s, triggernum_mcontrol6, priv_bits_sw, priv_bits_outcome;  // NTRIG * 2 outcomes
    `endif
    `ifdef UDB_SDTRIG_S_WRITABLE
        cp_mcontrol6_execute_adr:     cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_adr, tdata1_xsl, exec_adr_target;                                                             // NTRIG * 8 xsl * 2 tdata2
        cp_mcontrol6_load_store_adr:  cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_adr, tdata1_xsl, tdata2_ls_adr, store_offset, lw_sw;                                    // NTRIG * 8 xsl * 3 tdata2 * 2 offsets * 2 instrs
    `ifdef SDTRIG_EXEC_ADR_SIZE
    `ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE
        cp_mcontrol6_execute_adr_size: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_select_adr, tdata1_execute_on, exec_adr_size_case; // NTRIG * legal (size, instruction) pairs (up to 8)
    `endif
    `endif
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_LOAD_WRITABLE
        cp_mcontrol6_load_store_size: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_select_adr, tdata1_xsl_load_store, tdata1_size_ls, tdata2_adr, load_store_instr;               // NTRIG * 5 sizes * 2 tdata2 * instrs
    `endif
    `endif
    `ifdef SDTRIG_MATCH_SIZE_STORE
        cp_mcontrol6_match_size_store: cross exec_mode_s, triggernum_mcontrol6, ms_match, tdata1_size_data, ms_store_case; // NTRIG * legal matches * legal sizes * 3
    `endif
    `ifdef SDTRIG_MATCH_SIZE_LOAD
        cp_mcontrol6_match_size_load:  cross exec_mode_s, triggernum_mcontrol6, ms_match, tdata1_size_data, ms_load_case;  // NTRIG * legal matches * legal sizes * 3
    `endif
    `ifdef SDTRIG_CHAIN_3
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_mcontrol6_chain_long: cross exec_mode_s, triggernum_chain_end, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_select_adr, tdata1_size_any, tdata1_xsl_store, store_xlen, chain_store_x0, chain_store_adr, chain_fired; // chain lengths * 2
    `endif
    `endif
    `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE  // select = 1 (data)
        cp_mcontrol6_execute_data:    cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_data, tdata1_xsl, exec_data_target;                                                     // NTRIG * 8 xsl * 2 tdata2
        cp_mcontrol6_load_store_data: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_data, tdata1_xsl, load_store_xlen;                                                            // NTRIG * 8 xsl * 2 instrs
    `ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_LOAD_WRITABLE
        cp_mcontrol6_execute_size:    cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_select_data, tdata1_xsl_load_store_execute, tdata1_size, tdata2_exec_size, exec_size_target;              // NTRIG * 7 sizes * 2 tdata2 * 2 instrs
    `endif
    `endif
    `endif
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_mcontrol6_match:           cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_size_any, tdata1_select_data, tdata1_xsl_store, tdata1_match_cmp, store_data_cmp, store_xlen;                   // NTRIG * 4 match * 5 values
    `ifdef SDTRIG_MATCH_NAPOT
        cp_mcontrol6_match_napot: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_size_any, tdata1_select_data, tdata1_xsl_store, tdata1_match_napot, tdata2_napot, store_data_napot, store_xlen; // NTRIG * 2 match * min(maskmax6, XLEN-1) tdata2 * 3 values
    `endif
    `ifdef SDTRIG_MATCH_MASK
        cp_mcontrol6_match_mask:  cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_size_any, tdata1_select_data, tdata1_xsl_store, tdata1_match_mask, store_data_mask, store_xlen;                 // NTRIG * 4 match * 11 values
    `endif
    `ifdef SDTRIG_SIZE_DATA
        cp_mcontrol6_size_data: cross exec_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_s_on, tdata1_chain_disabled, tdata1_select_data, tdata1_xsl_store, tdata1_size_data, size_data_case, size_data_outcome; // NTRIG * sizes * 3
    `endif
    `ifdef SDTRIG_CHAIN_ANY_PAIR
        cp_mcontrol6_chain_adr:       cross exec_mode_s, triggernum_chain, tdata1_type_mcontrol6, tdata1_s_on, tdata1_select_data, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_xsl_store, store_data_chain, store_offset, store_xlen;                    // (NTRIG-1) * 2 data * 2 adr
    `endif
    `endif
    `endif
    `endif
endgroup
`endif

`ifdef SDTRIG_S_TEXTRA
covergroup Sdtrig_S_textra_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_textra_coverpoints.svh"

    // main coverpoints: sampled on the instruction in S-mode that the armed trigger acts on
    // icount triggers enabled in S-mode
    `ifdef SDTRIG_ICOUNT_ANY
    `ifdef UDB_SDTRIG_S_WRITABLE
    `ifdef SDTRIG_TEXTRA_MCONTEXT
        cp_textra_mcontext_icount:          cross exec_mode_s, triggernum_icount, textra_action_icount, mhselect_mcontext, sselect_ignore, mcontext_match;  // icount triggers * 2
    `endif
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_scontext_icount:          cross exec_mode_s, triggernum_icount, textra_action_icount, sselect_scontext, sbytemask, scontext_match;  // icount triggers * 5 (RV32 3) masks * 2
        cp_textra_scontext_all_icount:      cross exec_mode_s, triggernum_icount, textra_action_icount, sselect_scontext, sbytemask_all, scontext_match_only;  // icount triggers
    `endif
    `ifdef SDTRIG_TEXTRA_MCONTEXT
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_double_context_icount:    cross exec_mode_s, triggernum_icount, textra_action_icount, mhselect, sselect, mcontext_match, scontext_match;  // icount triggers * 16
    `endif
    `endif
    `ifdef S_SUPPORTED
    `ifdef UDB_SDTRIG_TEXTRA_SSELECT_ASID_MATCH
        cp_textra_asid_icount:              cross exec_mode_s, triggernum_icount, textra_action_icount, mhselect_ignore, sselect_asid, asid_match;  // icount triggers * 2
        cp_textra_asid_sbytemask_icount:    cross exec_mode_s, triggernum_icount, textra_action_icount, mhselect_ignore, sselect_asid, sbytemask_all, asid_match;  // icount triggers * 2
    `endif
    `endif
    `endif
    `endif
    // mcontrol6 triggers enabled in S-mode with store data matching
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_S_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
    `ifdef SDTRIG_TEXTRA_MCONTEXT
        cp_textra_mcontext_mcontrol6:       cross exec_mode_s, triggernum_mcontrol6, textra_action_mcontrol6, mhselect_mcontext, sselect_ignore, mcontext_match;  // mcontrol6 triggers * 2
    `endif
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_scontext_mcontrol6:       cross exec_mode_s, triggernum_mcontrol6, textra_action_mcontrol6, sselect_scontext, sbytemask, scontext_match;  // mcontrol6 triggers * 5 (RV32 3) masks * 2
        cp_textra_scontext_all_mcontrol6:   cross exec_mode_s, triggernum_mcontrol6, textra_action_mcontrol6, sselect_scontext, sbytemask_all, scontext_match_only;  // mcontrol6 triggers
    `endif
    `ifdef SDTRIG_TEXTRA_MCONTEXT
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_double_context_mcontrol6: cross exec_mode_s, triggernum_mcontrol6, textra_action_mcontrol6, mhselect, sselect, mcontext_match, scontext_match;  // mcontrol6 triggers * 16
    `endif
    `endif
    `ifdef S_SUPPORTED
    `ifdef UDB_SDTRIG_TEXTRA_SSELECT_ASID_MATCH
        cp_textra_asid_mcontrol6:           cross exec_mode_s, triggernum_mcontrol6, textra_action_mcontrol6, mhselect_ignore, sselect_asid, asid_match;  // mcontrol6 triggers * 2
        cp_textra_asid_sbytemask_mcontrol6: cross exec_mode_s, triggernum_mcontrol6, textra_action_mcontrol6, mhselect_ignore, sselect_asid, sbytemask_all, asid_match;  // mcontrol6 triggers * 2
    `endif
    `endif
    `endif
    `endif
    `endif
    `endif
    `ifndef H_SUPPORTED
    `ifdef SDTRIG_ICOUNT_ANY
        cp_textra_mhselect_no_h_icount:    cross priv_mode_m, triggernum_icount, csrw, csr_tdata3, armed_icount, mhselect_written, mhselect_legal;  // through T-SBI: icount triggers * 6
    `endif
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE
        cp_textra_mhselect_no_h_mcontrol6: cross priv_mode_m, triggernum_mcontrol6, csrw, csr_tdata3, armed_mcontrol6, mhselect_written, mhselect_legal;  // through T-SBI: mcontrol6 triggers * 6
    `endif
    `endif
    `endif
endgroup
`endif

`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE  // the tests use execute address triggers
covergroup Sdtrig_S_address_matches_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_xlate_coverpoints.svh"

    // main coverpoints
    cp_tdata2_translate:          cross priv_mode_m, triggernum_mcontrol6, csrr, csr_tdata2, tdata1_type_mcontrol6, tdata1_select_adr, tdata2_xlate_value;                       // through T-SBI: NTRIG * (2 * VA modes + 1)
    `ifdef UDB_SDTRIG_S_WRITABLE
        cp_tdata2_translate_exec: cross priv_mode_s, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_select_adr, tdata1_execute_on, satp_xlate_mode, tdata2_xlate_exec; // NTRIG * VA modes * 2
    `endif
endgroup
`endif
`endif

`undef SDTRIG_SUITE_S
`undef SDTRIG_ICOUNT_MODE_BIT
`undef SDTRIG_MCONTROL6_MODE_BIT
`endif

`ifdef U_SUPPORTED
// group-local defines for the shared coverpoints, undefined at the end of the group
`define SDTRIG_SUITE_U               // the tests run in U-mode
`define SDTRIG_ICOUNT_MODE_BIT 6     // icount tdata1.u: the tests count in U-mode
`define SDTRIG_MCONTROL6_MODE_BIT 3  // mcontrol6 tdata1.u

`ifdef UDB_SDTRIG_U_WRITABLE  // the tests enable the triggers in U-mode
`ifdef SDTRIG_BREAKPOINT_ANY
covergroup Sdtrig_U_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_bp_coverpoints.svh"

    // main coverpoints: breakpoints taken from U-mode, handled in S (medeleg[3] = 1) or M (tcontrol)
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_mcontrol6_breakpoint_u: cross priv_mode_u, triggernum_mcontrol6, bp_mcontrol6;              // mcontrol6 triggers
        `ifdef S_SUPPORTED
            cp_mcontrol6_delegate_u: cross priv_mode_u, triggernum_mcontrol6, bp_mcontrol6, bp_routing;  // mcontrol6 triggers * 2 (medeleg[3] = 0 into M, 1 into S)
        `endif
    `endif
    `endif
    `ifdef SDTRIG_ICOUNT_ANY
        cp_icount_breakpoint_u:    cross priv_mode_u, triggernum_icount, bp_icount;                    // icount triggers
        `ifdef S_SUPPORTED
            cp_icount_delegate_u:  cross priv_mode_u, triggernum_icount, bp_icount, bp_routing;        // icount triggers * 2 (medeleg[3] = 0 into M, 1 into S)
        `endif
    `endif
endgroup
`endif
`endif

covergroup Sdtrig_U_access_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_access_coverpoints.svh"

    // main coverpoints
    cp_csr_access_trap_u: cross priv_mode_u, csr_read_write, csr_trigger_mlevel, illegal_insn_trap;  // 2 accesses * implemented M-level trigger CSRs (5-7)
endgroup

`ifdef SDTRIG_ICOUNT_ANY
`ifdef UDB_SDTRIG_U_WRITABLE  // the icount tests count in U-mode
covergroup Sdtrig_U_icount_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_icount_coverpoints.svh"

    // main coverpoints: the readbacks (csrr tdata1) run in M-mode through T-SBI; the fires are taken from U-mode
    `ifdef UDB_SDTRIG_ICOUNT_COUNT_HARDWIRED_1
        cp_icount_hardwired: cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_hardwired, hardwired_result;  // NTRIG
    `else
        cp_icount_instr:      cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_gt1, icount_count_result;  // NTRIG * 2 u
        cp_icount_instr_fire: cross exec_mode_u, triggernum_icount, icount_fired, fired_gt1_mode;                                         // NTRIG
        cp_icount_eq0:        cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_zero_mode, icount_eq0_result; // NTRIG * 2 pending
        cp_icount_eq0_fire:   cross exec_mode_u, triggernum_icount, icount_fired, fired_zero_pending;                                     // NTRIG
    `endif
    cp_icount_trap:           cross priv_mode_m, triggernum_icount, csrr, csr_tdata1, icount_readback, armed_one, icount_count_result;   // NTRIG * 2 u
    cp_icount_trap_fire:      cross exec_mode_u, triggernum_icount, icount_fired, fired_one_mode;                                          // NTRIG
endgroup
`endif
`endif

`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_U_WRITABLE  // the tests enable the triggers in U-mode
`ifdef SDTRIG_LRSC_OR_AMO
covergroup Sdtrig_U_a_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_a_coverpoints.svh"

    // main coverpoints
    `ifdef ZALRSC_SUPPORTED
        cp_lrsc_addr: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_select_adr, tdata2_rs1, tdata1_xsl_one, lrsc_op, a_outcome;        // NTRIG * 2 tdata2 * 3 xsl * 2 (RV64 4) ops
        `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE
            cp_lrsc_data: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_select_data, a_tdata2_data, tdata1_xsl_one, lrsc_op_xlen, a_outcome; // NTRIG * 2 tdata2 * 3 xsl * 2 ops
        `endif
    `endif
    `ifdef ZAAMO_SUPPORTED
        cp_amo:       cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_select_adr, tdata2_rs1, tdata1_xsl_one, amo_op, a_outcome;         // NTRIG * 2 tdata2 * 3 xsl * 9 (RV64 18) ops
    `endif
endgroup
`endif
`endif
`endif

`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_U_WRITABLE  // the tests enable the triggers in U-mode
`ifdef SDTRIG_CBO_OR_PREFETCH
covergroup Sdtrig_U_cache_operations_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_cache_coverpoints.svh"

    // main coverpoints
    `ifdef ZICBOM_SUPPORTED
        cp_cache_zicbom: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, cbo_tdata2, cbo_select, tdata1_size, tdata1_xsl_one, cbom_op, cbo_outcome;                  // NTRIG * 4 tdata2 * 2 select * sizes * 3 xsl * 3 ops
    `endif
    `ifdef ZICBOZ_SUPPORTED
        cp_cache_zicboz: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, cbo_tdata2, cbo_select, tdata1_size, tdata1_xsl_one, cboz_op, cbo_outcome;                  // NTRIG * 4 tdata2 * 2 select * sizes * 3 xsl
    `endif
    `ifdef ZICBOP_SUPPORTED
    `ifdef UDB_SDTRIG_MCONTROL6_LOAD_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_cache_zicbop: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata2_rs1, cbo_select, tdata1_size_any, tdata1_xsl_load_store, prefetch_op, cbo_outcome; // NTRIG * 2 tdata2 * 2 select * 3 ops
    `endif
    `endif
    `endif
endgroup
`endif
`endif
`endif

`ifdef ZVL32B_SUPPORTED
`ifdef SDTRIG_MCONTROL6_ANY
`ifdef UDB_SDTRIG_U_WRITABLE  // the tests enable the triggers in U-mode
covergroup Sdtrig_U_combined_accesses_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_vector_coverpoints.svh"

    // main coverpoints
    cp_vector_load_store: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_select_adr, tdata2_rs1, tdata1_size, vec_vl_one, vec_unmasked, vec_access, vec_xsl, vec_outcome;  // NTRIG * 2 tdata2 * sizes * 6 (Zve64x 8) accesses
    cp_vector_accesses:   cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_select_adr, vec_tdata2, tdata1_size_any, vec_vl, vec_unmasked, vec_access, vec_xsl, vec_outcome;    // NTRIG * 3 tdata2 * 2 vl * 6 (8) accesses
    cp_vector_mask:       cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_select_adr, vec_tdata2_plus_8, tdata1_size_any, vec_vl_reaches_8, vec_masked, vec_element_8, vec_access, vec_xsl, vec_outcome; // NTRIG * 2 mask states * 6 (8) accesses
endgroup
`endif
`endif
`endif

`ifdef SDTRIG_ITRIGGER_ANY
`ifdef S_SUPPORTED
`ifdef UDB_SDTRIG_U_WRITABLE  // the tests enable the triggers in U-mode
covergroup Sdtrig_U_itrigger_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_trap_coverpoints.svh"

    // main coverpoints: S-level interrupts taken from U-mode and delegated to S
    cp_itrigger_u:       cross exec_mode_u, triggernum_itrigger, itrigger_interrupt, itrigger_code_s, trap_delegated, trap_selected, trap_handled_s;   // NTRIG * S interrupts * 2 u
    cp_itrigger_u_other: cross exec_mode_u, triggernum_itrigger, itrigger_interrupt, trap_delegated, trap_not_selected, trap_result_s_other;    // NTRIG * 2 u
endgroup
`endif
`endif
`endif

`ifdef SDTRIG_ETRIGGER_ANY
`ifdef S_SUPPORTED
`ifdef UDB_SDTRIG_U_WRITABLE  // the tests enable the triggers in U-mode
covergroup Sdtrig_U_etrigger_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_trap_coverpoints.svh"

    // main coverpoints: exceptions raised in U-mode (etrigger_route)
    cp_etrigger_u:       cross exec_mode_u, triggernum_etrigger, etrigger_exception, trap_selected, etrigger_route, trap_priv;  // NTRIG * U exceptions * 2 u
    cp_etrigger_u_other: cross exec_mode_u, triggernum_etrigger, etrigger_exception, trap_not_selected, trap_result_other;     // NTRIG * 2 u
endgroup
`endif
`endif
`endif

`ifdef SDTRIG_MCONTROL6_ANY
covergroup Sdtrig_U_mcontrol6_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_mcontrol6_coverpoints.svh"

    // main coverpoints
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE  // own_fired needs a writable mode bit (priv_bits_outcome)
        cp_mcontrol6_priv_bits_u:    cross priv_mode_u, triggernum_mcontrol6, priv_bits_sw, priv_bits_outcome;  // NTRIG * 2 outcomes
    `endif
    `ifdef UDB_SDTRIG_U_WRITABLE
        cp_mcontrol6_execute_adr:     cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_adr, tdata1_xsl, exec_adr_target;                                                             // NTRIG * 8 xsl * 2 tdata2
        cp_mcontrol6_load_store_adr:  cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_adr, tdata1_xsl, tdata2_ls_adr, store_offset, lw_sw;                                    // NTRIG * 8 xsl * 3 tdata2 * 2 offsets * 2 instrs
    `ifdef SDTRIG_EXEC_ADR_SIZE
    `ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE
        cp_mcontrol6_execute_adr_size: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_select_adr, tdata1_execute_on, exec_adr_size_case; // NTRIG * legal (size, instruction) pairs (up to 8)
    `endif
    `endif
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_LOAD_WRITABLE
        cp_mcontrol6_load_store_size: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_select_adr, tdata1_xsl_load_store, tdata1_size_ls, tdata2_adr, load_store_instr;               // NTRIG * 5 sizes * 2 tdata2 * instrs
    `endif
    `endif
    `ifdef SDTRIG_MATCH_SIZE_STORE
        cp_mcontrol6_match_size_store: cross exec_mode_u, triggernum_mcontrol6, ms_match, tdata1_size_data, ms_store_case; // NTRIG * legal matches * legal sizes * 3
    `endif
    `ifdef SDTRIG_MATCH_SIZE_LOAD
        cp_mcontrol6_match_size_load:  cross exec_mode_u, triggernum_mcontrol6, ms_match, tdata1_size_data, ms_load_case;  // NTRIG * legal matches * legal sizes * 3
    `endif
    `ifdef SDTRIG_CHAIN_3
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_mcontrol6_chain_long: cross exec_mode_u, triggernum_chain_end, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_select_adr, tdata1_size_any, tdata1_xsl_store, store_xlen, chain_store_x0, chain_store_adr, chain_fired; // chain lengths * 2
    `endif
    `endif
    `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE  // select = 1 (data)
        cp_mcontrol6_execute_data:    cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_data, tdata1_xsl, exec_data_target;                                                     // NTRIG * 8 xsl * 2 tdata2
        cp_mcontrol6_load_store_data: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_select_data, tdata1_xsl, load_store_xlen;                                                            // NTRIG * 8 xsl * 2 instrs
    `ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_LOAD_WRITABLE
        cp_mcontrol6_execute_size:    cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_match_equal, tdata1_select_data, tdata1_xsl_load_store_execute, tdata1_size, tdata2_exec_size, exec_size_target;              // NTRIG * 7 sizes * 2 tdata2 * 2 instrs
    `endif
    `endif
    `endif
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_mcontrol6_match:           cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_size_any, tdata1_select_data, tdata1_xsl_store, tdata1_match_cmp, store_data_cmp, store_xlen;                   // NTRIG * 4 match * 5 values
    `ifdef SDTRIG_MATCH_NAPOT
        cp_mcontrol6_match_napot: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_size_any, tdata1_select_data, tdata1_xsl_store, tdata1_match_napot, tdata2_napot, store_data_napot, store_xlen; // NTRIG * 2 match * min(maskmax6, XLEN-1) tdata2 * 3 values
    `endif
    `ifdef SDTRIG_MATCH_MASK
        cp_mcontrol6_match_mask:  cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_size_any, tdata1_select_data, tdata1_xsl_store, tdata1_match_mask, store_data_mask, store_xlen;                 // NTRIG * 4 match * 11 values
    `endif
    `ifdef SDTRIG_SIZE_DATA
        cp_mcontrol6_size_data: cross exec_mode_u, triggernum_mcontrol6, tdata1_type_mcontrol6, tdata1_u_on, tdata1_chain_disabled, tdata1_select_data, tdata1_xsl_store, tdata1_size_data, size_data_case, size_data_outcome; // NTRIG * sizes * 3
    `endif
    `ifdef SDTRIG_CHAIN_ANY_PAIR
        cp_mcontrol6_chain_adr:       cross exec_mode_u, triggernum_chain, tdata1_type_mcontrol6, tdata1_u_on, tdata1_select_data, tdata1_chain_disabled, tdata1_match_equal, tdata1_size_any, tdata1_xsl_store, store_data_chain, store_offset, store_xlen;                    // (NTRIG-1) * 2 data * 2 adr
    `endif
    `endif
    `endif
    `endif
endgroup
`endif

`ifdef UDB_TDATA3_IMPLEMENTED
`ifdef UDB_SDTRIG_U_WRITABLE  // the tests enable the triggers in U-mode
covergroup Sdtrig_U_textra_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_textra_coverpoints.svh"

    // main coverpoints: sampled on the instruction in U-mode that the armed trigger acts on
    // icount triggers enabled in U-mode
    `ifdef SDTRIG_ICOUNT_ANY
    `ifdef SDTRIG_TEXTRA_MCONTEXT
        cp_textra_mcontext_icount:          cross exec_mode_u, triggernum_icount, textra_action_icount, mhselect_mcontext, sselect_ignore, mcontext_match;  // icount triggers * 2
    `endif
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_scontext_icount:          cross exec_mode_u, triggernum_icount, textra_action_icount, sselect_scontext, sbytemask, scontext_match;  // icount triggers * 5 (RV32 3) masks * 2
        cp_textra_scontext_all_icount:      cross exec_mode_u, triggernum_icount, textra_action_icount, sselect_scontext, sbytemask_all, scontext_match_only;  // icount triggers
    `endif
    `ifdef SDTRIG_TEXTRA_MCONTEXT
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_double_context_icount:    cross exec_mode_u, triggernum_icount, textra_action_icount, mhselect, sselect, mcontext_match, scontext_match;  // icount triggers * 16
    `endif
    `endif
    `endif
    // mcontrol6 triggers enabled in U-mode with store data matching
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_MCONTROL6_SELECT_WRITABLE
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
    `ifdef SDTRIG_TEXTRA_MCONTEXT
        cp_textra_mcontext_mcontrol6:       cross exec_mode_u, triggernum_mcontrol6, textra_action_mcontrol6, mhselect_mcontext, sselect_ignore, mcontext_match;  // mcontrol6 triggers * 2
    `endif
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_scontext_mcontrol6:       cross exec_mode_u, triggernum_mcontrol6, textra_action_mcontrol6, sselect_scontext, sbytemask, scontext_match;  // mcontrol6 triggers * 5 (RV32 3) masks * 2
        cp_textra_scontext_all_mcontrol6:   cross exec_mode_u, triggernum_mcontrol6, textra_action_mcontrol6, sselect_scontext, sbytemask_all, scontext_match_only;  // mcontrol6 triggers
    `endif
    `ifdef SDTRIG_TEXTRA_MCONTEXT
    `ifdef SDTRIG_TEXTRA_SCONTEXT
        cp_textra_double_context_mcontrol6: cross exec_mode_u, triggernum_mcontrol6, textra_action_mcontrol6, mhselect, sselect, mcontext_match, scontext_match;  // mcontrol6 triggers * 16
    `endif
    `endif
    `endif
    `endif
    `endif
endgroup
`endif
`endif

`undef SDTRIG_SUITE_U
`undef SDTRIG_ICOUNT_MODE_BIT
`undef SDTRIG_MCONTROL6_MODE_BIT
`endif

// Groups H and HSm: triggers in VS-mode and VU-mode, guest breakpoint delegation, the H-only textra selects
// and hcontext.
`ifdef H_SUPPORTED
// addi x0, x0, 0x5a: the instruction an icount trigger armed with count = 1 is taken on, which runs when it does not fire
`define SDTRIG_H_MARKER 32'h05a00013

// 1 when a trigger breakpoint was taken on this record into M, HS or VS
function automatic logic sdtrig_h_bp_taken(ins_t ins);
    return sdtrig_bp_taken(ins) || sdtrig_bp_into(ins, CSR_VSCAUSE);
endfunction

// Mode that took the trigger breakpoint on this record: 3 = M, 1 = HS, 2 = VS, 0 = none
function automatic logic [1:0] sdtrig_h_bp_handler(ins_t ins);
    if (sdtrig_bp_into(ins, CSR_MCAUSE)) return 2'd3;
    if (sdtrig_bp_into(ins, CSR_SCAUSE)) return 2'd1;
    if (sdtrig_bp_into(ins, CSR_VSCAUSE)) return 2'd2;
    return 2'd0;
endfunction

// 1 when the breakpoint taken on this record set GVA exactly when it wrote a guest virtual address to tval: an mcontrol6
// trigger writes the address or 0, and icount writes 0. A breakpoint taken into VS-mode has no GVA bit.
function automatic logic sdtrig_h_gva_ok(ins_t ins);
    logic mcontrol6 = get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "type")[3:0] == 4'd6;
    logic mtval_va = mcontrol6 && get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MTVAL) != '0;
    logic stval_va = mcontrol6 && get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STVAL) != '0;
    case (sdtrig_h_bp_handler(ins))
        2'd3: `ifdef UDB_MXLEN_64
                  return get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MSTATUS, "gva")[0] == mtval_va;
              `else
                  return get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MSTATUSH, "gva")[0] == mtval_va;
              `endif
        2'd1: return get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HSTATUS, "gva")[0] == stval_va;
        2'd2: return 1'b1;
        default: return 1'b0;
    endcase
endfunction

// Outcome for the selected trigger, whose tdata1 bit own enables it in the guest mode under test and whose bits
// others enable it in every other mode:
//   1: own set, others clear, and a breakpoint was taken    2: own clear, others set, and no breakpoint    0: other
// A bit of a mode that the hart cannot enable reads 0, so "others set" needs only one of them.
function automatic logic [1:0] sdtrig_h_mode_outcome(ins_t ins, int own, logic [XLEN-1:0] others);
    logic [XLEN-1:0] tdata1 = get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1);
    logic bp = sdtrig_h_bp_taken(ins);
    if (tdata1[own] && (tdata1 & others) == '0 && bp) return 2'd1;
    if (!tdata1[own] && (tdata1 & others) != '0 && !bp) return 2'd2;
    return 2'd0;
endfunction

// {V, mode} the trap on this record was taken from: an interrupt taken on an mret record is taken in the mode the
// mret returns to
function automatic logic [2:0] sdtrig_h_trap_origin(ins_t ins);
    logic mpv;
    `ifdef UDB_MXLEN_64
        mpv = get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpv")[0];
    `else
        mpv = get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUSH, "mpv")[0];
    `endif
    if (ins.current.insn == MRET) return {mpv, get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0]};
    return {ins.prev.mode_virt, ins.prev.mode};
endfunction

// 1 when a trap with cause was taken into HS-mode on this record
function automatic logic sdtrig_h_hs_trap(ins_t ins, logic [XLEN-1:0] cause);
    return sdtrig_trap_wrote(ins, CSR_SCAUSE) && get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE) == cause;
endfunction

// With an icount trigger selected: the marker, or the record that takes the breakpoint, which the trace puts on the
// counted instruction before the marker
function automatic logic sdtrig_h_icount_point(ins_t ins);
    return get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "type")[3:0] == 4'd3 &&
           (ins.current.insn == `SDTRIG_H_MARKER || sdtrig_h_bp_taken(ins));
endfunction

// textra: {mhvalue, mhselect[2]}, 14 bits on RV64 and 7 on RV32
function automatic logic [13:0] sdtrig_h_mhvalue_sel(logic [XLEN-1:0] t3);
    return {sdtrig_textra_mhvalue(t3), sdtrig_textra_mhselect(t3)[2]};
endfunction
// mhselect = 1/5: {mhvalue, mhselect[2]} equals the low bits of mcontext, in the MHVALUE_LEN + 1 bits it implements
function automatic logic sdtrig_h_mctx_match(logic [XLEN-1:0] t3, logic [XLEN-1:0] mcontext);
    logic [13:0] mask = 14'((2 << `UDB_SDTRIG_TEXTRA_MHVALUE_LEN) - 1);
    return (sdtrig_h_mhvalue_sel(t3) & mask) == (14'(mcontext) & mask);
endfunction
// mhselect = 2/6: the low VMIDMAX bits of {mhvalue, mhselect[2]} equal hgatp.VMID (RV64 57:44, RV32 28:22)
function automatic logic sdtrig_h_vmid_match(logic [XLEN-1:0] t3, logic [XLEN-1:0] hgatp);
    return sdtrig_h_mhvalue_sel(t3) == 14'((XLEN == 64) ? ((hgatp >> 44) & 'h3fff) : ((hgatp >> 22) & 'h7f));
endfunction
// 1: the context matches and a breakpoint was taken    2: it does not match and no breakpoint    0: other
function automatic logic [1:0] sdtrig_h_textra_outcome(ins_t ins, logic match);
    logic bp = sdtrig_h_bp_taken(ins);
    if (match && bp) return 2'd1;
    if (!match && !bp) return 2'd2;
    return 2'd0;
endfunction

covergroup Sdtrig_H_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"

    // mcontrol6: a sw to the address that a store address trigger watches (select = 0, store = 1)
    sw_watched: coverpoint ins.current.insn iff (
            get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "type")[3:0] == 4'd6 &&
            get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "store")[0] &&
            !get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "select")[0] &&
            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA2) == ins.current.eff_addr) {
        type_option.weight = 0;
        wildcard bins sw = {SW};
    }
    // mcontrol6 mode bits: vs 24, vu 23, m 6, s 4, u 3
    mcontrol6_outcome_vs: coverpoint sdtrig_h_mode_outcome(ins, 24, (1 << 23) | (1 << 6) | (1 << 4) | (1 << 3)) {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_VS_WRITABLE
            bins own_fired  = {2'd1};
        `endif
        bins others_no_fire = {2'd2};
    }
    mcontrol6_outcome_vu: coverpoint sdtrig_h_mode_outcome(ins, 23, (1 << 24) | (1 << 6) | (1 << 4) | (1 << 3)) {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_VU_WRITABLE
            bins own_fired  = {2'd1};
        `endif
        bins others_no_fire = {2'd2};
    }
    // icount: the marker or the breakpoint taken before it
    icount_point: coverpoint sdtrig_h_icount_point(ins) {
        type_option.weight = 0;
        bins marker_or_breakpoint = {1'b1};
    }
    // icount mode bits: vs 26, vu 25, m 9, s 7, u 6
    icount_outcome_vs: coverpoint sdtrig_h_mode_outcome(ins, 26, (1 << 25) | (1 << 9) | (1 << 7) | (1 << 6)) {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_VS_WRITABLE
            bins own_fired  = {2'd1};
        `endif
        bins others_no_fire = {2'd2};
    }
    icount_outcome_vu: coverpoint sdtrig_h_mode_outcome(ins, 25, (1 << 26) | (1 << 9) | (1 << 7) | (1 << 6)) {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_VU_WRITABLE
            bins own_fired  = {2'd1};
        `endif
        bins others_no_fire = {2'd2};
    }
    // delegation: the type of the trigger whose breakpoint was taken, and where it was taken
    bp_mcontrol6: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "type")[3:0] iff (sdtrig_h_bp_taken(ins)) {
        type_option.weight = 0;
        bins mcontrol6 = {4'd6};
    }
    bp_icount: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "type")[3:0] iff (sdtrig_h_bp_taken(ins)) {
        type_option.weight = 0;
        bins icount = {4'd3};
    }
    // {medeleg[3], hedeleg[3], the mode that took the breakpoint}
    bp_routing: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MEDELEG)[3],
                            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG)[3],
                            sdtrig_h_bp_handler(ins)} iff (sdtrig_h_bp_taken(ins)) {
        type_option.weight = 0;
        `ifdef UDB_MEDELEG_DELEGATABLE_3  // medeleg[3] is read-only 0 on a hart that uses tcontrol for reentrancy
            bins delegated_to_hs = {4'b10_01};
            bins delegated_to_vs = {4'b11_10};
        `endif
    }
    bp_gva: coverpoint sdtrig_h_gva_ok(ins) iff (sdtrig_h_bp_taken(ins)) {
        type_option.weight = 0;
        bins as_specified = {1'b1};
    }
    // textra
    guest_mode: coverpoint {ins.prev.mode_virt, ins.prev.mode} {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_VS_WRITABLE
            bins VS_mode = {3'b101};
        `endif
        `ifdef UDB_SDTRIG_VU_WRITABLE
            bins VU_mode = {3'b100};
        `endif
    }
    mhselect_mctx: coverpoint sdtrig_textra_mhselect(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA3)) {
        type_option.weight = 0;
        bins mcontext_select_0 = {3'd1};
        bins mcontext_select_1 = {3'd5};
    }
    mctx_outcome: coverpoint sdtrig_h_textra_outcome(ins, sdtrig_h_mctx_match(
            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA3),
            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MCONTEXT))) {
        type_option.weight = 0;
        bins match_fired      = {2'd1};
        bins mismatch_no_fire = {2'd2};
    }
    mhselect_vmid: coverpoint sdtrig_textra_mhselect(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA3)) {
        type_option.weight = 0;
        bins vmid_select_0 = {3'd2};
        bins vmid_select_1 = {3'd6};
    }
    vmid_outcome: coverpoint sdtrig_h_textra_outcome(ins, sdtrig_h_vmid_match(
            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA3),
            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGATP))) {
        type_option.weight = 0;
        bins match_fired      = {2'd1};
        bins mismatch_no_fire = {2'd2};
    }
    sselect_asid: coverpoint sdtrig_textra_sselect(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA3)) {
        type_option.weight = 0;
        bins asid = {2'd2};
    }
    asid_outcome: coverpoint sdtrig_h_textra_outcome(ins, sdtrig_textra_asid_match(
            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA3),
            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSATP))) {
        type_option.weight = 0;
        bins match_fired      = {2'd1};
        bins mismatch_no_fire = {2'd2};
    }
    // hcontext
    csr_hcontext: coverpoint ins.current.insn[31:20] {
        type_option.weight = 0;
        bins hcontext = {CSR_HCONTEXT};
    }

    // main coverpoints
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        cp_mcontrol6_vs: cross priv_mode_vs, triggernum_mcontrol6, sw_watched, mcontrol6_outcome_vs;  // mcontrol6 triggers * 2 outcomes
        cp_mcontrol6_vu: cross priv_mode_vu, triggernum_mcontrol6, sw_watched, mcontrol6_outcome_vu;  // mcontrol6 triggers * 2 outcomes
    `endif
    `endif
    `ifdef SDTRIG_ICOUNT_ANY
        cp_icount_vs: cross priv_mode_vs, triggernum_icount, icount_point, icount_outcome_vs;  // icount triggers * 2 outcomes
        cp_icount_vu: cross priv_mode_vu, triggernum_icount, icount_point, icount_outcome_vu;  // icount triggers * 2 outcomes
    `endif
    `ifdef UDB_MEDELEG_DELEGATABLE_3
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        `ifdef UDB_SDTRIG_VS_WRITABLE
            cp_mcontrol6_delegate_vs: cross priv_mode_vs, triggernum_mcontrol6, bp_mcontrol6, bp_routing, bp_gva;  // mcontrol6 triggers * 2 (into HS, into VS)
        `endif
        `ifdef UDB_SDTRIG_VU_WRITABLE
            cp_mcontrol6_delegate_vu: cross priv_mode_vu, triggernum_mcontrol6, bp_mcontrol6, bp_routing, bp_gva;  // mcontrol6 triggers * 2 (into HS, into VS)
        `endif
    `endif
    `endif
    `ifdef SDTRIG_ICOUNT_ANY
        `ifdef UDB_SDTRIG_VS_WRITABLE
            cp_icount_delegate_vs: cross priv_mode_vs, triggernum_icount, bp_icount, bp_routing, bp_gva;  // icount triggers * 2 (into HS, into VS)
        `endif
        `ifdef UDB_SDTRIG_VU_WRITABLE
            cp_icount_delegate_vu: cross priv_mode_vu, triggernum_icount, bp_icount, bp_routing, bp_gva;  // icount triggers * 2 (into HS, into VS)
        `endif
    `endif
    `endif
    `ifdef SDTRIG_ICOUNT_ANY
    `ifdef SDTRIG_GUEST_WRITABLE  // with neither guest mode bit writable, guest_mode would get automatic bins
        `ifdef SDTRIG_TEXTRA_MCONTEXT
        `ifndef UDB_DBG_HCONTEXT_WIDTH_0
            cp_textra_mctx_sel:   cross guest_mode, triggernum_icount, icount_point, mhselect_mctx, mctx_outcome;  // 2 modes * icount triggers * 2 selects * 2
        `endif
        `endif
        `ifdef SDTRIG_H_TEXTRA_VMID
            cp_textra_vmid_sel:   cross guest_mode, triggernum_icount, icount_point, mhselect_vmid, vmid_outcome;  // 2 modes * icount triggers * 2 selects * 2
        `endif
        `ifdef SDTRIG_H_TEXTRA_ASID
            cp_textra_vsatp_asid: cross guest_mode, triggernum_icount, icount_point, sselect_asid, asid_outcome;   // 2 modes * icount triggers * 2
        `endif
    `endif
    `endif
    `ifdef UDB_HCONTEXT_IMPLEMENTED
    `ifndef UDB_DBG_HCONTEXT_WIDTH_0
        cp_hcontext_hs: cross priv_mode_hs, csr_read_write, csr_hcontext;  // 2
    `endif
    `endif
endgroup

// Sm tests are not part of a certificate without Sm (EXCLUDE_SM), so neither is their covergroup
`ifndef EXCLUDE_SM
covergroup Sdtrig_HSm_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    `include "general/RISCV_coverage_sdtrig_coverpoints.svh"

    // delegation: breakpoints from the guest into M-mode
    bp_mcontrol6: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "type")[3:0] iff (sdtrig_h_bp_taken(ins)) {
        type_option.weight = 0;
        bins mcontrol6 = {4'd6};
    }
    bp_icount: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "type")[3:0] iff (sdtrig_h_bp_taken(ins)) {
        type_option.weight = 0;
        bins icount = {4'd3};
    }
    // {medeleg[3], the mode that took the breakpoint}
    bp_routing: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MEDELEG)[3], sdtrig_h_bp_handler(ins)} iff (sdtrig_h_bp_taken(ins)) {
        type_option.weight = 0;
        bins not_delegated_to_m = {3'b0_11};
    }
    bp_gva: coverpoint sdtrig_h_gva_ok(ins) iff (sdtrig_h_bp_taken(ins)) {
        type_option.weight = 0;
        bins as_specified = {1'b1};
    }
    // itrigger and etrigger: the trap was taken from VS-mode or VU-mode
    trap_from_vs: coverpoint sdtrig_h_trap_origin(ins) {
        type_option.weight = 0;
        bins VS_mode = {3'b101};
    }
    trap_from_vu: coverpoint sdtrig_h_trap_origin(ins) {
        type_option.weight = 0;
        bins VU_mode = {3'b100};
    }
    // an itrigger selecting SSI is selected, and an SSI was taken into HS-mode on this record
    itrigger_ssi: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "type")[3:0] iff (
            sdtrig_h_hs_trap(ins, {1'b1, (XLEN-1)'(1)}) && get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA2)[1]) {
        type_option.weight = 0;
        bins itrigger = {4'd4};
    }
    // an etrigger selecting virtual instruction is selected, and a virtual-instruction exception was taken into
    // HS-mode on this record
    etrigger_virtual: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA1, "type")[3:0] iff (
            sdtrig_h_hs_trap(ins, 22) && get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_TDATA2)[22]) {
        type_option.weight = 0;
        bins etrigger = {4'd5};
    }
    // itrigger and etrigger mode bits: vs 12, vu 11, m 9, s 7, u 6
    trap_outcome_vs: coverpoint sdtrig_h_mode_outcome(ins, 12, (1 << 11) | (1 << 9) | (1 << 7) | (1 << 6)) {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_VS_WRITABLE
            bins own_fired  = {2'd1};
        `endif
        bins others_no_fire = {2'd2};
    }
    trap_outcome_vu: coverpoint sdtrig_h_mode_outcome(ins, 11, (1 << 12) | (1 << 9) | (1 << 7) | (1 << 6)) {
        type_option.weight = 0;
        `ifdef UDB_SDTRIG_VU_WRITABLE
            bins own_fired  = {2'd1};
        `endif
        bins others_no_fire = {2'd2};
    }
    // hcontext
    csr_hcontext: coverpoint ins.current.insn[31:20] {
        type_option.weight = 0;
        bins hcontext = {CSR_HCONTEXT};
    }

    // main coverpoints
    `ifdef SDTRIG_MCONTROL6_ANY
    `ifdef UDB_SDTRIG_MCONTROL6_STORE_WRITABLE
        `ifdef UDB_SDTRIG_VS_WRITABLE
            cp_mcontrol6_delegate_vs: cross priv_mode_vs, triggernum_mcontrol6, bp_mcontrol6, bp_routing, bp_gva;  // mcontrol6 triggers
        `endif
        `ifdef UDB_SDTRIG_VU_WRITABLE
            cp_mcontrol6_delegate_vu: cross priv_mode_vu, triggernum_mcontrol6, bp_mcontrol6, bp_routing, bp_gva;  // mcontrol6 triggers
        `endif
    `endif
    `endif
    `ifdef SDTRIG_ICOUNT_ANY
        `ifdef UDB_SDTRIG_VS_WRITABLE
            cp_icount_delegate_vs: cross priv_mode_vs, triggernum_icount, bp_icount, bp_routing, bp_gva;  // icount triggers
        `endif
        `ifdef UDB_SDTRIG_VU_WRITABLE
            cp_icount_delegate_vu: cross priv_mode_vu, triggernum_icount, bp_icount, bp_routing, bp_gva;  // icount triggers
        `endif
    `endif
    `ifdef SDTRIG_ITRIGGER_ANY
    `ifdef UDB_SDTRIG_ITRIGGER_SUPPORTED_INTERRUPTS_1
    `ifdef UDB_MIDELEG_DELEGATABLE_1
        cp_itrigger_vs: cross trap_from_vs, triggernum_itrigger, itrigger_ssi, trap_outcome_vs;  // itrigger triggers * 2 outcomes
        cp_itrigger_vu: cross trap_from_vu, triggernum_itrigger, itrigger_ssi, trap_outcome_vu;  // itrigger triggers * 2 outcomes
    `endif
    `endif
    `endif
    `ifdef SDTRIG_ETRIGGER_ANY
    `ifdef UDB_SDTRIG_ETRIGGER_SUPPORTED_EXCEPTIONS_22
    `ifdef UDB_MEDELEG_DELEGATABLE_22
        cp_etrigger_vs: cross trap_from_vs, triggernum_etrigger, etrigger_virtual, trap_outcome_vs;  // etrigger triggers * 2 outcomes
        cp_etrigger_vu: cross trap_from_vu, triggernum_etrigger, etrigger_virtual, trap_outcome_vu;  // etrigger triggers * 2 outcomes
    `endif
    `endif
    `endif
    `ifdef UDB_HCONTEXT_IMPLEMENTED
    `ifndef UDB_DBG_HCONTEXT_WIDTH_0
        cp_hcontext_m: cross priv_mode_m, csr_read_write, csr_hcontext;  // 2
    `endif
    `endif
endgroup
`endif

`undef SDTRIG_H_MARKER
`endif

function void sdtrig_sample(int hart, int issue, ins_t ins);
    // The S and U covergroups are sampled only on the records their crosses can hit (CSR accesses, traps, and the
    // instructions that triggers act on), and H and HSm only on CSR accesses, traps and VS-mode and VU-mode
    // instructions, which keeps coverage of long runs fast.
    logic [6:0] op;
    logic       csr, trap, ldst;
    op   = ins.current.insn[6:0];
    csr  = op == 7'b1110011 && ins.current.insn[14:12] != 3'b000;
    trap = ins.current.csr_wb[CSR_MCAUSE] || ins.current.csr_wb[CSR_SCAUSE];
    ldst = op == 7'b0000011 || op == 7'b0100011 || op == 7'b0000111 || op == 7'b0100111 || ins.current.insn[1:0] != 2'b11;
    `ifndef EXCLUDE_SM
        Sdtrig_Sm_trig_module_reg_cg.sample(ins);
        Sdtrig_Sm_access_cg.sample(ins);
        `ifdef SDTRIG_ICOUNT_ANY
        `ifdef UDB_SDTRIG_M_WRITABLE
            Sdtrig_Sm_icount_cg.sample(ins);
        `endif
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
        `ifdef UDB_SDTRIG_M_WRITABLE
        `ifdef SDTRIG_LRSC_OR_AMO
            Sdtrig_Sm_a_cg.sample(ins);
        `endif
        `endif
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
        `ifdef UDB_SDTRIG_M_WRITABLE
        `ifdef SDTRIG_CBO_OR_PREFETCH
            Sdtrig_Sm_cache_operations_cg.sample(ins);
        `endif
        `endif
        `endif
        `ifdef ZVL32B_SUPPORTED
            `ifdef SDTRIG_MCONTROL6_ANY
            `ifdef UDB_SDTRIG_M_WRITABLE
                Sdtrig_Sm_combined_accesses_cg.sample(ins);
            `endif
            `endif
        `endif
        `ifdef SDTRIG_ITRIGGER_ANY
            Sdtrig_Sm_itrigger_cg.sample(ins);
        `endif
        `ifdef SDTRIG_ETRIGGER_ANY
            Sdtrig_Sm_etrigger_cg.sample(ins);
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
            Sdtrig_Sm_mcontrol6_cg.sample(ins);
        `endif
        `ifdef UDB_TDATA3_IMPLEMENTED
            Sdtrig_Sm_textra_cg.sample(ins);
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
        `ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE
            Sdtrig_Sm_address_matches_cg.sample(ins);
        `endif
        `endif
        `ifdef UDB_TCONTROL_IMPLEMENTED
            Sdtrig_Sm_tcontrol_cg.sample(ins);
        `endif
    `endif
    `ifdef S_SUPPORTED
        `ifdef UDB_SDTRIG_S_WRITABLE
        `ifdef SDTRIG_BREAKPOINT_ANY
            if (trap) Sdtrig_S_cg.sample(ins);
        `endif
        `endif
        if (csr) Sdtrig_S_access_cg.sample(ins);
        if (csr) Sdtrig_S_trig_module_reg_cg.sample(ins);
        `ifdef SDTRIG_ICOUNT_ANY
        `ifdef UDB_SDTRIG_S_WRITABLE
            if (csr || trap) Sdtrig_S_icount_cg.sample(ins);
        `endif
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
        `ifdef UDB_SDTRIG_S_WRITABLE
        `ifdef SDTRIG_LRSC_OR_AMO
            if (op == 7'b0101111) Sdtrig_S_a_cg.sample(ins);
        `endif
        `endif
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
        `ifdef UDB_SDTRIG_S_WRITABLE
        `ifdef SDTRIG_CBO_OR_PREFETCH
            if (op == 7'b0001111 || op == 7'b0010011) Sdtrig_S_cache_operations_cg.sample(ins);
        `endif
        `endif
        `endif
        `ifdef ZVL32B_SUPPORTED
            `ifdef SDTRIG_MCONTROL6_ANY
            `ifdef UDB_SDTRIG_S_WRITABLE
                if (op == 7'b0000111 || op == 7'b0100111) Sdtrig_S_combined_accesses_cg.sample(ins);
            `endif
            `endif
        `endif
        `ifdef SDTRIG_ITRIGGER_ANY
        `ifdef UDB_SDTRIG_S_WRITABLE
            if (trap) Sdtrig_S_itrigger_cg.sample(ins);
        `endif
        `endif
        `ifdef SDTRIG_ETRIGGER_ANY
        `ifdef UDB_SDTRIG_S_WRITABLE
            if (trap) Sdtrig_S_etrigger_cg.sample(ins);
        `endif
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
            if (trap || ldst || op == 7'b0110011 || op == 7'b0010011) Sdtrig_S_mcontrol6_cg.sample(ins);
        `endif
        `ifdef SDTRIG_S_TEXTRA
            if (csr || ldst || op == 7'b0010011) Sdtrig_S_textra_cg.sample(ins);
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
        `ifdef UDB_SDTRIG_MCONTROL6_EXECUTE_WRITABLE
            if (csr || trap || op == 7'b0010011 || op == 7'b1100111) Sdtrig_S_address_matches_cg.sample(ins);
        `endif
        `endif
    `endif
    `ifdef U_SUPPORTED
        `ifdef UDB_SDTRIG_U_WRITABLE
        `ifdef SDTRIG_BREAKPOINT_ANY
            if (trap) Sdtrig_U_cg.sample(ins);
        `endif
        `endif
        if (csr) Sdtrig_U_access_cg.sample(ins);
        `ifdef SDTRIG_ICOUNT_ANY
        `ifdef UDB_SDTRIG_U_WRITABLE
            if (csr || trap) Sdtrig_U_icount_cg.sample(ins);
        `endif
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
        `ifdef UDB_SDTRIG_U_WRITABLE
        `ifdef SDTRIG_LRSC_OR_AMO
            if (op == 7'b0101111) Sdtrig_U_a_cg.sample(ins);
        `endif
        `endif
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
        `ifdef UDB_SDTRIG_U_WRITABLE
        `ifdef SDTRIG_CBO_OR_PREFETCH
            if (op == 7'b0001111 || op == 7'b0010011) Sdtrig_U_cache_operations_cg.sample(ins);
        `endif
        `endif
        `endif
        `ifdef ZVL32B_SUPPORTED
            `ifdef SDTRIG_MCONTROL6_ANY
            `ifdef UDB_SDTRIG_U_WRITABLE
                if (op == 7'b0000111 || op == 7'b0100111) Sdtrig_U_combined_accesses_cg.sample(ins);
            `endif
            `endif
        `endif
        `ifdef S_SUPPORTED
        `ifdef SDTRIG_ITRIGGER_ANY
        `ifdef UDB_SDTRIG_U_WRITABLE
            if (trap) Sdtrig_U_itrigger_cg.sample(ins);
        `endif
        `endif
        `endif
        `ifdef S_SUPPORTED
        `ifdef SDTRIG_ETRIGGER_ANY
        `ifdef UDB_SDTRIG_U_WRITABLE
            if (trap) Sdtrig_U_etrigger_cg.sample(ins);
        `endif
        `endif
        `endif
        `ifdef SDTRIG_MCONTROL6_ANY
            if (trap || ldst || op == 7'b0110011 || op == 7'b0010011) Sdtrig_U_mcontrol6_cg.sample(ins);
        `endif
        `ifdef UDB_TDATA3_IMPLEMENTED
        `ifdef UDB_SDTRIG_U_WRITABLE
            if (csr || ldst || op == 7'b0010011) Sdtrig_U_textra_cg.sample(ins);
        `endif
        `endif
    `endif
    `ifdef H_SUPPORTED
        if (csr || trap || ins.prev.mode_virt) Sdtrig_H_cg.sample(ins);
        `ifndef EXCLUDE_SM
            if (csr || trap || ins.prev.mode_virt) Sdtrig_HSm_cg.sample(ins);
        `endif
    `endif
endfunction
