    cp_hazard_vxsat : coverpoint {hz_prev_changed(ins, CSR_VCSR, "vxsat"), hz_prev_reads_csr(ins, CSR_VXSAT, CSR_VCSR)}  iff (ins.trap == 0 )  {
        // RAW and WAW: the previous instruction changed vxsat; WAR: it read vxsat or vcsr
        bins raw_waw = {2'b10, 2'b11};
        bins war = {2'b01, 2'b11};
    }
