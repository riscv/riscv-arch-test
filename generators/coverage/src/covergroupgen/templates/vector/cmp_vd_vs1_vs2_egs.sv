    //////////////////////////////////////////////////////////////////////////////////
    // cmp_vd_vs1_vs2_egs@EGS@
    //////////////////////////////////////////////////////////////////////////////////

    cmp_vd_vs1_vs2_egs@EGS@ : coverpoint ins.get_vr_reg(ins.current.vd)  iff (ins.current.vd == ins.current.vs1 & ins.current.vd == ins.current.vs2 & ins.trap == 0 )  {
        // Every vd = vs1 = vs2 that can hold an element group: LMUL * VLEN >= EGS * SEW
@EGW_IGNORE_BINS@
    }

        //// end cmp_vd_vs1_vs2_egs@EGS@////////////////////////////////////////////////
