    //////////////////////////////////////////////////////////////////////////////////
    // cp_vd_overlap_masked_vs2_vf8
    //////////////////////////////////////////////////////////////////////////////////

    // masked: vd (EEW = SEW) overlaps vs2 (EEW = SEW/8) at its highest-numbered part
    cp_vd_overlap_masked_vs2_vf8_lmul: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul")
        iff (ins.current.insn[25] == 0 && ins.current.insn[24:20] == ins.current.insn[11:7] + 7) {
        bins lmul[] = {[3:3]}; // vlmul
    }
    cp_vd_overlap_masked_vs2_vf8: cross std_vec, cp_vd_overlap_masked_vs2_vf8_lmul;

    //// end cp_vd_overlap_masked_vs2_vf8////////////////////////////////////////////////
