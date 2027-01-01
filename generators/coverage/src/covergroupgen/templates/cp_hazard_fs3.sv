    cp_hazard_fs3 : coverpoint hz_prev_writes_f(ins, ins.current.fs3)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction wrote fs3
        bins raw = {1};
    }
