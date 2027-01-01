    cp_hazard_vl : coverpoint hz_prev_changed(ins, CSR_VL, "vl")  iff (ins.trap == 0 && ins.current.rs1 == "x0" && ins.current.rd == "x0")  {
        // RAW: the previous instruction changed vl, which rd = rs1 = x0 keeps
        bins raw = {1};
    }
