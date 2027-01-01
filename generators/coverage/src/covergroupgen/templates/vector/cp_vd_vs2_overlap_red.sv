    //////////////////////////////////////////////////////////////////////////////////
    // cp_vd_vs2_overlap_red
    //////////////////////////////////////////////////////////////////////////////////

    // the scalar vd of a reduction is any register of vs2
    cp_vd_vs2_overlap_red_vl: coverpoint vl_overlap_check(ins.hart, ins.issue, @EFFEW@) {
        wildcard bins one_reg  = {2'b?1}; // vl fits in one register of vs2
        wildcard bins last_reg = {2'b1?}; // vl ends within the last register of vs2
    }

    cp_vd_vs2_overlap_red_single_lmul: coverpoint 3'(get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")) ^ 3'b100
        iff (ins.current.insn[24:20] == ins.current.insn[11:7]) {
        // LMULs whose vs2 is one register, as 1/8 = 1, 1/4 = 2, 1/2 = 3, 1 = 4. LMUL is at least SEW/ELEN.
        `ifdef UDB_ELEN_64
            bins lmul[] = {[1+@EFFVSEW@:4]};
        `else
            bins lmul[] = {[2+@EFFVSEW@:4]};
        `endif
    }
    cp_vd_vs2_overlap_red_single: cross std_vec, cp_vd_vs2_overlap_red_single_lmul;

    // position of vd within vs2
    cp_vd_vs2_overlap_red_lmul2_pos: coverpoint ins.current.insn[7]
        iff (same_group(ins.hart, ins.issue, ins.current.insn[11:7], ins.current.insn[24:20]) && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") == 1) {}
    cp_vd_vs2_overlap_red_lmul2: cross std_vec, cp_vd_vs2_overlap_red_vl, cp_vd_vs2_overlap_red_lmul2_pos;

    // position of vd within vs2
    cp_vd_vs2_overlap_red_lmul4_pos: coverpoint ins.current.insn[8:7]
        iff (same_group(ins.hart, ins.issue, ins.current.insn[11:7], ins.current.insn[24:20]) && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") == 2) {}
    cp_vd_vs2_overlap_red_lmul4: cross std_vec, cp_vd_vs2_overlap_red_vl, cp_vd_vs2_overlap_red_lmul4_pos;

    // position of vd within vs2
    cp_vd_vs2_overlap_red_lmul8_pos: coverpoint ins.current.insn[9:7]
        iff (same_group(ins.hart, ins.issue, ins.current.insn[11:7], ins.current.insn[24:20]) && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") == 3) {}
    cp_vd_vs2_overlap_red_lmul8: cross std_vec, cp_vd_vs2_overlap_red_vl, cp_vd_vs2_overlap_red_lmul8_pos;

    //// end cp_vd_vs2_overlap_red////////////////////////////////////////////////
