    cp_hazard_pc : coverpoint (ins.prev.pc_rdata + ((ins.prev.insn[1:0] == 2'b11) ? 4 : 2) != ins.current.pc_rdata)  iff (ins.trap == 0 )  {
        // The previous instruction (a taken jump or branch) transferred control to this one
        bins redirect = {1};
    }
