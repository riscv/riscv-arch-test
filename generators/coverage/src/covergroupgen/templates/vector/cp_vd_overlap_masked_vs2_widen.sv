    //////////////////////////////////////////////////////////////////////////////////
    // cp_vd_overlap_masked_vs2_widen
    //////////////////////////////////////////////////////////////////////////////////

    // masked: vd (EEW = 2*SEW) overlaps vs2 (EEW = SEW) at its highest-numbered part
    cp_vd_overlap_masked_vs2_widen_lmul: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")
        iff (ins.current.insn[25] == 0 && ins.current.insn[24:20] == ins.current.insn[11:7] + (1 << get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul"))) {
        bins lmul[] = {[0:2]}; // vlmul
    }
    cp_vd_overlap_masked_vs2_widen: cross std_vec, cp_vd_overlap_masked_vs2_widen_lmul;

    //// end cp_vd_overlap_masked_vs2_widen////////////////////////////////////////////////
