///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage Covergroups Initialization File
//
// Copyright (C) 2026 SiFive, Inc.
//
// SPDX-License-Identifier: Apache-2.0
//
////////////////////////////////////////////////////////////////////////////////////////////////

`ifndef EXCLUDE_SM
  `ifdef S_SUPPORTED
    Svukte_Sm_cg = new(); Svukte_Sm_cg.set_inst_name("obj_Svukte_Sm");
    Svukte_S_cg = new(); Svukte_S_cg.set_inst_name("obj_Svukte_S");
  `endif
  `ifdef H_SUPPORTED
    Svukte_H_cg = new(); Svukte_H_cg.set_inst_name("obj_Svukte_H");
  `endif
`endif
