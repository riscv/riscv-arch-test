    //////////////////////////////////////////////////////////////////////////////////
    // cp_custom_shift_wv_sew16
    //////////////////////////////////////////////////////////////////////////////////

    // Custom coverpoints for Vector shift and clip instructions with wv operands

    // ensures vd updates
    // cross vtype_prev_vill_clear, vstart_zero, vl_nonzero, no_trap;
    vs1_top_bits_one_cross_sew16 : coverpoint {get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vsew")[1:0],  get_vr_element_zero(ins.hart, ins.issue, ins.current.vs1_val)} {
        wildcard bins sew16     = {66'b01_????????_????????_????????_????????_????????_????????_11111111_111?????};
    }

    cp_custom_vshiftn_upperbits_vs1_ones : cross std_vec, vs1_top_bits_one_cross_sew16;

    //// end cp_custom_shift_wv_sew16 ////////////////////////////////////////////////
