    //////////////////////////////////////////////////////////////////////////////////
    // cp_custom_indexed_overlap_eew16
    //
    // Index EEW = 16. Coverage for legal vd/vs2 register-group overlap per
    // V-spec register overlap rules:
    //   (a) EEW_dest == EEW_src           -> any overlap legal
    //   (b) EEW_dest <  EEW_src           -> overlap in LOWEST part of source group
    //   (c) EEW_dest >  EEW_src, EMUL_src>=1 -> overlap in HIGHEST part of destination group
    // For indexed loads: dest = vd (EEW=SEW), src = vs2 (EEW=16).
    // Bins enumerate only vd values aligned to the minimum legal EMUL_dest.
    //////////////////////////////////////////////////////////////////////////////////

    // SEW=32, EEW=16 -> rule (c). LMUL >= 2 -> vd aligned to 2.
    cp_custom_indexed_overlap_eew16_sew32 : coverpoint ins.get_vr_reg(ins.current.vd) iff (
        (get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul") < 4) &
        (ins.get_vr_reg(ins.current.vs2) > ins.get_vr_reg(ins.current.vd)) &
        (ins.get_vr_reg(ins.current.vs2) < ins.get_vr_reg(ins.current.vd) + (1 << get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VTYPE, "vlmul"))) &
        (ins.trap == 0) &
        (get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_VL) == `UDB_MXLEN'(get_vtype_vlmax(ins.hart, ins.issue, `SAMPLE_BEFORE)))
    ) {
        bins v0  = {v0};
        bins v2  = {v2};
        bins v4  = {v4};
        bins v6  = {v6};
        bins v8  = {v8};
        bins v10 = {v10};
        bins v12 = {v12};
        bins v14 = {v14};
        bins v16 = {v16};
        bins v18 = {v18};
        bins v20 = {v20};
        bins v22 = {v22};
        bins v24 = {v24};
        bins v26 = {v26};
        bins v28 = {v28};
        bins v30 = {v30};
    }

    //// end cp_custom_indexed_overlap_eew16////////////////////////////////////////////////
