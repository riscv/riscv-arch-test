    cp_hazard_fd : coverpoint {hz_prev_writes_f(ins, ins.current.fd), hz_prev_reads_f(ins, ins.current.fd)}  iff (ins.trap == 0 )  {
        // WAW: the previous instruction wrote fd; WAR: the previous instruction read fd
        bins waw = {2'b10, 2'b11};
        bins war = {2'b01, 2'b11};
    }
