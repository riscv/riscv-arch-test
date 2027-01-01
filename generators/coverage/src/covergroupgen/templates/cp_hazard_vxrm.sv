    cp_hazard_vxrm : coverpoint hz_prev_changed(ins, CSR_VCSR, "vxrm")  iff (ins.trap == 0 )  {
        // RAW: the previous instruction changed the fixed-point rounding mode
        bins raw = {1};
    }
