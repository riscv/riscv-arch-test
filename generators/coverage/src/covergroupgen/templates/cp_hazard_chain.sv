    cp_hazard_chain : coverpoint hz_vector(ins, `SAMPLE_PREV) && hz_vector(ins, `SAMPLE_PREV + 1)  iff (ins.trap == 0 )  {
        // The two previous instructions are vector instructions other than vset{i}vl{i}
        bins chain = {1};
    }
