    cp_hazard_rd : coverpoint {hz_prev_writes_x(ins, ins.current.rd), hz_prev_reads_x(ins, ins.current.rd)}  iff (ins.trap == 0 )  {
        // WAW: the previous instruction wrote rd; WAR: the previous instruction read rd
        bins waw = {2'b10, 2'b11};
        bins war = {2'b01, 2'b11};
    }
