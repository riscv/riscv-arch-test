    cp_hazard_rs1 : coverpoint hz_prev_writes_x(ins, ins.current.rs1)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction wrote rs1
        bins raw = {1};
    }
