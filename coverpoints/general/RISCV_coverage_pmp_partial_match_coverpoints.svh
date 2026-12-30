///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage Covergroups
//
// Copyright (C) : 2026 Harvey Mudd College, 10x Engineers, UET Lahore, Habib University
// SPDX-License-Identifier: Apache-2.0
// Description: Shared coverpoints for accesses that only partly match a PMP region
//
// Each PMP covergroup that includes this file crosses the coverpoints with its own privilege mode.
//
///////////////////////////////////////////

// cp_na4_boundary and cp_tor_boundary: an aligned ld or sd whose lower or upper word is the whole region of
// an L = {0, 1}, XWR = 111 entry. The entry matches only part of the access, so the access faults.
`ifdef UDB_MXLEN_64
  ld_sd_instr: coverpoint ins.current.insn {
    wildcard bins ld = {LD};
    wildcard bins sd = {SD};
  }
  `ifdef UDB_PMP_NA4_SUPPORTED
    pmp0cfg_na4_xwr111: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPCFG0)[7:0] {
      bins L0 = {8'h17};
      bins L1 = {8'h97};
    }
    // Access address minus the NA4 region base: 0 when the region is the lower word, -4 when the upper word
    na4_dword_half: coverpoint (64'(ins.current.eff_addr) - (64'(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPADDR0)) << 2)) {
      bins lower = {64'h0};
      bins upper = {64'hFFFF_FFFF_FFFF_FFFC};
    }
  `endif
  `ifdef UDB_PMP_TOR_SUPPORTED
    `ifdef UDB_PMP_GRANULARITY_2
      // Entry 1: TOR, XWR = 111; entry 0: OFF, no permissions, only the bottom of the region
      pmp1cfg_tor_xwr111: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPCFG0)[15:0] {
        bins L0 = {16'h0F00};
        bins L1 = {16'h8F00};
      }
      tor_4byte_region: coverpoint (64'(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPADDR1)) -
                                    64'(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPADDR0))) {
        bins one_word = {64'h1};
      }
      tor_dword_half: coverpoint (64'(ins.current.eff_addr) - (64'(get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPADDR0)) << 2)) {
        bins lower = {64'h0};
        bins upper = {64'hFFFF_FFFF_FFFF_FFFC};
      }
    `endif
  `endif
`endif
