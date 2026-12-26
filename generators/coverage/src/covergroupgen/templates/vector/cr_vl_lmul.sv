    //////////////////////////////////////////////////////////////////////////////////
    // cr_vl_lmul@SUFFIX@_sew@EFFEW@
    //////////////////////////////////////////////////////////////////////////////////

    cp_csr_vtype_lmul@SUFFIX@_sew@EFFEW@ : coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")  iff (ins.trap == 0 & get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vsew") == @EFFVSEW@) {
        // Legal LMULs at SEW = @EFFEW@
@LMUL_BINS@
    }

    cp_csr_vl_edges : coverpoint vl_check(ins.hart, ins.issue)  iff (ins.trap == 0 )  {
        // vl = 1, VLMAX and a value in between
        bins one   = {vl_one};
        bins vlmax = {vl_vlmax};
        bins legal = {vl_legal};
    }

    cr_vl_lmul@SUFFIX@_sew@EFFEW@ : cross cp_csr_vtype_lmul@SUFFIX@_sew@EFFEW@, cp_csr_vl_edges  iff (ins.trap == 0 & get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vsew") == @EFFVSEW@)  {
        // Each LMUL crossed with vl = 1, VLMAX and a value in between
    }

    //////////////////////////////////////////////////////////////////////////////////

    //// end cr_vl_lmul@SUFFIX@_sew@EFFEW@////////////////////////////////////////////////
