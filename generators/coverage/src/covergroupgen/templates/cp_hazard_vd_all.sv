    cp_hazard_vd_all : coverpoint hz_prev_reads_result(ins)  iff (ins.trap == 0 )  {
        // RAW: the previous instruction read every register of the result of the same instruction just before it
        bins raw = {1};
    }
