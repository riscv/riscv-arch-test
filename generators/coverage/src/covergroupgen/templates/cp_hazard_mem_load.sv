    cp_hazard_mem_load : coverpoint hz_mem(ins)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction wrote the memory this load reads
        bins raw = {2'b10, 2'b11};
    }
