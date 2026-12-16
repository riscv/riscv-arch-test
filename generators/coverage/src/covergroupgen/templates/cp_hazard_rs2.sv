    cp_hazard_rs2 : coverpoint hz_prev_writes_x(ins, ins.current.rs2)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction wrote rs2
        bins raw = {1};
    }
