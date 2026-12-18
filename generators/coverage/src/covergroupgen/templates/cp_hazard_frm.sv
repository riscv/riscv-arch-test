    cp_hazard_frm : coverpoint hz_prev_changed(ins, CSR_FCSR, "frm")  iff (ins.trap == 0 )  {
        // RAW: the previous instruction changed the dynamic rounding mode
        bins raw = {1};
    }
