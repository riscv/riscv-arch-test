    //////////////////////////////////////////////////////////////////////////////////
    // cp_vd_vs1_vs2_overlap_widen
    //////////////////////////////////////////////////////////////////////////////////

    // vd (EEW = 2*SEW) overlaps vs1 = vs2 (EEW = SEW) at its highest-numbered part
    cp_vd_vs1_vs2_overlap_widen_vl: coverpoint vl_overlap_check(ins.hart, ins.issue, 2*@EFFEW@) {
        wildcard bins one_reg  = {2'b?1}; // vl fits in one register of the wider group
        wildcard bins last_reg = {2'b1?}; // vl ends within the last register of the wider group
    }

    cp_vd_vs1_vs2_overlap_widen_lmul1_reg: coverpoint ins.current.insn[11:8]
        iff (ins.current.insn[11:7] % 2 == 0 && ins.current.insn[19:15] == ins.current.insn[24:20] && ins.current.insn[24:20] == ins.current.insn[11:7] + 1 && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") == 0) {
        bins group[] = {[0:15]};
    }
    cp_vd_vs1_vs2_overlap_widen_lmul1: cross std_vec, cp_vd_vs1_vs2_overlap_widen_vl, cp_vd_vs1_vs2_overlap_widen_lmul1_reg;

    cp_vd_vs1_vs2_overlap_widen_lmul2_reg: coverpoint ins.current.insn[11:9]
        iff (ins.current.insn[11:7] % 4 == 0 && ins.current.insn[19:15] == ins.current.insn[24:20] && ins.current.insn[24:20] == ins.current.insn[11:7] + 2 && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") == 1) {
        bins group[] = {[0:7]};
    }
    cp_vd_vs1_vs2_overlap_widen_lmul2: cross std_vec, cp_vd_vs1_vs2_overlap_widen_vl, cp_vd_vs1_vs2_overlap_widen_lmul2_reg;

    cp_vd_vs1_vs2_overlap_widen_lmul4_reg: coverpoint ins.current.insn[11:10]
        iff (ins.current.insn[11:7] % 8 == 0 && ins.current.insn[19:15] == ins.current.insn[24:20] && ins.current.insn[24:20] == ins.current.insn[11:7] + 4 && get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") == 2) {
        bins group[] = {[0:3]};
    }
    cp_vd_vs1_vs2_overlap_widen_lmul4: cross std_vec, cp_vd_vs1_vs2_overlap_widen_vl, cp_vd_vs1_vs2_overlap_widen_lmul4_reg;

    //// end cp_vd_vs1_vs2_overlap_widen////////////////////////////////////////////////
