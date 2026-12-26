    cp_hazard_fflags : coverpoint {hz_prev_changed(ins, CSR_FCSR, "fflags"), hz_prev_reads_csr(ins, CSR_FFLAGS, CSR_FCSR)}  iff (ins.trap == 0 )  {
        // RAW and WAW: the previous instruction changed the accumulated flags; WAR: it read fflags or fcsr
        bins raw_waw = {2'b10, 2'b11};
        bins war = {2'b01, 2'b11};
    }
