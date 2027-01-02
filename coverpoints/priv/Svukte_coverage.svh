///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage Covergroups
//
// Copyright (C) 2026 SiFive, Inc.
//
// SPDX-License-Identifier: Apache-2.0
//
////////////////////////////////////////////////////////////////////////////////////////////////

`define COVER_SVUKTE

`ifndef EXCLUDE_SM
`ifdef S_SUPPORTED
covergroup Svukte_Sm_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include  "general/RISCV_coverage_standard_coverpoints.svh"

    ukte_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SENVCFG, "ukte") {
        bins set = {1};
    }
    ukte_not_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SENVCFG, "ukte") {
        bins not_set = {0};
    }
    no_trap: coverpoint ins.current.trap {
        bins success = {0};
    }

    exec_acc: coverpoint ins.current.execute_access {
        bins set = {1};
    }
    read_acc: coverpoint ins.current.read_access {
        bins set = {1};
    }
    write_acc: coverpoint ins.current.write_access {
        bins set = {1};
    }
    rw_acc: coverpoint (ins.current.write_access | ins.current.read_access) {
        bins set = {1};
    }

    pte_permissive_i: coverpoint ins.current.pte_i[7:0] {
        // Ensures the leaf page is readable, executable and user-accessible.
        wildcard bins user_rx = {8'b???11?11};
    }
    pte_permissive_d: coverpoint ins.current.pte_d[7:0] {
        // Ensures the leaf page is readable, writable and user-accessible.
        wildcard bins user_rw = {8'b???1?111};
    }

    mprv_mstatus_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mprv") {
        bins set = {1'b1};
    }
    mprv_mstatus_not_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mprv") {
        bins not_set = {1'b0};
    }
    mpp_mstatus_u: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp") {
        bins u_mode = {2'b00};
    }

    satp_not_bare: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SATP, "mode") {
        // At least one of these should always be active, as Svukte requires Sv39.
        `ifdef SV39_SUPPORTED
            bins sv39 = {4'b1000};
        `endif
        `ifdef SV48_SUPPORTED
            bins sv48 = {4'b1001};
        `endif
        `ifdef SV57_SUPPORTED
            bins sv57 = {4'b1010};
        `endif
    }

    load_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE, "code") {
        bins load_page_fault = {LOAD_PAGE_FAULT} iff (ins.current.trap);
    }
    store_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE, "code") {
        bins store_amo_page_fault = {STORE_AMO_PAGE_FAULT} iff (ins.current.trap);
    }

    va_high_bit_i: coverpoint ins.current.virt_adr_i[63] {
        bins high = {1'b1};
    }
    va_high_bit_d: coverpoint ins.current.virt_adr_d[63] {
        bins high = {1'b1};
    }

    // -----------------------------------------------------------------------
    // Machine Svukte-Qualified Accesses (using MPRV)
    // -----------------------------------------------------------------------

    cp_svukte_qualified_mprv_read_fault:  cross ukte_set, priv_mode_m, mprv_mstatus_set, mpp_mstatus_u, satp_not_bare, va_high_bit_d, read_acc,  load_page_fault;
    cp_svukte_qualified_mprv_write_fault: cross ukte_set, priv_mode_m, mprv_mstatus_set, mpp_mstatus_u, satp_not_bare, va_high_bit_d, write_acc, store_page_fault;

    // -----------------------------------------------------------------------
    // Effective U-mode accesses with UKTE clear
    // -----------------------------------------------------------------------

    cp_not_svukte_qualified_mprv_read:  cross ukte_not_set, priv_mode_m, mprv_mstatus_set, mpp_mstatus_u, satp_not_bare, va_high_bit_d, pte_permissive_d, read_acc, no_trap;
    cp_not_svukte_qualified_mprv_write: cross ukte_not_set, priv_mode_m, mprv_mstatus_set, mpp_mstatus_u, satp_not_bare, va_high_bit_d, pte_permissive_d, write_acc, no_trap;

endgroup

covergroup Svukte_S_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include  "general/RISCV_coverage_standard_coverpoints.svh"

    ukte_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SENVCFG, "ukte") {
        bins set = {1};
    }
    ukte_not_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SENVCFG, "ukte") {
        bins not_set = {0};
    }
    no_trap: coverpoint ins.current.trap {
        bins success = {0};
    }
    exec_acc: coverpoint ins.current.execute_access {
        bins set = {1};
    }
    read_acc: coverpoint ins.current.read_access {
        bins set = {1};
    }
    write_acc: coverpoint ins.current.write_access {
        bins set = {1};
    }
    rw_acc: coverpoint (ins.current.write_access | ins.current.read_access) {
        bins set = {1};
    }

    pte_permissive_i: coverpoint ins.current.pte_i[7:0] {
        // Ensures the leaf page is readable, executable and user-accessible.
        wildcard bins user_rx = {8'b???11?11};
    }
    pte_permissive_d: coverpoint ins.current.pte_d[7:0] {
        // Ensures the leaf page is readable, writable and user-accessible.
        wildcard bins user_rw = {8'b???1?111};
    }
    pte_supervisor_i: coverpoint ins.current.pte_i[7:0] {
        wildcard bins supervisor_rx = {8'b???01?11};
    }
    pte_supervisor_d: coverpoint ins.current.pte_d[7:0] {
        wildcard bins supervisor_rw = {8'b???0?111};
    }

    satp_not_bare: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SATP, "mode") {
        // At least one of these should always be active, as Svukte requires Sv39.
        `ifdef SV39_SUPPORTED
            bins sv39 = {4'b1000};
        `endif
        `ifdef SV48_SUPPORTED
            bins sv48 = {4'b1001};
        `endif
        `ifdef SV57_SUPPORTED
            bins sv57 = {4'b1010};
        `endif
    }
    satp_bare: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SATP, "mode") {
        bins bare = {4'b0000};
    }

    ins_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code") {
        bins ins_page_fault = {INSTRUCTION_PAGE_FAULT} iff (ins.current.trap);
    }
    load_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code") {
        bins load_page_fault = {LOAD_PAGE_FAULT} iff (ins.current.trap);
    }
    store_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code") {
        bins store_amo_page_fault = {STORE_AMO_PAGE_FAULT} iff (ins.current.trap);
    }

    va_high_bit_i: coverpoint ins.current.virt_adr_i[63] {
        bins high = {1'b1};
    }
    no_va_high_bit_i: coverpoint ins.current.virt_adr_i[63] {
        bins high = {1'b0};
    }
    va_high_bit_d: coverpoint ins.current.virt_adr_d[63] {
        bins high = {1'b1};
    }
    no_va_high_bit_d: coverpoint ins.current.virt_adr_d[63] {
        bins high = {1'b0};
    }
    fault_va_high_bit_i: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STVAL) >> 63) {
        bins high = {1'b1};
    }
    fault_va_low_bit_i: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STVAL) >> 63) {
        bins low = {1'b0};
    }

    // -----------------------------------------------------------------------
    // User Svukte-Qualified Accesses
    // -----------------------------------------------------------------------

    cp_svukte_qualified_exec_fault:  cross ukte_set, priv_mode_u, satp_not_bare, fault_va_high_bit_i, exec_acc, ins_page_fault;
    cp_svukte_qualified_read_fault:  cross ukte_set, priv_mode_u, satp_not_bare, va_high_bit_d, read_acc,  load_page_fault;
    cp_svukte_qualified_write_fault: cross ukte_set, priv_mode_u, satp_not_bare, va_high_bit_d, write_acc, store_page_fault;

    // The cp_unmapped_high_ukte_set_* crosses use the same predicates as the
    // qualified-fault crosses above: a high-address fault with UKTE set can occur
    // before a page walk, so neither set of crosses checks the mapping.
    cp_unmapped_high_ukte_clear_write: cross ukte_not_set, priv_mode_u, satp_not_bare, va_high_bit_d, write_acc, store_page_fault;
    cp_unmapped_high_ukte_clear_read:  cross ukte_not_set, priv_mode_u, satp_not_bare, va_high_bit_d, read_acc, load_page_fault;
    cp_unmapped_high_ukte_set_write:   cross ukte_set,     priv_mode_u, satp_not_bare, va_high_bit_d, write_acc, store_page_fault;
    cp_unmapped_high_ukte_set_read:    cross ukte_set,     priv_mode_u, satp_not_bare, va_high_bit_d, read_acc, load_page_fault;
    cp_unmapped_low_ukte_clear_write:  cross ukte_not_set, priv_mode_u, satp_not_bare, no_va_high_bit_d, write_acc, store_page_fault;
    cp_unmapped_low_ukte_clear_read:   cross ukte_not_set, priv_mode_u, satp_not_bare, no_va_high_bit_d, read_acc, load_page_fault;
    cp_unmapped_low_ukte_set_write:    cross ukte_set,     priv_mode_u, satp_not_bare, no_va_high_bit_d, write_acc, store_page_fault;
    cp_unmapped_low_ukte_set_read:     cross ukte_set,     priv_mode_u, satp_not_bare, no_va_high_bit_d, read_acc, load_page_fault;

    cp_unmapped_high_ukte_clear_i: cross ukte_not_set, priv_mode_u, satp_not_bare, fault_va_high_bit_i, exec_acc, ins_page_fault;
    cp_unmapped_high_ukte_set_i:   cross ukte_set,     priv_mode_u, satp_not_bare, fault_va_high_bit_i, exec_acc, ins_page_fault;
    cp_unmapped_low_ukte_clear_i:  cross ukte_not_set, priv_mode_u, satp_not_bare, fault_va_low_bit_i, exec_acc, ins_page_fault;
    cp_unmapped_low_ukte_set_i:    cross ukte_set,     priv_mode_u, satp_not_bare, fault_va_low_bit_i, exec_acc, ins_page_fault;

    // -----------------------------------------------------------------------
    // Accesses not rejected by Svukte
    // -----------------------------------------------------------------------

    cp_not_svukte_qualified_disabled: cross ukte_not_set, priv_mode_u, satp_not_bare, va_high_bit_d,    pte_permissive_d, rw_acc, no_trap;
    cp_not_svukte_qualified_bare:     cross ukte_set,     priv_mode_u, satp_bare,     va_high_bit_d,                      rw_acc;
    cp_not_svukte_qualified_addr:     cross ukte_set,     priv_mode_u, satp_not_bare, no_va_high_bit_d, pte_permissive_d, rw_acc, no_trap;
    cp_not_svukte_qualified_addr_clear: cross ukte_not_set, priv_mode_u, satp_not_bare, no_va_high_bit_d, pte_permissive_d, rw_acc, no_trap;
    cp_not_svukte_qualified_addr_clear_i: cross ukte_not_set, priv_mode_u, satp_not_bare, no_va_high_bit_i, pte_permissive_i, exec_acc, no_trap;
    cp_not_svukte_qualified_s:        cross ukte_set,     priv_mode_s, satp_not_bare, va_high_bit_d,    pte_supervisor_d, rw_acc, no_trap;

    cp_not_svukte_qualified_disabled_i: cross ukte_not_set, priv_mode_u, satp_not_bare, va_high_bit_i, pte_permissive_i, exec_acc, no_trap;
    cp_not_svukte_qualified_bare_i:     cross ukte_set,     priv_mode_u, satp_bare,     va_high_bit_i,                      exec_acc;
    cp_not_svukte_qualified_addr_i:     cross ukte_set,     priv_mode_u, satp_not_bare, no_va_high_bit_i, pte_permissive_i, exec_acc, no_trap;
    cp_not_svukte_qualified_s_i:        cross ukte_set,     priv_mode_s, satp_not_bare, va_high_bit_i,    pte_supervisor_i, exec_acc, no_trap;

endgroup
`endif

`ifdef H_SUPPORTED
covergroup Svukte_H_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include  "general/RISCV_coverage_standard_coverpoints.svh"

    ukte_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SENVCFG, "ukte") {
        bins set = {1};
    }
    ukte_not_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_SENVCFG, "ukte") {
        bins not_set = {0};
    }

    hukte_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "hukte") {
        bins set = {1};
    }
    hukte_not_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "hukte") {
        bins not_set = {0};
    }

    // hstatus.SPVP selects the effective privilege of hlv/hlvx/hsv: VU when clear, VS when set.
    spvp_vu: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "spvp") {
        bins eff_vu = {0};
    }
    spvp_vs: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "spvp") {
        bins eff_vs = {1};
    }

    // hstatus.HU permits hlv/hlvx/hsv to execute in U-mode.
    hu_set: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HSTATUS, "hu") {
        bins set = {1};
    }

    exec_acc: coverpoint ins.current.execute_access {
        bins set = {1};
    }
    read_acc: coverpoint ins.current.read_access {
        bins set = {1};
    }
    write_acc: coverpoint ins.current.write_access {
        bins set = {1};
    }
    guest_read_insn: coverpoint ins.current.insn {
        wildcard bins hlv_w = {HLV_W};
        wildcard bins hlvx_wu = {HLVX_WU};
    }
    guest_write_insn: coverpoint ins.current.insn {
        wildcard bins hsv_w = {HSV_W};
    }
    guest_access_insn: coverpoint ins.current.insn {
        wildcard bins explicit_guest_access = {HLV_W, HLVX_WU, HSV_W};
    }
    no_trap: coverpoint ins.current.trap {
        bins success = {0};
    }
    rw_acc: coverpoint (ins.current.write_access | ins.current.read_access) {
        bins set = {1};
    }

    pte_permissive_i: coverpoint ins.current.pte_i[7:0] {
        // Ensures the leaf page is readable, executable and user-accessible.
        wildcard bins user_rx = {8'b???11?11};
    }
    pte_permissive_d: coverpoint ins.current.pte_d[7:0] {
        // Ensures the leaf page is readable, writable and user-accessible.
        wildcard bins user_rw = {8'b???1?111};
    }

    // With V=1, or for the guest accesses made by hlv/hlvx/hsv, vsatp is the active satp register.
    vsatp_not_bare: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSATP, "mode") {
        // At least one of these should always be active, as Svukte requires Sv39.
        `ifdef SV39_SUPPORTED
            bins sv39 = {4'b1000};
        `endif
        `ifdef SV48_SUPPORTED
            bins sv48 = {4'b1001};
        `endif
        `ifdef SV57_SUPPORTED
            bins sv57 = {4'b1010};
        `endif
    }

    ins_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code") {
        bins ins_page_fault = {INSTRUCTION_PAGE_FAULT} iff (ins.current.trap);
    }
    load_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code") {
        bins load_page_fault = {LOAD_PAGE_FAULT} iff (ins.current.trap);
    }
    store_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code") {
        bins store_amo_page_fault = {STORE_AMO_PAGE_FAULT} iff (ins.current.trap);
    }

    va_high_bit_i: coverpoint ins.current.virt_adr_i[63] {
        bins high = {1'b1};
    }
    no_va_high_bit_i: coverpoint ins.current.virt_adr_i[63] {
        bins high = {1'b0};
    }
    fault_va_high_bit_i: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_STVAL) >> 63) {
        bins high = {1'b1};
    }
    va_high_bit_d: coverpoint ins.current.virt_adr_d[63] {
        bins high = {1'b1};
    }
    no_va_high_bit_d: coverpoint ins.current.virt_adr_d[63] {
        bins high = {1'b0};
    }

    // -----------------------------------------------------------------------
    // HS-Mode Svukte-Qualified Accesses (hlv/hlvx/hsv with hstatus.SPVP=0)
    //
    // The effective privilege of the access is VU even though the hart never
    // leaves HS-mode, so senvcfg.UKTE qualifies it.
    // -----------------------------------------------------------------------

    cp_svukte_qualified_hs_read_fault:  cross ukte_set, priv_mode_hs, spvp_vu, vsatp_not_bare, va_high_bit_d, guest_read_insn,  read_acc,  load_page_fault;
    cp_svukte_qualified_hs_write_fault: cross ukte_set, priv_mode_hs, spvp_vu, vsatp_not_bare, va_high_bit_d, guest_write_insn, write_acc, store_page_fault;

    // -----------------------------------------------------------------------
    // U-Mode Svukte-Qualified Accesses (hlv/hlvx/hsv with hstatus.HU=1)
    //
    // Crossed with ukte_not_set as well, so hitting these bins proves that
    // hstatus.HUKTE alone qualified the access.
    // -----------------------------------------------------------------------

    cp_svukte_qualified_hukte_read_fault:  cross hukte_set, ukte_not_set, priv_mode_u, hu_set, spvp_vu, vsatp_not_bare, va_high_bit_d, guest_read_insn,  read_acc,  load_page_fault;
    cp_svukte_qualified_hukte_write_fault: cross hukte_set, ukte_not_set, priv_mode_u, hu_set, spvp_vu, vsatp_not_bare, va_high_bit_d, guest_write_insn, write_acc, store_page_fault;

    // -----------------------------------------------------------------------
    // VU-Mode Svukte-Qualified Accesses
    // -----------------------------------------------------------------------

    cp_svukte_qualified_vu_exec_fault:  cross ukte_set, priv_mode_vu, vsatp_not_bare, fault_va_high_bit_i, exec_acc, ins_page_fault;
    cp_svukte_qualified_vu_read_fault:  cross ukte_set, priv_mode_vu, vsatp_not_bare, va_high_bit_d, read_acc,  load_page_fault;
    cp_svukte_qualified_vu_write_fault: cross ukte_set, priv_mode_vu, vsatp_not_bare, va_high_bit_d, write_acc, store_page_fault;

    // -----------------------------------------------------------------------
    // Accesses not rejected by Svukte
    // -----------------------------------------------------------------------

    cp_not_svukte_qualified_hs_disabled: cross ukte_not_set, priv_mode_hs, spvp_vu, vsatp_not_bare, va_high_bit_d,    pte_permissive_d, guest_access_insn, rw_acc, no_trap;
    cp_not_svukte_qualified_hs_addr:     cross ukte_set,     priv_mode_hs, spvp_vu, vsatp_not_bare, no_va_high_bit_d, pte_permissive_d, guest_access_insn, rw_acc, no_trap;
    // Effective privilege VS is never qualified, so the test maps a supervisor page.
    cp_not_svukte_qualified_hs_eff_vs:   cross ukte_set,     priv_mode_hs, spvp_vs, vsatp_not_bare, va_high_bit_d,                      guest_access_insn, rw_acc, no_trap;

    cp_not_svukte_qualified_hukte_clear: cross hukte_not_set, ukte_set, priv_mode_u, hu_set, spvp_vu, vsatp_not_bare, va_high_bit_d,    pte_permissive_d, guest_access_insn, rw_acc, no_trap;
    cp_not_svukte_qualified_hukte_addr:  cross hukte_set,     priv_mode_u, hu_set,   spvp_vu, vsatp_not_bare,         no_va_high_bit_d, pte_permissive_d, guest_access_insn, rw_acc, no_trap;

    cp_not_svukte_qualified_vu_disabled:   cross ukte_not_set, priv_mode_vu, vsatp_not_bare, va_high_bit_d,    pte_permissive_d, rw_acc, no_trap;
    cp_not_svukte_qualified_vu_addr:       cross ukte_set,     priv_mode_vu, vsatp_not_bare, no_va_high_bit_d, pte_permissive_d, rw_acc, no_trap;
    cp_not_svukte_qualified_vu_disabled_i: cross ukte_not_set, priv_mode_vu, vsatp_not_bare, va_high_bit_i,    pte_permissive_i, exec_acc, no_trap;
    cp_not_svukte_qualified_vu_addr_i:     cross ukte_set,     priv_mode_vu, vsatp_not_bare, no_va_high_bit_i, pte_permissive_i, exec_acc, no_trap;

    vsatp_bare: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSATP, "mode") {
        bins bare = {0};
    }
    hgatp_paged: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_HGATP, "mode") {
        `ifdef UDB_SV39X4_TRANSLATION
            bins sv39x4 = {4'b1000};
        `endif
        `ifdef UDB_SV48X4_TRANSLATION
            bins sv48x4 = {4'b1001};
        `endif
        `ifdef UDB_SV57X4_TRANSLATION
            bins sv57x4 = {4'b1010};
        `endif
    }

    load_store_insn: coverpoint ins.current.insn {
        wildcard bins load_word = {LW};
        wildcard bins store_word = {SW};
    }

    // A trace can report a fetch fault with the preceding retired instruction, without setting trap.
    ins_guest_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code")
                          iff (ins.current.csr_wb[CSR_SCAUSE]) {
        bins ins_guest_page_fault = {INSTRUCTION_GUEST_PAGE_FAULT};
    }
    load_guest_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code")
                           iff (ins.current.trap && ins.current.csr_wb[CSR_SCAUSE]) {
        bins load_guest_page_fault = {LOAD_GUEST_PAGE_FAULT};
    }
    store_guest_page_fault: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code")
                            iff (ins.current.trap && ins.current.csr_wb[CSR_SCAUSE]) {
        bins store_amo_guest_page_fault = {STORE_AMO_GUEST_PAGE_FAULT};
    }

    // G-stage translation does not qualify an access when vsatp.MODE is Bare.
    cp_not_svukte_qualified_vu_vs_bare:             cross ukte_set, priv_mode_vu, vsatp_bare, hgatp_paged, no_va_high_bit_d,   load_store_insn, no_trap;
    cp_not_svukte_qualified_vu_vs_bare_i:           cross ukte_set, priv_mode_vu, vsatp_bare, hgatp_paged, no_va_high_bit_i,   no_trap;
    cp_not_svukte_qualified_vu_vs_bare_exec_fault:  cross ukte_set, priv_mode_vu, vsatp_bare, hgatp_paged, fault_va_high_bit_i, ins_guest_page_fault;
    cp_not_svukte_qualified_vu_vs_bare_load_fault:  cross ukte_set, priv_mode_vu, vsatp_bare, hgatp_paged, va_high_bit_d,      load_guest_page_fault;
    cp_not_svukte_qualified_vu_vs_bare_store_fault: cross ukte_set, priv_mode_vu, vsatp_bare, hgatp_paged, va_high_bit_d,      store_guest_page_fault;

endgroup
`endif

`endif

function void svukte_sample(int hart, int issue, ins_t ins);
    `ifndef EXCLUDE_SM
        `ifdef S_SUPPORTED
            Svukte_Sm_cg.sample(ins);
            Svukte_S_cg.sample(ins);
        `endif
        `ifdef H_SUPPORTED
            Svukte_H_cg.sample(ins);
        `endif
    `endif
endfunction
