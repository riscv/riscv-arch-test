    //////////////////////////////////////////////////////////////////////////////////
    // cp_vstart
    //////////////////////////////////////////////////////////////////////////////////

    vstart_vals: coverpoint vstart_check_vl(ins.hart, ins.issue, (get_vtype_vlmax(ins.hart, ins.issue, `SAMPLE_BEFORE) + 7) / 8) {
        bins vstart_one     = {vstart_one};
        bins vstart_vlmaxm1 = {vstart_vlmaxm1};
        bins vstart_vlmaxd2 = {vstart_vlmaxd2};
        bins vstart_legal   = {vstart_legal};   // random vstart
    }

    vl_eq_vlmax: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VL) == `UDB_MXLEN'(get_vtype_vlmax(ins.hart, ins.issue, `SAMPLE_BEFORE))
    {
        bins true = { 1 };
    }

    cp_vstart: cross vstart_vals, vl_eq_vlmax;

    //// end cp_vstart////////////////////////////////////////////////
