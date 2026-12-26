    cp_hazard_v0 : coverpoint hz_prev_writes_v(ins, "v0")  iff (ins.trap == 0 && ins.current.vm == 0)  {
        // RAW: the previous instruction wrote the mask register of a masked instruction
        bins raw = {1};
    }
