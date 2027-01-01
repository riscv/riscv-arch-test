    cp_hazard_vs1 : coverpoint hz_prev_writes_v(ins, ins.current.vs1)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction wrote vs1
        bins raw = {1};
    }
