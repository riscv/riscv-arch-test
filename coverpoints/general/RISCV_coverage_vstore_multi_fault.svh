///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage
// Shared vector store multi-fault coverpoints
//
// SPDX-License-Identifier: Apache-2.0
///////////////////////////////////////////

// Both tests place the read-only boundary on a 4 KiB alignment. The base
// and stride come from the GPRs before the store, vstart from the trap.
    strided_store: coverpoint ins.current.insn {
        type_option.weight = 0;
        wildcard bins vsse16 = {VSSE16_V} iff (
            ins.current.insn[31:28] == 0 && ins.current.insn[25] &&
            ins.prev.x_wdata[ins.current.insn[24:20]] == 2 &&
            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE) == 10 && // e16, m4, tu, mu
            get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VSTART) == 0);
    }

    store_vl: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VL) {
        type_option.weight = 0;
        bins vl4 = {4};
        `ifndef UDB_VLEN_32
            `ifndef UDB_VLEN_64
                bins vl25 = {25};
            `endif
        `endif
    }

    first_fault: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_VSTART) {
        type_option.weight = 0;
        bins element0 = {0} iff (ins.prev.x_wdata[ins.current.insn[19:15]][11:0] == 12'h000);
        bins element2 = {2} iff (ins.prev.x_wdata[ins.current.insn[19:15]][11:0] == 12'hffc);
    }

    cp_vstore_multi_fault: cross priv_mode_s, strided_store, store_fault, first_fault, store_vl;
