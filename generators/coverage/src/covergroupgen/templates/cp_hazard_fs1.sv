    cp_hazard_fs1 : coverpoint hz_prev_writes_f(ins, ins.current.fs1)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction wrote fs1
        bins raw = {1};
    }
