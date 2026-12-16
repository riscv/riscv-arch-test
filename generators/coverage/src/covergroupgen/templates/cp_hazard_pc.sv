    cp_hazard_pc : coverpoint hz_prev_redirect(ins)  iff (ins.trap == 0 )  {
        // The previous instruction (a taken jump or branch) transferred control to this one
        bins redirect = {1};
    }
