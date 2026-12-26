    //////////////////////////////////////////////////////////////////////////////////
    // cr_vl_lmul@SUFFIX@_sew@EFFEW@
    //////////////////////////////////////////////////////////////////////////////////

    cr_vl_lmul@SUFFIX@_sew@EFFEW@ : coverpoint {get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")[2:0], 3'(vl_check(ins.hart, ins.issue, @EGS@))}
        iff (ins.trap == 0 & get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vsew") == @EFFVSEW@)  {
        // Each legal LMUL at SEW = @EFFEW@ with vl = @EGS@, VLMAX and a value in between, where VLEN makes them distinct
@VL_LMUL_BINS@
    }

    //////////////////////////////////////////////////////////////////////////////////

    //// end cr_vl_lmul@SUFFIX@_sew@EFFEW@////////////////////////////////////////////////
