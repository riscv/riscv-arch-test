    // A nonzero rd returns the memory operand, in a register pair when wider than XLEN.
    cmp_rd_rs1_val_eq : coverpoint (
        @AMO_WIDTH@'({ins.current.rd_upper_pair_val, ins.current.rd_val}) ==
        @AMO_WIDTH@'({ins.current.rd_upper_pair_val_pre, ins.current.rd_val_pre})
    ) iff (ins.trap == 0 && ins.get_gpr_reg(ins.current.rd) != x0) {
    }
