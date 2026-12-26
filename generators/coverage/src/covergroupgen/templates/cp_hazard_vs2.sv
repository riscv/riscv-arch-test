    cp_hazard_vs2 : coverpoint hz_prev_writes_v(ins, ins.current.vs2)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction wrote vs2
        bins raw = {1};
    }
