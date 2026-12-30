    cp_cntr : coverpoint ins.current.insn[31:20] iff (ins.get_gpr_reg(ins.current.rs1) == x0) {
        bins cntr[] = {[CSR_CYCLE:CSR_INSTRET]} with ((`COUNTER_READABLE_MASK >> (item - CSR_CYCLE)) & 1);
        `ifdef UDB_MXLEN_32
            bins cntrh[] = {[CSR_CYCLEH:CSR_INSTRETH]} with ((`COUNTER_READABLE_MASK >> (item - CSR_CYCLEH)) & 1);
        `endif
    }
