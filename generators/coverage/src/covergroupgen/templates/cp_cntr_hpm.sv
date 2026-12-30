    cp_cntr_hpm : coverpoint ins.current.insn[31:20] iff (ins.get_gpr_reg(ins.current.rs1) == x0) {
        bins hpmcounter[] = {[CSR_HPMCOUNTER3:CSR_HPMCOUNTER31]} with ((`COUNTER_READABLE_MASK >> (item - CSR_CYCLE)) & 1);
        `ifdef UDB_MXLEN_32
            bins hpmcounterh[] = {[CSR_HPMCOUNTER3H:CSR_HPMCOUNTER31H]} with ((`COUNTER_READABLE_MASK >> (item - CSR_CYCLEH)) & 1);
        `endif
    }
