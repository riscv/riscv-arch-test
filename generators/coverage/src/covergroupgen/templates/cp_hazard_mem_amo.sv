    cp_hazard_mem_amo : coverpoint hz_mem(ins)  iff (ins.trap == 0 )  {
        // RAW and WAW: the previous instruction wrote the memory this AMO accesses; WAR: it read that memory
        bins raw_waw = {2'b10, 2'b11};
        bins war = {2'b01, 2'b11};
    }
