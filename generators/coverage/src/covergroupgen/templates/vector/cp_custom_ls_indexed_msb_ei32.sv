    //////////////////////////////////////////////////////////////////////////////////
    // cp_custom_ls_indexed_msb_ei32
    //////////////////////////////////////////////////////////////////////////////////

    `ifdef UDB_MXLEN_64
        // Index element 0 has its top bit set, so it must be zero-extended to XLEN
        vs2_element_zero_msb_ei32 : coverpoint get_vr_element_zero_eew(ins.hart, ins.issue, ins.current.vs2_val, 32) {
            bins msb_set = {[32'h8000_0000:32'hFFFF_FFFF]};
        }

        cp_custom_ls_indexed_msb_ei32 : cross std_vec, vs2_element_zero_msb_ei32;
    `endif

    //// end cp_custom_ls_indexed_msb_ei32 ////////////////////////////////////////////////
