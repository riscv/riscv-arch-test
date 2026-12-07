    //////////////////////////////////////////////////////////////////////////////////
    // cp_exceptionsv_masked_no_access
    //////////////////////////////////////////////////////////////////////////////////

    // A masked strided load has the access-fault address in element 1. In one
    // testcase element 1 is masked off (v0[1:0]=01) and the load must complete;
    // in the other element 1 is active (v0[1:0]=10) and the same load must trap
    // with vstart=1. Mask and configuration are sampled before the load, the
    // trap cause and vstart after it, so each bin ties one mask pattern to the
    // outcome observed for that same instruction.
    `ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD

    // Valid vector type with the vector unit enabled.
    masked_no_access_state_before: coverpoint {
        get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vill") == 0 &&
        get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "vs") != 0
    } {
        bins valid_and_enabled = {1'b1};
    }

    masked_no_access_vstart_before: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSTART) {
        bins zero = {0};
    }

    masked_no_access_vl: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VL) {
        bins two = {2};
    }

    // SEW=32 (vsew=2'b10), LMUL=1 (vlmul=3'b000).
    masked_no_access_sew_lmul: coverpoint {
        get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vsew")[1:0],
        get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")[2:0]
    } {
        bins sew32_lmul1 = {{2'b10, 3'b000}};
    }

    // Only the masked form of the load is relevant.
    masked_no_access_vm: coverpoint ins.current.insn[25] {
        bins masked = {1'b0};
    }

    // Element 1 address = base + stride, computed modulo XLEN.
    masked_no_access_element1_addr: coverpoint
        ((ins.current.rs1_val + ins.current.rs2_val) == `UDB_MXLEN'(`RVMODEL_ACCESS_FAULT_ADDRESS_LOAD)) {
        bins fault_addr = {1'b1};
    }

    // v0[1:0] holds the mask for elements 0 and 1 before the load.
    masked_no_access_mask: coverpoint ins.current.v0_val[1:0] {
        bins fault_element_masked = {2'b01};
        bins fault_element_active = {2'b10};
    }

    // Trap state and the post-instruction cause/vstart of this same instruction.
    // These tests run in the lowest supported mode, so a trap lands in S-mode
    // (scause) on harts with S and in M-mode (mcause) otherwise. csr_wb shows
    // which xcause this instruction wrote, so a stale value cannot count.
    masked_no_access_after: coverpoint {
        ins.trap,
        ins.trap && (
            (ins.current.csr_wb[CSR_MCAUSE] &&
             get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE, "code") == LOAD_ACCESS_FAULT) ||
            (ins.current.csr_wb[CSR_SCAUSE] &&
             get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SCAUSE, "code") == LOAD_ACCESS_FAULT)
        ),
        ins.trap && (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTART) == 1)
    } {
        bins no_trap = {3'b000};
        bins load_fault_vstart1 = {3'b111};
    }

    cp_exceptionsv_masked_no_access: cross
        masked_no_access_state_before,
        masked_no_access_vstart_before,
        masked_no_access_vl,
        masked_no_access_sew_lmul,
        masked_no_access_vm,
        masked_no_access_element1_addr,
        masked_no_access_mask,
        masked_no_access_after {
        // The mask pattern determines the outcome, so only these two
        // combinations are architecturally reachable for a fault address in
        // element 1: masked off must not trap, active must trap at element 1.
        ignore_bins masked_element_but_traps =
            binsof(masked_no_access_mask.fault_element_masked) &&
            binsof(masked_no_access_after.load_fault_vstart1);
        ignore_bins active_element_but_no_trap =
            binsof(masked_no_access_mask.fault_element_active) &&
            binsof(masked_no_access_after.no_trap);
    }

    `endif

//// end cp_exceptionsv_masked_no_access ///////////////////////////////////////////////////
