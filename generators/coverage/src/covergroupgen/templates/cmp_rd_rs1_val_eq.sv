    // RV32 AMOCAS.D and RV64 AMOCAS.Q return the memory operand in a register pair.
    cmp_rd_rs1_val_eq : coverpoint (
        (ins.current.insn ==? AMOCAS_W) ? (ins.current.rd_val[31:0] == ins.current.rd_val_pre[31:0]) :
        (XLEN == 64 && (ins.current.insn ==? AMOCAS_D)) ? (ins.current.rd_val == ins.current.rd_val_pre) :
        ({ins.current.rd_upper_pair_val, ins.current.rd_val} ==
         {ins.current.rd_upper_pair_val_pre, ins.current.rd_val_pre})
    ) iff (ins.trap == 0 && ins.get_gpr_reg(ins.current.rd) != x0) {
    }
