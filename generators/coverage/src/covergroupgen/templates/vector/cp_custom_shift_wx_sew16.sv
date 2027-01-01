    //////////////////////////////////////////////////////////////////////////////////
    // cp_custom_shift_wx_sew16
    //////////////////////////////////////////////////////////////////////////////////

    // Custom coverpoints for Vector shift and clip instructions with wx operands

    // ensures vd updates
    // cross vtype_prev_vill_clear, vstart_zero, vl_nonzero, no_trap;
    rs1_top_bits_one_cross_sew16 : coverpoint {get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vsew")[1:0],  ins.current.rs1_val} {
        `ifdef UDB_MXLEN_32
        wildcard bins sew16     = {34'b01_11111111_11111111_11111111_111?????};
        `endif

        `ifdef UDB_MXLEN_64
        wildcard bins sew16     = {66'b01_????????_????????_????????_????????_11111111_11111111_11111111_111?????};
        `endif
    }

    cp_custom_vshiftn_upperbits_rs1_ones : cross std_vec, rs1_top_bits_one_cross_sew16;

    //// end cp_custom_shift_wx_sew16 ////////////////////////////////////////////////
