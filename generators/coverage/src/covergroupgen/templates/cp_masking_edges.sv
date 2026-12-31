    cp_masking_edges : coverpoint mask_edges_check(ins.hart, ins.issue, ins.prev.v_wdata[0])  iff (ins.trap == 0 & ins.current.vm == 0)  {
        // Edge values of v0 (vector mask register), where VLEN makes them distinct
        bins zero = {mask_zero};
        bins ones = {mask_ones};
@MASK_EDGE_BINS@
    }
