    cp_hazard_fflags : coverpoint hz_fflags(ins)  iff (ins.trap == 0 )  {
        // RAW and WAW: the previous instruction changed the accumulated flags; WAR: it read fflags or fcsr
        bins raw_waw = {2'b10, 2'b11};
        bins war = {2'b01, 2'b11};
    }
