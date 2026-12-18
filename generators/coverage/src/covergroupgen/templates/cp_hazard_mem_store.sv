    cp_hazard_mem_store : coverpoint hz_mem(ins)  iff (ins.trap == 0 )  {
        // WAW: the previous instruction wrote the memory this store writes; WAR: it read that memory
        bins waw = {2'b10, 2'b11};
        bins war = {2'b01, 2'b11};
    }
