    cp_hazard_vtype : coverpoint hz_prev_changed(ins, CSR_VTYPE, "vsew")  iff (ins.trap == 0 )  {
        // RAW: the previous instruction changed vtype (the hazard tests always change SEW)
        bins raw = {1};
    }
