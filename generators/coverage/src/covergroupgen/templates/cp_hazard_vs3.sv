    cp_hazard_vs3 : coverpoint hz_prev_writes_v(ins, ins.current.vs3)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction wrote vs3
        bins raw = {1};
    }
