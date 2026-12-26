    cp_hazard_fs2 : coverpoint hz_prev_writes_f(ins, ins.current.fs2)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction wrote fs2
        bins raw = {1};
    }
