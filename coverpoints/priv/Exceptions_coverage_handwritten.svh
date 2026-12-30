///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage Covergroups
//
// Written: Corey Hickson chickson@hmc.edu 18 November 2024
//
// Copyright (C) 2024 Harvey Mudd College, 10x Engineers, UET Lahore, Habib University
//
// SPDX-License-Identifier: Apache-2.0
//
////////////////////////////////////////////////////////////////////////////////////////////////

`define COVER_EXCEPTIONS

`ifdef ZICBOM_SUPPORTED
    `define EXCEPTIONS_ZICBO_ANY
`elsif ZICBOZ_SUPPORTED
    `define EXCEPTIONS_ZICBO_ANY
`elsif ZICBOP_SUPPORTED
    `define EXCEPTIONS_ZICBO_ANY
`endif

`ifdef F_SUPPORTED
covergroup Exceptions_F_cg with function sample(ins_t ins);
    option.per_instance = 0;

    // building blocks for the main coverpoints
    mstatus_FS_zero: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "fs")[1:0] {
        bins disabled = {2'b00};
    }
    mstatus_FS_status: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "fs")[1:0] {
        `ifdef UDB_MSTATUS_FS_LEGAL_VALUES_1
            bins fs_initial = {2'b01};
        `endif
        `ifdef UDB_MSTATUS_FS_LEGAL_VALUES_2
            bins fs_clean   = {2'b10};
        `endif
        bins fs_dirty   = {2'b11};
    }
    frm_legal: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_FCSR, "frm")[2:0] {
        bins legal_frm = {3'b000, 3'b001, 3'b010, 3'b011, 3'b100};
    }
    instrs: coverpoint ins.current.insn {
        wildcard bins fsw          = {FSW};
        wildcard bins flw          = {FLW};
        wildcard bins fadd         = {FADD_S};
        wildcard bins fsub         = {FSUB_S};
        wildcard bins fmul         = {FMUL_S};
        wildcard bins fdiv         = {FDIV_S};
        wildcard bins fcvt_x_f     = {FCVT_W_S};
        wildcard bins fcvt_f_x     = {FCVT_S_W};
        `ifdef D_SUPPORTED
            wildcard bins fcvt_f_f     = {FCVT_S_D};
        `endif
        wildcard bins fmadd        = {FMADD_S};
        wildcard bins fsqrt        = {FSQRT_S};
        wildcard bins fsgnj        = {FSGNJ_S};
        wildcard bins feq          = {FEQ_S};
        wildcard bins fmv_x_f      = {FMV_X_S};
        wildcard bins fmv_f_x      = {FMV_S_X};
        wildcard bins fclass       = {FCLASS_S};
        wildcard bins fmin         = {FMIN_S};
        `ifdef ZFA_SUPPORTED
            wildcard bins fli          = {FLI_S};
            wildcard bins fround       = {FROUND_S};
            `ifdef UDB_MXLEN_32
                `ifdef D_SUPPORTED
                    wildcard bins fmvh         = {FMVH_X_D};
                    wildcard bins fmvp         = {FMVP_D_X};
                `endif
            `endif
        `endif
    }
    csr_accesses: coverpoint ins.current.insn {
        wildcard bins csrrw_fcsr   = {CSRRW} iff (ins.current.insn[31:20] == CSR_FCSR);
        wildcard bins csrrw_frm    = {CSRRW} iff (ins.current.insn[31:20] == CSR_FRM);
        wildcard bins csrrw_fflags = {CSRRW} iff (ins.current.insn[31:20] == CSR_FFLAGS);
        wildcard bins csrrs_fcsr   = {CSRRS} iff (ins.current.insn[31:20] == CSR_FCSR);
        wildcard bins csrrs_frm    = {CSRRS} iff (ins.current.insn[31:20] == CSR_FRM);
        wildcard bins csrrs_fflags = {CSRRS} iff (ins.current.insn[31:20] == CSR_FFLAGS);
        wildcard bins csrrc_fcsr   = {CSRRC} iff (ins.current.insn[31:20] == CSR_FCSR);
        wildcard bins csrrc_frm    = {CSRRC} iff (ins.current.insn[31:20] == CSR_FRM);
        wildcard bins csrrc_fflags = {CSRRC} iff (ins.current.insn[31:20] == CSR_FFLAGS);
    }
    loadops: coverpoint ins.current.insn {
        wildcard bins flw = {FLW};
        `ifdef ZFHMIN_SUPPORTED
            wildcard bins flh = {FLH};
        `endif
        `ifdef D_SUPPORTED
            wildcard bins fld = {FLD};
        `endif
        `ifdef Q_SUPPORTED
            wildcard bins flq = {FLQ};
        `endif
    }
    storeops: coverpoint ins.current.insn {
        wildcard bins fsw = {FSW};
        `ifdef ZFHMIN_SUPPORTED
            wildcard bins fsh = {FSH};
        `endif
        `ifdef D_SUPPORTED
            wildcard bins fsd = {FSD};
        `endif
        `ifdef Q_SUPPORTED
            wildcard bins fsq = {FSQ};
        `endif
    }
    adr_LSBs: coverpoint ins.current.eff_addr[3:0]  {
        // auto fills 0000 through 1111
    }


    // main coverpoints
    cp_mstatus_fs_illegal_instr: cross instrs, mstatus_FS_zero;
    cp_mstatus_fs_csr_access:    cross csr_accesses, mstatus_FS_zero;
    cp_mstatus_fs_legal:         cross instrs, mstatus_FS_status, frm_legal;
    cp_load_address_misaligned:  cross loadops, adr_LSBs;
    cp_store_address_misaligned: cross storeops, adr_LSBs;

    // access fault coverpoints
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
        illegal_address_load: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        cp_load_access_fault:        cross loadops, illegal_address_load;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address_store: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        cp_store_access_fault:       cross storeops, illegal_address_store;
    `endif
endgroup

`endif // F_SUPPORTED

`ifdef S_SUPPORTED
covergroup Exceptions_S_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    ecall: coverpoint ins.current.insn {
        bins ecall  = {ECALL};
    }
    branch: coverpoint ins.current.insn {
        wildcard bins branch = {32'b???????_?????_?????_???_?????_1100011};
    }
    branches_taken: coverpoint {ins.current.insn[14:12],                                     // funct3
                                ins.current.rs1_val == ins.current.rs2_val,                  // A = B
                                $signed(ins.current.rs1_val) < $signed(ins.current.rs2_val), // A < B (signed)
                                $unsigned(ins.current.rs1_val) < $unsigned(ins.current.rs2_val)} {                 // A < B (unsigned)
        //wildcard bins beq_taken  = {3'b000, 1'b1, 1'b?, 1'b?};
        wildcard bins beq_taken  = {6'b000_1_?_?};
        wildcard bins bne_taken  = {6'b001_0_?_?};
        wildcard bins blt_taken  = {6'b100_?_1_?};
        wildcard bins bge_taken  = {6'b101_?_0_?};
        wildcard bins bltu_taken = {6'b110_?_?_1};
        wildcard bins bgeu_taken = {6'b111_?_?_0};
    }
    branches_nottaken: coverpoint {ins.current.insn[14:12],                                     // funct3
                                   ins.current.rs1_val == ins.current.rs2_val,                  // A == B
                                   $signed(ins.current.rs1_val) < $signed(ins.current.rs2_val), // A < B (signed)
                                   $unsigned(ins.current.rs1_val) < $unsigned(ins.current.rs2_val)} {                 // A < B (unsigned)
        wildcard bins beq_nottaken  = {6'b000_0_?_?};
        wildcard bins bne_nottaken  = {6'b001_1_?_?};
        wildcard bins blt_nottaken  = {6'b100_?_0_?};
        wildcard bins bge_nottaken  = {6'b101_?_1_?};
        wildcard bins bltu_nottaken = {6'b110_?_?_0};
        wildcard bins bgeu_nottaken = {6'b111_?_?_1};
    }
    `ifdef ZIBI_SUPPORTED
        zibi_branches_taken: coverpoint {ins.current.insn[6:0], ins.current.insn[14:12],
                                         ins.current.rs1_val == ins.current.imm2} {
            bins beqi_taken = {11'b1100011_010_1};
            bins bnei_taken = {11'b1100011_011_0};
        }
        zibi_branches_nottaken: coverpoint {ins.current.insn[6:0], ins.current.insn[14:12],
                                            ins.current.rs1_val == ins.current.imm2} {
            bins beqi_nottaken = {11'b1100011_010_0};
            bins bnei_nottaken = {11'b1100011_011_1};
        }
    `endif
    jal: coverpoint ins.current.insn {
        wildcard bins jal = {JAL};
    }
    jalr: coverpoint ins.current.insn {
        wildcard bins jalr = {JALR};
    }
    csrops: coverpoint ins.current.insn {
        wildcard bins csrrs  = {CSRRS};
        wildcard bins csrrc  = {CSRRC};
        wildcard bins csrrsi = {CSRRSI};
        wildcard bins csrrci = {CSRRCI};
    }
    loadops: coverpoint ins.current.insn {
        wildcard bins lw  = {LW};
        wildcard bins lh  = {LH};
        wildcard bins lhu = {LHU};
        wildcard bins lb  = {LB};
        wildcard bins lbu = {LBU};
        `ifdef UDB_MXLEN_64
            wildcard bins ld  = {LD};
            wildcard bins lwu = {LWU};
        `endif
    }
    storeops: coverpoint ins.current.insn {
        wildcard bins sb = {SB};
        wildcard bins sh = {SH};
        wildcard bins sw = {SW};
        `ifdef UDB_MXLEN_64
            wildcard bins sd = {SD};
        `endif
    }
    lw: coverpoint ins.current.insn {
        wildcard bins lw = {LW};
    }
    sw: coverpoint ins.current.insn {
        wildcard bins sw = {SW};
    }
    illegalops: coverpoint ins.current.insn {
        bins zeros = {'0};
        bins ones  = {'1};
    }
    ebreak: coverpoint ins.current.insn {
        bins ebreak = {EBREAK};
    }
    `ifdef ZCA_SUPPORTED
        // 32-bit ebreak at 62 mod 64: the fetch straddles a 64-byte boundary. xtval must still
        // be zero or the address of the ebreak, never the address of the second half of the fetch.
        straddle64: coverpoint ins.current.pc_rdata[5:1] {
            bins straddle64 = {5'b11111};
        }
    `endif
    adr_LSBs: coverpoint ins.current.eff_addr[2:0]  {
        // auto fills 000 through 111
    }
    rs1_zero: coverpoint ins.current.insn[19:15] {
        bins zero = {5'b00000};
    }
    seed: coverpoint ins.current.insn[31:20] {
        bins seed = {CSR_SEED};
    }
    csr_0x000: coverpoint ins.current.insn[31:20] {
        bins zero = {12'h000};
    }
    mstatus_MIE: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mie")[0] {
        // auto fills 1 and 0
    }
    mstatus_SIE: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "sie")[0] {
        // auto fills 1 and 0
    }
    pc_bit_1: coverpoint ins.current.pc_rdata[1] {
        bins zero = {0};
    }
    imm_bit_1: coverpoint ins.current.imm[1] {
        bins one = {1};
    }
    offset: coverpoint ins.current.imm[1:0] {
    }
    rs1_1_0: coverpoint ins.current.rs1_val[1:0] {
    }
    medeleg_illegalinstr_enabled: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MEDELEG)[2] {
        bins enabled = {1};
    }
    mtvec_stvec_ne: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MTVEC) != get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STVEC)} {
        bins notequal = {1};
    }

    // main coverpoints
    cp_instr_adr_misaligned_branch:          cross priv_mode_s, branch, branches_taken, pc_bit_1, imm_bit_1;
    cp_instr_adr_misaligned_branch_nottaken: cross priv_mode_s, branch, branches_nottaken, pc_bit_1, imm_bit_1;
    `ifdef ZIBI_SUPPORTED
        cp_instr_adr_misaligned_zibi_branch:          cross priv_mode_s, zibi_branches_taken, pc_bit_1, imm_bit_1;
        cp_instr_adr_misaligned_zibi_branch_nottaken: cross priv_mode_s, zibi_branches_nottaken, pc_bit_1, imm_bit_1;
    `endif
    cp_instr_adr_misaligned_jal:             cross priv_mode_s, jal, pc_bit_1, imm_bit_1;
    cp_instr_adr_misaligned_jalr:            cross priv_mode_s, jalr, rs1_1_0, offset;
    cp_illegal_instruction:                  cross priv_mode_s, illegalops;
    cp_illegal_instruction_seed:             cross priv_mode_s, csrops, rs1_zero, seed;
    cp_illegal_instruction_csr:              cross priv_mode_s, csrops, csr_0x000;
    cp_breakpoint:                           cross priv_mode_s, ebreak;
    `ifdef ZCA_SUPPORTED
        cp_ebreak_straddle64:                cross priv_mode_s, ebreak, straddle64;
    `endif
    cp_load_address_misaligned:              cross priv_mode_s, loadops, adr_LSBs;
    cp_store_address_misaligned:             cross priv_mode_s, storeops, adr_LSBs;
    cp_ecall_s:                              cross priv_mode_s, ecall;
    cp_stvec:                                cross priv_mode_s_u, illegalops, medeleg_illegalinstr_enabled, mtvec_stvec_ne; // Testplan was not specific, I chose illegal instruction fault for the delegated exception
    cp_xstatus_ie:                           cross priv_mode_s_u, ecall, mstatus_MIE, mstatus_SIE;

    // access fault coverpoints
    // Both misaligned and illegal: +1 for lw/sw; +2 for jalr, which clears bit 0 of the target
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_FETCH
        illegal_address_fetch: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_FETCH};
        }
        illegal_address_misaligned_fetch: coverpoint ins.current.eff_addr {
            bins illegal_misaligned = {`RVMODEL_ACCESS_FAULT_ADDRESS_FETCH + 2};
        }
        cp_instr_access_fault:                   cross priv_mode_s, jalr, illegal_address_fetch;
        cp_misaligned_priority_fetch:            cross priv_mode_s, jalr, illegal_address_misaligned_fetch;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
        illegal_address_load: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        illegal_address_misaligned_load: coverpoint ins.current.eff_addr {
            bins illegal_misaligned = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD + 1};
        }
        cp_load_access_fault:                    cross priv_mode_s, loadops, illegal_address_load;
        cp_misaligned_priority_load:             cross priv_mode_s, lw, illegal_address_misaligned_load;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address_store: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        illegal_address_misaligned_store: coverpoint ins.current.eff_addr {
            bins illegal_misaligned = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE + 1};
        }
        cp_store_access_fault:                   cross priv_mode_s, storeops, illegal_address_store;
        cp_misaligned_priority_store:            cross priv_mode_s, sw, illegal_address_misaligned_store;
    `endif

endgroup

`endif // S_SUPPORTED

`ifndef EXCLUDE_SM
covergroup Exceptions_Sm_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"
    // building blocks for the main coverpoints
    ecall: coverpoint ins.current.insn {
        bins ecall  = {ECALL};
    }
    branch: coverpoint ins.current.insn {
        wildcard bins branch = {32'b???????_?????_?????_???_?????_1100011};
    }
    branches_taken: coverpoint {ins.current.insn[14:12],                                     // funct3
                                ins.current.rs1_val == ins.current.rs2_val,                  // A = B
                                $signed(ins.current.rs1_val) < $signed(ins.current.rs2_val), // A < B (signed)
                                $unsigned(ins.current.rs1_val) < $unsigned(ins.current.rs2_val)} {                 // A < B (unsigned)
        wildcard bins beq_taken  = {6'b000_1_?_?};
        wildcard bins bne_taken  = {6'b001_0_?_?};
        wildcard bins blt_taken  = {6'b100_?_1_?};
        wildcard bins bge_taken  = {6'b101_?_0_?};
        wildcard bins bltu_taken = {6'b110_?_?_1};
        wildcard bins bgeu_taken = {6'b111_?_?_0};
    }
    branches_nottaken: coverpoint {ins.current.insn[14:12],                                     // funct3
                                   ins.current.rs1_val == ins.current.rs2_val,                  // A == B
                                   $signed(ins.current.rs1_val) < $signed(ins.current.rs2_val), // A < B (signed)
                                   $unsigned(ins.current.rs1_val) < $unsigned(ins.current.rs2_val)} {                 // A < B (unsigned)
        wildcard bins beq_nottaken  = {6'b000_0_?_?};
        wildcard bins bne_nottaken  = {6'b001_1_?_?};
        wildcard bins blt_nottaken  = {6'b100_?_0_?};
        wildcard bins bge_nottaken  = {6'b101_?_1_?};
        wildcard bins bltu_nottaken = {6'b110_?_?_0};
        wildcard bins bgeu_nottaken = {6'b111_?_?_1};
    }
    `ifdef ZIBI_SUPPORTED
        zibi_branches_taken: coverpoint {ins.current.insn[6:0], ins.current.insn[14:12],
                                         ins.current.rs1_val == ins.current.imm2} {
            bins beqi_taken = {11'b1100011_010_1};
            bins bnei_taken = {11'b1100011_011_0};
        }
        zibi_branches_nottaken: coverpoint {ins.current.insn[6:0], ins.current.insn[14:12],
                                            ins.current.rs1_val == ins.current.imm2} {
            bins beqi_nottaken = {11'b1100011_010_0};
            bins bnei_nottaken = {11'b1100011_011_1};
        }
    `endif
    jal: coverpoint ins.current.insn {
        wildcard bins jal = {JAL};
    }
    jalr: coverpoint ins.current.insn {
        wildcard bins jalr = {JALR};
    }
    csrops: coverpoint ins.current.insn {
        wildcard bins csrrs  = {CSRRS};
        wildcard bins csrrc  = {CSRRC};
        wildcard bins csrrsi = {CSRRSI};
        wildcard bins csrrci = {CSRRCI};
    }
    loadops: coverpoint ins.current.insn {
        wildcard bins lw  = {LW};
        wildcard bins lh  = {LH};
        wildcard bins lhu = {LHU};
        wildcard bins lb  = {LB};
        wildcard bins lbu = {LBU};
        `ifdef UDB_MXLEN_64
            wildcard bins ld  = {LD};
            wildcard bins lwu = {LWU};
        `endif
    }
    storeops: coverpoint ins.current.insn {
        wildcard bins sb = {SB};
        wildcard bins sh = {SH};
        wildcard bins sw = {SW};
        `ifdef UDB_MXLEN_64
            wildcard bins sd = {SD};
        `endif
    }
    illegalops: coverpoint ins.current.insn {
        bins zeros = {'0};
        bins ones  = {'1};
    }
    ebreak: coverpoint ins.current.insn {
        bins ebreak = {EBREAK};
    }
    `ifdef ZCA_SUPPORTED
        // 32-bit ebreak at 62 mod 64: the fetch straddles a 64-byte boundary. xtval must still
        // be zero or the address of the ebreak, never the address of the second half of the fetch.
        straddle64: coverpoint ins.current.pc_rdata[5:1] {
            bins straddle64 = {5'b11111};
        }
    `endif
    adr_LSBs: coverpoint ins.current.eff_addr[2:0]  {
        // auto fills 000 through 111
    }
    rs1_zero: coverpoint ins.current.insn[19:15] {
        bins zero = {5'b00000};
    }
    rd_zero: coverpoint ins.current.insn[11:7] {
        bins zero = {5'b00000};
    }
    seed: coverpoint ins.current.insn[31:20] {
        bins seed = {CSR_SEED};
    }
    mstatus_MIE: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mie")[0] {
        // auto fills 1 and 0
    }
    pc_bit_1: coverpoint ins.current.pc_rdata[1] {
        bins zero = {0};
    }
    imm_bit_1: coverpoint ins.current.imm[1] {
        bins one = {'1};
    }
    offset: coverpoint ins.current.imm[1:0] {
    }
    rs1_1_0: coverpoint ins.current.rs1_val[1:0] {
    }
    `ifdef S_SUPPORTED
        // The values the test writes, as read back: a bit that is not delegatable is read-only 0
        medeleg_walk: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MEDELEG) {
            bins zeros                    = {16'b0000_0000_0000_0000};
            `ifndef ZCA_SUPPORTED
                `ifdef UDB_MEDELEG_DELEGATABLE_0 bins instrmisaligned_enabled  = {16'b0000_0000_0000_0001}; `endif
            `endif
            `ifdef UDB_MEDELEG_DELEGATABLE_1  bins instraccessfault_enabled = {16'b0000_0000_0000_0010}; `endif
            `ifdef UDB_MEDELEG_DELEGATABLE_2  bins illegalinstr_enabled     = {16'b0000_0000_0000_0100}; `endif
            `ifdef UDB_MEDELEG_DELEGATABLE_3  bins breakpoint_enabled       = {16'b0000_0000_0000_1000}; `endif
            `ifdef UDB_MEDELEG_DELEGATABLE_4  bins loadmisaligned_enabled   = {16'b0000_0000_0001_0000}; `endif
            `ifdef UDB_MEDELEG_DELEGATABLE_5  bins loadaccessfault_enabled  = {16'b0000_0000_0010_0000}; `endif
            `ifdef UDB_MEDELEG_DELEGATABLE_6  bins storemisaligned_enabled  = {16'b0000_0000_0100_0000}; `endif
            `ifdef UDB_MEDELEG_DELEGATABLE_7  bins storeaccessfault_enabled = {16'b0000_0000_1000_0000}; `endif
            `ifdef UDB_MEDELEG_DELEGATABLE_8  bins ecallu_enabled           = {16'b0000_0001_0000_0000}; `endif
            // Delegating ecall to S mode makes it impossible to escape S mode
            // bins ecalls_enabled           = {16'b0000_0010_0000_0000};
            // bit 10 reserved
            // bit 11 is read only zero
            `ifdef UDB_MEDELEG_DELEGATABLE_12 bins instrpagefault_enabled   = {16'b0001_0000_0000_0000}; `endif
            `ifdef UDB_MEDELEG_DELEGATABLE_13 bins loadpagefault_enabled    = {16'b0010_0000_0000_0000}; `endif
            // bit 14 reserved
            `ifdef UDB_MEDELEG_DELEGATABLE_15 bins storepagefault_enabled   = {16'b1000_0000_0000_0000}; `endif
            bins ones                     = {32'h0000_B1FF & `UDB_MEDELEG_DELEGATABLE_MASK};
        }
        mstatus_SIE: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "sie")[0] {
            // auto fills 1 and 0
        }
        `ifdef UDB_MEDELEG_DELEGATABLE_8
            medeleg_b8: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MEDELEG)[8] {
                // auto fills 1 and 0: ecall from U-mode delegated to S-mode or not
            }
        `else
            // medeleg[8] is read-only 0, so ecall from U-mode is never delegated
            medeleg_b8: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MEDELEG)[8] {
                bins not_delegated = {0};
            }
        `endif
        jalr_target_bit1: coverpoint ins.current.eff_addr[1] {}
    `endif

    // main coverpoints
    cp_instr_adr_misaligned_branch:          cross priv_mode_m, branch, branches_taken, pc_bit_1, imm_bit_1;
    cp_instr_adr_misaligned_branch_nottaken: cross priv_mode_m, branch, branches_nottaken, pc_bit_1, imm_bit_1;
    `ifdef ZIBI_SUPPORTED
        cp_instr_adr_misaligned_zibi_branch:          cross priv_mode_m, zibi_branches_taken, pc_bit_1, imm_bit_1;
        cp_instr_adr_misaligned_zibi_branch_nottaken: cross priv_mode_m, zibi_branches_nottaken, pc_bit_1, imm_bit_1;
    `endif
    cp_instr_adr_misaligned_jal:             cross priv_mode_m, jal, pc_bit_1, imm_bit_1;
    cp_instr_adr_misaligned_jalr:            cross priv_mode_m, jalr, rs1_1_0, offset;
    cp_illegal_instruction:                  cross priv_mode_m, illegalops;
    cp_illegal_instruction_seed:             cross priv_mode_m, csrops, rs1_zero, seed;
    cp_breakpoint:                           cross priv_mode_m, ebreak;
    `ifdef ZCA_SUPPORTED
        cp_ebreak_straddle64:                cross priv_mode_m, ebreak, straddle64;
    `endif
    cp_load_address_misaligned:              cross priv_mode_m, loadops, adr_LSBs;
    cp_store_address_misaligned:             cross priv_mode_m, storeops, adr_LSBs;
    cp_ecall_m:                              cross priv_mode_m, ecall;
    cp_mstatus_ie:                           cross priv_mode_m, ecall, mstatus_MIE;
    `ifdef S_SUPPORTED
        cp_medeleg_msu_instrmisaligned:      cross priv_mode_m_s_u, jalr,       jalr_target_bit1, medeleg_walk;
        cp_medeleg_msu_loadmisaligned:       cross priv_mode_m_s_u, loadops,    adr_LSBs,         medeleg_walk;
        cp_medeleg_msu_storemisaligned:      cross priv_mode_m_s_u, storeops,   adr_LSBs,         medeleg_walk;
        cp_medeleg_msu_illegalinstruction:   cross priv_mode_m_s_u, illegalops,                   medeleg_walk;
        cp_medeleg_msu_ecall:                cross priv_mode_m_s_u, ecall,                        medeleg_walk;
        cp_medeleg_msu_ebreak:               cross priv_mode_m_s_u, ebreak,                       medeleg_walk;
        cp_xstatus_ie:                       cross priv_mode_s_u, ecall, mstatus_MIE, mstatus_SIE, medeleg_b8;
        `ifdef ZICFILP_SUPPORTED
            // The previous instruction was a jalr through a register other than x1, x5 and x7, and the current
            // one is not an lpad: with xLPE = 1, a software-check exception (landing pad fault)
            missing_lpad: coverpoint ((ins.prev.insn ==? JALR) && !(ins.prev.insn[19:15] inside {5'd1, 5'd5, 5'd7}) &&
                                      !(ins.current.insn ==? LPAD)) {
                bins missing_lpad = {1};
            }
            // xLPE of the current mode: mseccfg.MLPE in M-mode, menvcfg.LPE in S-mode, senvcfg.LPE in U-mode
            lpe_enabled: coverpoint ((ins.prev.mode == 2'b11) ? get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSECCFG, "mlpe") :
                                     (ins.prev.mode == 2'b01) ? get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MENVCFG, "lpe") :
                                                                get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SENVCFG, "lpe")) {
                bins enabled = {1};
            }
            // medeleg values of the software-check walk: none, bit 18 alone, and medeleg_walk's ones plus bit 18
            medeleg_swcheck_walk: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MEDELEG) {
                bins zeros                  = {20'b0000_0000_0000_0000_0000};
                bins softwarecheck_enabled  = {20'b0100_0000_0000_0000_0000};
                wildcard bins ones          = {20'b0100_1011_00?1_1111_111?};
            }
            cp_medeleg_msu_softwarecheck:    cross priv_mode_m_s_u, missing_lpad, lpe_enabled, medeleg_swcheck_walk;
        `endif
    `endif
    // Loads with rd = x0 still raise their exceptions
    `ifndef UDB_MISALIGNED_LDST
        load_multibyte: coverpoint ins.current.insn {
            wildcard bins lh  = {LH};
            wildcard bins lhu = {LHU};
            wildcard bins lw  = {LW};
            `ifdef UDB_MXLEN_64
                wildcard bins lwu = {LWU};
                wildcard bins ld  = {LD};
            `endif
        }
        load_misaligned: coverpoint ins.current.eff_addr[0] {
            bins misaligned = {1};
        }
        cp_load_x0_misaligned:               cross priv_mode_m, load_multibyte, rd_zero, load_misaligned;
    `endif

    // access fault coverpoints
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_FETCH
        illegal_address_fetch: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_FETCH};
        }
        i_phys_adr_misaligned: coverpoint ins.current.eff_addr[1:0] {
            bins aligned    = {2'b00};
            bins misaligned = {2'b10};
        }
        `ifdef UDB_MXLEN_64 // RV64 physical addresses have 56 bits; an RV32 address zero-extends into 34
            i_phys_address_nonexistent: coverpoint ({8'b0, ins.current.eff_addr[55:2], 2'b00} == `RVMODEL_ACCESS_FAULT_ADDRESS_FETCH) {
                // auto fill 1/0 for the physical address being valid
            }
        `else
            i_phys_address_nonexistent: coverpoint ({32'b0, ins.current.eff_addr[31:2], 2'b00} == `RVMODEL_ACCESS_FAULT_ADDRESS_FETCH) {
                // auto fill 1/0 for the physical address being valid
            }
        `endif
        cp_instr_access_fault:                   cross priv_mode_m, jalr, illegal_address_fetch;
        cp_misaligned_priority_fetch:            cross priv_mode_m, i_phys_adr_misaligned, i_phys_address_nonexistent, jalr;
        `ifdef S_SUPPORTED
            cp_medeleg_msu_instraccessfault:         cross priv_mode_m_s_u, jalr,       illegal_address_fetch,  medeleg_walk;
        `endif
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
        illegal_address_load: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        illegal_address_priority_load: coverpoint {ins.current.eff_addr[`UDB_MXLEN-1:3], 3'b000} {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        cp_load_access_fault:                    cross priv_mode_m, loadops, illegal_address_load;
        cp_misaligned_priority_load:             cross priv_mode_m, loadops, adr_LSBs, illegal_address_priority_load;
        cp_load_x0_access_fault:                 cross priv_mode_m, loadops, rd_zero, illegal_address_load;
        `ifdef S_SUPPORTED
            cp_medeleg_msu_loadaccessfault:          cross priv_mode_m_s_u, loadops,    illegal_address_load,  medeleg_walk;
        `endif
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address_store: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        illegal_address_priority_store: coverpoint {ins.current.eff_addr[`UDB_MXLEN-1:3], 3'b000} {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        cp_store_access_fault:                   cross priv_mode_m, storeops, illegal_address_store;
        cp_misaligned_priority_store:            cross priv_mode_m, storeops, adr_LSBs, illegal_address_priority_store;
        `ifdef S_SUPPORTED
            cp_medeleg_msu_storeaccessfault:         cross priv_mode_m_s_u, storeops,   illegal_address_store,  medeleg_walk;
        `endif
    `endif

endgroup


`endif // EXCLUDE_SM

`ifdef U_SUPPORTED
covergroup Exceptions_U_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    ecall: coverpoint ins.current.insn {
        bins ecall  = {ECALL};
    }
    branch: coverpoint ins.current.insn {
        wildcard bins branch = {32'b???????_?????_?????_???_?????_1100011};
    }
    branches_taken: coverpoint {ins.current.insn[14:12],                                               // funct3
                                ins.current.rs1_val == ins.current.rs2_val,                            // A = B
                                $signed(ins.current.rs1_val) < $signed(ins.current.rs2_val),           // A < B (signed)
                                $unsigned(ins.current.rs1_val) < $unsigned(ins.current.rs2_val)} {     // A < B (unsigned)
        wildcard bins beq_taken  = {6'b000_1_?_?};
        wildcard bins bne_taken  = {6'b001_0_?_?};
        wildcard bins blt_taken  = {6'b100_?_1_?};
        wildcard bins bge_taken  = {6'b101_?_0_?};
        wildcard bins bltu_taken = {6'b110_?_?_1};
        wildcard bins bgeu_taken = {6'b111_?_?_0};
    }
    branches_nottaken: coverpoint {ins.current.insn[14:12],                                              // funct3
                                   ins.current.rs1_val == ins.current.rs2_val,                           // A == B
                                   $signed(ins.current.rs1_val) < $signed(ins.current.rs2_val),          // A < B (signed)
                                   $unsigned(ins.current.rs1_val) < $unsigned(ins.current.rs2_val)} {    // A < B (unsigned)
        wildcard bins beq_nottaken  = {6'b000_0_?_?};
        wildcard bins bne_nottaken  = {6'b001_1_?_?};
        wildcard bins blt_nottaken  = {6'b100_?_0_?};
        wildcard bins bge_nottaken  = {6'b101_?_1_?};
        wildcard bins bltu_nottaken = {6'b110_?_?_0};
        wildcard bins bgeu_nottaken = {6'b111_?_?_1};
    }
    `ifdef ZIBI_SUPPORTED
        zibi_branches_taken: coverpoint {ins.current.insn[6:0], ins.current.insn[14:12],
                                         ins.current.rs1_val == ins.current.imm2} {
            bins beqi_taken = {11'b1100011_010_1};
            bins bnei_taken = {11'b1100011_011_0};
        }
        zibi_branches_nottaken: coverpoint {ins.current.insn[6:0], ins.current.insn[14:12],
                                            ins.current.rs1_val == ins.current.imm2} {
            bins beqi_nottaken = {11'b1100011_010_0};
            bins bnei_nottaken = {11'b1100011_011_1};
        }
    `endif
    jal: coverpoint ins.current.insn {
        wildcard bins jal = {JAL};
    }
    jalr: coverpoint ins.current.insn {
        wildcard bins jalr = {JALR};
    }
    csrops: coverpoint ins.current.insn {
        wildcard bins csrrs  = {CSRRS};
        wildcard bins csrrc  = {CSRRC};
        wildcard bins csrrsi = {CSRRSI};
        wildcard bins csrrci = {CSRRCI};
    }
    loadops: coverpoint ins.current.insn {
        wildcard bins lw  = {LW};
        wildcard bins lh  = {LH};
        wildcard bins lhu = {LHU};
        wildcard bins lb  = {LB};
        wildcard bins lbu = {LBU};
        `ifdef UDB_MXLEN_64
            wildcard bins ld  = {LD};
            wildcard bins lwu = {LWU};
        `endif
    }
    storeops: coverpoint ins.current.insn {
        wildcard bins sb = {SB};
        wildcard bins sh = {SH};
        wildcard bins sw = {SW};
        `ifdef UDB_MXLEN_64
            wildcard bins sd = {SD};
        `endif
    }
    illegalops: coverpoint ins.current.insn {
        bins zeros = {'0};
        bins ones  = {'1};
    }
    ebreak: coverpoint ins.current.insn {
        bins ebreak = {EBREAK};
    }
    `ifdef ZCA_SUPPORTED
        // 32-bit ebreak at 62 mod 64: the fetch straddles a 64-byte boundary. xtval must still
        // be zero or the address of the ebreak, never the address of the second half of the fetch.
        straddle64: coverpoint ins.current.pc_rdata[5:1] {
            bins straddle64 = {5'b11111};
        }
    `endif
    adr_LSBs: coverpoint ins.current.eff_addr[2:0]  {
        // auto fills 000 through 111
    }
    rs1_zero: coverpoint ins.current.insn[19:15] {
        bins zero = {5'b00000};
    }
    seed: coverpoint ins.current.insn[31:20] {
        bins seed = {CSR_SEED};
    }
    mstatus_MIE: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mie")[0] {
        // auto fills 1 and 0
    }
    pc_bit_1: coverpoint ins.current.pc_rdata[1] {
        bins zero = {0};
    }
    imm_bit_1: coverpoint ins.current.imm[1] {
        bins one = {'1};
    }
    offset: coverpoint ins.current.imm[1:0] {
    }
    rs1_1_0: coverpoint ins.current.rs1_val[1:0] {
    }
    // main coverpoints
    cp_instr_adr_misaligned_branch:          cross priv_mode_u, branch, branches_taken, pc_bit_1, imm_bit_1;
    cp_instr_adr_misaligned_branch_nottaken: cross priv_mode_u, branch, branches_nottaken, pc_bit_1, imm_bit_1;
    `ifdef ZIBI_SUPPORTED
        cp_instr_adr_misaligned_zibi_branch:          cross priv_mode_u, zibi_branches_taken, pc_bit_1, imm_bit_1;
        cp_instr_adr_misaligned_zibi_branch_nottaken: cross priv_mode_u, zibi_branches_nottaken, pc_bit_1, imm_bit_1;
    `endif
    cp_instr_adr_misaligned_jal:             cross priv_mode_u, jal, pc_bit_1, imm_bit_1;
    cp_instr_adr_misaligned_jalr:            cross priv_mode_u, jalr, rs1_1_0, offset;
    cp_illegal_instruction:                  cross priv_mode_u, illegalops;
    cp_illegal_instruction_seed:             cross priv_mode_u, csrops, rs1_zero, seed;
    cp_breakpoint:                           cross priv_mode_u, ebreak;
    `ifdef ZCA_SUPPORTED
        cp_ebreak_straddle64:                cross priv_mode_u, ebreak, straddle64;
    `endif
    cp_load_address_misaligned:              cross priv_mode_u, loadops, adr_LSBs;
    cp_store_address_misaligned:             cross priv_mode_u, storeops, adr_LSBs;
    cp_ecall_u:                              cross priv_mode_u, ecall;
    cp_mstatus_ie:                           cross priv_mode_u, ecall, mstatus_MIE;

    // access fault coverpoints
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_FETCH
        illegal_address_fetch: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_FETCH};
        }
        cp_instr_access_fault:                   cross priv_mode_u, jalr, illegal_address_fetch;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
        illegal_address_load: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        illegal_address_priority_load: coverpoint {ins.current.eff_addr[`UDB_MXLEN-1:3], 3'b000} {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        cp_load_access_fault:                    cross priv_mode_u, loadops, illegal_address_load;
        cp_misaligned_priority_load:             cross priv_mode_u, loadops, adr_LSBs, illegal_address_priority_load;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address_store: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        illegal_address_priority_store: coverpoint {ins.current.eff_addr[`UDB_MXLEN-1:3], 3'b000} {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        cp_misaligned_priority_store:            cross priv_mode_u, storeops, adr_LSBs, illegal_address_priority_store;
        cp_store_access_fault:                   cross priv_mode_u, storeops, illegal_address_store;
    `endif


endgroup

`endif // U_SUPPORTED

`ifdef ZILX_SUPPORTED
covergroup Exceptions_Zilx_cg with function sample(ins_t ins);
    option.per_instance = 0;
    loadops: coverpoint ins.current.insn {
        `include "general/RISCV_coverage_zilx_loads.svh"
    }
    rd_kind: coverpoint ins.current.insn[11:7] {
        bins zero = {0};
        bins nonzero = {[1:31]};
    }
    adr_LSBs: coverpoint ins.current.eff_addr[2:0] {
        bins offsets[] = {[0:7]};
    }
    cp_load_address_misaligned: cross loadops, rd_kind, adr_LSBs;
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
        illegal_address: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        cp_load_access_fault: cross loadops, rd_kind, illegal_address;
    `endif
endgroup
`endif

`ifdef ZAAMO_SUPPORTED
covergroup Exceptions_Zaamo_cg with function sample(ins_t ins);
    option.per_instance = 0;

    // building blocks for the main coverpoints
    amo_instrs: coverpoint ins.current.insn {
        wildcard bins amoswap_w = {AMOSWAP_W};
        wildcard bins amoadd_w  = {AMOADD_W};
        wildcard bins amoand_w  = {AMOAND_W};
        wildcard bins amoor_w   = {AMOOR_W};
        wildcard bins amoxor_w  = {AMOXOR_W};
        wildcard bins amomax_w  = {AMOMAX_W};
        wildcard bins amomaxu_w = {AMOMAXU_W};
        wildcard bins amomin_w  = {AMOMIN_W};
        wildcard bins amominu_w = {AMOMINU_W};
        `ifdef ZACAS_SUPPORTED
          wildcard bins amocas_w  = {AMOCAS_W};
          wildcard bins amocas_d  = {AMOCAS_D};
        `endif
        `ifdef UDB_MXLEN_64
            wildcard bins amoswap_d = {AMOSWAP_D};
            wildcard bins amoadd_d  = {AMOADD_D};
            wildcard bins amoand_d  = {AMOAND_D};
            wildcard bins amoor_d   = {AMOOR_D};
            wildcard bins amoxor_d  = {AMOXOR_D};
            wildcard bins amomax_d  = {AMOMAX_D};
            wildcard bins amomaxu_d = {AMOMAXU_D};
            wildcard bins amomin_d  = {AMOMIN_D};
            wildcard bins amominu_d = {AMOMINU_D};
            `ifdef ZACAS_SUPPORTED
              wildcard bins amocas_q  = {AMOCAS_Q};
            `endif
        `endif
        `ifdef ZABHA_SUPPORTED
            wildcard bins amoswap_h = {AMOSWAP_H};
            wildcard bins amoadd_h  = {AMOADD_H};
            wildcard bins amoand_h  = {AMOAND_H};
            wildcard bins amoor_h   = {AMOOR_H};
            wildcard bins amoxor_h  = {AMOXOR_H};
            wildcard bins amomax_h  = {AMOMAX_H};
            wildcard bins amomaxu_h = {AMOMAXU_H};
            wildcard bins amomin_h  = {AMOMIN_H};
            wildcard bins amominu_h = {AMOMINU_H};
            wildcard bins amoswap_b = {AMOSWAP_B};
            wildcard bins amoadd_b  = {AMOADD_B};
            wildcard bins amoand_b  = {AMOAND_B};
            wildcard bins amoor_b   = {AMOOR_B};
            wildcard bins amoxor_b  = {AMOXOR_B};
            wildcard bins amomax_b  = {AMOMAX_B};
            wildcard bins amomaxu_b = {AMOMAXU_B};
            wildcard bins amomin_b  = {AMOMIN_B};
            wildcard bins amominu_b = {AMOMINU_B};
        `endif
    }
    // TODO: adjust number of lsbs based on MISALIGNED_MAX_ATOMICITY_GRANULE_SIZE
    adr_LSBs: coverpoint ins.current.rs1_val[4:0]  {
        // auto fills 00000 through 11111
    }
    // main coverpoints
    cp_amo_address_misaligned:  cross amo_instrs, adr_LSBs;

    // access fault coverpoints
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_AMO
        illegal_address: coverpoint ins.current.rs1_val {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_AMO};
        }
        cp_amo_access_fault:        cross amo_instrs, illegal_address;
    `endif

endgroup

`endif // ZAAMO_SUPPORTED

`ifdef ZALRSC_SUPPORTED
covergroup Exceptions_Zalrsc_cg with function sample(ins_t ins);
    option.per_instance = 0;

    // building blocks for the main coverpoints
    lr: coverpoint ins.current.insn {
        wildcard bins lr_w = {LR_W};
        `ifdef UDB_MXLEN_64
            wildcard bins lr_d = {LR_D};
        `endif
    }
    sc: coverpoint ins.current.insn {
        wildcard bins sc_w = {SC_W};
        `ifdef UDB_MXLEN_64
            wildcard bins sc_d = {SC_D};
        `endif
    }
    lr_w: coverpoint ins.current.insn {
    wildcard bins lr_w = {LR_W};
    }
    sc_w: coverpoint ins.current.insn {
        wildcard bins sc_w = {SC_W};
    }
    `ifdef UDB_MXLEN_64
        lr_d: coverpoint ins.current.insn {
            wildcard bins lr_d = {LR_D};
        }
        sc_d: coverpoint ins.current.insn {
                wildcard bins sc_d = {SC_D};
        }
        adr_LSBs_illegal_d: coverpoint ins.current.rs1_val[2:0]  {
        ignore_bins zero = {0};
        }
        adr_LSBs_legal_d: coverpoint ins.current.rs1_val[2:0]  {
            bins zero = {0};
        }
    `endif

    adr_LSBs_illegal_w: coverpoint ins.current.rs1_val[2:0]  {
        ignore_bins zero = {0};
        ignore_bins four = {3'b100};
    }
    adr_LSBs_legal_w: coverpoint ins.current.rs1_val[2:0]  {
        bins zero = {0};
        bins four = {3'b100};
    }
    rd_gt_one_prev: coverpoint ins.prev.rd_val {
        bins nonzero = {[2:$]};
    }
    rd_gt_one_cur: coverpoint ins.current.rd_val {
        bins nonzero = {[2:$]};
    }
    rd_zero_cur: coverpoint ins.current.rd_val {
        bins zero = {0};
    }
    adr_LSBs: coverpoint ins.current.rs1_val[2:0]  {
        // auto fills 000 through 111
    }

    // Ideally this coverpoint would check the rs1 of the paired lr.x and sc.x
    // to match the test plan. With our current toolflow
    // Testing that the rs1 value of the previous lr.x matches the rs1 of the sc.x
    // is not possible.
    // As a proxy we can check that the rd value changes as expected for rd when an
    // sc.x instruction is executed. Load rd with a value > 1.
    // Faulting instructions should not modify the rd value while
    // Successful instructions should write 0 to rd.
    // sc.w and sc.d have a different set of legal LSB offset
    // (4 byte aligned vs ) so they are handled differently in the coverpoints.

    // main coverpoints


    // access fault coverpoints
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LRSC
        illegal_address: coverpoint ins.current.rs1_val {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LRSC};
        }
        illegal_address_misaligned: coverpoint ins.current.rs1_val {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LRSC + 1};
        }
        non_illegal_address: coverpoint (64'({ins.current.eff_addr[`UDB_MXLEN-1:3], 3'b000}) != `RVMODEL_ACCESS_FAULT_ADDRESS_LRSC) {
            bins non_illegal = {1};
        }
        cp_load_address_misaligned:                cross lr, adr_LSBs, non_illegal_address;
        cp_load_access_fault:                      cross lr, illegal_address;
        cp_load_access_misaligned_priority:        cross lr, illegal_address_misaligned;
        cp_store_address_misaligned_legal_w:       cross sc_w, adr_LSBs_legal_w,rd_gt_one_prev, rd_zero_cur, non_illegal_address;
        cp_store_address_misaligned_illegal_w:     cross sc_w, adr_LSBs_illegal_w, rd_gt_one_prev, rd_gt_one_cur, non_illegal_address;
        `ifdef UDB_MXLEN_64
            cp_store_address_misaligned_legal_d:     cross sc_d, adr_LSBs_legal_d,rd_gt_one_prev, rd_zero_cur, non_illegal_address;
            cp_store_address_misaligned_illegal_d:   cross sc_d, adr_LSBs_illegal_d, rd_gt_one_prev, rd_gt_one_cur, non_illegal_address;
        `endif
        cp_store_access_fault:                cross sc, illegal_address, rd_gt_one_prev, rd_gt_one_cur;
        cp_store_access_misaligned_priority:  cross sc, illegal_address_misaligned, rd_gt_one_prev, rd_gt_one_cur;
    `else // if no access faults, exclude non_illegal_address condition
        cp_load_address_misaligned:                cross lr, adr_LSBs;
        cp_store_address_misaligned_legal_w:       cross sc_w, adr_LSBs_legal_w,rd_gt_one_prev, rd_zero_cur;
        cp_store_address_misaligned_illegal_w:     cross sc_w, adr_LSBs_illegal_w, rd_gt_one_prev, rd_gt_one_cur;
        `ifdef UDB_MXLEN_64
            cp_store_address_misaligned_legal_d:     cross sc_d, adr_LSBs_legal_d,rd_gt_one_prev, rd_zero_cur;
            cp_store_address_misaligned_illegal_d:   cross sc_d, adr_LSBs_illegal_d, rd_gt_one_prev, rd_gt_one_cur;
        `endif
    `endif
endgroup

`endif // ZALRSC_SUPPORTED

`ifdef ZCA_SUPPORTED
covergroup Exceptions_Zc_cg with function sample(ins_t ins);
    option.per_instance = 0;

    // building blocks for the main coverpoints
    loadops: coverpoint ins.current.insn {

        wildcard bins c_lw    = {C_LW};
        wildcard bins c_lwsp  = {C_LWSP};
        `ifdef ZCB_SUPPORTED
            wildcard bins c_lh    = {C_LH};
            wildcard bins c_lhu   = {C_LHU};
            wildcard bins c_lbu   = {C_LBU};
        `endif
        `ifdef ZCD_SUPPORTED
            wildcard bins c_fld   = {C_FLD};
            wildcard bins c_fldsp = {C_FLDSP};
        `endif
        `ifdef ZCF_SUPPORTED // UDB_MXLEN_32
            wildcard bins c_flw   = {C_FLW};
            wildcard bins c_flwsp = {C_FLWSP};
        `endif

        `ifdef UDB_MXLEN_64
            wildcard bins c_ld   = {C_LD};
            wildcard bins c_ldsp = {C_LDSP};
        `endif

    }

    storeops: coverpoint ins.current.insn {
        wildcard bins c_sw    = {C_SW};
        wildcard bins c_swsp  = {C_SWSP};
        `ifdef ZCB_SUPPORTED
            wildcard bins c_sb    = {C_SB};
            wildcard bins c_sh    = {C_SH};
        `endif
        `ifdef ZCD_SUPPORTED
            wildcard bins c_fsd   = {C_FSD};
            wildcard bins c_fsdsp = {C_FSDSP};
        `endif
        `ifdef ZCF_SUPPORTED // only supported in UDB_MXLEN_32
            wildcard bins c_fsw   = {C_FSW};
            wildcard bins c_fswsp = {C_FSWSP};
        `endif

        `ifdef UDB_MXLEN_64
            wildcard bins c_sd   = {C_SD};
            wildcard bins c_sdsp = {C_SDSP};
        `endif

    }

    adr_LSBs: coverpoint ins.current.eff_addr[2:0]  {
        // auto fills 000 through 111
    }

    // main coverpoints
    cp_breakpoint:                           coverpoint ins.current.insn[15:0] {bins c_ebreak = {16'h9002};}
    cp_load_address_misaligned:              cross loadops, adr_LSBs;
    cp_store_address_misaligned:             cross storeops, adr_LSBs;
    cp_illegal_instruction:                  coverpoint ins.current.insn[15:0] { bins illegal0 = {'0}; }

    // access fault coverpoints
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
        illegal_address_load: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        cp_load_access_fault:                    cross loadops, illegal_address_load;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address_store: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        cp_store_access_fault:                   cross storeops, illegal_address_store;
    `endif
endgroup

`endif // ZCA_SUPPORTED

`ifdef S_SUPPORTED
`ifdef EXCEPTIONS_ZICBO_ANY
covergroup Exceptions_ZicboS_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    `ifdef ZICBOM_SUPPORTED
        cbo_inval: coverpoint ins.current.insn {
            wildcard bins cbo_inval = {CBO_INVAL};
        }
        cbo_flushclean: coverpoint ins.current.insn {
            wildcard bins cbo_flush = {CBO_FLUSH};
            wildcard bins cbo_clean = {CBO_CLEAN};
        }
        `ifdef SM1P12P0_OR_LATER_SUPPORTED
            menvcfg_cbie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "cbie")[1:0] {
                ignore_bins reserved = {2'b10};
            }
            menvcfg_cbcfe: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "cbcfe")[0] {
            }
            // cbo.inval only executes with cbie enabled; 00 traps and 10 is reserved
            menvcfg_cbie_enabled: coverpoint ins.current.csr[CSR_MENVCFG][5:4] {
                bins flush = {2'b01};
                bins inval = {2'b11};
            }
        `endif
        `ifdef S1P12P0_OR_LATER_SUPPORTED
            senvcfg_cbie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SENVCFG, "cbie")[1:0] {
                ignore_bins reserved = {2'b10};
            }
            senvcfg_cbcfe: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SENVCFG, "cbcfe")[0] {
            }
            senvcfg_cbie_enabled: coverpoint ins.current.csr[CSR_SENVCFG][5:4] {
                bins flush = {2'b01};
                bins inval = {2'b11};
            }
        `endif
    `endif
    `ifdef ZICBOZ_SUPPORTED
        cbo_zero: coverpoint ins.current.insn {
            wildcard bins cbo_zero = {CBO_ZERO};
        }
        `ifdef SM1P12P0_OR_LATER_SUPPORTED
            menvcfg_cbze: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "cbze")[0] {
            }
        `endif
        `ifdef S1P12P0_OR_LATER_SUPPORTED
            senvcfg_cbze: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SENVCFG, "cbze")[0] {
            }
        `endif
    `endif

    adr_misaligned: coverpoint ins.current.rs1_val[0]  {
    }
    `ifdef SM1P12P0_OR_LATER_SUPPORTED
        menvcfg_all_enable: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG)[7:4] {
            bins ones = {4'b1111};
        }
    `endif
    `ifdef S1P12P0_OR_LATER_SUPPORTED
        senvcfg_all_enable: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SENVCFG)[7:4] {
            bins ones = {4'b1111};
        }
    `endif
    cbo_instrs: coverpoint ins.current.insn {
        `ifdef ZICBOM_SUPPORTED
            wildcard bins inval  = {CBO_INVAL};
            wildcard bins clean  = {CBO_CLEAN};
            wildcard bins flush  = {CBO_FLUSH};
        `endif
        `ifdef ZICBOZ_SUPPORTED
            wildcard bins zero   = {CBO_ZERO};
        `endif
        wildcard bins prefetch_i  = {PREFETCH_I};
        wildcard bins prefetch_w  = {PREFETCH_W};
        wildcard bins prefetch_r  = {PREFETCH_R};
    }

    // cbie/cbcfe/cbze crosses need both menvcfg (Sm1.12+) and senvcfg (S1.12+)
    `ifdef SM1P12P0_OR_LATER_SUPPORTED
        `ifdef S1P12P0_OR_LATER_SUPPORTED
            `ifdef ZICBOM_SUPPORTED
                cp_cbie:  cross cbo_inval,      menvcfg_cbie,  senvcfg_cbie,  priv_mode_s_u;
                cp_cbo_inval_data: cross cbo_inval, menvcfg_cbie_enabled, senvcfg_cbie_enabled, priv_mode_s_u;
                cp_cbcfe: cross cbo_flushclean, menvcfg_cbcfe, senvcfg_cbcfe, priv_mode_s_u;
            `endif
            `ifdef ZICBOZ_SUPPORTED
                cp_cbze:  cross cbo_zero,       menvcfg_cbze,  senvcfg_cbze,  priv_mode_s_u;
            `endif
            cp_cbo_address_misaligned:  cross cbo_instrs, adr_misaligned, priv_mode_s_u, menvcfg_all_enable, senvcfg_all_enable;
        `else
            cp_cbo_address_misaligned:  cross cbo_instrs, adr_misaligned, priv_mode_s_u;
        `endif
    `else
        cp_cbo_address_misaligned:  cross cbo_instrs, adr_misaligned, priv_mode_s_u;
    `endif

    // access fault coverpoints
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address: coverpoint {ins.current.rs1_val[XLEN-1:1], 1'b0} {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        `ifdef SM1P12P0_OR_LATER_SUPPORTED
            `ifdef S1P12P0_OR_LATER_SUPPORTED
                cp_cbo_access_fault: cross cbo_instrs, illegal_address, adr_misaligned, priv_mode_s_u, menvcfg_all_enable, senvcfg_all_enable;
            `else
                cp_cbo_access_fault: cross cbo_instrs, illegal_address, adr_misaligned, priv_mode_s_u;
            `endif
        `else
            cp_cbo_access_fault: cross cbo_instrs, illegal_address, adr_misaligned, priv_mode_s_u;
        `endif
    `endif

endgroup

`endif // EXCEPTIONS_ZICBO_ANY
`endif // S_SUPPORTED

`ifndef EXCLUDE_SM
`ifdef EXCEPTIONS_ZICBO_ANY
covergroup Exceptions_ZicboSm_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    `ifdef ZICBOM_SUPPORTED
        cbo_inval: coverpoint ins.current.insn {
            wildcard bins cbo_inval = {CBO_INVAL};
        }
        cbo_flushclean: coverpoint ins.current.insn {
            wildcard bins cbo_flush = {CBO_FLUSH};
            wildcard bins cbo_clean = {CBO_CLEAN};
        }

        // menvcfg does not exist before Sm1.12.0
        `ifdef SM1P12P0_OR_LATER_SUPPORTED
            `ifdef U_SUPPORTED
                menvcfg_cbie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "cbie")[1:0] {
                    ignore_bins reserved = {2'b10};
                }
                menvcfg_cbcfe: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "cbcfe")[0] {
                }
            `endif
        `endif
    `endif

    `ifdef ZICBOZ_SUPPORTED
        cbo_zero: coverpoint ins.current.insn {
            wildcard bins cbo_zero = {CBO_ZERO};
        }

        `ifdef SM1P12P0_OR_LATER_SUPPORTED
            `ifdef U_SUPPORTED
                menvcfg_cbze: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "cbze")[0] {
                }
            `endif
        `endif
    `endif

    adr_misaligned: coverpoint ins.current.rs1_val[0]  {
    }

    `ifdef SM1P12P0_OR_LATER_SUPPORTED
        `ifdef U_SUPPORTED
            menvcfg_all_enable: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG)[7:4] {
                bins ones = {4'b1111};
            }
        `endif
    `endif
    cbo_instrs: coverpoint ins.current.insn {
        `ifdef ZICBOM_SUPPORTED
            wildcard bins inval  = {CBO_INVAL};
            wildcard bins clean  = {CBO_CLEAN};
            wildcard bins flush  = {CBO_FLUSH};
        `endif
        `ifdef ZICBOZ_SUPPORTED
            wildcard bins zero   = {CBO_ZERO};
        `endif
        wildcard bins prefetch_i = {PREFETCH_I};
        wildcard bins prefetch_w = {PREFETCH_W};
        wildcard bins prefetch_r = {PREFETCH_R};
    }

    // main coverpoints
    `ifdef ZICBOM_SUPPORTED
        // cbo.inval data check in M-mode, where no xenvcfg.CBIE applies
        cp_cbo_inval_data: cross cbo_inval, priv_mode_m;
    `endif
    `ifdef SM1P12P0_OR_LATER_SUPPORTED
        `ifdef U_SUPPORTED
            `ifdef ZICBOM_SUPPORTED
                cp_cbie: cross cbo_inval, menvcfg_cbie, priv_mode_m;
                cp_cbcfe: cross cbo_flushclean, menvcfg_cbcfe, priv_mode_m;
            `endif
            `ifdef ZICBOZ_SUPPORTED
                cp_cbze: cross cbo_zero, menvcfg_cbze, priv_mode_m;
            `endif
            cp_cbo_address_misaligned: cross cbo_instrs, adr_misaligned, priv_mode_m, menvcfg_all_enable;
        `else
            cp_cbo_address_misaligned: cross cbo_instrs, adr_misaligned, priv_mode_m;
        `endif
    `else
        cp_cbo_address_misaligned:  cross cbo_instrs, adr_misaligned, priv_mode_m;
    `endif

    // access fault coverpoints
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address: coverpoint {ins.current.rs1_val[XLEN-1:1], 1'b0} {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }

        `ifdef SM1P12P0_OR_LATER_SUPPORTED
            `ifdef U_SUPPORTED
                cp_cbo_access_fault: cross cbo_instrs, illegal_address, adr_misaligned, priv_mode_m, menvcfg_all_enable;
            `else
                cp_cbo_access_fault: cross cbo_instrs, illegal_address, adr_misaligned, priv_mode_m;
            `endif
        `else
            cp_cbo_access_fault: cross cbo_instrs, illegal_address, adr_misaligned, priv_mode_m;
        `endif
    `endif
endgroup

`endif // EXCEPTIONS_ZICBO_ANY
`endif // EXCLUDE_SM

`ifdef U_SUPPORTED
`ifdef EXCEPTIONS_ZICBO_ANY
covergroup Exceptions_ZicboU_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // building blocks for the main coverpoints
    `ifdef ZICBOM_SUPPORTED
        cbo_inval: coverpoint ins.current.insn {
            wildcard bins cbo_inval = {CBO_INVAL};
        }
        cbo_flushclean: coverpoint ins.current.insn {
            wildcard bins cbo_flush = {CBO_FLUSH};
            wildcard bins cbo_clean = {CBO_CLEAN};
        }
        // menvcfg does not exist before Sm1.12.0
        `ifdef SM1P12P0_OR_LATER_SUPPORTED
            menvcfg_cbie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "cbie")[1:0] {
                ignore_bins reserved = {2'b10};
            }
            menvcfg_cbcfe: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "cbcfe")[0] {
            }
            // cbo.inval only executes with cbie enabled; 00 traps and 10 is reserved
            menvcfg_cbie_enabled: coverpoint ins.current.csr[CSR_MENVCFG][5:4] {
                bins flush = {2'b01};
                bins inval = {2'b11};
            }
        `endif
        `ifdef S1P12P0_OR_LATER_SUPPORTED
            senvcfg_cbie_enabled: coverpoint ins.current.csr[CSR_SENVCFG][5:4] {
                bins flush = {2'b01};
                bins inval = {2'b11};
            }
        `endif
    `endif
    `ifdef ZICBOZ_SUPPORTED
        cbo_zero: coverpoint ins.current.insn {
            wildcard bins cbo_zero = {CBO_ZERO};
        }
        `ifdef SM1P12P0_OR_LATER_SUPPORTED
            menvcfg_cbze: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "cbze")[0] {
            }
        `endif
    `endif

    adr_misaligned: coverpoint ins.current.rs1_val[0]  {
    }
    `ifdef SM1P12P0_OR_LATER_SUPPORTED
        menvcfg_all_enable: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG)[7:4] {
            bins ones = {4'b1111};
        }
    `endif
    cbo_instrs: coverpoint ins.current.insn {
        `ifdef ZICBOM_SUPPORTED
            wildcard bins inval = {CBO_INVAL};
            wildcard bins clean  = {CBO_CLEAN};
            wildcard bins flush  = {CBO_FLUSH};
        `endif
        `ifdef ZICBOZ_SUPPORTED
            wildcard bins zero   = {CBO_ZERO};
        `endif
        wildcard bins prefetch_i  = {PREFETCH_I};
        wildcard bins prefetch_w  = {PREFETCH_W};
        wildcard bins prefetch_r  = {PREFETCH_R};
    }

    // main coverpoints
    `ifdef SM1P12P0_OR_LATER_SUPPORTED
        `ifdef ZICBOM_SUPPORTED
            cp_cbie:  cross cbo_inval,      menvcfg_cbie,  priv_mode_u;
            `ifdef S1P12P0_OR_LATER_SUPPORTED
                cp_cbo_inval_data: cross cbo_inval, menvcfg_cbie_enabled, senvcfg_cbie_enabled, priv_mode_u;
            `else
                cp_cbo_inval_data: cross cbo_inval, menvcfg_cbie_enabled, priv_mode_u;
            `endif
            cp_cbcfe: cross cbo_flushclean, menvcfg_cbcfe, priv_mode_u;
        `endif
        `ifdef ZICBOZ_SUPPORTED
            cp_cbze:  cross cbo_zero,       menvcfg_cbze,  priv_mode_u;
        `endif
        cp_cbo_address_misaligned:  cross cbo_instrs, adr_misaligned, priv_mode_u, menvcfg_all_enable;
    `else
        cp_cbo_address_misaligned:  cross cbo_instrs, adr_misaligned, priv_mode_u;
    `endif

    // access fault coverpoints
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address: coverpoint {ins.current.rs1_val[XLEN-1:1], 1'b0} {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        `ifdef SM1P12P0_OR_LATER_SUPPORTED
            cp_cbo_access_fault: cross cbo_instrs, illegal_address, adr_misaligned, priv_mode_u, menvcfg_all_enable;
        `else
            cp_cbo_access_fault: cross cbo_instrs, illegal_address, adr_misaligned, priv_mode_u;
        `endif
    `endif

endgroup

`endif // EXCEPTIONS_ZICBO_ANY
`endif // U_SUPPORTED

`ifdef H_SUPPORTED
covergroup Exceptions_H_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // ============================================================================
    // Instructions
    // ============================================================================

    ecall: coverpoint ins.current.insn {
        bins ecall = {ECALL};
    }
    ebreak: coverpoint ins.current.insn {
        bins ebreak = {EBREAK};
    }
    illegalops: coverpoint ins.current.insn {
        bins zeros = {'0};
        bins ones  = {'1};
    }
    illegal_zeros: coverpoint ins.current.insn {
        bins zeros = {'0};
    }
    lw: coverpoint ins.current.insn {
        wildcard bins lw = {LW};
    }
    sw: coverpoint ins.current.insn {
        wildcard bins sw = {SW};
    }
    loadops: coverpoint ins.current.insn {
        wildcard bins lw  = {LW};
        wildcard bins lh  = {LH};
        wildcard bins lhu = {LHU};
        wildcard bins lb  = {LB};
        wildcard bins lbu = {LBU};
        `ifdef UDB_MXLEN_64
            wildcard bins ld  = {LD};
            wildcard bins lwu = {LWU};
        `endif
    }
    storeops: coverpoint ins.current.insn {
        wildcard bins sb = {SB};
        wildcard bins sh = {SH};
        wildcard bins sw = {SW};
        `ifdef UDB_MXLEN_64
            wildcard bins sd = {SD};
        `endif
    }
    csrr: coverpoint ins.current.insn {
        wildcard bins csrr = {CSRR};
    }
    hlvw_hlvxwu_hsvw_instr: coverpoint ins.current.insn {
        wildcard bins hlv_w   = {HLV_W};
        wildcard bins hlvx_wu = {HLVX_WU};
        wildcard bins hsv_w   = {HSV_W};
    }
    hlvw_hlvxwu_hsvw_hfencevvma_hfencegvma_instr: coverpoint ins.current.insn {
        wildcard bins hlv_w       = {HLV_W};
        wildcard bins hlvx_wu     = {HLVX_WU};
        wildcard bins hsv_w       = {HSV_W};
        wildcard bins hfence_vvma = {HFENCE_VVMA};
        wildcard bins hfence_gvma = {HFENCE_GVMA};
    }
    wfi: coverpoint ins.current.insn {
        bins wfi = {WFI};
    }
    sret: coverpoint ins.current.insn {
        bins sret = {SRET};
    }
    sfence_sinval_vma: coverpoint ins.current.insn {
        wildcard bins sfence_vma = {SFENCE_VMA};
        `ifdef SVINVAL_SUPPORTED
            wildcard bins sinval_vma = {SINVAL_VMA};
        `endif
    }
    sfence_vma: coverpoint ins.current.insn {
        wildcard bins sfence_vma = {SFENCE_VMA};
    }

    // CSR numbers
    vstval_htval: coverpoint ins.current.insn[31:20] {
        bins vstval = {CSR_VSTVAL};
        bins htval  = {CSR_HTVAL};
    }
    vstval: coverpoint ins.current.insn[31:20] {
        bins vstval = {CSR_VSTVAL};
    }
    stval: coverpoint ins.current.insn[31:20] {
        bins stval = {CSR_STVAL};
    }
    satp: coverpoint ins.current.insn[31:20] {
        bins satp = {CSR_SATP};
    }
    vsatp: coverpoint ins.current.insn[31:20] {
        bins vsatp = {CSR_VSATP};
    }
    hgatp: coverpoint ins.current.insn[31:20] {
        bins hgatp = {CSR_HGATP};
    }
    vsatp_hgatp: coverpoint ins.current.insn[31:20] {
        bins vsatp = {CSR_VSATP};
        bins hgatp = {CSR_HGATP};
    }
    satp_vsatp_hgatp: coverpoint ins.current.insn[31:20] {
        bins satp  = {CSR_SATP};
        bins vsatp = {CSR_VSATP};
        bins hgatp = {CSR_HGATP};
    }

    // Addresses
    adr_LSBs: coverpoint ins.current.eff_addr[2:0] {
        // auto fills 000 through 111
    }

    // ============================================================================
    // CSR fields
    // ============================================================================

    // medeleg as set up by BOOT_TO_SMODE: every exception but the ecalls from HS-mode and M-mode, as read back
    // (a bit that is not delegatable is read-only 0).  Bits 0, 18 and 19 may hold either value.
    medeleg_delegation: coverpoint (get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MEDELEG, "deleg")[31:0] & 32'h00F3_FFFE) {
        bins ones = {32'h00F0_B5FE & `UDB_MEDELEG_DELEGATABLE_MASK};
    }
    medeleg_ecall_u_enabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MEDELEG, "deleg")[8] {
        bins delegated = {1};
    }
    medeleg_ecall_u_vs_enabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MEDELEG, "deleg")[10:8] {
        wildcard bins delegated = {3'b1?1};
    }
    // Bits 16 and 20-23 are read-only 0; bit 0 is writable only when IALIGN = 32
    hedeleg_walk: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg") {
        bins zeros              = {32'h00000000};
        `ifndef ZCA_SUPPORTED
            bins instrmisaligned = {32'h00000001};
        `endif
        bins instraccessfault   = {32'h00000002};
        bins illegalinstr       = {32'h00000004};
        bins breakpoint         = {32'h00000008};
        bins loadmisaligned     = {32'h00000010};
        bins loadaccessfault    = {32'h00000020};
        bins storemisaligned    = {32'h00000040};
        bins storeaccessfault   = {32'h00000080};
        bins ecallu             = {32'h00000100};
        wildcard bins ones      = {32'b????_????_0000_1100_1011_0001_1111_111?};
    }
    hedeleg_writable: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg") {
        wildcard bins ones = {32'b????_????_0000_1100_1011_0001_1111_111?};
    }
    hedeleg_disabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg") {
        bins disabled = {32'h00000000};
    }
    hedeleg_ecall_u_enabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg")[8] {
        bins delegated = {1};
    }
    hedeleg_ecall_u_vs_disabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg")[10:8] {
        wildcard bins not_delegated = {3'b0?0};
    }
    hstatus_spvp: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "spvp")[0] {}
    hstatus_hu: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "hu")[0] {}
    hstatus_vtsr_enabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtsr") {
        bins one = {1};
    }
    hstatus_vtvm_enabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtvm") {
        bins one = {1};
    }
    vsstatus_sie: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS, "sie")[0] {}
    mstatus_tvm_disabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tvm") {
        bins tvm_disabled = {0};
    }
    mstatus_tw_disabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tw") {
        bins tw_disabled = {0};
    }
    // Written before entering VS-mode, so the trap record shows what the exception writes
    htval_htinst_nonzero: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HTVAL) != 0 &&
                                      get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HTINST) != 0) {
        bins nonzero = {1};
    }

    // ============================================================================
    // Crosses
    // ============================================================================

    // Each exception from VS and VU modes with each hedeleg value.  Misaligned branch and jal targets are left out:
    // they trap only without Zca, and the jalr cases below cover instruction-address-misaligned delegation.
    cp_hedeleg_illegal_instruction: cross priv_mode_vs_vu, illegalops, medeleg_delegation, hedeleg_walk;
    cp_hedeleg_breakpoint:          cross priv_mode_vs_vu, ebreak, medeleg_delegation, hedeleg_walk;
    cp_hedeleg_load_misaligned:     cross priv_mode_vs_vu, loadops, adr_LSBs, medeleg_delegation, hedeleg_walk;
    cp_hedeleg_store_misaligned:    cross priv_mode_vs_vu, storeops, adr_LSBs, medeleg_delegation, hedeleg_walk;
    cp_hedeleg_ecall:               cross priv_mode_vs_vu, ecall, medeleg_delegation, hedeleg_walk;

    // Traps from HS and U ignore hedeleg, even with all of its writable bits set
    cp_hedeleg_hs_u_illegal_instruction: cross priv_mode_s_u, illegalops, medeleg_delegation, hedeleg_writable;
    cp_hedeleg_hs_u_breakpoint:          cross priv_mode_s_u, ebreak, medeleg_delegation, hedeleg_writable;
    cp_hedeleg_hs_u_load_misaligned:     cross priv_mode_s_u, loadops, adr_LSBs, medeleg_delegation, hedeleg_writable;
    cp_hedeleg_hs_u_store_misaligned:    cross priv_mode_s_u, storeops, adr_LSBs, medeleg_delegation, hedeleg_writable;
    cp_hedeleg_hs_u_ecall:               cross priv_mode_s_u, ecall, medeleg_delegation, hedeleg_writable;

    // Ecalls taken in VS-mode and HS-mode; the trap record holds the status fields they write
    cp_ecall_to_vs: cross ecall, priv_mode_vu, medeleg_ecall_u_enabled, hedeleg_ecall_u_enabled, vsstatus_sie;
    cp_ecall_to_hs: cross ecall, priv_mode_vs_u_vu, medeleg_ecall_u_vs_enabled, hedeleg_ecall_u_vs_disabled, hstatus_spvp;

    // Traps delegated to VS-mode go through vstvec, which points to a different handler than stvec
    vstvec_trap: coverpoint ins.current.insn {
        bins ecall  = {ECALL}  iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg")[8]);
        bins ebreak = {EBREAK} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg")[3]);
    }
    vstvec_not_stvec: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSTVEC) != get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_STVEC)) {
        bins different = {1};
    }
    cp_vstvec: cross priv_mode_vs_vu, vstvec_trap, vstvec_not_stvec {
        // An ecall from VS-mode is never delegated to VS-mode: hedeleg[10] is read-only 0
        ignore_bins vs_ecall = binsof(priv_mode_vs_vu.VS_mode) && binsof(vstvec_trap.ecall);
    }

    // Virtual-instruction exceptions from VS-mode
    cp_virtual_instr_vs_execute_hypervisor: cross priv_mode_vs, hlvw_hlvxwu_hsvw_hfencevvma_hfencegvma_instr;
    cp_virtual_instr_vs_read_vstval_htval:  cross priv_mode_vs, csrr, vstval_htval;
    cp_virtual_instr_vs_mstatus_vsatp:      cross priv_mode_vs, csrr, vsatp, mstatus_tvm_disabled;
    cp_virtual_instr_vs_mstatus_hgatp:      cross priv_mode_vs, csrr, hgatp, mstatus_tvm_disabled;
    cp_virtual_instr_vs_sret:               cross priv_mode_vs, sret, hstatus_vtsr_enabled;
    cp_virtual_instr_vs_s_vma_instr:        cross priv_mode_vs, sfence_sinval_vma, hstatus_vtvm_enabled;
    cp_virtual_instr_vs_satp:               cross priv_mode_vs, csrr, satp, hstatus_vtvm_enabled;

    // Virtual-instruction exceptions from VU-mode
    cp_virtual_instr_vu_execute_h:          cross priv_mode_vu, hlvw_hlvxwu_hsvw_hfencevvma_hfencegvma_instr;
    cp_virtual_instr_vu_read_vstval_htval:  cross priv_mode_vu, csrr, vstval_htval;
    cp_virtual_instr_vu_read_stval:         cross priv_mode_vu, csrr, stval;
    cp_virtual_instr_vu_satp:               cross priv_mode_vu, csrr, satp, mstatus_tvm_disabled;
    cp_virtual_instr_vu_vsatp:              cross priv_mode_vu, csrr, vsatp, mstatus_tvm_disabled;
    cp_virtual_instr_vu_wfi:                cross priv_mode_vu, wfi, mstatus_tw_disabled;
    cp_virtual_instr_vu_sret:               cross priv_mode_vu, sret;
    cp_virtual_instr_vu_sfence_vma:         cross priv_mode_vu, sfence_vma;

    // hedelegh from VS-mode and VU-mode (RV32)
    `ifdef UDB_MXLEN_32
        `ifdef SM1P13P0_OR_LATER_SUPPORTED
            hedelegh: coverpoint ins.current.insn[31:20] {
                bins hedelegh = {CSR_HEDELEGH};
            }
            cp_virtual_instr_vs_rv32_hedelegh: cross priv_mode_vs, csrr, hedelegh;
            cp_virtual_instr_vu_rv32_hedelegh: cross priv_mode_vu, csrr, hedelegh;
        `endif
    `endif

    // hlv.w, hlvx.wu and hsv.w in each mode with hstatus.HU = 0 and 1
    cp_loadstore_priv: cross priv_mode_hs_vs_u_vu, hlvw_hlvxwu_hsvw_instr, hstatus_hu;

    // Exceptions from VS-mode taken in HS-mode write htval = 0 and htinst = 0 or a transformed instruction
    cp_xtinst_illegalinstr: cross priv_mode_vs, illegal_zeros, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
    cp_xtinst_breakpoint:   cross priv_mode_vs, ebreak, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
    cp_xtinst_virtinstr:    cross priv_mode_vs, csrr, vstval, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
    cp_xtinst_ecall:        cross priv_mode_vs, ecall, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
    // Traps from HS-mode and U-mode write htval and htinst too
    cp_xtinst_v0_illegalinstr: cross priv_mode_s_u, illegal_zeros, medeleg_delegation, htval_htinst_nonzero;

    // A trap from VS-mode or VU-mode into HS-mode leaves the VS CSRs alone.  vsstatus.SPP and SPIE are set before it.
    vsstatus_spp_spie_set: coverpoint {get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS, "spp")[0],
                                       get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSSTATUS, "spie")[0]} {
        bins set = {2'b11};
    }
    cp_hs_trap_isolation: cross priv_mode_vs_vu, illegal_zeros, medeleg_delegation, hedeleg_disabled, vsstatus_spp_spie_set;
    // Misaligned fetches trap only when IALIGN = 32
    `ifndef ZCA_SUPPORTED
        jal: coverpoint ins.current.insn {
            wildcard bins jal = {JAL};
        }
        pc_bit_1: coverpoint ins.current.pc_rdata[1] {
            bins zero = {0};
        }
        imm_bit_1: coverpoint ins.current.imm[1] {
            bins one = {1};
        }
        cp_xtinst_instr_misaligned: cross priv_mode_vs, jal, pc_bit_1, imm_bit_1, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
    `endif
    // Misaligned loads and stores trap only when the hart does not perform them
    `ifndef UDB_MISALIGNED_LDST
        addr_misaligned: coverpoint (ins.current.eff_addr[1:0] != 2'b00) {
            bins misaligned = {1};
        }
        cp_xtinst_load_misaligned:  cross priv_mode_vs, lw, addr_misaligned, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        cp_xtinst_store_misaligned: cross priv_mode_vs, sw, addr_misaligned, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
    `endif

    hlv_addr_alignment: coverpoint ins.current.rs1_val[1:0] {
        bins aligned    = {2'b00};
        bins misaligned = {2'b01};
    }
    hstatus_gva_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_HSTATUS, "gva") {
        bins set = {1};
    }
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_FETCH
        jalr: coverpoint ins.current.insn {
            wildcard bins jalr = {JALR};
        }
        jalr_target_bit1: coverpoint ins.current.eff_addr[1] {}
        illegal_address_fetch: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_FETCH};
        }
        cp_hedeleg_instr_misaligned_jalr: cross priv_mode_vs_vu, jalr, jalr_target_bit1, medeleg_delegation, hedeleg_walk;
        cp_hedeleg_instr_access_fault:    cross priv_mode_vs_vu, jalr, illegal_address_fetch, medeleg_delegation, hedeleg_walk;
        cp_hedeleg_hs_u_instr_misaligned_jalr: cross priv_mode_s_u, jalr, jalr_target_bit1, medeleg_delegation, hedeleg_writable;
        cp_hedeleg_hs_u_instr_access_fault:    cross priv_mode_s_u, jalr, illegal_address_fetch, medeleg_delegation, hedeleg_writable;
        cp_xtinst_instr_access: cross priv_mode_vs, jalr, illegal_address_fetch, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
        illegal_address_load: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        cp_hedeleg_load_access_fault:     cross priv_mode_vs_vu, loadops, illegal_address_load, medeleg_delegation, hedeleg_walk;
        cp_hedeleg_hs_u_load_access_fault:     cross priv_mode_s_u, loadops, illegal_address_load, medeleg_delegation, hedeleg_writable;
        cp_xtinst_load_access:  cross priv_mode_vs, lw, illegal_address_load, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        cp_xtinst_v0_load_access: cross priv_mode_s_u, lw, illegal_address_load, medeleg_delegation, htval_htinst_nonzero;
        hlv_w: coverpoint ins.current.insn {
            wildcard bins hlv_w = {HLV_W};
        }
        // hlv.w has no immediate
        hlv_address_legality: coverpoint (ins.current.rs1_val & ~`UDB_MXLEN'(3)) == (`UDB_MXLEN'(`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD) & ~`UDB_MXLEN'(3)) {}
        hlv_illegal_address: coverpoint ins.current.rs1_val {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        // Highest-priority exception of hlv.w on legal and access-fault addresses, aligned and misaligned
        cp_priority_hlv: cross priv_mode_hs_vs_u_vu, hlv_w, hlv_address_legality, hlv_addr_alignment, hstatus_hu;
        // An HLV fault taken into HS-mode sets hstatus.GVA
        cp_hstatus_gva_hlv: cross priv_mode_s_u, hlv_w, hlv_illegal_address, hstatus_gva_set;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address_store: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        cp_hedeleg_store_access_fault:    cross priv_mode_vs_vu, storeops, illegal_address_store, medeleg_delegation, hedeleg_walk;
        cp_hedeleg_hs_u_store_access_fault:    cross priv_mode_s_u, storeops, illegal_address_store, medeleg_delegation, hedeleg_writable;
        cp_xtinst_store_access: cross priv_mode_vs, sw, illegal_address_store, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        hsv_w: coverpoint ins.current.insn {
            wildcard bins hsv_w = {HSV_W};
        }
        // hsv.w has no immediate
        hsv_address_legality: coverpoint (ins.current.rs1_val & ~`UDB_MXLEN'(3)) == (`UDB_MXLEN'(`RVMODEL_ACCESS_FAULT_ADDRESS_STORE) & ~`UDB_MXLEN'(3)) {}
        hsv_illegal_address: coverpoint ins.current.rs1_val {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        // Highest-priority exception of hsv.w on legal and access-fault addresses, aligned and misaligned
        cp_priority_hsv: cross priv_mode_hs_vs_u_vu, hsv_w, hsv_address_legality, hlv_addr_alignment, hstatus_hu;
        // An HSV fault taken into HS-mode sets hstatus.GVA
        cp_hstatus_gva_hsv: cross priv_mode_s_u, hsv_w, hsv_illegal_address, hstatus_gva_set;
    `endif
    // Floating-point loads and stores and their compressed forms at the access-fault address, from VS-mode with
    // hedeleg = 0.  xtinst holds zero or the transformed instruction (H_trans_load, H_trans_store,
    // H_trans_compressed_list).
    `ifdef F_SUPPORTED
        xtinst_fp_loads: coverpoint ins.current.insn {
            wildcard bins flw = {FLW};
            `ifdef D_SUPPORTED
                wildcard bins fld = {FLD};
            `endif
            `ifdef ZFHMIN_SUPPORTED
                wildcard bins flh = {FLH};
            `endif
            `ifdef ZCF_SUPPORTED
                wildcard bins c_flw = {C_FLW};
            `endif
            `ifdef ZCD_SUPPORTED
                wildcard bins c_fld = {C_FLD};
            `endif
        }
        xtinst_fp_stores: coverpoint ins.current.insn {
            wildcard bins fsw = {FSW};
            `ifdef D_SUPPORTED
                wildcard bins fsd = {FSD};
            `endif
            `ifdef ZFHMIN_SUPPORTED
                wildcard bins fsh = {FSH};
            `endif
            `ifdef ZCF_SUPPORTED
                wildcard bins c_fsw = {C_FSW};
            `endif
            `ifdef ZCD_SUPPORTED
                wildcard bins c_fsd = {C_FSD};
            `endif
        }
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
            cp_xtinst_fp_load_access:  cross priv_mode_vs, xtinst_fp_loads, illegal_address_load, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        `endif
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
            cp_xtinst_fp_store_access: cross priv_mode_vs, xtinst_fp_stores, illegal_address_store, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        `endif
    `endif
    `ifdef ZICFILP_SUPPORTED
        // The previous instruction was a jalr through a register other than x1, x5 and x7, and the current one is
        // not an lpad: with xLPE = 1, a software-check exception (landing pad fault)
        missing_lpad: coverpoint ((ins.prev.insn ==? JALR) && !(ins.prev.insn[19:15] inside {5'd1, 5'd5, 5'd7}) &&
                                  !(ins.current.insn ==? LPAD)) {
            bins missing_lpad = {1};
        }
        // xLPE of the current mode: menvcfg.LPE in HS-mode, henvcfg.LPE in VS-mode, senvcfg.LPE in U-mode and VU-mode
        lpe_enabled: coverpoint ((ins.prev.mode == 2'b00) ? get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SENVCFG, "lpe") :
                                 ins.prev.mode_virt       ? get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HENVCFG, "lpe") :
                                                            get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MENVCFG, "lpe")) {
            bins enabled = {1};
        }
        hedeleg_softwarecheck: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg")[18] {
            // auto fills 0 and 1
        }
        // A missing landing pad in HS, VS, U and VU modes with medeleg[18] = 1 and hedeleg[18] = 0 and 1
        medeleg_softwarecheck_delegated: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MEDELEG, "deleg")[18] {
            bins delegated = {1};
        }
        cp_hedeleg_software_check: cross priv_mode_hs_vs_u_vu, missing_lpad, lpe_enabled, medeleg_softwarecheck_delegated, hedeleg_softwarecheck;
    `endif

    // Exceptions from VS-mode on explicit memory accesses by AMOs, LR/SC, compressed loads and stores and CBOs write
    // htval = 0 and htinst = 0 or the transformed instruction (bit 1 = 0 when compressed)
    `ifdef ZAAMO_SUPPORTED
        amoswap_w: coverpoint ins.current.insn {
            wildcard bins amoswap_w = {AMOSWAP_W};
        }
        // scratch + 14: the word crosses a 16-byte boundary
        amo_granule_crossing: coverpoint ins.current.rs1_val[3:0] {
            bins crossing = {4'd14};
        }
        cp_xtinst_amo_misaligned: cross priv_mode_vs, amoswap_w, amo_granule_crossing, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_AMO
            illegal_address_amo: coverpoint ins.current.rs1_val {
                bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_AMO};
            }
            // The transformation keeps aq and rl
            amoswap: coverpoint ins.current.insn {
                wildcard bins amoswap_w      = {AMOSWAP_W} iff (ins.current.insn[26:25] == 2'b00);
                wildcard bins amoswap_w_aq   = {AMOSWAP_W} iff (ins.current.insn[26:25] == 2'b10);
                wildcard bins amoswap_w_rl   = {AMOSWAP_W} iff (ins.current.insn[26:25] == 2'b01);
                wildcard bins amoswap_w_aqrl = {AMOSWAP_W} iff (ins.current.insn[26:25] == 2'b11);
                `ifdef UDB_MXLEN_64
                    wildcard bins amoswap_d  = {AMOSWAP_D};
                `endif
            }
            cp_xtinst_amo_access: cross priv_mode_vs, amoswap, illegal_address_amo, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
            `ifdef ZABHA_SUPPORTED
                amoadd_b: coverpoint ins.current.insn {
                    wildcard bins amoadd_b = {AMOADD_B};
                }
                cp_xtinst_zabha_access: cross priv_mode_vs, amoadd_b, illegal_address_amo, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
            `endif
            `ifdef ZACAS_SUPPORTED
                // amocas.d on RV32 takes register pairs; the test leaves it out there
                amocas: coverpoint ins.current.insn {
                    wildcard bins amocas_w = {AMOCAS_W};
                    `ifdef UDB_MXLEN_64
                        wildcard bins amocas_d = {AMOCAS_D};
                    `endif
                }
                cp_xtinst_zacas_access: cross priv_mode_vs, amocas, illegal_address_amo, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
            `endif
        `endif
    `endif
    `ifdef ZALRSC_SUPPORTED
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LRSC
            lr_sc: coverpoint ins.current.insn {
                wildcard bins lr_w      = {LR_W} iff (ins.current.insn[26:25] == 2'b00);
                wildcard bins sc_w      = {SC_W} iff (ins.current.insn[26:25] == 2'b00);
                wildcard bins lr_w_aqrl = {LR_W} iff (ins.current.insn[26:25] == 2'b11);
                wildcard bins sc_w_aqrl = {SC_W} iff (ins.current.insn[26:25] == 2'b11);
                `ifdef UDB_MXLEN_64
                    wildcard bins lr_d  = {LR_D};
                    wildcard bins sc_d  = {SC_D};
                `endif
            }
            illegal_address_lrsc: coverpoint ins.current.rs1_val {
                bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LRSC};
            }
            cp_xtinst_lrsc_access: cross priv_mode_vs, lr_sc, illegal_address_lrsc, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        `endif
    `endif
    `ifdef ZCA_SUPPORTED
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
            c_loads: coverpoint ins.current.insn {
                wildcard bins c_lw  = {C_LW};
                `ifdef UDB_MXLEN_64
                    wildcard bins c_ld  = {C_LD};
                `endif
                `ifdef ZCB_SUPPORTED
                    wildcard bins c_lbu = {C_LBU};
                    wildcard bins c_lhu = {C_LHU};
                    wildcard bins c_lh  = {C_LH};
                `endif
            }
            cp_xtinst_c_load_access: cross priv_mode_vs, c_loads, illegal_address_load, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        `endif
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
            c_stores: coverpoint ins.current.insn {
                wildcard bins c_sw = {C_SW};
                `ifdef UDB_MXLEN_64
                    wildcard bins c_sd = {C_SD};
                `endif
                `ifdef ZCB_SUPPORTED
                    wildcard bins c_sb = {C_SB};
                    wildcard bins c_sh = {C_SH};
                `endif
            }
            cp_xtinst_c_store_access: cross priv_mode_vs, c_stores, illegal_address_store, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        `endif
    `endif
    // CBOs take the store access-fault address; rs1 is their address
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        `ifdef ZICBOM_SUPPORTED
            cbom_instrs: coverpoint ins.current.insn {
                wildcard bins cbo_clean = {CBO_CLEAN};
                wildcard bins cbo_flush = {CBO_FLUSH};
                wildcard bins cbo_inval = {CBO_INVAL};
            }
            illegal_address_cbom: coverpoint ins.current.rs1_val {
                bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
            }
            cp_xtinst_cbom_access: cross priv_mode_vs, cbom_instrs, illegal_address_cbom, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        `endif
        `ifdef ZICBOZ_SUPPORTED
            cbo_zero: coverpoint ins.current.insn {
                wildcard bins cbo_zero = {CBO_ZERO};
            }
            illegal_address_cboz: coverpoint ins.current.rs1_val {
                bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
            }
            cp_xtinst_cboz_access: cross priv_mode_vs, cbo_zero, illegal_address_cboz, medeleg_delegation, hedeleg_disabled, htval_htinst_nonzero;
        `endif
    `endif
endgroup
`endif // H_SUPPORTED

`ifdef H_SUPPORTED
`ifndef EXCLUDE_SM
covergroup Exceptions_HSm_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    // ============================================================================
    // Instructions
    // ============================================================================

    ecall: coverpoint ins.current.insn {
        bins ecall = {ECALL};
    }
    ebreak: coverpoint ins.current.insn {
        bins ebreak = {EBREAK};
    }
    illegalops: coverpoint ins.current.insn {
        bins zeros = {'0};
        bins ones  = {'1};
    }
    illegal_zeros: coverpoint ins.current.insn {
        bins zeros = {'0};
    }
    lw: coverpoint ins.current.insn {
        wildcard bins lw = {LW};
    }
    sw: coverpoint ins.current.insn {
        wildcard bins sw = {SW};
    }
    loadops: coverpoint ins.current.insn {
        wildcard bins lw  = {LW};
        wildcard bins lh  = {LH};
        wildcard bins lhu = {LHU};
        wildcard bins lb  = {LB};
        wildcard bins lbu = {LBU};
        `ifdef UDB_MXLEN_64
            wildcard bins ld  = {LD};
            wildcard bins lwu = {LWU};
        `endif
    }
    storeops: coverpoint ins.current.insn {
        wildcard bins sb = {SB};
        wildcard bins sh = {SH};
        wildcard bins sw = {SW};
        `ifdef UDB_MXLEN_64
            wildcard bins sd = {SD};
        `endif
    }
    csrr: coverpoint ins.current.insn {
        wildcard bins csrr = {CSRR};
    }
    sret: coverpoint ins.current.insn {
        bins sret = {SRET};
    }
    vstval: coverpoint ins.current.insn[31:20] {
        bins vstval = {CSR_VSTVAL};
    }
    hlv_instructions: coverpoint ins.current.insn {
        wildcard bins hlv_b   = {HLV_B};
        wildcard bins hlv_bu  = {HLV_BU};
        wildcard bins hlv_h   = {HLV_H};
        wildcard bins hlv_hu  = {HLV_HU};
        wildcard bins hlv_w   = {HLV_W};
        wildcard bins hlvx_hu = {HLVX_HU};
        wildcard bins hlvx_wu = {HLVX_WU};
        `ifdef UDB_MXLEN_64
            wildcard bins hlv_wu = {HLV_WU};
            wildcard bins hlv_d  = {HLV_D};
        `endif
    }
    hsv_instructions: coverpoint ins.current.insn {
        wildcard bins hsv_b = {HSV_B};
        wildcard bins hsv_h = {HSV_H};
        wildcard bins hsv_w = {HSV_W};
        `ifdef UDB_MXLEN_64
            wildcard bins hsv_d = {HSV_D};
        `endif
    }
    hlvw_hlvxwu_hsvw_instr: coverpoint ins.current.insn {
        wildcard bins hlv_w   = {HLV_W};
        wildcard bins hlvx_wu = {HLVX_WU};
        wildcard bins hsv_w   = {HSV_W};
    }

    // Addresses
    adr_LSBs: coverpoint ins.current.eff_addr[2:0] {
        // auto fills 000 through 111
    }
    // HLV and HSV have no immediate
    hlv_adr_LSBs: coverpoint ins.current.rs1_val[2:0] {
        // auto fills 000 through 111
    }

    // ============================================================================
    // CSR fields
    // ============================================================================

    medeleg_delegation: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MEDELEG, "deleg") {
        bins zeros = {32'h00000000};
    }
    // With medeleg = 0, hedeleg has no effect: none and all of its writable bits (bit 0 only when IALIGN = 32)
    hedeleg_none_all: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg") {
        bins zeros         = {32'h00000000};
        wildcard bins ones = {32'b????_????_0000_1100_1011_0001_1111_111?};
    }
    hedeleg_disabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg") {
        bins disabled = {32'h00000000};
    }
    hstatus_hu: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "hu")[0] {}
    hstatus_vtsr: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "vtsr")[0] {}
    mstatus_tsr_enabled: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "tsr") {
        bins tsr_enabled = {1};
    }
    // Written before entering VS-mode, so the trap record shows what the exception writes
    mtval2_mtinst_nonzero: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MTVAL2) != 0 &&
                                       get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MTINST) != 0) {
        bins nonzero = {1};
    }

    // ============================================================================
    // Crosses
    // ============================================================================

    // With medeleg = 0, each exception from VS and VU modes traps to M-mode whatever hedeleg holds
    cp_hedeleg_illegal_instruction: cross priv_mode_vs_vu, illegalops, medeleg_delegation, hedeleg_none_all;
    cp_hedeleg_breakpoint:          cross priv_mode_vs_vu, ebreak, medeleg_delegation, hedeleg_none_all;
    cp_hedeleg_load_misaligned:     cross priv_mode_vs_vu, loadops, adr_LSBs, medeleg_delegation, hedeleg_none_all;
    cp_hedeleg_store_misaligned:    cross priv_mode_vs_vu, storeops, adr_LSBs, medeleg_delegation, hedeleg_none_all;
    cp_hedeleg_ecall:               cross priv_mode_vs_vu, ecall, medeleg_delegation, hedeleg_none_all;

    // ecall and ebreak from M, VS and VU trap to M-mode; the record holds MPP/MPIE/MIE and MPV/GVA
    cp_ecall_to_m:  cross priv_mode_m_vs_vu, ecall, medeleg_delegation;
    cp_ebreak_to_m: cross priv_mode_m_vs_vu, ebreak, medeleg_delegation;

    // mstatus.TSR affects only HS-mode: sret in VS-mode executes when hstatus.VTSR = 0 and raises virtual instruction
    // when VTSR = 1
    cp_tsr_vs_sret: cross priv_mode_vs, sret, mstatus_tsr_enabled, hstatus_vtsr;
    // sret is HS-qualified assuming TSR = 0, so in VU-mode it raises virtual instruction even with mstatus.TSR = 1
    cp_tsr_vu_sret: cross priv_mode_vu, sret, mstatus_tsr_enabled;
    // Every hlv, hlvx and hsv in M-mode at each offset of a doubleword
    cp_hlv_address_misaligned: cross priv_mode_m, hlv_instructions, hlv_adr_LSBs;
    cp_hsv_address_misaligned: cross priv_mode_m, hsv_instructions, hlv_adr_LSBs;

    // hlv.w, hlvx.wu and hsv.w in M-mode with hstatus.HU = 0 and 1
    cp_loadstore_priv: cross priv_mode_m, hlvw_hlvxwu_hsvw_instr, hstatus_hu;

    // Exceptions from VS-mode taken in M-mode write mtval2 = 0 and mtinst = 0 or a transformed instruction
    cp_xtinst_illegalinstr: cross priv_mode_vs, illegal_zeros, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
    cp_xtinst_breakpoint:   cross priv_mode_vs, ebreak, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
    cp_xtinst_virtinstr:    cross priv_mode_vs, csrr, vstval, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
    cp_xtinst_ecall:        cross priv_mode_vs, ecall, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
    // Traps from M-mode, HS-mode and U-mode write mtval2 and mtinst too
    cp_xtinst_v0_illegalinstr: cross priv_mode_m_s_u, illegal_zeros, medeleg_delegation, mtval2_mtinst_nonzero;

    // A trap from VS-mode or VU-mode into VS-mode leaves hstatus, the HS-level sstatus and the other HS CSRs alone.
    // medeleg and hedeleg delegate only illegal instruction, and hstatus.SPV, SPVP and GVA are set before the trap.
    medeleg_illegal_only: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MEDELEG, "deleg") {
        bins illegal = {32'h00000004};
    }
    hedeleg_illegal_only: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg") {
        bins illegal = {32'h00000004};
    }
    hstatus_spv_spvp_gva_set: coverpoint {get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "spv")[0],
                                          get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "spvp")[0],
                                          get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "gva")[0]} {
        bins set = {3'b111};
    }
    cp_vs_trap_isolation: cross priv_mode_vs_vu, illegal_zeros, medeleg_illegal_only, hedeleg_illegal_only, hstatus_spv_spvp_gva_set;
    // Misaligned fetches trap only when IALIGN = 32
    `ifndef ZCA_SUPPORTED
        jal: coverpoint ins.current.insn {
            wildcard bins jal = {JAL};
        }
        pc_bit_1: coverpoint ins.current.pc_rdata[1] {
            bins zero = {0};
        }
        imm_bit_1: coverpoint ins.current.imm[1] {
            bins one = {1};
        }
        cp_xtinst_instr_misaligned: cross priv_mode_vs, jal, pc_bit_1, imm_bit_1, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
    `endif
    // Misaligned loads and stores trap only when the hart does not perform them
    `ifndef UDB_MISALIGNED_LDST
        addr_misaligned: coverpoint (ins.current.eff_addr[1:0] != 2'b00) {
            bins misaligned = {1};
        }
        cp_xtinst_load_misaligned:  cross priv_mode_vs, lw, addr_misaligned, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        cp_xtinst_store_misaligned: cross priv_mode_vs, sw, addr_misaligned, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
    `endif

    hlv_addr_alignment: coverpoint ins.current.rs1_val[1:0] {
        bins aligned    = {2'b00};
        bins misaligned = {2'b01};
    }
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_FETCH
        jalr: coverpoint ins.current.insn {
            wildcard bins jalr = {JALR};
        }
        jalr_target_bit1: coverpoint ins.current.eff_addr[1] {}
        illegal_address_fetch: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_FETCH};
        }
        cp_hedeleg_instr_misaligned_jalr: cross priv_mode_vs_vu, jalr, jalr_target_bit1, medeleg_delegation, hedeleg_none_all;
        cp_hedeleg_instr_access_fault:    cross priv_mode_vs_vu, jalr, illegal_address_fetch, medeleg_delegation, hedeleg_none_all;
        cp_xtinst_instr_access: cross priv_mode_vs, jalr, illegal_address_fetch, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
        illegal_address_load: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        hlv_illegal_address: coverpoint ins.current.rs1_val {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD};
        }
        cp_hedeleg_load_access_fault:     cross priv_mode_vs_vu, loadops, illegal_address_load, medeleg_delegation, hedeleg_none_all;
        cp_hlv_access_fault: cross priv_mode_m, hlv_instructions, hlv_illegal_address;
        cp_xtinst_load_access:  cross priv_mode_vs, lw, illegal_address_load, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        cp_xtinst_v0_load_access: cross priv_mode_m_s_u, lw, illegal_address_load, medeleg_delegation, mtval2_mtinst_nonzero;
        hlv_w: coverpoint ins.current.insn {
            wildcard bins hlv_w = {HLV_W};
        }
        // hlv.w has no immediate
        hlv_address_legality: coverpoint (ins.current.rs1_val & ~`UDB_MXLEN'(3)) == (`UDB_MXLEN'(`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD) & ~`UDB_MXLEN'(3)) {}
        // Highest-priority exception of hlv.w on legal and access-fault addresses, aligned and misaligned
        cp_priority_hlv: cross priv_mode_m, hlv_w, hlv_address_legality, hlv_addr_alignment, hstatus_hu;
    `endif
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        illegal_address_store: coverpoint ins.current.eff_addr {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        hsv_illegal_address: coverpoint ins.current.rs1_val {
            bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
        }
        cp_hedeleg_store_access_fault:    cross priv_mode_vs_vu, storeops, illegal_address_store, medeleg_delegation, hedeleg_none_all;
        cp_hsv_access_fault: cross priv_mode_m, hsv_instructions, hsv_illegal_address;
        cp_xtinst_store_access: cross priv_mode_vs, sw, illegal_address_store, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        hsv_w: coverpoint ins.current.insn {
            wildcard bins hsv_w = {HSV_W};
        }
        // hsv.w has no immediate
        hsv_address_legality: coverpoint (ins.current.rs1_val & ~`UDB_MXLEN'(3)) == (`UDB_MXLEN'(`RVMODEL_ACCESS_FAULT_ADDRESS_STORE) & ~`UDB_MXLEN'(3)) {}
        // Highest-priority exception of hsv.w on legal and access-fault addresses, aligned and misaligned
        cp_priority_hsv: cross priv_mode_m, hsv_w, hsv_address_legality, hlv_addr_alignment, hstatus_hu;
    `endif
    // Floating-point loads and stores and their compressed forms at the access-fault address, from VS-mode with
    // hedeleg = 0.  xtinst holds zero or the transformed instruction (H_trans_load, H_trans_store,
    // H_trans_compressed_list).
    `ifdef F_SUPPORTED
        xtinst_fp_loads: coverpoint ins.current.insn {
            wildcard bins flw = {FLW};
            `ifdef D_SUPPORTED
                wildcard bins fld = {FLD};
            `endif
            `ifdef ZFHMIN_SUPPORTED
                wildcard bins flh = {FLH};
            `endif
            `ifdef ZCF_SUPPORTED
                wildcard bins c_flw = {C_FLW};
            `endif
            `ifdef ZCD_SUPPORTED
                wildcard bins c_fld = {C_FLD};
            `endif
        }
        xtinst_fp_stores: coverpoint ins.current.insn {
            wildcard bins fsw = {FSW};
            `ifdef D_SUPPORTED
                wildcard bins fsd = {FSD};
            `endif
            `ifdef ZFHMIN_SUPPORTED
                wildcard bins fsh = {FSH};
            `endif
            `ifdef ZCF_SUPPORTED
                wildcard bins c_fsw = {C_FSW};
            `endif
            `ifdef ZCD_SUPPORTED
                wildcard bins c_fsd = {C_FSD};
            `endif
        }
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
            cp_xtinst_fp_load_access:  cross priv_mode_vs, xtinst_fp_loads, illegal_address_load, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        `endif
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
            cp_xtinst_fp_store_access: cross priv_mode_vs, xtinst_fp_stores, illegal_address_store, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        `endif
    `endif
    `ifdef ZICFILP_SUPPORTED
        // The previous instruction was a jalr through a register other than x1, x5 and x7, and the current one is
        // not an lpad: with xLPE = 1, a software-check exception (landing pad fault)
        missing_lpad: coverpoint ((ins.prev.insn ==? JALR) && !(ins.prev.insn[19:15] inside {5'd1, 5'd5, 5'd7}) &&
                                  !(ins.current.insn ==? LPAD)) {
            bins missing_lpad = {1};
        }
        // xLPE of the current mode: menvcfg.LPE in HS-mode, henvcfg.LPE in VS-mode, senvcfg.LPE in U-mode and VU-mode
        lpe_enabled: coverpoint ((ins.prev.mode == 2'b00) ? get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SENVCFG, "lpe") :
                                 ins.prev.mode_virt       ? get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HENVCFG, "lpe") :
                                                            get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MENVCFG, "lpe")) {
            bins enabled = {1};
        }
        hedeleg_softwarecheck: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HEDELEG, "deleg")[18] {
            // auto fills 0 and 1
        }
        // A missing landing pad in HS, VS, U and VU modes with medeleg = 0 and hedeleg[18] = 0 and 1 traps to M-mode
        cp_software_check_to_m: cross priv_mode_hs_vs_u_vu, missing_lpad, lpe_enabled, medeleg_delegation, hedeleg_softwarecheck;
    `endif

    // Exceptions from VS-mode on explicit memory accesses by AMOs, LR/SC, compressed loads and stores and CBOs write
    // mtval2 = 0 and mtinst = 0 or the transformed instruction (bit 1 = 0 when compressed)
    `ifdef ZAAMO_SUPPORTED
        amoswap_w: coverpoint ins.current.insn {
            wildcard bins amoswap_w = {AMOSWAP_W};
        }
        // scratch + 14: the word crosses a 16-byte boundary
        amo_granule_crossing: coverpoint ins.current.rs1_val[3:0] {
            bins crossing = {4'd14};
        }
        cp_xtinst_amo_misaligned: cross priv_mode_vs, amoswap_w, amo_granule_crossing, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_AMO
            illegal_address_amo: coverpoint ins.current.rs1_val {
                bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_AMO};
            }
            // The transformation keeps aq and rl
            amoswap: coverpoint ins.current.insn {
                wildcard bins amoswap_w      = {AMOSWAP_W} iff (ins.current.insn[26:25] == 2'b00);
                wildcard bins amoswap_w_aq   = {AMOSWAP_W} iff (ins.current.insn[26:25] == 2'b10);
                wildcard bins amoswap_w_rl   = {AMOSWAP_W} iff (ins.current.insn[26:25] == 2'b01);
                wildcard bins amoswap_w_aqrl = {AMOSWAP_W} iff (ins.current.insn[26:25] == 2'b11);
                `ifdef UDB_MXLEN_64
                    wildcard bins amoswap_d  = {AMOSWAP_D};
                `endif
            }
            cp_xtinst_amo_access: cross priv_mode_vs, amoswap, illegal_address_amo, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
            `ifdef ZABHA_SUPPORTED
                amoadd_b: coverpoint ins.current.insn {
                    wildcard bins amoadd_b = {AMOADD_B};
                }
                cp_xtinst_zabha_access: cross priv_mode_vs, amoadd_b, illegal_address_amo, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
            `endif
            `ifdef ZACAS_SUPPORTED
                // amocas.d on RV32 takes register pairs; the test leaves it out there
                amocas: coverpoint ins.current.insn {
                    wildcard bins amocas_w = {AMOCAS_W};
                    `ifdef UDB_MXLEN_64
                        wildcard bins amocas_d = {AMOCAS_D};
                    `endif
                }
                cp_xtinst_zacas_access: cross priv_mode_vs, amocas, illegal_address_amo, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
            `endif
        `endif
    `endif
    `ifdef ZALRSC_SUPPORTED
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LRSC
            lr_sc: coverpoint ins.current.insn {
                wildcard bins lr_w      = {LR_W} iff (ins.current.insn[26:25] == 2'b00);
                wildcard bins sc_w      = {SC_W} iff (ins.current.insn[26:25] == 2'b00);
                wildcard bins lr_w_aqrl = {LR_W} iff (ins.current.insn[26:25] == 2'b11);
                wildcard bins sc_w_aqrl = {SC_W} iff (ins.current.insn[26:25] == 2'b11);
                `ifdef UDB_MXLEN_64
                    wildcard bins lr_d  = {LR_D};
                    wildcard bins sc_d  = {SC_D};
                `endif
            }
            illegal_address_lrsc: coverpoint ins.current.rs1_val {
                bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_LRSC};
            }
            cp_xtinst_lrsc_access: cross priv_mode_vs, lr_sc, illegal_address_lrsc, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        `endif
    `endif
    `ifdef ZCA_SUPPORTED
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD
            c_loads: coverpoint ins.current.insn {
                wildcard bins c_lw  = {C_LW};
                `ifdef UDB_MXLEN_64
                    wildcard bins c_ld  = {C_LD};
                `endif
                `ifdef ZCB_SUPPORTED
                    wildcard bins c_lbu = {C_LBU};
                    wildcard bins c_lhu = {C_LHU};
                    wildcard bins c_lh  = {C_LH};
                `endif
            }
            cp_xtinst_c_load_access: cross priv_mode_vs, c_loads, illegal_address_load, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        `endif
        `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
            c_stores: coverpoint ins.current.insn {
                wildcard bins c_sw = {C_SW};
                `ifdef UDB_MXLEN_64
                    wildcard bins c_sd = {C_SD};
                `endif
                `ifdef ZCB_SUPPORTED
                    wildcard bins c_sb = {C_SB};
                    wildcard bins c_sh = {C_SH};
                `endif
            }
            cp_xtinst_c_store_access: cross priv_mode_vs, c_stores, illegal_address_store, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        `endif
    `endif
    // CBOs take the store access-fault address; rs1 is their address
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_STORE
        `ifdef ZICBOM_SUPPORTED
            cbom_instrs: coverpoint ins.current.insn {
                wildcard bins cbo_clean = {CBO_CLEAN};
                wildcard bins cbo_flush = {CBO_FLUSH};
                wildcard bins cbo_inval = {CBO_INVAL};
            }
            illegal_address_cbom: coverpoint ins.current.rs1_val {
                bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
            }
            cp_xtinst_cbom_access: cross priv_mode_vs, cbom_instrs, illegal_address_cbom, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        `endif
        `ifdef ZICBOZ_SUPPORTED
            cbo_zero: coverpoint ins.current.insn {
                wildcard bins cbo_zero = {CBO_ZERO};
            }
            illegal_address_cboz: coverpoint ins.current.rs1_val {
                bins illegal = {`RVMODEL_ACCESS_FAULT_ADDRESS_STORE};
            }
            cp_xtinst_cboz_access: cross priv_mode_vs, cbo_zero, illegal_address_cboz, medeleg_delegation, hedeleg_disabled, mtval2_mtinst_nonzero;
        `endif
    `endif
endgroup
`endif // EXCLUDE_SM
`endif // H_SUPPORTED

function void exceptions_handwritten_sample(int hart, int issue, ins_t ins);
`ifdef ZILX_SUPPORTED
    Exceptions_Zilx_cg.sample(ins);
`endif
`ifdef F_SUPPORTED
    Exceptions_F_cg.sample(ins);
`endif // F_SUPPORTED
`ifdef S_SUPPORTED
    Exceptions_S_cg.sample(ins);
`endif // S_SUPPORTED
`ifndef EXCLUDE_SM
    Exceptions_Sm_cg.sample(ins);
`endif // EXCLUDE_SM
`ifdef U_SUPPORTED
    Exceptions_U_cg.sample(ins);
`endif // U_SUPPORTED
`ifdef ZAAMO_SUPPORTED
    Exceptions_Zaamo_cg.sample(ins);
`endif // ZAAMO_SUPPORTED
`ifdef ZALRSC_SUPPORTED
    Exceptions_Zalrsc_cg.sample(ins);
`endif // ZALRSC_SUPPORTED
`ifdef ZCA_SUPPORTED
    Exceptions_Zc_cg.sample(ins);
`endif // ZCA_SUPPORTED
`ifdef EXCEPTIONS_ZICBO_ANY
    `ifdef S_SUPPORTED
        Exceptions_ZicboS_cg.sample(ins);
    `endif // S_SUPPORTED
    `ifndef EXCLUDE_SM
        Exceptions_ZicboSm_cg.sample(ins);
    `endif // EXCLUDE_SM
    `ifdef U_SUPPORTED
        Exceptions_ZicboU_cg.sample(ins);
    `endif // U_SUPPORTED
`endif // EXCEPTIONS_ZICBO_ANY
`ifdef H_SUPPORTED
    Exceptions_H_cg.sample(ins);
    `ifndef EXCLUDE_SM
        Exceptions_HSm_cg.sample(ins);
    `endif // EXCLUDE_SM
`endif // H_SUPPORTED
endfunction
