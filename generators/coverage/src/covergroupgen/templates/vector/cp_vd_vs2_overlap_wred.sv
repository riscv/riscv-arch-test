    //////////////////////////////////////////////////////////////////////////////////
    // cp_vd_vs2_overlap_wred
    //////////////////////////////////////////////////////////////////////////////////

    // the scalar vd (EEW = 2*SEW) of a widening reduction is any register of vs2 (EEW = SEW)
    cp_vd_vs2_overlap_wred_vl: coverpoint vl_overlap_check(ins.hart, ins.issue, @EFFEW@) {
        wildcard bins one_reg  = {2'b?1}; // vl fits in one register of vs2
        wildcard bins last_reg = {2'b1?}; // vl ends within the last register of vs2
    }
    cp_vd_vs2_overlap_wred_lmul: coverpoint 3'(get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")) ^ 3'b100 {
        // 1/8 = 1, 1/4 = 2, 1/2 = 3, 1 = 4, 2 = 5, 4 = 6, 8 = 7. LMUL is at least SEW/ELEN.
        `ifdef UDB_ELEN_64
            bins lmul[] = {[1+@EFFVSEW@:7]};
        `else
            bins lmul[] = {[2+@EFFVSEW@:7]};
        `endif
    }
    cp_vd_vs2_overlap_wred_reg: coverpoint ins.current.insn[11:7]
        iff (same_group(ins.hart, ins.issue, ins.current.insn[11:7], ins.current.insn[24:20])) {
        bins v[] = {[0:31]};
    }
    cp_vd_vs2_overlap_wred: cross std_vec, cp_vd_vs2_overlap_wred_vl, cp_vd_vs2_overlap_wred_lmul, cp_vd_vs2_overlap_wred_reg;

    //// end cp_vd_vs2_overlap_wred///////////////////////////////////////////////
