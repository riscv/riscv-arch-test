    cp_hazard_vd : coverpoint {hz_prev_writes_v(ins, ins.current.vd), hz_prev_reads_v(ins, ins.current.vd)}  iff (ins.trap == 0 )  {
        // WAW: the previous instruction wrote vd; WAR: the previous instruction read vd
        bins waw = {2'b10, 2'b11};
        bins war = {2'b01, 2'b11};
    }
