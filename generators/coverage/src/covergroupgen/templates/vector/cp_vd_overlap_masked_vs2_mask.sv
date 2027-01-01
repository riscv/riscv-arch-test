    //////////////////////////////////////////////////////////////////////////////////
    // cp_vd_overlap_masked_vs2_mask
    //////////////////////////////////////////////////////////////////////////////////

    // masked: mask vd is the lowest-numbered register of vs2
    cp_vd_overlap_masked_vs2_mask_lmul: coverpoint 3'(get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")) ^ 3'b100
        iff (ins.current.insn[25] == 0 && ins.current.insn[24:20] == ins.current.insn[11:7]) {
        // 1/8 = 1, 1/4 = 2, 1/2 = 3, 1 = 4, 2 = 5, 4 = 6, 8 = 7. LMUL is at least SEW/ELEN.
        `ifdef UDB_ELEN_64
            bins lmul[] = {[1+@EFFVSEW@:7]};
        `else
            bins lmul[] = {[2+@EFFVSEW@:7]};
        `endif
    }
    cp_vd_overlap_masked_vs2_mask: cross std_vec, cp_vd_overlap_masked_vs2_mask_lmul;

    //// end cp_vd_overlap_masked_vs2_mask////////////////////////////////////////////////
