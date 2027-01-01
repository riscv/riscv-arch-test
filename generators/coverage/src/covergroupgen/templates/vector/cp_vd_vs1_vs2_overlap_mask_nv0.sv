    //////////////////////////////////////////////////////////////////////////////////
    // cp_vd_vs1_vs2_overlap_mask_nv0
    //////////////////////////////////////////////////////////////////////////////////

    // mask vd is the lowest-numbered register of vs1 = vs2 (v0 is a mask operand)
    cp_vd_vs1_vs2_overlap_mask_nv0_vl: coverpoint vl_overlap_check(ins.hart, ins.issue, @EFFEW@) {
        wildcard bins one_reg  = {2'b?1}; // vl fits in one register of the wider group
        wildcard bins last_reg = {2'b1?}; // vl ends within the last register of the wider group
    }

    cp_vd_vs1_vs2_overlap_mask_nv0_single_lmul: coverpoint 3'(get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")) ^ 3'b100 {
        // LMULs whose wider group is one register, as 1/8 = 1, 1/4 = 2, 1/2 = 3, 1 = 4. LMUL is at least SEW/ELEN.
        `ifdef UDB_ELEN_64
            bins lmul[] = {[1+@EFFVSEW@:4]};
        `else
            bins lmul[] = {[2+@EFFVSEW@:4]};
        `endif
    }
    cp_vd_vs1_vs2_overlap_mask_nv0_single_reg: coverpoint ins.current.insn[11:7] iff (ins.current.insn[19:15] == ins.current.insn[24:20] && ins.current.insn[24:20] == ins.current.insn[11:7]) {
        bins v[] = {[1:31]};
    }
    cp_vd_vs1_vs2_overlap_mask_nv0_single: cross std_vec, cp_vd_vs1_vs2_overlap_mask_nv0_single_lmul, cp_vd_vs1_vs2_overlap_mask_nv0_single_reg;

    cp_vd_vs1_vs2_overlap_mask_nv0_lmul2_reg: coverpoint ins.current.insn[11:8]
        iff (ins.current.insn[11:7] % 2 == 0 && ins.current.insn[19:15] == ins.current.insn[24:20] && ins.current.insn[24:20] == ins.current.insn[11:7] && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") == 1) {
        bins group[] = {[1:15]};
    }
    cp_vd_vs1_vs2_overlap_mask_nv0_lmul2: cross std_vec, cp_vd_vs1_vs2_overlap_mask_nv0_vl, cp_vd_vs1_vs2_overlap_mask_nv0_lmul2_reg;

    cp_vd_vs1_vs2_overlap_mask_nv0_lmul4_reg: coverpoint ins.current.insn[11:9]
        iff (ins.current.insn[11:7] % 4 == 0 && ins.current.insn[19:15] == ins.current.insn[24:20] && ins.current.insn[24:20] == ins.current.insn[11:7] && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") == 2) {
        bins group[] = {[1:7]};
    }
    cp_vd_vs1_vs2_overlap_mask_nv0_lmul4: cross std_vec, cp_vd_vs1_vs2_overlap_mask_nv0_vl, cp_vd_vs1_vs2_overlap_mask_nv0_lmul4_reg;

    cp_vd_vs1_vs2_overlap_mask_nv0_lmul8_reg: coverpoint ins.current.insn[11:10]
        iff (ins.current.insn[11:7] % 8 == 0 && ins.current.insn[19:15] == ins.current.insn[24:20] && ins.current.insn[24:20] == ins.current.insn[11:7] && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") == 3) {
        bins group[] = {[1:3]};
    }
    cp_vd_vs1_vs2_overlap_mask_nv0_lmul8: cross std_vec, cp_vd_vs1_vs2_overlap_mask_nv0_vl, cp_vd_vs1_vs2_overlap_mask_nv0_lmul8_reg;

    //// end cp_vd_vs1_vs2_overlap_mask_nv0////////////////////////////////////////////////
