    //////////////////////////////////////////////////////////////////////////////////
    // cp_vd_overlap_masked_vs2_vf4
    //////////////////////////////////////////////////////////////////////////////////

    // masked: vd (EEW = SEW) overlaps vs2 (EEW = SEW/4) at its highest-numbered part
    cp_vd_overlap_masked_vs2_vf4_lmul: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")
        iff (ins.current.insn[25] == 0 && ins.current.insn[24:20] == ins.current.insn[11:7] + (1 << get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")) * 3 / 4) {
        bins lmul[] = {[2:3]}; // vlmul
    }
    cp_vd_overlap_masked_vs2_vf4: cross std_vec, cp_vd_overlap_masked_vs2_vf4_lmul;

    //// end cp_vd_overlap_masked_vs2_vf4////////////////////////////////////////////////
