///////////////////////////////////////////
//
// RISC-V Architectural Functional Coverage Covergroups
//
// Copyright (C) 2024 Harvey Mudd College, 10x Engineers, UET Lahore, Habib University
//
// SPDX-License-Identifier: Apache-2.0
//
////////////////////////////////////////////////////////////////////////////////////////////////

`define COVER_PMP

// pmpaddr bits that don't depend on test code size (PMP_PMPADDR_LOWMASK) and read the same with the entry OFF or
// NAPOT. With G = UDB_PMP_GRANULARITY - 2 >= 1, OFF reads pmpaddr[G-1:0] as 0 and NAPOT reads pmpaddr[G-2:0] as 1s.
// The tests write pmpaddr while the entry is OFF and set A later, which logs no new pmpaddr value.
`define PMP_PMPADDR_GRAINMASK (`PMP_PMPADDR_LOWMASK & `READ_ZERO_MASK)

// TOR twins. Each test that checks a feature with a NAPOT region has a twin, run when TOR is supported,
// that bounds the same bytes with a TOR entry i: pmpaddr[i-1] holds the region's base and pmpaddr[i]
// its top. pmp_tor_entry returns the lowest-numbered such entry, the one that decides an access to the
// region, or 0 when there is none. pmpaddr values are compared on the PMP_PMPADDR_GRAINMASK bits (TOR
// entries, like OFF ones, read bits G-1:0 of pmpaddr as zero).
`define PMP_TOR_TWIN_BASE (`PMP_NAPOT_REGION_START >> 2)
`define PMP_TOR_TWIN_TOP ((`PMP_NAPOT_REGION_START + `g_napot) >> 2)
// Zaamo and Zalrsc place their region at PMP_SPECIAL_REGION_START
`define PMP_TOR_SPECIAL_BASE (`PMP_SPECIAL_REGION_START >> 2)
`define PMP_TOR_SPECIAL_TOP ((`PMP_SPECIAL_REGION_START + `g_napot) >> 2)
// The highest entry a TOR twin uses: pmpaddr[background - 1] is the bottom of a TOR background entry.
// The Sm walks stop at entry 13, below the background entry of a 16-entry PMP.
`define PMP_TOR_TOP_ENTRY (`UDB_NUM_USABLE_PMP_ENTRIES - 3)
`define PMP_TOR_WALK_TOP ((`PMP_TOR_TOP_ENTRY < 13) ? `PMP_TOR_TOP_ENTRY : 13)

function automatic int pmp_tor_entry(logic [7:0] pmpcfg [63:0], logic [`UDB_MXLEN-1:0] pmpaddr [62:0],
                                     logic [`UDB_MXLEN-1:0] base, logic [`UDB_MXLEN-1:0] top);
  for (int i = 1; i < 63; i++) begin
    if (pmpcfg[i][4:3] == 2'b01 &&
        (pmpaddr[i-1] & `PMP_PMPADDR_GRAINMASK) == (base & `PMP_PMPADDR_GRAINMASK) &&
        (pmpaddr[i] & `PMP_PMPADDR_GRAINMASK) == (top & `PMP_PMPADDR_GRAINMASK))
      return i;
  end
  return 0;
endfunction

// The configuration of the entry pmp_tor_entry returns, or 0 when there is none
function automatic logic [7:0] pmp_tor_cfg(logic [7:0] pmpcfg [63:0], logic [`UDB_MXLEN-1:0] pmpaddr [62:0],
                                           logic [`UDB_MXLEN-1:0] base, logic [`UDB_MXLEN-1:0] top);
  int entry = pmp_tor_entry(pmpcfg, pmpaddr, base, top);
  return (entry == 0) ? 8'h00 : pmpcfg[entry];
endfunction

`ifndef PMP_HAS_SV
  `ifdef SV32_SUPPORTED
    `define PMP_HAS_SV
  `elsif SV39_SUPPORTED
    `define PMP_HAS_SV
  `endif
`endif

`ifdef CBO_SUPPORTED
  `define PMP_HAS_ZICBO
`elsif ZICBOP_SUPPORTED
  `define PMP_HAS_ZICBO
`endif

`ifdef PMP_HAS_SV
  `ifdef CBO_SUPPORTED
    `define PMP_COVER_SVZICBO
  `endif
`endif

// PMP_HSvZicbo needs a NAPOT entry, or a TOR entry, the size of the 4 KiB test page (a grain of at most 4 KiB) below
// the background entry
`ifdef UDB_PMP_NAPOT_SUPPORTED
  `define PMP_HSVZICBO_AMODE
`elsif UDB_PMP_TOR_SUPPORTED
  `define PMP_HSVZICBO_AMODE
`endif
`ifdef H_SUPPORTED
  `ifdef CBO_SUPPORTED
    `ifdef PMP_HSVZICBO_AMODE
      `ifdef UDB_PMP_GRANULARITY_2
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_3
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_4
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_5
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_6
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_7
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_8
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_9
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_10
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_11
        `define PMP_COVER_HSVZICBO
      `elsif UDB_PMP_GRANULARITY_12
        `define PMP_COVER_HSVZICBO
      `endif
      `ifdef UDB_NUM_PMP_ENTRIES_0
        `undef PMP_COVER_HSVZICBO
      `elsif UDB_NUM_PMP_ENTRIES_1
        `undef PMP_COVER_HSVZICBO
      `endif
    `endif
  `endif
`endif


`ifndef UDB_PMP_NA4_SUPPORTED
  `define PMP_A_MODE_UNSUPPORTED
`elsif UDB_PMP_TOR_SUPPORTED
  `ifndef UDB_PMP_NAPOT_SUPPORTED
    `define PMP_A_MODE_UNSUPPORTED
  `endif
`else
  `define PMP_A_MODE_UNSUPPORTED
`endif

`ifdef ZILX_SUPPORTED
covergroup PMP_Zilx_cg with function sample(ins_t ins,logic [7:0] pmpcfg [63:0],logic [14:0] pmp_hit);
  option.per_instance = 0;
  `include  "general/RISCV_coverage_standard_coverpoints.svh"

  // The NAPOT region keeps every indexed-load width naturally aligned.
  addr_in_napot_region: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};
  }

  read_instr: coverpoint ins.current.insn {
    `include "general/RISCV_coverage_zilx_loads.svh"
  }


  legal_lxwr: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins cfg_l000 = {54'b????????????????????????????????????????10011000_100000};
    wildcard bins cfg_l001 = {54'b????????????????????????????????10011001????????_?10000};
    wildcard bins cfg_l011 = {54'b????????????????????????10011011????????????????_??1000};
    wildcard bins cfg_l100 = {54'b????????????????10011100????????????????????????_???100};
    wildcard bins cfg_l101 = {54'b????????10011101????????????????????????????????_????10};
    wildcard bins cfg_l111 = {54'b10011111????????????????????????????????????????_?????1};
  }


  cp_cfg_R: cross priv_mode_m, legal_lxwr, read_instr, addr_in_napot_region;

endgroup

function void pmp_Zilx_sample(int hart, int issue, ins_t ins);

  logic [7:0] pmpcfg [63:0];
  logic [`UDB_MXLEN-1:0] pmpaddr [62:0];
  logic [14:0] pmp_hit;   // for first 15 Regions

  `ifdef UDB_MXLEN_32
    // Each pmpcfg CSR holds 4 region configs in 32-bit (4x 8-bit)
    for (int i = 0; i < 16; i++) begin
      logic [31:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(i));
      pmpcfg[i*4 + 0] = cfg_word[7:0];
      pmpcfg[i*4 + 1] = cfg_word[15:8];
      pmpcfg[i*4 + 2] = cfg_word[23:16];
      pmpcfg[i*4 + 3] = cfg_word[31:24];
    end
  `elsif UDB_MXLEN_64
    // Each pmpcfg CSR holds 8 region configs in 64-bit (8x 8-bit)
    for (int i = 0; i < 8; i++) begin
      logic [63:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(2*i));
      pmpcfg[i*8 + 0] = cfg_word[7:0];
      pmpcfg[i*8 + 1] = cfg_word[15:8];
      pmpcfg[i*8 + 2] = cfg_word[23:16];
      pmpcfg[i*8 + 3] = cfg_word[31:24];
      pmpcfg[i*8 + 4] = cfg_word[39:32];
      pmpcfg[i*8 + 5] = cfg_word[47:40];
      pmpcfg[i*8 + 6] = cfg_word[55:48];
      pmpcfg[i*8 + 7] = cfg_word[63:56];
    end
  `endif

  for (int j = 0; j < 63; j++) begin
    pmpaddr[j] = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0 + 12'(j));
  end

  for (int k = 0; k < 15; k++) begin  // Check for first 15 PMP regions
    pmp_hit[k] = ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK)) || ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`NON_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK));
  end

  PMP_Zilx_cg.sample(ins, pmpcfg, pmp_hit);
endfunction
`endif
`ifdef F_SUPPORTED
covergroup PMP_F_cg with function sample(ins_t ins,logic [7:0] pmpcfg [63:0],logic [14:0] pmp_hit, logic [7:0] tor_cfg);
  option.per_instance = 0;
  `include  "general/RISCV_coverage_standard_coverpoints.svh"

  // The test places its NAPOT region at PMP_NAPOT_REGION_START, which is g_napot-aligned, so the
  // fld/fsd probes are naturally aligned at every grain.
  addr_in_napot_region: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};
  }

  read_fp_instr: coverpoint ins.current.insn {
  `ifdef ZFHMIN_SUPPORTED
    wildcard bins flh = {FLH};
  `endif
    wildcard bins flw = {FLW};
  `ifdef D_SUPPORTED
    wildcard bins fld = {FLD};
  `endif
  }

  write_fp_instr: coverpoint ins.current.insn {
  `ifdef ZFHMIN_SUPPORTED
    wildcard bins fsh = {FSH};
  `endif
    wildcard bins fsw = {FSW};
  `ifdef D_SUPPORTED
    wildcard bins fsd = {FSD};
  `endif
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  legal_lxwr: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins cfg_l000 = {54'b????????????????????????????????????????10011000_100000};
    wildcard bins cfg_l001 = {54'b????????????????????????????????10011001????????_?10000};
    wildcard bins cfg_l011 = {54'b????????????????????????10011011????????????????_??1000};
    wildcard bins cfg_l100 = {54'b????????????????10011100????????????????????????_???100};
    wildcard bins cfg_l101 = {54'b????????10011101????????????????????????????????_????10};
    wildcard bins cfg_l111 = {54'b10011111????????????????????????????????????????_?????1};
  }
  `endif

  fs_mstatus: coverpoint (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MSTATUS, "fs")[1:0]!=0) {
    bins non_zero = {1};
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_R: cross priv_mode_m, fs_mstatus, legal_lxwr, read_fp_instr, addr_in_napot_region;
    cp_cfg_W: cross priv_mode_m, fs_mstatus, legal_lxwr, write_fp_instr, addr_in_napot_region;
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    // TOR twin: the deciding entry is a locked TOR region over the same bytes
    legal_lxwr_tor: coverpoint tor_cfg {
      bins cfg_l000 = {8'b10001000};
      bins cfg_l001 = {8'b10001001};
      bins cfg_l011 = {8'b10001011};
      bins cfg_l100 = {8'b10001100};
      bins cfg_l101 = {8'b10001101};
      bins cfg_l111 = {8'b10001111};
    }
    cp_cfg_R_tor: cross priv_mode_m, fs_mstatus, legal_lxwr_tor, read_fp_instr, addr_in_napot_region;
    cp_cfg_W_tor: cross priv_mode_m, fs_mstatus, legal_lxwr_tor, write_fp_instr, addr_in_napot_region;
  `endif

endgroup

function void pmp_F_sample(int hart, int issue, ins_t ins);

  logic [7:0] pmpcfg [63:0];
  logic [`UDB_MXLEN-1:0] pmpaddr [62:0];
  logic [14:0] pmp_hit;   // for first 15 Regions

  `ifdef UDB_MXLEN_32
    // Each pmpcfg CSR holds 4 region configs in 32-bit (4x 8-bit)
    for (int i = 0; i < 16; i++) begin
      logic [31:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(i));
      pmpcfg[i*4 + 0] = cfg_word[7:0];
      pmpcfg[i*4 + 1] = cfg_word[15:8];
      pmpcfg[i*4 + 2] = cfg_word[23:16];
      pmpcfg[i*4 + 3] = cfg_word[31:24];
    end
  `elsif UDB_MXLEN_64
    // Each pmpcfg CSR holds 8 region configs in 64-bit (8x 8-bit)
    for (int i = 0; i < 8; i++) begin
      logic [63:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(2*i));
      pmpcfg[i*8 + 0] = cfg_word[7:0];
      pmpcfg[i*8 + 1] = cfg_word[15:8];
      pmpcfg[i*8 + 2] = cfg_word[23:16];
      pmpcfg[i*8 + 3] = cfg_word[31:24];
      pmpcfg[i*8 + 4] = cfg_word[39:32];
      pmpcfg[i*8 + 5] = cfg_word[47:40];
      pmpcfg[i*8 + 6] = cfg_word[55:48];
      pmpcfg[i*8 + 7] = cfg_word[63:56];
    end
  `endif

  for (int j = 0; j < 63; j++) begin
    pmpaddr[j] = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0 + 12'(j));
  end

  for (int k = 0; k < 15; k++) begin  // Check for first 15 PMP regions
    pmp_hit[k] = ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK)) || ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`NON_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK));
  end

  PMP_F_cg.sample(ins, pmpcfg, pmp_hit, pmp_tor_cfg(pmpcfg, pmpaddr, `PMP_TOR_TWIN_BASE, `PMP_TOR_TWIN_TOP));
endfunction
`endif

`ifdef S_SUPPORTED
covergroup PMP_S_cg with function sample(ins_t ins, logic [16*`UDB_MXLEN-1:0] pack_pmpaddr, logic [31:0] pmpcfg_a, [7:0] pmpcfg [63:0], logic [14:0] pmp_hit, logic [7:0] tor_cfg);
  option.per_instance = 0;
  `include  "general/RISCV_coverage_standard_coverpoints.svh"

  addr_in_region: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};
  }

  // Bins are relative to PMP_NAPOT_REGION_START (not PMP_REGION_START): the actual
  // NAPOT region-under-test sits g_napot-aligned to avoid swallowing the return-pad
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  addr_offset_napot: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_base      = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};                // Access exactly at the region base
    bins below_base   = {(`PMP_NAPOT_REGION_START - 4) & `PMP_ADDR_LOWMASK};            // Access 4 bytes below the region
    bins just_inside  = {(`PMP_NAPOT_REGION_START + 4) & `PMP_ADDR_LOWMASK};            // Access 4 bytes into the region
    bins highest_word = {(`PMP_NAPOT_REGION_START + `g_napot - 4) & `PMP_ADDR_LOWMASK}; // Access at the last word in region
    bins just_beyond  = {(`PMP_NAPOT_REGION_START + `g_napot) & `PMP_ADDR_LOWMASK};     // Access exactly at the end of the region
  }
  `endif

  addr_offset_na4: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_base     = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};      // Access exactly at the region base
    bins below_base  = {(`PMP_REGION_START - 4) & `PMP_ADDR_LOWMASK};  // Access below region base
    bins beyond_top  = {(`PMP_REGION_START + 4) & `PMP_ADDR_LOWMASK};  // Access beyond top of region
  }

  `ifdef UDB_PMP_TOR_SUPPORTED
    // if range is from `PMP_REGION_START to `PMP_REGION_START + `g
    addr_offset_tor: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins at_base      = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};              // Access exactly at the region base
      bins below_base   = {(`PMP_REGION_START - 4) & `PMP_ADDR_LOWMASK};          // Access 4 bytes below the base
      bins at_top       = {(`PMP_REGION_START + `g_tor) & `PMP_ADDR_LOWMASK};     // Access exactly at top of range
      bins highest_word = {(`PMP_REGION_START + `g_tor - 4) & `PMP_ADDR_LOWMASK}; // Access at the last word in region
    }
  `endif

  exec_instr: coverpoint ins.current.insn {
    wildcard bins jalr = {JALR};
  }

  read_instr: coverpoint ins.current.insn {
    wildcard bins lb  = {LB};
    wildcard bins lbu = {LBU};
    wildcard bins lh  = {LH};
    wildcard bins lhu = {LHU};
    wildcard bins lw  = {LW};
    `ifdef UDB_MXLEN_64
      wildcard bins lwu = {LWU};
      wildcard bins ld  = {LD};
    `endif
  }
  read_instr_lw: coverpoint ins.current.insn {
    wildcard bins lw  = {LW};
  }

  write_instr: coverpoint ins.current.insn {
    wildcard bins sb = {SB};
    wildcard bins sh = {SH};
    wildcard bins sw = {SW};
    `ifdef UDB_MXLEN_64
      wildcard bins sd = {SD};
    `endif
  }

  write_instr_sw: coverpoint ins.current.insn {
    wildcard bins sw = {SW};
  }

//-------------------------------------------------------

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  standard_region: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0) & `PMP_PMPADDR_GRAINMASK) {
    bins standard_region = {`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK};
  }
  `endif

  // Accesses to a NAPOT region that the tests place at PMP_NAPOT_REGION_START (cp_cfg_X/R/W and
  // cp_mprv_*). That base is g_napot-aligned, so the 8-byte ld/sd probes are naturally aligned at
  // every grain; PMP_REGION_START is only 4-byte aligned at PMP_GRANULARITY 2.
  addr_in_napot_region: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  legal_lxwr: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins cfg_1000 = {54'b????????????????????????????????????????10011000_100000};
    wildcard bins cfg_1001 = {54'b????????????????????????????????10011001????????_?10000};
    wildcard bins cfg_1011 = {54'b????????????????????????10011011????????????????_??1000};
    wildcard bins cfg_1100 = {54'b????????????????10011100????????????????????????_???100};
    wildcard bins cfg_1101 = {54'b????????10011101????????????????????????????????_????10};
    wildcard bins cfg_1111 = {54'b10011111????????????????????????????????????????_?????1};
    wildcard bins cfg_0000 = {54'b????????????????????????????????????????00011000_100000};
    wildcard bins cfg_0001 = {54'b????????????????????????????????00011001????????_?10000};
    wildcard bins cfg_0011 = {54'b????????????????????????00011011????????????????_??1000};
    wildcard bins cfg_0100 = {54'b????????????????00011100????????????????????????_???100};
    wildcard bins cfg_0101 = {54'b????????00011101????????????????????????????????_????10};
    wildcard bins cfg_0111 = {54'b00011111????????????????????????????????????????_?????1};
  }
  `endif


  pmpaddr_entries: coverpoint ins.current.insn[31:20] {
    bins pmpaddr0   = {CSR_PMPADDR0};
    bins pmpaddr1   = {CSR_PMPADDR1};
    bins pmpaddr2   = {CSR_PMPADDR2};
    bins pmpaddr3   = {CSR_PMPADDR3};
    bins pmpaddr4   = {CSR_PMPADDR4};
    bins pmpaddr5   = {CSR_PMPADDR5};
    bins pmpaddr6   = {CSR_PMPADDR6};
    bins pmpaddr7   = {CSR_PMPADDR7};
    bins pmpaddr8   = {CSR_PMPADDR8};
    bins pmpaddr9   = {CSR_PMPADDR9};
    bins pmpaddr10  = {CSR_PMPADDR10};
    bins pmpaddr11  = {CSR_PMPADDR11};
    bins pmpaddr12  = {CSR_PMPADDR12};
    bins pmpaddr13  = {CSR_PMPADDR13};
    bins pmpaddr14  = {CSR_PMPADDR14};
    bins pmpaddr15  = {CSR_PMPADDR15};
    bins pmpaddr16  = {CSR_PMPADDR16};
    bins pmpaddr17  = {CSR_PMPADDR17};
    bins pmpaddr18  = {CSR_PMPADDR18};
    bins pmpaddr19  = {CSR_PMPADDR19};
    bins pmpaddr20  = {CSR_PMPADDR20};
    bins pmpaddr21  = {CSR_PMPADDR21};
    bins pmpaddr22  = {CSR_PMPADDR22};
    bins pmpaddr23  = {CSR_PMPADDR23};
    bins pmpaddr24  = {CSR_PMPADDR24};
    bins pmpaddr25  = {CSR_PMPADDR25};
    bins pmpaddr26  = {CSR_PMPADDR26};
    bins pmpaddr27  = {CSR_PMPADDR27};
    bins pmpaddr28  = {CSR_PMPADDR28};
    bins pmpaddr29  = {CSR_PMPADDR29};
    bins pmpaddr30  = {CSR_PMPADDR30};
    bins pmpaddr31  = {CSR_PMPADDR31};
    bins pmpaddr32  = {CSR_PMPADDR32};
    bins pmpaddr33  = {CSR_PMPADDR33};
    bins pmpaddr34  = {CSR_PMPADDR34};
    bins pmpaddr35  = {CSR_PMPADDR35};
    bins pmpaddr36  = {CSR_PMPADDR36};
    bins pmpaddr37  = {CSR_PMPADDR37};
    bins pmpaddr38  = {CSR_PMPADDR38};
    bins pmpaddr39  = {CSR_PMPADDR39};
    bins pmpaddr40  = {CSR_PMPADDR40};
    bins pmpaddr41  = {CSR_PMPADDR41};
    bins pmpaddr42  = {CSR_PMPADDR42};
    bins pmpaddr43  = {CSR_PMPADDR43};
    bins pmpaddr44  = {CSR_PMPADDR44};
    bins pmpaddr45  = {CSR_PMPADDR45};
    bins pmpaddr46  = {CSR_PMPADDR46};
    bins pmpaddr47  = {CSR_PMPADDR47};
    bins pmpaddr48  = {CSR_PMPADDR48};
    bins pmpaddr49  = {CSR_PMPADDR49};
    bins pmpaddr50  = {CSR_PMPADDR50};
    bins pmpaddr51  = {CSR_PMPADDR51};
    bins pmpaddr52  = {CSR_PMPADDR52};
    bins pmpaddr53  = {CSR_PMPADDR53};
    bins pmpaddr54  = {CSR_PMPADDR54};
    bins pmpaddr55  = {CSR_PMPADDR55};
    bins pmpaddr56  = {CSR_PMPADDR56};
    bins pmpaddr57  = {CSR_PMPADDR57};
    bins pmpaddr58  = {CSR_PMPADDR58};
    bins pmpaddr59  = {CSR_PMPADDR59};
    bins pmpaddr60  = {CSR_PMPADDR60};
    bins pmpaddr61  = {CSR_PMPADDR61};
    bins pmpaddr62  = {CSR_PMPADDR62};
    bins pmpaddr63  = {CSR_PMPADDR63};
  }

  pmpcfg_entries: coverpoint ins.current.insn[31:20] {
    bins pmpcfg0   = {CSR_PMPCFG0};
    bins pmpcfg1   = {CSR_PMPCFG1};
    bins pmpcfg2   = {CSR_PMPCFG2};
    bins pmpcfg3   = {CSR_PMPCFG3};
    bins pmpcfg4   = {CSR_PMPCFG4};
    bins pmpcfg5   = {CSR_PMPCFG5};
    bins pmpcfg6   = {CSR_PMPCFG6};
    bins pmpcfg7   = {CSR_PMPCFG7};
    bins pmpcfg8   = {CSR_PMPCFG8};
    bins pmpcfg9   = {CSR_PMPCFG9};
    bins pmpcfg10  = {CSR_PMPCFG10};
    bins pmpcfg11  = {CSR_PMPCFG11};
    bins pmpcfg12  = {CSR_PMPCFG12};
    bins pmpcfg13  = {CSR_PMPCFG13};
    bins pmpcfg14  = {CSR_PMPCFG14};
    bins pmpcfg15  = {CSR_PMPCFG15};
  }

  mode_switch: coverpoint ins.current.insn {
    bins mret = {MRET};
  }

  csrrw: coverpoint ins.current.insn {
    wildcard bins csrrw  = {CSRRW};
  }

  mprv_mstatus: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mprv")[0]{}

  mpp_mstatus: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0] {
    bins S_mode = {2'b01};
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  lxwr: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0] {
    bins cfg_1000 = {8'b10011000};
    bins cfg_1111 = {8'b10011111};
    bins cfg_0000 = {8'b00011000};
    bins cfg_0111 = {8'b00011111};
  }
  `endif

  // pmpcfg_i.L = 0, pmpcfg_i.A = OFF, pmpcfg_i.XWR = 000, pmpaddr_i = all 1s
  cfg_A_off: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0],get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0)} {
    bins region_off = {8'b00000000,{(`EFFECTIVE_PMPADDR + 1){1'b1}}};
  }

  // pmpcfg_i.L = 0, pmpcfg_i.A = NAPOT, all legal pmpcfg_i.XWR, pmpaddr_i = `STANDARD_REGION
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  cfg_A_napot: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins napot_lwxr_0000 = {54'b????????????????????????????????????????00011000_100000};
    wildcard bins napot_lwxr_0001 = {54'b????????????????????????????????00011001????????_?10000};
    wildcard bins napot_lwxr_0011 = {54'b????????????????????????00011011????????????????_??1000};
    wildcard bins napot_lwxr_0100 = {54'b????????????????00011100????????????????????????_???100};
    wildcard bins napot_lwxr_0101 = {54'b????????00011101????????????????????????????????_????10};
    wildcard bins napot_lwxr_0111 = {54'b00011111????????????????????????????????????????_?????1};
  }
  `endif

  `ifdef UDB_PMP_NA4_SUPPORTED
    // pmpcfg_i.L = 0, pmpcfg_i.A = NA4, all legal pmpcfg_i.XWR, pmpaddr_i = `NON_STANDARD_REGION
    cfg_A_na4: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
      wildcard bins na4_lwxr_0000 = {54'b????????????????????????????????????????00010000_100000};
      wildcard bins na4_lwxr_0001 = {54'b????????????????????????????????00010001????????_?10000};
      wildcard bins na4_lwxr_0011 = {54'b????????????????????????00010011????????????????_??1000};
      wildcard bins na4_lwxr_0100 = {54'b????????????????00010100????????????????????????_???100};
      wildcard bins na4_lwxr_0101 = {54'b????????00010101????????????????????????????????_????10};
      wildcard bins na4_lwxr_0111 = {54'b00010111????????????????????????????????????????_?????1};
    }
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    // pmpcfg_i.L = 0, pmpcfg_i.A = TOR, all legal pmpcfg_i.XWR, pmpaddr_i = `NON_STANDARD_REGION + `g, pmpaddr_i-1 = `NON_STANDARD_REGION
    // Each half of the six encodings uses entries 5, 3 and 1.
    cfg_A_tor: coverpoint {pmpcfg[1],pmpcfg[3],pmpcfg[5],pmp_hit[5:0]} {
      wildcard bins tor_lwxr_0000 = {30'b????????????????00001000_?10000};
      wildcard bins tor_lwxr_0001 = {30'b????????00001001????????_???100};
      wildcard bins tor_lwxr_0011 = {30'b00001011????????????????_?????1};
      wildcard bins tor_lwxr_0100 = {30'b????????????????00001100_?10000};
      wildcard bins tor_lwxr_0101 = {30'b????????00001101????????_???100};
      wildcard bins tor_lwxr_0111 = {30'b00001111????????????????_?????1};
    }
  `endif

//-------------------------------------------------------

  `ifdef UDB_PMP_TOR_SUPPORTED
    // TOR twins: the deciding entry is a TOR region over the same bytes as the NAPOT tests' region
    legal_lxwr_tor: coverpoint tor_cfg {
      bins cfg_1000 = {8'b10001000};
      bins cfg_1001 = {8'b10001001};
      bins cfg_1011 = {8'b10001011};
      bins cfg_1100 = {8'b10001100};
      bins cfg_1101 = {8'b10001101};
      bins cfg_1111 = {8'b10001111};
      bins cfg_0000 = {8'b00001000};
      bins cfg_0001 = {8'b00001001};
      bins cfg_0011 = {8'b00001011};
      bins cfg_0100 = {8'b00001100};
      bins cfg_0101 = {8'b00001101};
      bins cfg_0111 = {8'b00001111};
    }
    // cp_mprv_*_tor: entry 1, L = {0, 1}, XWR = {000, 111}
    lxwr_tor: coverpoint tor_cfg {
      bins cfg_1000 = {8'b10001000};
      bins cfg_1111 = {8'b10001111};
      bins cfg_0000 = {8'b00001000};
      bins cfg_0111 = {8'b00001111};
    }
    cp_cfg_X_tor: cross priv_mode_s, legal_lxwr_tor, exec_instr, addr_in_napot_region ;
    cp_cfg_R_tor: cross priv_mode_s, legal_lxwr_tor, read_instr, addr_in_napot_region ;
    cp_cfg_W_tor: cross priv_mode_s, legal_lxwr_tor, write_instr, addr_in_napot_region ;
    cp_mprv_tor_jalr: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr_tor, exec_instr, addr_in_napot_region ;
    cp_mprv_tor_lw: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr_tor, read_instr_lw, addr_in_napot_region ;
    cp_mprv_tor_sw: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr_tor, write_instr_sw, addr_in_napot_region ;
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_X: cross priv_mode_s, legal_lxwr, exec_instr, addr_in_napot_region ;
    cp_cfg_R: cross priv_mode_s, legal_lxwr, read_instr, addr_in_napot_region ;
    cp_cfg_W: cross priv_mode_s, legal_lxwr, write_instr, addr_in_napot_region ;
  `endif

  cp_cfg_A_off_jalr: cross priv_mode_s, cfg_A_off, exec_instr, addr_in_region ;
  cp_cfg_A_off_lw: cross priv_mode_s, cfg_A_off, read_instr_lw, addr_in_region ;
  cp_cfg_A_off_sw: cross priv_mode_s, cfg_A_off, write_instr_sw, addr_in_region ;

  // Access at start of region, start - 4, start + 4, highest word in region, just beyond top of the region
  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_A_napot_jalr: cross priv_mode_s, cfg_A_napot, exec_instr, addr_offset_napot ;
    cp_cfg_A_napot_lw: cross priv_mode_s, cfg_A_napot, read_instr_lw, addr_offset_napot ;
    cp_cfg_A_napot_sw: cross priv_mode_s, cfg_A_napot, write_instr_sw, addr_offset_napot ;
  `endif

  `ifdef UDB_PMP_NA4_SUPPORTED
    // Access at start of address, that address - 4, just beyond top of the region.
    cp_cfg_A_na4_jalr: cross priv_mode_s, cfg_A_na4, exec_instr, addr_offset_na4 ;
    cp_cfg_A_na4_lw: cross priv_mode_s, cfg_A_na4, read_instr_lw, addr_offset_na4 ;
    cp_cfg_A_na4_sw: cross priv_mode_s, cfg_A_na4, write_instr_sw, addr_offset_na4 ;
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    // Access at address, address-4, address-g, address-g-4.
    cp_cfg_A_tor_jalr: cross priv_mode_s, cfg_A_tor, exec_instr, addr_offset_tor ;
    cp_cfg_A_tor_lw: cross priv_mode_s, cfg_A_tor, read_instr_lw, addr_offset_tor ;
    cp_cfg_A_tor_sw: cross priv_mode_s, cfg_A_tor, write_instr_sw, addr_offset_tor ;
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_mprv_jalr: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr, exec_instr, standard_region, addr_in_napot_region ;
    cp_mprv_lw: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr, read_instr_lw, standard_region, addr_in_napot_region ;
    cp_mprv_sw: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr, write_instr_sw, standard_region, addr_in_napot_region ;
  `endif

  cp_pmpaddr_access_s: cross priv_mode_s, csrrw, pmpaddr_entries ;
  cp_pmpcfg_access_s: cross priv_mode_s, csrrw, pmpcfg_entries ;

  `include "general/RISCV_coverage_pmp_partial_match_coverpoints.svh"
  `ifdef UDB_MXLEN_64
    `ifdef UDB_PMP_NA4_SUPPORTED
      cp_na4_boundary: cross priv_mode_s, pmp0cfg_na4_xwr111, na4_dword_half, ld_sd_instr;
    `endif
    `ifdef UDB_PMP_TOR_SUPPORTED
      `ifdef UDB_PMP_GRANULARITY_2
        cp_tor_boundary: cross priv_mode_s, pmp1cfg_tor_xwr111, tor_4byte_region, tor_dword_half, ld_sd_instr;
      `endif
    `endif
  `endif

endgroup

function void pmp_S_sample(int hart, int issue, ins_t ins);

  logic [16*`UDB_MXLEN-1:0] pack_pmpaddr;
  logic [31:0] pmpcfg_a;      // for first 15 Regions
  logic [7:0] pmpcfg [63:0];
  logic [`UDB_MXLEN-1:0] pmpaddr [62:0];
  logic [14:0] pmp_hit;

  `ifdef UDB_MXLEN_32
    // Each pmpcfg CSR holds 4 region configs in 32-bit (4x 8-bit)
    for (int i = 0; i < 16; i++) begin
      logic [31:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(i));
      pmpcfg[i*4 + 0] = cfg_word[7:0];
      pmpcfg[i*4 + 1] = cfg_word[15:8];
      pmpcfg[i*4 + 2] = cfg_word[23:16];
      pmpcfg[i*4 + 3] = cfg_word[31:24];
    end
  `elsif UDB_MXLEN_64
    // Each pmpcfg CSR holds 8 region configs in 64-bit (8x 8-bit)
    for (int i = 0; i < 8; i++) begin
      logic [63:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(2*i));
      pmpcfg[i*8 + 0] = cfg_word[7:0];
      pmpcfg[i*8 + 1] = cfg_word[15:8];
      pmpcfg[i*8 + 2] = cfg_word[23:16];
      pmpcfg[i*8 + 3] = cfg_word[31:24];
      pmpcfg[i*8 + 4] = cfg_word[39:32];
      pmpcfg[i*8 + 5] = cfg_word[47:40];
      pmpcfg[i*8 + 6] = cfg_word[55:48];
      pmpcfg[i*8 + 7] = cfg_word[63:56];
    end
  `endif

  for (int j = 0; j < 63; j++) begin
    pmpaddr[j] = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0 + 12'(j));
  end

  for (int k = 0; k < 15; k++) begin  // Check for first 15 PMP regions
    pmp_hit[k] = ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK)) || ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`NON_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK));
  end

  pack_pmpaddr = { get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR15)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR14)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR13)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR12)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR11)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR10)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR9)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR8)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR7)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR6)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR5)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR4)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR3)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR2)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR1)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0)
                };

  `ifdef UDB_MXLEN_32
    pmpcfg_a =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp15cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp14cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp13cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp12cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp7cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp6cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp5cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp4cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_a")[1:0]
          };
  `endif
  `ifdef UDB_MXLEN_64
    pmpcfg_a =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp15cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp14cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp13cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp12cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp7cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp6cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp5cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp4cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_a")[1:0]
          };
  `endif
  PMP_S_cg.sample(ins, pack_pmpaddr, pmpcfg_a, pmpcfg, pmp_hit,
                     pmp_tor_cfg(pmpcfg, pmpaddr, `PMP_TOR_TWIN_BASE, `PMP_TOR_TWIN_TOP));
endfunction

`endif
`define PMP_NAPOT_PRIORITY_REGION_START ((`PMP_REGION_START & ~(64*`g_napot - 1)) + 64*`g_napot)

covergroup PMP_Sm_cg with function sample(
                    ins_t ins,
                    logic [7:0] pmpcfg [63:0],        // Per region config registers
                    logic [`UDB_MXLEN-1:0] pmpaddr [62:0],  // 63 unpacked pmpaddress registers
                    logic [16*`UDB_MXLEN-1:0] pack_pmpaddr, // 16 packed pmpaddress registers
                    logic [29:0] pmpcfg_wr,           // first 15 regions RW fields
                    logic [29:0] pmpcfg_a,            // first 15 regions A fields
                    logic [14:0] pmpcfg_x,            // first 15 regions X fields
                    logic [14:0] pmpcfg_l,            // first 15 regions L fields
                    logic [14:0] pmp_hit,             // for first 15 regions indicating hit of pmp_entry
                    int pmp64_entry,                  // lowest of entries 15-62 over STANDARD_REGION, or 0
                    int tor_entry,                    // TOR twins: the entry deciding an access to the region (pmp_tor_entry)
                    logic [7:0] tor_cfg               // and its configuration
                    );
  option.per_instance = 0;
  `include  "general/RISCV_coverage_standard_coverpoints.svh"

  // Address coverpoints mask the access address to its code-size-invariant low bits (see
  // PMP_ADDR_LOWMASK) so they match wherever .data landed (region at 0x80005xxx or 0x80009xxx).
  addr_in_region: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};   // NAPOT/OFF region-under-test start
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  addr_offset_cp_cfg_A_napot_all: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_base      = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};
    bins below_base   = {(`PMP_NAPOT_REGION_START-4) & `PMP_ADDR_LOWMASK};
    bins just_beyond  = {(`PMP_NAPOT_REGION_START+`g_napot) & `PMP_ADDR_LOWMASK};
  }
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    address_offsets_tor: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins at_base      = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};
      bins below_base   = {(`PMP_REGION_START-4) & `PMP_ADDR_LOWMASK};
      bins above_base   = {(`PMP_REGION_START+4) & `PMP_ADDR_LOWMASK};
      bins just_beyond  = {(`PMP_REGION_START+`g_tor) & `PMP_ADDR_LOWMASK};
      bins highest_word  = {(`PMP_REGION_START +`g_tor-4) & `PMP_ADDR_LOWMASK};
    }
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  address_offsets_napot: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_base      = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};
    bins below_base   = {(`PMP_NAPOT_REGION_START-4) & `PMP_ADDR_LOWMASK};
    bins above_base   = {(`PMP_NAPOT_REGION_START+4) & `PMP_ADDR_LOWMASK};
    bins just_beyond  = {(`PMP_NAPOT_REGION_START+`g_napot) & `PMP_ADDR_LOWMASK};
    bins highest_word  = {(`PMP_NAPOT_REGION_START +`g_napot-4) & `PMP_ADDR_LOWMASK};
  }
  `endif

  `ifdef UDB_PMP_NA4_SUPPORTED
    addr_offset_cp_cfg_A_na4: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins at_base     = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};
      bins just_beyond = {(`PMP_REGION_START+4) & `PMP_ADDR_LOWMASK};
      bins below_base  = {(`PMP_REGION_START-4) & `PMP_ADDR_LOWMASK};
    }
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    addr_offset_cp_cfg_A_tor0: coverpoint ins.current.eff_addr {
      bins zero         = {0};
      bins below_top    = {`g_tor-4};
    }
  `endif

  exec_instr: coverpoint ins.current.insn {
    wildcard bins jalr = {JALR};
  }

  read_instr_lw: coverpoint ins.current.insn {
    wildcard bins lw  = {LW};
  }

  read_instr: coverpoint ins.current.insn {
    wildcard bins lb  = {LB};
    wildcard bins lbu = {LBU};
    wildcard bins lh  = {LH};
    wildcard bins lhu = {LHU};
    wildcard bins lw  = {LW};
    `ifdef UDB_MXLEN_64
      wildcard bins lwu = {LWU};
      wildcard bins ld  = {LD};
    `endif
  }

  write_instr_sw: coverpoint ins.current.insn {
    wildcard bins sw = {SW};
  }

  write_instr: coverpoint ins.current.insn {
    wildcard bins sb = {SB};
    wildcard bins sh = {SH};
    wildcard bins sw = {SW};
    `ifdef UDB_MXLEN_64
      wildcard bins sd = {SD};
    `endif
  }

//-------------------------------------------------------

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  legal_lxwr: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins cfg_l000 = {54'b????????????????????????????????????????10011000_100000};
    wildcard bins cfg_l001 = {54'b????????????????????????????????10011001????????_?10000};
    wildcard bins cfg_l011 = {54'b????????????????????????10011011????????????????_??1000};
    wildcard bins cfg_l100 = {54'b????????????????10011100????????????????????????_???100};
    wildcard bins cfg_l101 = {54'b????????10011101????????????????????????????????_????10};
    wildcard bins cfg_l111 = {54'b10011111????????????????????????????????????????_?????1};
  }
  `endif

//-------------------------------------------------------
  `ifdef UDB_PMP_TOR_SUPPORTED
    // Addresses for TOR regions moving up by g*i. Masked to low bits (see
    // PMP_ADDR_LOWMASK) so they match wherever .data landed for this test's code
    // size, same rationale as addr_in_region/address_offsets_tor above.
    addr_for_tor_all_region0: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START-4) & `PMP_ADDR_LOWMASK}; // Region with XWR-111 for test to be executed.
    }
    // Access at the start of the region
    addr_for_tor_all_region1: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START) & `PMP_ADDR_LOWMASK};
    }
    addr_for_tor_all_region2: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + `g_tor) & `PMP_ADDR_LOWMASK};
    }
    addr_for_tor_all_region3: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 3*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    addr_for_tor_all_region4: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 6*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    addr_for_tor_all_region5: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 10*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    addr_for_tor_all_region6: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 15*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    addr_for_tor_all_region7: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 21*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    addr_for_tor_all_region8: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 28*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    addr_for_tor_all_region9: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 36*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    addr_for_tor_all_region10: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 45*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    addr_for_tor_all_region11: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 55*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    addr_for_tor_all_region12: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 66*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    addr_for_tor_all_region13: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 78*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    addr_for_tor_all_region14: coverpoint(ins.current.eff_addr & `PMP_ADDR_LOWMASK){
      bins address = {(`PMP_REGION_START + 91*`g_tor) & `PMP_ADDR_LOWMASK};
    }
    `endif

    // TOR regions increasing size by g*i. pmpaddr comparisons masked to
    // PMP_PMPADDR_LOWMASK (PMP_ADDR_LOWMASK >> 2) for the same reason.
    pmpaddr_for_tor_region0: coverpoint ((pmpaddr[0] & `PMP_PMPADDR_LOWMASK)==((`PMP_REGION_START >> 2) & `PMP_PMPADDR_LOWMASK))  {
      bins region_setup  = {1};
    }
    pmpaddr_for_tor_region1: coverpoint (((pmpaddr[1] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 1*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[0] & `PMP_PMPADDR_LOWMASK)==((`PMP_REGION_START >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    pmpaddr_for_tor_region2: coverpoint (((pmpaddr[2] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 3*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[1] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 1*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    pmpaddr_for_tor_region3: coverpoint (((pmpaddr[3] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 6*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[2] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 3*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    pmpaddr_for_tor_region4: coverpoint (((pmpaddr[4] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 10*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[3] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 6*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK))) {
      bins region_setup  = {1};
    }
    pmpaddr_for_tor_region5: coverpoint (((pmpaddr[5] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 15*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[4] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 10*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    pmpaddr_for_tor_region6: coverpoint (((pmpaddr[6] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 21*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[5] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 15*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    pmpaddr_for_tor_region7: coverpoint (((pmpaddr[7] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 28*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[6] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 21*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    pmpaddr_for_tor_region8: coverpoint (((pmpaddr[8] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 36*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[7] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 28*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    pmpaddr_for_tor_region9: coverpoint (((pmpaddr[9] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 45*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[8] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 36*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    pmpaddr_for_tor_region10: coverpoint (((pmpaddr[10] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 55*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[9] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 45*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    pmpaddr_for_tor_region11: coverpoint (((pmpaddr[11] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 66*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[10] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 55*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    pmpaddr_for_tor_region12: coverpoint (((pmpaddr[12] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 78*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[11] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 66*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    pmpaddr_for_tor_region13: coverpoint (((pmpaddr[13] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 91*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[12] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 78*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    pmpaddr_for_tor_region14: coverpoint (((pmpaddr[14] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 105*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[13] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START + 91*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)))  {
      bins region_setup  = {1};
    }
    `endif

    //15 configurations, with  pmpcfg.L = 1, pmpcfg.A = TOR, pmpcfg.XWR=00(i%2)

    // Region from 0 to PMP_REGION_START needs XWR Permissions for test to be exexcuted.
    RWXL_i111_pmp0cfg: coverpoint { pmpcfg[0]} {
      bins pmp0cfg_wrx111  = {8'b10001111};
    }

    RWXL_i001_pmp1cfg: coverpoint pmpcfg[1] {
      bins pmp1cfg_xwr001  = {8'b10001001};
    }

    RWXL_i001_pmp2cfg: coverpoint pmpcfg[2] {
      bins pmp2cfg_xwr000  = {8'b10001000};
    }

    RWXL_i001_pmp3cfg: coverpoint pmpcfg[3] {
      bins pmp3cfg_xwr001  = {8'b10001001};
    }

    RWXL_i001_pmp4cfg: coverpoint pmpcfg[4] {
      bins pmp4cfg_xwr000  = {8'b10001000};
    }

    RWXL_i001_pmp5cfg: coverpoint pmpcfg[5] {
      bins pmp5cfg_xwr001  = {8'b10001001};
    }

    RWXL_i001_pmp6cfg: coverpoint pmpcfg[6] {
      bins pmp6cfg_xwr000  = {8'b10001000};
    }

    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    RWXL_i001_pmp7cfg: coverpoint pmpcfg[7] {
      bins pmp7cfg_xwr001  = {8'b10001001};
    }
    `endif

    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    RWXL_i001_pmp8cfg: coverpoint pmpcfg[8] {
      bins pmp8cfg_xwr000  = {8'b10001000};
    }
    `endif

    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    RWXL_i001_pmp9cfg: coverpoint pmpcfg[9] {
      bins pmp9cfg_xwr001  = {8'b10001001};
    }
    `endif

    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    RWXL_i001_pmp10cfg: coverpoint pmpcfg[10] {
      bins pmp10cfg_xwr000  = {8'b10001000};
    }
    `endif

    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    RWXL_i001_pmp11cfg: coverpoint pmpcfg[11] {
      bins pmp11cfg_xwr001  = {8'b10001001};
    }
    `endif

    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    RWXL_i001_pmp12cfg: coverpoint pmpcfg[12] {
      bins pmp0cfg_xwr000  = {8'b10001000};
    }
    `endif

    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    RWXL_i001_pmp13cfg: coverpoint pmpcfg[13] {
      bins pmp0cfg_xwr001  = {8'b10001001};
    }
    `endif

    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    RWXL_i001_pmp14cfg: coverpoint pmpcfg[14] {
      bins pmp0cfg_xwr000  = {8'b10001000};
    }
    `endif
  `endif

//-------------------------------------------------------

  pmpcfgA_OFF: coverpoint {pmpcfg_a,pmpcfg_l,pmpcfg_x,pmpcfg_wr,pmp_hit} {
    wildcard bins OFF0  = {105'b????????????????????????????00_??????????????1_??????????????0_????????????????????????????00_??????????????1};
    wildcard bins OFF1  = {105'b??????????????????????????00??_?????????????1?_?????????????0?_??????????????????????????00??_?????????????10};
    wildcard bins OFF2  = {105'b????????????????????????00????_????????????1??_????????????0??_????????????????????????00????_????????????100};
    wildcard bins OFF3  = {105'b??????????????????????00??????_???????????1???_???????????0???_??????????????????????00??????_???????????1000};
    wildcard bins OFF4  = {105'b????????????????????00????????_??????????1????_??????????0????_????????????????????00????????_??????????10000};
    wildcard bins OFF5  = {105'b??????????????????00??????????_?????????1?????_?????????0?????_??????????????????00??????????_?????????100000};
    wildcard bins OFF6  = {105'b????????????????00????????????_????????1??????_????????0??????_????????????????00????????????_????????1000000};
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    wildcard bins OFF7  = {105'b??????????????00??????????????_???????1???????_???????0???????_??????????????00??????????????_???????10000000};
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    wildcard bins OFF8  = {105'b????????????00????????????????_??????1????????_??????0????????_????????????00????????????????_??????100000000};
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    wildcard bins OFF9  = {105'b??????????00??????????????????_?????1?????????_?????0?????????_??????????00??????????????????_?????1000000000};
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    wildcard bins OFF10 = {105'b????????00????????????????????_????1??????????_????0??????????_????????00????????????????????_????10000000000};
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    wildcard bins OFF11 = {105'b??????00??????????????????????_???1???????????_???0???????????_??????00??????????????????????_???100000000000};
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    wildcard bins OFF12 = {105'b????00????????????????????????_??1????????????_??0????????????_????00????????????????????????_??1000000000000};
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    wildcard bins OFF13 = {105'b??00??????????????????????????_?1?????????????_?0?????????????_??00??????????????????????????_?10000000000000};
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    wildcard bins OFF14 = {105'b00????????????????????????????_1??????????????_0??????????????_00????????????????????????????_100000000000000};
    `endif
  }

  `ifdef UDB_PMP_NA4_SUPPORTED
    pmpcfgA_NA4: coverpoint {pmpcfg_a,pmpcfg_l,pmpcfg_x,pmpcfg_wr,pmp_hit} {
      wildcard bins NA40  = {105'b????????????????????????????10_??????????????1_??????????????0_????????????????????????????00_??????????????1};
      wildcard bins NA41  = {105'b??????????????????????????10??_?????????????1?_?????????????0?_??????????????????????????00??_?????????????10};
      wildcard bins NA42  = {105'b????????????????????????10????_????????????1??_????????????0??_????????????????????????00????_????????????100};
      wildcard bins NA43  = {105'b??????????????????????10??????_???????????1???_???????????0???_??????????????????????00??????_???????????1000};
      wildcard bins NA44  = {105'b????????????????????10????????_??????????1????_??????????0????_????????????????????00????????_??????????10000};
      wildcard bins NA45  = {105'b??????????????????10??????????_?????????1?????_?????????0?????_??????????????????00??????????_?????????100000};
      wildcard bins NA46  = {105'b????????????????10????????????_????????1??????_????????0??????_????????????????00????????????_????????1000000};
      `ifdef PMP_ENTRY7_BELOW_BACKGROUND
      wildcard bins NA47  = {105'b??????????????10??????????????_???????1???????_???????0???????_??????????????00??????????????_???????10000000};
      `endif
      `ifdef PMP_ENTRY8_BELOW_BACKGROUND
      wildcard bins NA48  = {105'b????????????10????????????????_??????1????????_??????0????????_????????????00????????????????_??????100000000};
      `endif
      `ifdef PMP_ENTRY9_BELOW_BACKGROUND
      wildcard bins NA49  = {105'b??????????10??????????????????_?????1?????????_?????0?????????_??????????00??????????????????_?????1000000000};
      `endif
      `ifdef PMP_ENTRY10_BELOW_BACKGROUND
      wildcard bins NA410 = {105'b????????10????????????????????_????1??????????_????0??????????_????????00????????????????????_????10000000000};
      `endif
      `ifdef PMP_ENTRY11_BELOW_BACKGROUND
      wildcard bins NA411 = {105'b??????10??????????????????????_???1???????????_???0???????????_??????00??????????????????????_???100000000000};
      `endif
      `ifdef PMP_ENTRY12_BELOW_BACKGROUND
      wildcard bins NA412 = {105'b????10????????????????????????_??1????????????_??0????????????_????00????????????????????????_??1000000000000};
      `endif
      `ifdef PMP_ENTRY13_BELOW_BACKGROUND
      wildcard bins NA413 = {105'b??10??????????????????????????_?1?????????????_?0?????????????_??00??????????????????????????_?10000000000000};
      `endif
      `ifdef PMP_ENTRY14_BELOW_BACKGROUND
      wildcard bins NA414 = {105'b10????????????????????????????_1??????????????_0??????????????_00????????????????????????????_100000000000000};
      `endif
    }
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  pmpcfgA_NAPOT: coverpoint {pmpcfg_a,pmpcfg_l,pmpcfg_x,pmpcfg_wr,pmp_hit} {
    wildcard bins NAPOT0  = {105'b????????????????????????????11_??????????????1_??????????????0_????????????????????????????00_??????????????1};
    wildcard bins NAPOT1  = {105'b??????????????????????????11??_?????????????1?_?????????????0?_??????????????????????????00??_?????????????10};
    wildcard bins NAPOT2  = {105'b????????????????????????11????_????????????1??_????????????0??_????????????????????????00????_????????????100};
    wildcard bins NAPOT3  = {105'b??????????????????????11??????_???????????1???_???????????0???_??????????????????????00??????_???????????1000};
    wildcard bins NAPOT4  = {105'b????????????????????11????????_??????????1????_??????????0????_????????????????????00????????_??????????10000};
    wildcard bins NAPOT5  = {105'b??????????????????11??????????_?????????1?????_?????????0?????_??????????????????00??????????_?????????100000};
    wildcard bins NAPOT6  = {105'b????????????????11????????????_????????1??????_????????0??????_????????????????00????????????_????????1000000};
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    wildcard bins NAPOT7  = {105'b??????????????11??????????????_???????1???????_???????0???????_??????????????00??????????????_???????10000000};
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    wildcard bins NAPOT8  = {105'b????????????11????????????????_??????1????????_??????0????????_????????????00????????????????_??????100000000};
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    wildcard bins NAPOT9  = {105'b??????????11??????????????????_?????1?????????_?????0?????????_??????????00??????????????????_?????1000000000};
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    wildcard bins NAPOT10 = {105'b????????11????????????????????_????1??????????_????0??????????_????????00????????????????????_????10000000000};
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    wildcard bins NAPOT11 = {105'b??????11??????????????????????_???1???????????_???0???????????_??????00??????????????????????_???100000000000};
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    wildcard bins NAPOT12 = {105'b????11????????????????????????_??1????????????_??0????????????_????00????????????????????????_??1000000000000};
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    wildcard bins NAPOT13 = {105'b??11??????????????????????????_?1?????????????_?0?????????????_??00??????????????????????????_?10000000000000};
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    wildcard bins NAPOT14 = {105'b11????????????????????????????_1??????????????_0??????????????_00????????????????????????????_100000000000000};
    `endif
  }
  `endif
//-------------------------------------------------------
  `ifndef UDB_PMP_GRANULARITY_2
    pmpcfg0_A_mode_was_OFF: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPCFG0)} {
      wildcard bins OFF = {8'b00000???};
    }

    `ifdef UDB_PMP_NAPOT_SUPPORTED
    pmpcfg0_A_mode_was_NAPOT: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPCFG0)} {
      wildcard bins OFF = {8'b00011???};
    }
    `endif

    pmpcfg0_A_mode_is_OFF: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)} {
      wildcard bins OFF = {8'b00000???};
    }

    `ifdef UDB_PMP_NAPOT_SUPPORTED
    pmpcfg0_A_mode_is_NAPOT: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)} {
      wildcard bins OFF = {8'b00011???};
    }
    `endif

    `ifdef UDB_PMP_TOR_SUPPORTED
      pmpcfg0_A_mode_is_TOR: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)} {
        wildcard bins OFF = {8'b00001???};
      }
    `endif
  `endif

  pmpcfg_for_cp_grain_check: coverpoint pmpcfg[0] {
    bins zero = {0};
  }

  value_to_write: coverpoint ins.current.rs1_val {
    bins one = {{(`UDB_MXLEN){1'b1}}};
  }

  csrw_to_pmpaddr0: coverpoint ins.current.insn {
    wildcard bins csrrw  = {CSRRW} iff (ins.current.insn[31:20] == CSR_PMPADDR0); // A write is being performed to pmpaddr[0]
  }

  csrr_to_pmpaddr0: coverpoint ins.current.insn {
    wildcard bins csrr  = {CSRR} iff (ins.current.insn[31:20] == CSR_PMPADDR0); // A read is being performed to pmpaddr[0]
  }

//-------------------------------------------------------

  `ifdef UDB_PMP_TOR_SUPPORTED
    pmpcfg_for_tor0: coverpoint {pmpcfg[0]} {
      wildcard bins pmp0cfg_xwr000  = {8'b10001000}; //L=1,A=TOR,XWR=000
    }

    pmpcfg_tor_bot_L0: coverpoint ({pmpcfg[1],pmpcfg[0]}) {
      bins pmp_cfg_tor1 =  {16'b10001101_00000000}; //L=0 for pmpcfg0 and L=1 for pmpcfg1.A=TOR,XWR=101 and 000 respectively
    }

    pmpcfg_tor_bot_L1: coverpoint ({pmpcfg[1],pmpcfg[0]}) {
      bins pmp_cfg_tor1 =  {16'b10001101_10000000}; //L=1 for pmpcfg0 and L=1 for pmpcfg1.A=TOR,XWR=101 and 000 respectively
    }

    pmp_addr_for_tor_bot: coverpoint (((pmpaddr[1] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START+`g_tor)>>2) & `PMP_PMPADDR_LOWMASK)) &&
                                      ((pmpaddr[0] & `PMP_PMPADDR_LOWMASK)==((`PMP_REGION_START>>2) & `PMP_PMPADDR_LOWMASK))) {
      bins range = {1};
    }

    pmp_addr_for_tor0: coverpoint pmpaddr[0] {
      bins range = {`g_tor >> 2};
    }

    addr_for_tor_bot: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins pmpaddr0_4 = {(((`NON_STANDARD_REGION)<<2)-4) & `PMP_ADDR_LOWMASK}; //pmpaddr0-4
      bins pmpaddr0   = {((`NON_STANDARD_REGION)<<2) & `PMP_ADDR_LOWMASK}; //pmpaddr0
      bins pmpaddr1_4 = {((`PMP_REGION_START+`g_tor)-4) & `PMP_ADDR_LOWMASK}; //pmpaddr1-4 NOTE: PMP_REGION_START>>2 => NON_STANDARD_REGION (pmp encoded address)
      bins pmpaddr1   = {(`PMP_REGION_START+`g_tor) & `PMP_ADDR_LOWMASK};
    }

    pmp_addr_for_tor_nonoverlap1: coverpoint (((pmpaddr[1] & `PMP_PMPADDR_LOWMASK)==((`PMP_REGION_START>>2) & `PMP_PMPADDR_LOWMASK)) &&
                                              ((pmpaddr[0] & `PMP_PMPADDR_LOWMASK)==((`PMP_REGION_START>>2) & `PMP_PMPADDR_LOWMASK))) { // pmpaddr0 == pmpaddr1.
      bins range1 = {1};
    }

    pmp_addr_for_tor_nonoverlap2: coverpoint (((pmpaddr[1] & `PMP_PMPADDR_LOWMASK)==((`PMP_REGION_START>>2) & `PMP_PMPADDR_LOWMASK)) &&
                                              ((pmpaddr[0] & `PMP_PMPADDR_LOWMASK)==(((`PMP_REGION_START+`g_tor)>>2) & `PMP_PMPADDR_LOWMASK))) { // pmpaddr0 >= pmpaddr1.
      bins range2 = {1};
    }

    // pmpaddr[0] here is compared against an all-ones value, not a region address, so it needs no mask.
    pmp_addr_for_tor_nonoverlap3: coverpoint (((pmpaddr[1] & `PMP_PMPADDR_LOWMASK)==((`PMP_REGION_START>>2) & `PMP_PMPADDR_LOWMASK)) &&
                                              (pmpaddr[0]==(`UDB_MXLEN'({$bits(pmpaddr[0][`EFFECTIVE_PMPADDR:0]){1'b1}}) & `READ_ZERO_MASK))) { // pmpaddr0 >= pmpaddr1.
      bins range3 = {1};
    }

    pmpcfg_tor_nonoverlap: coverpoint {pmpcfg[1],pmpcfg[0]} {
      bins pmp_cfg_tor1 =  {16'b10001000_00000000}; //L=1 for pmpcfg1 and L=0 for pmpcfg0,A=TOR for cf1 and A=OFF for 0,XWR=000(both)
    }

    addr_for_tor_nonoverlap: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins addr1 = {((`NON_STANDARD_REGION)<<2) & `PMP_ADDR_LOWMASK}; //pmpaddr1
      bins addr2 = {(((`NON_STANDARD_REGION)<<2)+4) & `PMP_ADDR_LOWMASK}; //pmpaddr1+4
      bins addr3 = {(((`NON_STANDARD_REGION)<<2)-4) & `PMP_ADDR_LOWMASK}; //pmpaddr1-4
    }
  `endif

//-------------------------------------------------------

  //6 legal combinations for XRW

  `ifdef UDB_PMP_TOR_SUPPORTED
    // Configuration for pairs of pmpaddr ((5,4),(3,2),(1,0)) for Default TOR; each half of the six encodings uses all three.
    legal_RWX_L_TOR: coverpoint {pmpcfg_l[5:0], pmpcfg_a[11:0], pmpcfg_x[5:0], pmpcfg_wr[11:0], pmp_hit[5:0]} { // pmpcfg.RWX = legal combinations, pmpcfg.L = 1 and pmpcfg.A = 1
      wildcard bins pmp1cfg_lxwr_1000  = {42'b1?????_01??????????_0?????_00??????????_?1????};
      wildcard bins pmp1cfg_lxwr_1001  = {42'b??1???_????01??????_??0???_????01??????_???1??};
      wildcard bins pmp0cfg_lxwr_1011  = {42'b????1?_????????01??_????0?_????????11??_?????1};
      wildcard bins pmp0cfg_lxwr_1100  = {42'b1?????_01??????????_1?????_00??????????_?1????};
      wildcard bins pmp0cfg_lxwr_1101  = {42'b??1???_????01??????_??1???_????01??????_???1??};
      wildcard bins pmp0cfg_lxwr_1111  = {42'b????1?_????????01??_????1?_????????11??_?????1};
    }
  `endif

    `ifdef UDB_PMP_NAPOT_SUPPORTED
    legal_RWX_L_NAPOT: coverpoint {pmpcfg_l[5:0], pmpcfg_a[11:0], pmpcfg_x[5:0], pmpcfg_wr[11:0], pmp_hit[5:0]} { // pmpcfg.RWX = legal combinations, pmpcfg.L = 1 and pmpcfg.A = 3
    wildcard bins pmp1cfg_lxwr_1000  = {42'b1?????_11??????????_0?????_00??????????_100000};
    wildcard bins pmp1cfg_lxwr_1001  = {42'b?1????_??11????????_?0????_??01????????_?10000};
    wildcard bins pmp0cfg_lxwr_1011  = {42'b??1???_????11??????_??0???_????11??????_??1000};
    wildcard bins pmp0cfg_lxwr_1100  = {42'b???1??_??????11????_???1??_??????00????_???100};
    wildcard bins pmp0cfg_lxwr_1101  = {42'b????1?_????????11??_????1?_????????01??_????10};
    wildcard bins pmp0cfg_lxwr_1111  = {42'b?????1_??????????11_?????1_??????????11_?????1};
  }

  //-------------------------------------------------------

  `ifdef UDB_PMP_NA4_SUPPORTED
    legal_RWX_L_NA4: coverpoint {pmpcfg_l[5:0], pmpcfg_a[11:0], pmpcfg_x[5:0], pmpcfg_wr[11:0], pmp_hit[5:0]} { // pmpcfg.RWX = legal combinations, pmpcfg.L = 1 and pmpcfg.A = 2'b10
      wildcard bins pmp1cfg_lxwr_1000  = {42'b1?????_10??????????_0?????_00??????????_100000};
      wildcard bins pmp1cfg_lxwr_1001  = {42'b?1????_??10????????_?0????_??01????????_?10000};
      wildcard bins pmp0cfg_lxwr_1011  = {42'b??1???_????10??????_??0???_????11??????_??1000};
      wildcard bins pmp0cfg_lxwr_1100  = {42'b???1??_??????10????_???1??_??????00????_???100};
      wildcard bins pmp0cfg_lxwr_1101  = {42'b????1?_????????10??_????1?_????????01??_????10};
      wildcard bins pmp0cfg_lxwr_1111  = {42'b?????1_??????????10_?????1_??????????11_?????1};
    }
    `endif
  `endif

//-------------------------------------------------------

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  X0: coverpoint {pmpcfg_x, pmpcfg_l, pmpcfg_a, pmp_hit} { // pmpcfg.X = 0, pmpcfg.L = 1 and pmpcfg.A = 3
    wildcard bins pmp0cfg_x0   = {75'b??????????????0_??????????????1_????????????????????????????11_??????????????1};
    wildcard bins pmp1cfg_x0   = {75'b?????????????0?_?????????????1?_??????????????????????????11??_?????????????1?};
    wildcard bins pmp2cfg_x0   = {75'b????????????0??_????????????1??_????????????????????????11????_????????????1??};
    wildcard bins pmp3cfg_x0   = {75'b???????????0???_???????????1???_??????????????????????11??????_???????????1???};
    wildcard bins pmp4cfg_x0   = {75'b??????????0????_??????????1????_????????????????????11????????_??????????1????};
    wildcard bins pmp5cfg_x0   = {75'b?????????0?????_?????????1?????_??????????????????11??????????_?????????1?????};
    wildcard bins pmp6cfg_x0   = {75'b????????0??????_????????1??????_????????????????11????????????_????????1??????};
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    wildcard bins pmp7cfg_x0   = {75'b???????0???????_???????1???????_??????????????11??????????????_???????1???????};
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    wildcard bins pmp8cfg_x0   = {75'b??????0????????_??????1????????_????????????11????????????????_??????1????????};
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    wildcard bins pmp9cfg_x0   = {75'b?????0?????????_?????1?????????_??????????11??????????????????_?????1?????????};
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    wildcard bins pmp10cfg_x0  = {75'b????0??????????_????1??????????_????????11????????????????????_????1??????????};
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    wildcard bins pmp11cfg_x0  = {75'b???0???????????_???1???????????_??????11??????????????????????_???1???????????};
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    wildcard bins pmp12cfg_x0  = {75'b??0????????????_??1????????????_????11????????????????????????_??1????????????};
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    wildcard bins pmp13cfg_x0  = {75'b?0?????????????_?1?????????????_??11??????????????????????????_?1?????????????};
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    wildcard bins pmp14cfg_x0  = {75'b0??????????????_1??????????????_11????????????????????????????_1??????????????};
    `endif
  }
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  X1: coverpoint {pmpcfg_x, pmpcfg_l, pmpcfg_a, pmp_hit} { // pmpcfg.X = 1, pmpcfg.L = 1 and pmpcfg.A = 3
    wildcard bins pmp0cfg_x1   = {75'b??????????????1_??????????????1_????????????????????????????11_??????????????1};
    wildcard bins pmp1cfg_x1   = {75'b?????????????1?_?????????????1?_??????????????????????????11??_?????????????1?};
    wildcard bins pmp2cfg_x1   = {75'b????????????1??_????????????1??_????????????????????????11????_????????????1??};
    wildcard bins pmp3cfg_x1   = {75'b???????????1???_???????????1???_??????????????????????11??????_???????????1???};
    wildcard bins pmp4cfg_x1   = {75'b??????????1????_??????????1????_????????????????????11????????_??????????1????};
    wildcard bins pmp5cfg_x1   = {75'b?????????1?????_?????????1?????_??????????????????11??????????_?????????1?????};
    wildcard bins pmp6cfg_x1   = {75'b????????1??????_????????1??????_????????????????11????????????_????????1??????};
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    wildcard bins pmp7cfg_x1   = {75'b???????1???????_???????1???????_??????????????11??????????????_???????1???????};
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    wildcard bins pmp8cfg_x1   = {75'b??????1????????_??????1????????_????????????11????????????????_??????1????????};
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    wildcard bins pmp9cfg_x1   = {75'b?????1?????????_?????1?????????_??????????11??????????????????_?????1?????????};
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    wildcard bins pmp10cfg_x1  = {75'b????1??????????_????1??????????_????????11????????????????????_????1??????????};
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    wildcard bins pmp11cfg_x1  = {75'b???1???????????_???1???????????_??????11??????????????????????_???1???????????};
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    wildcard bins pmp12cfg_x1  = {75'b??1????????????_??1????????????_????11????????????????????????_??1????????????};
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    wildcard bins pmp13cfg_x1  = {75'b?1?????????????_?1?????????????_??11??????????????????????????_?1?????????????};
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    wildcard bins pmp14cfg_x1  = {75'b1??????????????_1??????????????_11????????????????????????????_1??????????????};
    `endif
  }
  `endif

//-------------------------------------------------------

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  RW00: coverpoint {pmpcfg_wr, pmpcfg_l, pmpcfg_a, pmp_hit} { // pmpcfg.RW = 0, pmpcfg.L = 1 and pmpcfg.A = 3
    wildcard bins pmp0cfg_rw00   = {90'b????????????????????????????00_??????????????1_????????????????????????????11_??????????????1};
    wildcard bins pmp1cfg_rw00   = {90'b??????????????????????????00??_?????????????1?_??????????????????????????11??_?????????????1?};
    wildcard bins pmp2cfg_rw00   = {90'b????????????????????????00????_????????????1??_????????????????????????11????_????????????1??};
    wildcard bins pmp3cfg_rw00   = {90'b??????????????????????00??????_???????????1???_??????????????????????11??????_???????????1???};
    wildcard bins pmp4cfg_rw00   = {90'b????????????????????00????????_??????????1????_????????????????????11????????_??????????1????};
    wildcard bins pmp5cfg_rw00   = {90'b??????????????????00??????????_?????????1?????_??????????????????11??????????_?????????1?????};
    wildcard bins pmp6cfg_rw00   = {90'b????????????????00????????????_????????1??????_????????????????11????????????_????????1??????};
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    wildcard bins pmp7cfg_rw00   = {90'b??????????????00??????????????_???????1???????_??????????????11??????????????_???????1???????};
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    wildcard bins pmp8cfg_rw00   = {90'b????????????00????????????????_??????1????????_????????????11????????????????_??????1????????};
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    wildcard bins pmp9cfg_rw00   = {90'b??????????00??????????????????_?????1?????????_??????????11??????????????????_?????1?????????};
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    wildcard bins pmp10cfg_rw00  = {90'b????????00????????????????????_????1??????????_????????11????????????????????_????1??????????};
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    wildcard bins pmp11cfg_rw00  = {90'b??????00??????????????????????_???1???????????_??????11??????????????????????_???1???????????};
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    wildcard bins pmp12cfg_rw00  = {90'b????00????????????????????????_??1????????????_????11????????????????????????_??1????????????};
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    wildcard bins pmp13cfg_rw00  = {90'b??00??????????????????????????_?1?????????????_??11??????????????????????????_?1?????????????};
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    wildcard bins pmp14cfg_rw00  = {90'b00????????????????????????????_1??????????????_11????????????????????????????_1??????????????};
    `endif
  }
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  RW11: coverpoint {pmpcfg_wr, pmpcfg_l, pmpcfg_a, pmp_hit} { // pmpcfg.RW = 3, pmpcfg.L = 1 and pmpcfg.A = 3
    wildcard bins pmp0cfg_rw11     = {90'b????????????????????????????11_??????????????1_????????????????????????????11_??????????????1};
    wildcard bins pmp1cfg_rw11     = {90'b??????????????????????????11??_?????????????1?_??????????????????????????11??_?????????????1?};
    wildcard bins pmp2cfg_rw11     = {90'b????????????????????????11????_????????????1??_????????????????????????11????_????????????1??};
    wildcard bins pmp3cfg_rw11     = {90'b??????????????????????11??????_???????????1???_??????????????????????11??????_???????????1???};
    wildcard bins pmp4cfg_rw11     = {90'b????????????????????11????????_??????????1????_????????????????????11????????_??????????1????};
    wildcard bins pmp5cfg_rw11     = {90'b??????????????????11??????????_?????????1?????_??????????????????11??????????_?????????1?????};
    wildcard bins pmp6cfg_rw11     = {90'b????????????????11????????????_????????1??????_????????????????11????????????_????????1??????};
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    wildcard bins pmp7cfg_rw11     = {90'b??????????????11??????????????_???????1???????_??????????????11??????????????_???????1???????};
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    wildcard bins pmp8cfg_rw11     = {90'b????????????11????????????????_??????1????????_????????????11????????????????_??????1????????};
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    wildcard bins pmp9cfg_rw11     = {90'b??????????11??????????????????_?????1?????????_??????????11??????????????????_?????1?????????};
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    wildcard bins pmp10cfg_rw11    = {90'b????????11????????????????????_????1??????????_????????11????????????????????_????1??????????};
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    wildcard bins pmp11cfg_rw11    = {90'b??????11??????????????????????_???1???????????_??????11??????????????????????_???1???????????};
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    wildcard bins pmp12cfg_rw11    = {90'b????11????????????????????????_??1????????????_????11????????????????????????_??1????????????};
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    wildcard bins pmp13cfg_rw11    = {90'b??11??????????????????????????_?1?????????????_??11??????????????????????????_?1?????????????};
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    wildcard bins pmp14cfg_rw11    = {90'b11????????????????????????????_1??????????????_11????????????????????????????_1??????????????};
    `endif
  }
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  RW10: coverpoint {pmpcfg_wr, pmpcfg_l, pmpcfg_a, pmp_hit} { // pmpcfg.RW = 1, pmpcfg.L = 1 and pmpcfg.A = 3
    wildcard bins pmp0cfg_rw10     = {90'b????????????????????????????01_??????????????1_????????????????????????????11_??????????????1};
    wildcard bins pmp1cfg_rw10     = {90'b??????????????????????????01??_?????????????1?_??????????????????????????11??_?????????????1?};
    wildcard bins pmp2cfg_rw10     = {90'b????????????????????????01????_????????????1??_????????????????????????11????_????????????1??};
    wildcard bins pmp3cfg_rw10     = {90'b??????????????????????01??????_???????????1???_??????????????????????11??????_???????????1???};
    wildcard bins pmp4cfg_rw10     = {90'b????????????????????01????????_??????????1????_????????????????????11????????_??????????1????};
    wildcard bins pmp5cfg_rw10     = {90'b??????????????????01??????????_?????????1?????_??????????????????11??????????_?????????1?????};
    wildcard bins pmp6cfg_rw10     = {90'b????????????????01????????????_????????1??????_????????????????11????????????_????????1??????};
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    wildcard bins pmp7cfg_rw10     = {90'b??????????????01??????????????_???????1???????_??????????????11??????????????_???????1???????};
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    wildcard bins pmp8cfg_rw10     = {90'b????????????01????????????????_??????1????????_????????????11????????????????_??????1????????};
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    wildcard bins pmp9cfg_rw10     = {90'b??????????01??????????????????_?????1?????????_??????????11??????????????????_?????1?????????};
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    wildcard bins pmp10cfg_rw10    = {90'b????????01????????????????????_????1??????????_????????11????????????????????_????1??????????};
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    wildcard bins pmp11cfg_rw10    = {90'b??????01??????????????????????_???1???????????_??????11??????????????????????_???1???????????};
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    wildcard bins pmp12cfg_rw10    = {90'b????01????????????????????????_??1????????????_????11????????????????????????_??1????????????};
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    wildcard bins pmp13cfg_rw10    = {90'b??01??????????????????????????_?1?????????????_??11??????????????????????????_?1?????????????};
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    wildcard bins pmp14cfg_rw10    = {90'b01????????????????????????????_1??????????????_11????????????????????????????_1??????????????};
    `endif
  }
  `endif

//-------------------------------------------------------

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  RWX000: coverpoint {pmpcfg_wr, pmpcfg_x, pmpcfg_l, pmpcfg_a, pmp_hit} { // pmpcfg.RWX = 0, pmpcfg.L = 0 and pmpcfg.A = 3
    wildcard bins pmp0cfg_rwx000  = {105'b????????????????????????????00_??????????????0_??????????????0_????????????????????????????11_??????????????1};
    wildcard bins pmp1cfg_rwx000  = {105'b??????????????????????????00??_?????????????0?_?????????????0?_??????????????????????????11??_?????????????10};
    wildcard bins pmp2cfg_rwx000  = {105'b????????????????????????00????_????????????0??_????????????0??_????????????????????????11????_????????????100};
    wildcard bins pmp3cfg_rwx000  = {105'b??????????????????????00??????_???????????0???_???????????0???_??????????????????????11??????_???????????1000};
    wildcard bins pmp4cfg_rwx000  = {105'b????????????????????00????????_??????????0????_??????????0????_????????????????????11????????_??????????10000};
    wildcard bins pmp5cfg_rwx000  = {105'b??????????????????00??????????_?????????0?????_?????????0?????_??????????????????11??????????_?????????100000};
    wildcard bins pmp6cfg_rwx000  = {105'b????????????????00????????????_????????0??????_????????0??????_????????????????11????????????_????????1000000};
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    wildcard bins pmp7cfg_rwx000  = {105'b??????????????00??????????????_???????0???????_???????0???????_??????????????11??????????????_???????10000000};
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    wildcard bins pmp8cfg_rwx000  = {105'b????????????00????????????????_??????0????????_??????0????????_????????????11????????????????_??????100000000};
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    wildcard bins pmp9cfg_rwx000  = {105'b??????????00??????????????????_?????0?????????_?????0?????????_??????????11??????????????????_?????1000000000};
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    wildcard bins pmp10cfg_rwx000 = {105'b????????00????????????????????_????0??????????_????0??????????_????????11????????????????????_????10000000000};
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    wildcard bins pmp11cfg_rwx000 = {105'b??????00??????????????????????_???0???????????_???0???????????_??????11??????????????????????_???100000000000};
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    wildcard bins pmp12cfg_rwx000 = {105'b????00????????????????????????_??0????????????_??0????????????_????11????????????????????????_??1000000000000};
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    wildcard bins pmp13cfg_rwx000 = {105'b??00??????????????????????????_?0?????????????_?0?????????????_??11??????????????????????????_?10000000000000};
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    wildcard bins pmp14cfg_rwx000 = {105'b00????????????????????????????_0??????????????_0??????????????_11????????????????????????????_100000000000000};
    `endif
  }
  `endif

//-------------------------------------------------------

  /* These coverpoints are for cp_cfg_L_modify & cp_cfg_L_modify_TOR and it will just tell
   we're trying to write values in PMP CSRs when L = {0/1}, A = {OFF,TOR,NAPOT} and
   we need to check from tests and logs that pmpcfg and pmpaddr are unwritable when
   L = 1, and write to pmpaddr of previous region in case of TOR is also ignored.*/

  pmp_region: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPCFG0, "pmp1cfg_a")[1:0] {
    bins OFF   = {0};
    `ifdef UDB_PMP_TOR_SUPPORTED
      bins TOR   = {1};
    `endif
    `ifdef UDB_PMP_NAPOT_SUPPORTED
      bins NAPOT = {3};
    `endif
  }

  // L = {0/1} pmp_region_1 and check the writes on pmp_region_1 and pmp_region_0
  lock_checking: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_PMPCFG0, "pmp1cfg_l")[0] {}

  // Attempt to write values in given PMP CSRs when A = {OFF/TOR/NAPOT} and L = {0/1}
  // rs1 should be x0 while writing to pmpaddr1 & pmp1cfg0 in order to write all 0s.
  // rs1 should be x4 with the value -1 which we try to write in lower pmpaddr.
  // rs1 should be x5 having 3'b111 for XWR at LSB to write in lower pmpcfg.
  pmp_csr_to_write: coverpoint ins.current.insn {
    wildcard bins pmpaddr1 = {32'b001110110001_00000_001_?????_1110011};
    wildcard bins pmp1cfg0 = {32'b001110100000_00000_001_?????_1110011};
    wildcard bins pmp0cfg0 = {32'b001110100000_00101_001_?????_1110011};
    wildcard bins pmpaddr0 = {32'b001110110000_00100_001_?????_1110011};
  }

//-------------------------------------------------------

  `ifdef UDB_MXLEN_64
    cp_pmpaddr_upper_zero_rs1: coverpoint ins.current.rs1_val[63:54] {
      wildcard bins all_ones = {10'h3FF};
    }
  `endif

  cp_walk_pmpcfg_rs1: coverpoint ins.current.rs1_val {
    `ifdef UDB_MXLEN_32
      wildcard bins walking_ones_0  = {32'b00000000000000000000000000000001};
      wildcard bins walking_ones_2  = {32'b00000000000000000000000000000100};
      wildcard bins walking_ones_4  = {32'b00000000000000000000000000100000};
      wildcard bins walking_ones_5  = {32'b00000000000000000000000001000000};
      wildcard bins walking_ones_6  = {32'b00000000000000000000000010000000};
      wildcard bins walking_ones_7  = {32'b00000000000000000000000100000000};
      wildcard bins walking_ones_9  = {32'b00000000000000000000010000000000};
      wildcard bins walking_ones_11 = {32'b00000000000000000010000000000000};
      wildcard bins walking_ones_12 = {32'b00000000000000000100000000000000};
      wildcard bins walking_ones_13 = {32'b00000000000000001000000000000000};
      wildcard bins walking_ones_14 = {32'b00000000000000010000000000000000};
      wildcard bins walking_ones_16 = {32'b00000000000001000000000000000000};
      wildcard bins walking_ones_18 = {32'b00000000001000000000000000000000};
      wildcard bins walking_ones_19 = {32'b00000000010000000000000000000000};
      wildcard bins walking_ones_20 = {32'b00000000100000000000000000000000};
      wildcard bins walking_ones_21 = {32'b00000001000000000000000000000000};
      wildcard bins walking_ones_23 = {32'b00000100000000000000000000000000};
      wildcard bins walking_ones_25 = {32'b00100000000000000000000000000000};
      wildcard bins walking_ones_26 = {32'b01000000000000000000000000000000};
      wildcard bins walking_ones_27 = {32'b10000000000000000000000000000000};
    `endif
    `ifdef UDB_MXLEN_64
      wildcard bins walking_ones_0  = {64'b0000000000000000000000000000000000000000000000000000000000000001};
      wildcard bins walking_ones_2  = {64'b0000000000000000000000000000000000000000000000000000000000000100};
      wildcard bins walking_ones_4  = {64'b0000000000000000000000000000000000000000000000000000000000100000};
      wildcard bins walking_ones_5  = {64'b0000000000000000000000000000000000000000000000000000000001000000};
      wildcard bins walking_ones_6  = {64'b0000000000000000000000000000000000000000000000000000000010000000};
      wildcard bins walking_ones_7  = {64'b0000000000000000000000000000000000000000000000000000000100000000};
      wildcard bins walking_ones_9  = {64'b0000000000000000000000000000000000000000000000000000010000000000};
      wildcard bins walking_ones_11 = {64'b0000000000000000000000000000000000000000000000000010000000000000};
      wildcard bins walking_ones_12 = {64'b0000000000000000000000000000000000000000000000000100000000000000};
      wildcard bins walking_ones_13 = {64'b0000000000000000000000000000000000000000000000001000000000000000};
      wildcard bins walking_ones_14 = {64'b0000000000000000000000000000000000000000000000010000000000000000};
      wildcard bins walking_ones_16 = {64'b0000000000000000000000000000000000000000000001000000000000000000};
      wildcard bins walking_ones_18 = {64'b0000000000000000000000000000000000000000001000000000000000000000};
      wildcard bins walking_ones_19 = {64'b0000000000000000000000000000000000000000010000000000000000000000};
      wildcard bins walking_ones_20 = {64'b0000000000000000000000000000000000000000100000000000000000000000};
      wildcard bins walking_ones_21 = {64'b0000000000000000000000000000000000000001000000000000000000000000};
      wildcard bins walking_ones_23 = {64'b0000000000000000000000000000000000000100000000000000000000000000};
      wildcard bins walking_ones_25 = {64'b0000000000000000000000000000000000100000000000000000000000000000};
      wildcard bins walking_ones_26 = {64'b0000000000000000000000000000000001000000000000000000000000000000};
      wildcard bins walking_ones_27 = {64'b0000000000000000000000000000000010000000000000000000000000000000};
      wildcard bins walking_ones_28 = {64'b0000000000000000000000000000000100000000000000000000000000000000};
      wildcard bins walking_ones_30 = {64'b0000000000000000000000000000010000000000000000000000000000000000};
      wildcard bins walking_ones_32 = {64'b0000000000000000000000000010000000000000000000000000000000000000};
      wildcard bins walking_ones_33 = {64'b0000000000000000000000000100000000000000000000000000000000000000};
      wildcard bins walking_ones_34 = {64'b0000000000000000000000001000000000000000000000000000000000000000};
      wildcard bins walking_ones_35 = {64'b0000000000000000000000010000000000000000000000000000000000000000};
      wildcard bins walking_ones_37 = {64'b0000000000000000000001000000000000000000000000000000000000000000};
      wildcard bins walking_ones_39 = {64'b0000000000000000001000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_40 = {64'b0000000000000000010000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_41 = {64'b0000000000000000100000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_42 = {64'b0000000000000001000000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_44 = {64'b0000000000000100000000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_46 = {64'b0000000000100000000000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_47 = {64'b0000000001000000000000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_48 = {64'b0000000010000000000000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_49 = {64'b0000000100000000000000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_51 = {64'b0000010000000000000000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_53 = {64'b0010000000000000000000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_54 = {64'b0100000000000000000000000000000000000000000000000000000000000000};
      wildcard bins walking_ones_55 = {64'b1000000000000000000000000000000000000000000000000000000000000000};
    `endif
  }

  cp_zero_rs1: coverpoint ins.current.rs1_val {
    bins rs1_val = {0};
  }

  csrrw: coverpoint ins.current.insn {
    wildcard bins csrrw  = {CSRRW}; // Try to write pmpaddr or pmpcfg
  }

  legal_pmpaddr_entries: coverpoint ins.current.insn[31:20] {
    bins pmpaddr0   = {CSR_PMPADDR0};
    bins pmpaddr1   = {CSR_PMPADDR1};
    bins pmpaddr2   = {CSR_PMPADDR2};
    bins pmpaddr3   = {CSR_PMPADDR3};
    bins pmpaddr4   = {CSR_PMPADDR4};
    bins pmpaddr5   = {CSR_PMPADDR5};
    bins pmpaddr6   = {CSR_PMPADDR6};
    bins pmpaddr7   = {CSR_PMPADDR7};
    bins pmpaddr8   = {CSR_PMPADDR8};
    bins pmpaddr9   = {CSR_PMPADDR9};
    bins pmpaddr10  = {CSR_PMPADDR10};
    bins pmpaddr11  = {CSR_PMPADDR11};
    bins pmpaddr12  = {CSR_PMPADDR12};
    bins pmpaddr13  = {CSR_PMPADDR13};
    bins pmpaddr14  = {CSR_PMPADDR14};
    bins pmpaddr15  = {CSR_PMPADDR15};
    `ifdef UDB_NUM_PMP_ENTRIES_64
      bins pmpaddr16  = {CSR_PMPADDR16};
      bins pmpaddr17  = {CSR_PMPADDR17};
      bins pmpaddr18  = {CSR_PMPADDR18};
      bins pmpaddr19  = {CSR_PMPADDR19};
      bins pmpaddr20  = {CSR_PMPADDR20};
      bins pmpaddr21  = {CSR_PMPADDR21};
      bins pmpaddr22  = {CSR_PMPADDR22};
      bins pmpaddr23  = {CSR_PMPADDR23};
      bins pmpaddr24  = {CSR_PMPADDR24};
      bins pmpaddr25  = {CSR_PMPADDR25};
      bins pmpaddr26  = {CSR_PMPADDR26};
      bins pmpaddr27  = {CSR_PMPADDR27};
      bins pmpaddr28  = {CSR_PMPADDR28};
      bins pmpaddr29  = {CSR_PMPADDR29};
      bins pmpaddr30  = {CSR_PMPADDR30};
      bins pmpaddr31  = {CSR_PMPADDR31};
      bins pmpaddr32  = {CSR_PMPADDR32};
      bins pmpaddr33  = {CSR_PMPADDR33};
      bins pmpaddr34  = {CSR_PMPADDR34};
      bins pmpaddr35  = {CSR_PMPADDR35};
      bins pmpaddr36  = {CSR_PMPADDR36};
      bins pmpaddr37  = {CSR_PMPADDR37};
      bins pmpaddr38  = {CSR_PMPADDR38};
      bins pmpaddr39  = {CSR_PMPADDR39};
      bins pmpaddr40  = {CSR_PMPADDR40};
      bins pmpaddr41  = {CSR_PMPADDR41};
      bins pmpaddr42  = {CSR_PMPADDR42};
      bins pmpaddr43  = {CSR_PMPADDR43};
      bins pmpaddr44  = {CSR_PMPADDR44};
      bins pmpaddr45  = {CSR_PMPADDR45};
      bins pmpaddr46  = {CSR_PMPADDR46};
      bins pmpaddr47  = {CSR_PMPADDR47};
      bins pmpaddr48  = {CSR_PMPADDR48};
      bins pmpaddr49  = {CSR_PMPADDR49};
      bins pmpaddr50  = {CSR_PMPADDR50};
      bins pmpaddr51  = {CSR_PMPADDR51};
      bins pmpaddr52  = {CSR_PMPADDR52};
      bins pmpaddr53  = {CSR_PMPADDR53};
      bins pmpaddr54  = {CSR_PMPADDR54};
      bins pmpaddr55  = {CSR_PMPADDR55};
      bins pmpaddr56  = {CSR_PMPADDR56};
      bins pmpaddr57  = {CSR_PMPADDR57};
      bins pmpaddr58  = {CSR_PMPADDR58};
      bins pmpaddr59  = {CSR_PMPADDR59};
      bins pmpaddr60  = {CSR_PMPADDR60};
      bins pmpaddr61  = {CSR_PMPADDR61};
      bins pmpaddr62  = {CSR_PMPADDR62};
      bins pmpaddr63  = {CSR_PMPADDR63};
    `endif
  }

  legal_pmpcfg_entries_even: coverpoint ins.current.insn[31:20] {   // For writing walking ones in even PMPCFGs
    bins pmpcfg0   = {CSR_PMPCFG0};
    bins pmpcfg2   = {CSR_PMPCFG2};
    `ifdef UDB_NUM_PMP_ENTRIES_64
      bins pmpcfg4   = {CSR_PMPCFG4};
      bins pmpcfg6   = {CSR_PMPCFG6};
      bins pmpcfg8   = {CSR_PMPCFG8};
      bins pmpcfg10  = {CSR_PMPCFG10};
      bins pmpcfg12  = {CSR_PMPCFG12};
      bins pmpcfg14  = {CSR_PMPCFG14};
    `endif
  }

  `ifdef UDB_MXLEN_32
  legal_pmpcfg_entries_odd: coverpoint ins.current.insn[31:20] {   // For writing zero in odd PMPCFGs
    bins pmpcfg1   = {CSR_PMPCFG1};
    bins pmpcfg3   = {CSR_PMPCFG3};
    `ifdef UDB_NUM_PMP_ENTRIES_64
      bins pmpcfg5   = {CSR_PMPCFG5};
      bins pmpcfg7   = {CSR_PMPCFG7};
      bins pmpcfg9   = {CSR_PMPCFG9};
      bins pmpcfg11  = {CSR_PMPCFG11};
      bins pmpcfg13  = {CSR_PMPCFG13};
      bins pmpcfg15  = {CSR_PMPCFG15};
    `endif
  }
  `endif

  legal_pmpcfg_csrs: coverpoint ins.current.insn[31:20] {   // Every pmpcfg CSR of this XLEN
    bins pmpcfg0   = {CSR_PMPCFG0};
    bins pmpcfg2   = {CSR_PMPCFG2};
    `ifdef UDB_MXLEN_32
      bins pmpcfg1   = {CSR_PMPCFG1};
      bins pmpcfg3   = {CSR_PMPCFG3};
    `endif
    `ifdef UDB_NUM_PMP_ENTRIES_64
      bins pmpcfg4   = {CSR_PMPCFG4};
      bins pmpcfg6   = {CSR_PMPCFG6};
      bins pmpcfg8   = {CSR_PMPCFG8};
      bins pmpcfg10  = {CSR_PMPCFG10};
      bins pmpcfg12  = {CSR_PMPCFG12};
      bins pmpcfg14  = {CSR_PMPCFG14};
      `ifdef UDB_MXLEN_32
        bins pmpcfg5   = {CSR_PMPCFG5};
        bins pmpcfg7   = {CSR_PMPCFG7};
        bins pmpcfg9   = {CSR_PMPCFG9};
        bins pmpcfg11  = {CSR_PMPCFG11};
        bins pmpcfg13  = {CSR_PMPCFG13};
        bins pmpcfg15  = {CSR_PMPCFG15};
      `endif
    `endif
  }
//-------------------------------------------------------

  `ifdef UDB_NUM_PMP_ENTRIES_64
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  `ifdef PMP_ENTRY15_BELOW_BACKGROUND
    // The lowest-numbered of entries 15 and up that matches STANDARD_REGION, below the background entry
    pmp64: coverpoint pmp64_entry {
      bins entry[] = {[15:`UDB_NUM_USABLE_PMP_ENTRIES-2]};
    }
    // Its configuration: L = 1, X = 1, W = 0, R = 1
    pmp64_cfg: coverpoint {pmpcfg[pmp64_entry][7], pmpcfg[pmp64_entry][2:0]} {
      bins l_xr = {4'b1101};
    }
  `endif
  `endif
  `endif

  rs1_val_for_pmpcfg_A: coverpoint ins.current.rs1_val {
    bins OFF = {0};
    `ifdef UDB_MXLEN_32
      `ifdef UDB_PMP_TOR_SUPPORTED
        bins TOR   = {32'b00001000000010000000100000001000};
      `endif
      `ifdef UDB_PMP_NA4_SUPPORTED
        bins NA4   = {32'b00010000000100000001000000010000};
      `endif
      `ifdef UDB_PMP_NAPOT_SUPPORTED
        bins NAPOT = {32'b00011000000110000001100000011000};
      `endif
    `endif
    `ifdef UDB_MXLEN_64
      `ifdef UDB_PMP_TOR_SUPPORTED
        bins TOR   = {64'b0000100000001000000010000000100000001000000010000000100000001000};
      `endif
      `ifdef UDB_PMP_NA4_SUPPORTED
        bins NA4   = {64'b0001000000010000000100000001000000010000000100000001000000010000};
      `endif
      `ifdef UDB_PMP_NAPOT_SUPPORTED
        bins NAPOT = {64'b0001100000011000000110000001100000011000000110000001100000011000};
      `endif
    `endif
  }

//-------------------------------------------------------

  // Setting all 7 pmpcfg entries to NAPOT and rotating through the 6 legal XWR values.
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  pmp_entries_setup: coverpoint {pmpcfg_a[13:0], pmpcfg_l[6:0], pmpcfg_x[6:0], pmpcfg_wr[13:0]} {
    bins napot_legal_xwr = {42'b11_1111_1111_1111_1111111_0101010_00_1101_0011_0100};
  }
  `endif

  // 7 overlapping NAPOT regions all based at PMP_NAPOT_PRIORITY_REGION_START, with
  // sizes g_napot, 2x, 4x, 8x, 16x, 32x, 64x. The base is aligned to the
  // largest region size so every NAPOT entry is naturally aligned.
  // pmpaddr[i] = (PMP_NAPOT_PRIORITY_REGION_START >> 2) | ((1<<i) * g_napot/8 - 1),
  // compared on bits >= G because each is written while its entry is OFF.
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  napot_priority_regions: coverpoint (
                   ((pmpaddr[6] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START >> 2) | (64*(2**`k)-1)) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[5] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START >> 2) | (32*(2**`k)-1)) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[4] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START >> 2) | (16*(2**`k)-1)) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[3] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START >> 2) | ( 8*(2**`k)-1)) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[2] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START >> 2) | ( 4*(2**`k)-1)) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[1] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START >> 2) | ( 2*(2**`k)-1)) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[0] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START >> 2) | ( 1*(2**`k)-1)) & `PMP_PMPADDR_GRAINMASK))
                   ) {
    bins napot_regions = {1};
  }
  `endif

  // Address at the last word of each overlapping NAPOT region.
  // Region i has size (1<<i)*g_napot, so its last word is at REGIONSTART + (1<<i)*g_napot - 4.
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  addr_offset_for_priority_check: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_end_of_region6 = {(`PMP_NAPOT_PRIORITY_REGION_START + 64*`g_napot - 4) & `PMP_ADDR_LOWMASK};
    bins at_end_of_region5 = {(`PMP_NAPOT_PRIORITY_REGION_START + 32*`g_napot - 4) & `PMP_ADDR_LOWMASK};
    bins at_end_of_region4 = {(`PMP_NAPOT_PRIORITY_REGION_START + 16*`g_napot - 4) & `PMP_ADDR_LOWMASK};
    bins at_end_of_region3 = {(`PMP_NAPOT_PRIORITY_REGION_START +  8*`g_napot - 4) & `PMP_ADDR_LOWMASK};
    bins at_end_of_region2 = {(`PMP_NAPOT_PRIORITY_REGION_START +  4*`g_napot - 4) & `PMP_ADDR_LOWMASK};
    bins at_end_of_region1 = {(`PMP_NAPOT_PRIORITY_REGION_START +  2*`g_napot - 4) & `PMP_ADDR_LOWMASK};
    bins at_end_of_region0 = {(`PMP_NAPOT_PRIORITY_REGION_START +  1*`g_napot - 4) & `PMP_ADDR_LOWMASK};
  }
  `endif

//-------------------------------------------------------

  // {NAPOT, OFF, NAPOT, OFF} and {1111, 1000, 1101, 1000}
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  cfg_first_four_entries: coverpoint {pmpcfg[3],pmpcfg[2],pmpcfg[1],pmpcfg[0]} {
    bins cfg_regions = {32'h9F809D80};
  }
  `endif

  // pmpaddr0 and pmpaddr2 are OFF but set to the access address (PMP_NAPOT_REGION_START >> 2),
  // verifying they are ignored. pmpaddr1 and pmpaddr3 are NAPOT covering PMP_NAPOT_REGION_START.
  // All four are written while OFF, so they are compared on bits >= G.
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  first_four_pmp_entries: coverpoint (
                    ((pmpaddr[0] & `PMP_PMPADDR_GRAINMASK) == ((`PMP_NAPOT_REGION_START >> 2) & `PMP_PMPADDR_GRAINMASK)) &&
                    ((pmpaddr[1] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_REGION_START >> 2) | ((2**`k)-1)) & `PMP_PMPADDR_GRAINMASK)) &&
                    ((pmpaddr[2] & `PMP_PMPADDR_GRAINMASK) == ((`PMP_NAPOT_REGION_START >> 2) & `PMP_PMPADDR_GRAINMASK)) &&
                    ((pmpaddr[3] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_REGION_START >> 2) | ((2**`k)-1)) & `PMP_PMPADDR_GRAINMASK))
                    ) {
    bins pmp_entries = {1};
  }
  `endif

//-------------------------------------------------------

  all_pmp_entries_off: coverpoint {pmpcfg_a, pmpcfg[15][4:3]} { // Including Background Top PMP Entry
    bins PMP_OFF = {0};
  }

  // pack_pmpaddr has all the pmpaddr csrs, so when it's zero implies all pmpaddr = 0
  all_pmpaddr_zero: coverpoint pack_pmpaddr { // Including Background Top PMP Entry
    bins pmpaddr_zeros = {0};
  }

//-------------------------------------------------------

  `ifdef UDB_PMP_TOR_SUPPORTED
    // TOR twins (see pmp_tor_entry): the deciding entry is a TOR region over the same bytes as the
    // NAPOT tests' region, at most entry PMP_TOR_TOP_ENTRY (13 for the walks)
    tor_entry_walk: coverpoint tor_entry {
      bins entry[] = {[1:`PMP_TOR_WALK_TOP]};
    }
    // Odd entries 1, 3, 5, ...: index (entry - 1) / 2
    tor_entry_odd: coverpoint (tor_entry >> 1) iff (tor_entry[0]) {
      bins entry[] = {[0:(`PMP_TOR_WALK_TOP - 1) / 2]};
    }
    tor_entry_odd_all: coverpoint (tor_entry >> 1) iff (tor_entry[0]) {
      bins entry[] = {[0:(`PMP_TOR_TOP_ENTRY - 1) / 2]};
    }
    tor_rwx000: coverpoint tor_cfg {          // L = 0, A = TOR, XWR = 000
      bins l0_xwr000 = {8'b00001000};
    }
    tor_x0: coverpoint tor_cfg {              // L = 1, A = TOR, X = 0
      wildcard bins x0 = {8'b100010??};
    }
    tor_x1: coverpoint tor_cfg {              // L = 1, A = TOR, X = 1
      wildcard bins x1 = {8'b100011??};
    }
    tor_rw00: coverpoint tor_cfg {            // L = 1, A = TOR, WR = 00
      wildcard bins rw00 = {8'b10001?00};
    }
    tor_rw10: coverpoint tor_cfg {            // L = 1, A = TOR, WR = 01 (R only)
      wildcard bins rw10 = {8'b10001?01};
    }
    tor_rw11: coverpoint tor_cfg {            // L = 1, A = TOR, WR = 11
      wildcard bins rw11 = {8'b10001?11};
    }
    tor_xr_locked: coverpoint tor_cfg {       // L = 1, A = TOR, XWR = 101
      bins l1_xwr101 = {8'b10001101};
    }

    // Three nested TOR regions with a common base on entries 1, 3 and 5, of g_napot times 1, 2 and 4,
    // XWR = 000, 101, 011; entries 0, 2 and 4 hold the base
    priority_tor_setup: coverpoint (
                   ({pmpcfg[5], pmpcfg[4], pmpcfg[3], pmpcfg[2], pmpcfg[1], pmpcfg[0]} == 48'h8B008D008800) &&
                   ((pmpaddr[0] & `PMP_PMPADDR_GRAINMASK) == ((`PMP_NAPOT_PRIORITY_REGION_START >> 2) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[2] & `PMP_PMPADDR_GRAINMASK) == ((`PMP_NAPOT_PRIORITY_REGION_START >> 2) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[4] & `PMP_PMPADDR_GRAINMASK) == ((`PMP_NAPOT_PRIORITY_REGION_START >> 2) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[1] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START + 1*`g_napot) >> 2) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[3] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START + 2*`g_napot) >> 2) & `PMP_PMPADDR_GRAINMASK)) &&
                   ((pmpaddr[5] & `PMP_PMPADDR_GRAINMASK) == (((`PMP_NAPOT_PRIORITY_REGION_START + 4*`g_napot) >> 2) & `PMP_PMPADDR_GRAINMASK))
                   ) {
      bins tor_regions = {1};
    }
    addr_offset_for_priority_tor: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins at_end_of_region2 = {(`PMP_NAPOT_PRIORITY_REGION_START + 4*`g_napot - 4) & `PMP_ADDR_LOWMASK};
      bins at_end_of_region1 = {(`PMP_NAPOT_PRIORITY_REGION_START + 2*`g_napot - 4) & `PMP_ADDR_LOWMASK};
      bins at_end_of_region0 = {(`PMP_NAPOT_PRIORITY_REGION_START + 1*`g_napot - 4) & `PMP_ADDR_LOWMASK};
    }

    // Entries 3..0 = TOR XWR = 111, OFF, TOR XR, OFF, all L = 1; entries 0 and 2 hold the base, 1 and 3 the top
    cfg_first_four_entries_tor: coverpoint {pmpcfg[3],pmpcfg[2],pmpcfg[1],pmpcfg[0]} {
      bins cfg_regions = {32'h8F808D80};
    }
    first_four_pmp_entries_tor: coverpoint (
                    ((pmpaddr[0] & `PMP_PMPADDR_GRAINMASK) == (`PMP_TOR_TWIN_BASE & `PMP_PMPADDR_GRAINMASK)) &&
                    ((pmpaddr[1] & `PMP_PMPADDR_GRAINMASK) == (`PMP_TOR_TWIN_TOP & `PMP_PMPADDR_GRAINMASK)) &&
                    ((pmpaddr[2] & `PMP_PMPADDR_GRAINMASK) == (`PMP_TOR_TWIN_BASE & `PMP_PMPADDR_GRAINMASK)) &&
                    ((pmpaddr[3] & `PMP_PMPADDR_GRAINMASK) == (`PMP_TOR_TWIN_TOP & `PMP_PMPADDR_GRAINMASK))
                    ) {
      bins pmp_entries = {1};
    }

    cp_cfg_X1_all_tor: cross priv_mode_m, exec_instr, tor_entry_odd, tor_x1, addr_in_region ;
    cp_cfg_X0_all_tor: cross priv_mode_m, exec_instr, tor_entry_odd, tor_x0, addr_in_region ;

    cp_cfg_Rw00_all_tor: cross priv_mode_m, read_instr, tor_entry_odd, tor_rw00, addr_in_region ;
    cp_cfg_Rw10_all_tor: cross priv_mode_m, read_instr, tor_entry_odd, tor_rw10, addr_in_region ;
    cp_cfg_Rw11_all_tor: cross priv_mode_m, read_instr, tor_entry_odd, tor_rw11, addr_in_region ;
    cp_cfg_rW00_all_tor: cross priv_mode_m, write_instr, tor_entry_odd, tor_rw00, addr_in_region ;
    cp_cfg_rW10_all_tor: cross priv_mode_m, write_instr, tor_entry_odd, tor_rw10, addr_in_region ;
    cp_cfg_rW11_all_tor: cross priv_mode_m, write_instr, tor_entry_odd, tor_rw11, addr_in_region ;

    cp_cfg_L_access_exec_tor: cross priv_mode_m, exec_instr, tor_entry_walk, tor_rwx000, addr_in_region ;
    cp_cfg_L_access_read_tor: cross priv_mode_m, read_instr_lw, tor_entry_walk, tor_rwx000, addr_in_region ;
    cp_cfg_L_access_write_tor: cross priv_mode_m, write_instr_sw, tor_entry_walk, tor_rwx000, addr_in_region ;

    cp_priority_tor_lw: cross priv_mode_m, priority_tor_setup, addr_offset_for_priority_tor, read_instr_lw ;
    cp_priority_tor_sw: cross priv_mode_m, priority_tor_setup, addr_offset_for_priority_tor, write_instr_sw ;
    cp_priority_tor_jalr: cross priv_mode_m, priority_tor_setup, addr_offset_for_priority_tor, exec_instr ;

    cp_priority_off_tor_lw: cross priv_mode_m, cfg_first_four_entries_tor, first_four_pmp_entries_tor, read_instr_lw ;
    cp_priority_off_tor_sw: cross priv_mode_m, cfg_first_four_entries_tor, first_four_pmp_entries_tor, write_instr_sw ;
    cp_priority_off_tor_jalr: cross priv_mode_m, cfg_first_four_entries_tor, first_four_pmp_entries_tor, exec_instr ;

    cp_all_entries_tor_lw: cross priv_mode_m, read_instr_lw, tor_entry_odd_all, tor_xr_locked, addr_in_region ;
    cp_all_entries_tor_sw: cross priv_mode_m, write_instr_sw, tor_entry_odd_all, tor_xr_locked, addr_in_region ;
    cp_all_entries_tor_jalr: cross priv_mode_m, exec_instr, tor_entry_odd_all, tor_xr_locked, addr_in_region ;
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_X: cross priv_mode_m, legal_lxwr, exec_instr, addr_in_region ;
    cp_cfg_R: cross priv_mode_m, legal_lxwr, read_instr, addr_in_region ;
    cp_cfg_W: cross priv_mode_m, legal_lxwr, write_instr, addr_in_region ;

    cp_cfg_X1_all: cross priv_mode_m, exec_instr, X1, addr_in_region ;
    cp_cfg_X0_all: cross priv_mode_m, exec_instr, X0, addr_in_region ;

    cp_cfg_Rw00_all: cross priv_mode_m, read_instr, RW00, addr_in_region ;
    cp_cfg_Rw10_all: cross priv_mode_m, read_instr, RW10, addr_in_region ;
    cp_cfg_Rw11_all: cross priv_mode_m, read_instr, RW11, addr_in_region ;
    cp_cfg_rW00_all: cross priv_mode_m, write_instr, RW00, addr_in_region ;
    cp_cfg_rW10_all: cross priv_mode_m, write_instr, RW10, addr_in_region ;
    cp_cfg_rW11_all: cross priv_mode_m, write_instr, RW11, addr_in_region ;

    cp_cfg_L_access_exec: cross priv_mode_m, exec_instr, RWX000, addr_in_region ;
    cp_cfg_L_access_read: cross priv_mode_m, read_instr_lw, RWX000, addr_in_region ;
    cp_cfg_L_access_write: cross priv_mode_m, write_instr_sw, RWX000, addr_in_region ;
  `endif

  cp_cfg_L_modify: cross priv_mode_m, lock_checking, pmp_region, pmp_csr_to_write ;

  cp_cfg_A_all_even: cross priv_mode_m, rs1_val_for_pmpcfg_A, csrrw, legal_pmpcfg_entries_even ;
  `ifdef UDB_MXLEN_32
    cp_cfg_A_all_odd: cross priv_mode_m, rs1_val_for_pmpcfg_A, csrrw, legal_pmpcfg_entries_odd ;
  `endif

  // csrrw of each pmpcfg CSR with L = 0, XWR = 111 and an unsupported A in every byte
  `ifdef PMP_A_MODE_UNSUPPORTED
    rs1_val_pmpcfg_unsupported_A: coverpoint ins.current.rs1_val {
      `ifndef UDB_PMP_NA4_SUPPORTED
        bins na4 = {{(`UDB_MXLEN/8){8'h17}}};
      `endif
      `ifndef UDB_PMP_TOR_SUPPORTED
        bins tor = {{(`UDB_MXLEN/8){8'h0f}}};
      `endif
      `ifndef UDB_PMP_NAPOT_SUPPORTED
        bins napot = {{(`UDB_MXLEN/8){8'h1f}}};
      `endif
    }
    cp_cfg_A_unsupported: cross priv_mode_m, rs1_val_pmpcfg_unsupported_A, csrrw, legal_pmpcfg_csrs ;
  `endif

  cp_cfg_A_OFF_all_read : cross priv_mode_m, pmpcfgA_OFF, read_instr_lw, addr_in_region;
  cp_cfg_A_OFF_all_write : cross priv_mode_m, pmpcfgA_OFF, write_instr_sw, addr_in_region;
  cp_cfg_A_OFF_all_exec : cross priv_mode_m, pmpcfgA_OFF, exec_instr, addr_in_region;

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_A_napot_all: cross priv_mode_m, pmpcfgA_NAPOT, read_instr_lw, addr_offset_cp_cfg_A_napot_all;

    cp_cfg_A_napot_x : cross priv_mode_m, legal_RWX_L_NAPOT, address_offsets_napot, exec_instr;
    cp_cfg_A_napot_r : cross priv_mode_m, legal_RWX_L_NAPOT, address_offsets_napot, read_instr_lw;
    cp_cfg_A_napot_w : cross priv_mode_m, legal_RWX_L_NAPOT, address_offsets_napot, write_instr_sw;
  `endif

  `ifdef UDB_PMP_NA4_SUPPORTED
    cp_cfg_A_NA4_all: cross priv_mode_m, pmpcfgA_NA4, read_instr_lw, addr_offset_cp_cfg_A_na4 ;

    cp_cfg_A_na4_x : cross priv_mode_m, legal_RWX_L_NA4, addr_offset_cp_cfg_A_na4, exec_instr ;
    cp_cfg_A_na4_r : cross priv_mode_m, legal_RWX_L_NA4, addr_offset_cp_cfg_A_na4, read_instr_lw ;
    cp_cfg_A_na4_w : cross priv_mode_m, legal_RWX_L_NA4, addr_offset_cp_cfg_A_na4, write_instr_sw ;
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    cp_cfg_A_tor_x : cross priv_mode_m, legal_RWX_L_TOR, address_offsets_tor, exec_instr;
    cp_cfg_A_tor_r : cross priv_mode_m, legal_RWX_L_TOR, address_offsets_tor, read_instr_lw;
    cp_cfg_A_tor_w : cross priv_mode_m, legal_RWX_L_TOR, address_offsets_tor, write_instr_sw;

    cp_cfg_A_tor0_r: cross priv_mode_m, addr_offset_cp_cfg_A_tor0, pmp_addr_for_tor0,pmpcfg_for_tor0, read_instr_lw ;
    cp_cfg_A_tor0_w: cross priv_mode_m, addr_offset_cp_cfg_A_tor0, pmp_addr_for_tor0,pmpcfg_for_tor0, write_instr_sw ;
    cp_cfg_A_tor0_x: cross priv_mode_m, addr_offset_cp_cfg_A_tor0, pmp_addr_for_tor0,pmpcfg_for_tor0, exec_instr;

    cp_cfg_A_tor_all0: cross priv_mode_m, addr_for_tor_all_region0, pmpaddr_for_tor_region0, RWXL_i111_pmp0cfg, read_instr_lw;
    cp_cfg_A_tor_all1: cross priv_mode_m, addr_for_tor_all_region1, pmpaddr_for_tor_region1, RWXL_i001_pmp1cfg, read_instr_lw;
    cp_cfg_A_tor_all2: cross priv_mode_m, addr_for_tor_all_region2, pmpaddr_for_tor_region2, RWXL_i001_pmp2cfg, read_instr_lw;
    cp_cfg_A_tor_all3: cross priv_mode_m, addr_for_tor_all_region3, pmpaddr_for_tor_region3, RWXL_i001_pmp3cfg, read_instr_lw;
    cp_cfg_A_tor_all4: cross priv_mode_m, addr_for_tor_all_region4, pmpaddr_for_tor_region4, RWXL_i001_pmp4cfg, read_instr_lw;
    cp_cfg_A_tor_all5: cross priv_mode_m, addr_for_tor_all_region5, pmpaddr_for_tor_region5, RWXL_i001_pmp5cfg, read_instr_lw;
    cp_cfg_A_tor_all6: cross priv_mode_m, addr_for_tor_all_region6, pmpaddr_for_tor_region6, RWXL_i001_pmp6cfg, read_instr_lw;
    `ifdef PMP_ENTRY7_BELOW_BACKGROUND
    cp_cfg_A_tor_all7: cross priv_mode_m, addr_for_tor_all_region7, pmpaddr_for_tor_region7, RWXL_i001_pmp7cfg, read_instr_lw;
    `endif
    `ifdef PMP_ENTRY8_BELOW_BACKGROUND
    cp_cfg_A_tor_all8: cross priv_mode_m, addr_for_tor_all_region8, pmpaddr_for_tor_region8, RWXL_i001_pmp8cfg, read_instr_lw;
    `endif
    `ifdef PMP_ENTRY9_BELOW_BACKGROUND
    cp_cfg_A_tor_all9: cross priv_mode_m, addr_for_tor_all_region9, pmpaddr_for_tor_region9, RWXL_i001_pmp9cfg, read_instr_lw;
    `endif
    `ifdef PMP_ENTRY10_BELOW_BACKGROUND
    cp_cfg_A_tor_all10: cross priv_mode_m, addr_for_tor_all_region10, pmpaddr_for_tor_region10, RWXL_i001_pmp10cfg, read_instr_lw;
    `endif
    `ifdef PMP_ENTRY11_BELOW_BACKGROUND
    cp_cfg_A_tor_all11: cross priv_mode_m, addr_for_tor_all_region11, pmpaddr_for_tor_region11, RWXL_i001_pmp11cfg, read_instr_lw;
    `endif
    `ifdef PMP_ENTRY12_BELOW_BACKGROUND
    cp_cfg_A_tor_all12: cross priv_mode_m, addr_for_tor_all_region12, pmpaddr_for_tor_region12, RWXL_i001_pmp12cfg, read_instr_lw;
    `endif
    `ifdef PMP_ENTRY13_BELOW_BACKGROUND
    cp_cfg_A_tor_all13: cross priv_mode_m, addr_for_tor_all_region13, pmpaddr_for_tor_region13, RWXL_i001_pmp13cfg, read_instr_lw;
    `endif
    `ifdef PMP_ENTRY14_BELOW_BACKGROUND
    cp_cfg_A_tor_all14: cross priv_mode_m, addr_for_tor_all_region14, pmpaddr_for_tor_region14, RWXL_i001_pmp14cfg, read_instr_lw;
    `endif

    cp_cfg_A_tor_bot_L0_x: cross priv_mode_m, addr_for_tor_bot, pmpcfg_tor_bot_L0, pmp_addr_for_tor_bot, exec_instr;
    cp_cfg_A_tor_bot_L0_w: cross priv_mode_m, addr_for_tor_bot, pmpcfg_tor_bot_L0, pmp_addr_for_tor_bot, write_instr_sw;
    cp_cfg_A_tor_bot_L0_r: cross priv_mode_m, addr_for_tor_bot, pmpcfg_tor_bot_L0, pmp_addr_for_tor_bot, read_instr_lw;

    cp_cfg_A_tor_bot_L1_x: cross priv_mode_m, addr_for_tor_bot, pmpcfg_tor_bot_L1, pmp_addr_for_tor_bot, exec_instr;
    cp_cfg_A_tor_bot_L1_w: cross priv_mode_m, addr_for_tor_bot, pmpcfg_tor_bot_L1, pmp_addr_for_tor_bot, write_instr_sw;
    cp_cfg_A_tor_bot_L1_r: cross priv_mode_m, addr_for_tor_bot, pmpcfg_tor_bot_L1, pmp_addr_for_tor_bot, read_instr_lw;

    cp_cfg_A_tor_nonoverlap1_x: cross priv_mode_m, addr_for_tor_nonoverlap, pmpcfg_tor_nonoverlap, pmp_addr_for_tor_nonoverlap1, exec_instr;
    cp_cfg_A_tor_nonoverlap1_w: cross priv_mode_m, addr_for_tor_nonoverlap, pmpcfg_tor_nonoverlap, pmp_addr_for_tor_nonoverlap1, write_instr_sw;
    cp_cfg_A_tor_nonoverlap1_r: cross priv_mode_m, addr_for_tor_nonoverlap, pmpcfg_tor_nonoverlap, pmp_addr_for_tor_nonoverlap1, read_instr_lw;

    cp_cfg_A_tor_nonoverlap2_x: cross priv_mode_m, addr_for_tor_nonoverlap, pmpcfg_tor_nonoverlap, pmp_addr_for_tor_nonoverlap2, exec_instr;
    cp_cfg_A_tor_nonoverlap2_w: cross priv_mode_m, addr_for_tor_nonoverlap, pmpcfg_tor_nonoverlap, pmp_addr_for_tor_nonoverlap2, write_instr_sw;
    cp_cfg_A_tor_nonoverlap2_r: cross priv_mode_m, addr_for_tor_nonoverlap, pmpcfg_tor_nonoverlap, pmp_addr_for_tor_nonoverlap2, read_instr_lw;

    cp_cfg_A_tor_nonoverlap3_x: cross priv_mode_m, addr_for_tor_nonoverlap, pmpcfg_tor_nonoverlap, pmp_addr_for_tor_nonoverlap3, exec_instr;
    cp_cfg_A_tor_nonoverlap3_w: cross priv_mode_m, addr_for_tor_nonoverlap, pmpcfg_tor_nonoverlap, pmp_addr_for_tor_nonoverlap3, write_instr_sw;
    cp_cfg_A_tor_nonoverlap3_r: cross priv_mode_m, addr_for_tor_nonoverlap, pmpcfg_tor_nonoverlap, pmp_addr_for_tor_nonoverlap3, read_instr_lw;
  `endif

  `ifdef UDB_MXLEN_64
    cp_pmpaddr_upper_zero: cross priv_mode_m, cp_pmpaddr_upper_zero_rs1, csrrw, legal_pmpaddr_entries ;
  `endif
  cp_pmpcfg_walk: cross priv_mode_m, cp_walk_pmpcfg_rs1, csrrw, legal_pmpcfg_entries_even ;
  `ifdef UDB_MXLEN_32
    cp_pmpcfg_walk_odd: cross priv_mode_m, cp_walk_pmpcfg_rs1, csrrw, legal_pmpcfg_entries_odd ;
  `endif
  `ifdef UDB_MXLEN_32
    // Will throw illegal instruction when XLEN = 64.
    cp_pmpcfg_zero: cross priv_mode_m, cp_zero_rs1, csrrw, legal_pmpcfg_entries_odd ;
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  `ifdef UDB_NUM_PMP_ENTRIES_64
  `ifdef PMP_ENTRY15_BELOW_BACKGROUND
    cp_pmp64_write: cross priv_mode_m, write_instr_sw, pmp64, pmp64_cfg;
    cp_pmp64_read: cross priv_mode_m, read_instr_lw, pmp64, pmp64_cfg;
  `endif
  `endif

    cp_priority_lw: cross priv_mode_m, pmp_entries_setup, napot_priority_regions, addr_offset_for_priority_check, read_instr_lw ;
    cp_priority_sw: cross priv_mode_m, pmp_entries_setup, napot_priority_regions, addr_offset_for_priority_check, write_instr_sw ;
    cp_priority_jalr: cross priv_mode_m, pmp_entries_setup, napot_priority_regions, addr_offset_for_priority_check, exec_instr ;

    cp_priority_off_lw: cross priv_mode_m, cfg_first_four_entries, first_four_pmp_entries, read_instr_lw ;
    cp_priority_off_sw: cross priv_mode_m, cfg_first_four_entries, first_four_pmp_entries, write_instr_sw ;
    cp_priority_off_jalr: cross priv_mode_m, cfg_first_four_entries, first_four_pmp_entries, exec_instr ;
  `endif

  cp_none_lw: cross priv_mode_m, all_pmp_entries_off, all_pmpaddr_zero, read_instr_lw ;
  cp_none_sw: cross priv_mode_m, all_pmp_entries_off, all_pmpaddr_zero, write_instr_sw ;
  cp_none_jalr: cross priv_mode_m, all_pmp_entries_off, all_pmpaddr_zero, exec_instr ;

  // For cp_grain, writing and reading from pmpaddr0 and pmpcfg0 is a part of the test, even though it is
  // too difficult to check with the coverpoint. Below is the snippet of the code

  /*li t0, 8'b00011111
  li t1, 8'b00000111
  csrw pmpcfg0, t0 #pmpcfg0.A = NAPOT
  li t0, {0/1s/checkerboard}
  csrw pmpaddr0, t0 # pmpaddr0 = value under test
  csrr t2, pmpaddr0
  SIGUPD(t2) # read back pmpaddr0, which should have G-1 trailing 1s
  csrw pmpcfg0, t1 # pmpcfg0.A = OFF
  csrr t2, pmpaddr0
  SIGUPD(t2) # read back pmpaddr0, which should have G trailing 0s*/
  `ifndef UDB_PMP_GRANULARITY_2
    cp_grain_OFF_to_OFF : cross priv_mode_m, pmpcfg0_A_mode_was_OFF, pmpcfg0_A_mode_is_OFF ;
    `ifdef UDB_PMP_NAPOT_SUPPORTED
      cp_grain_OFF_to_NAPOT : cross priv_mode_m, pmpcfg0_A_mode_was_OFF, pmpcfg0_A_mode_is_NAPOT ;
      cp_grain_NAPOT_to_OFF : cross priv_mode_m, pmpcfg0_A_mode_was_NAPOT, pmpcfg0_A_mode_is_OFF ;
      cp_grain_NAPOT_to_NAPOT : cross priv_mode_m, pmpcfg0_A_mode_was_NAPOT, pmpcfg0_A_mode_is_NAPOT ;
    `endif
    `ifdef UDB_PMP_TOR_SUPPORTED
      cp_grain_OFF_to_TOR : cross priv_mode_m, pmpcfg0_A_mode_was_OFF, pmpcfg0_A_mode_is_TOR ;
      `ifdef UDB_PMP_NAPOT_SUPPORTED
        cp_grain_NAPOT_to_TOR : cross priv_mode_m, pmpcfg0_A_mode_was_NAPOT, pmpcfg0_A_mode_is_TOR ;
      `endif
    `endif
  `endif

  cp_grain_check_write: cross priv_mode_m, pmpcfg_for_cp_grain_check, value_to_write, csrw_to_pmpaddr0;
  cp_grain_check_read: cross priv_mode_m, pmpcfg_for_cp_grain_check, csrr_to_pmpaddr0;

  // cp_pmpcfg_xwr_all and cp_pmpcfg_rw01_rsv: csrrw pmpcfg0 with pmp0cfg L = 0, A = OFF or NAPOT, each XWR
  pmpcfg0_csrrw: coverpoint ins.current.insn {
    wildcard bins csrrw = {CSRRW} iff (ins.current.insn[31:20] == CSR_PMPCFG0);
  }
  pmp0cfg_xwr: coverpoint ins.current.rs1_val[2:0] iff (ins.current.rs1_val[7] == 1'b0) {
    bins xwr[] = {[0:7]};
  }
  pmp0cfg_a_off_napot: coverpoint ins.current.rs1_val[4:3] {
    bins off = {2'b00};
    `ifdef UDB_PMP_NAPOT_SUPPORTED
      bins napot = {2'b11};
    `endif
  }
  // R = 0, W = 1 is reserved while mseccfg.MML = 0
  pmp0cfg_rw01: coverpoint ins.current.rs1_val[7:0] {
    wildcard bins w_only = {8'b000??010};
    wildcard bins xw     = {8'b000??110};
  }
  cp_pmpcfg_xwr_all: cross priv_mode_m, pmpcfg0_csrrw, pmp0cfg_xwr, pmp0cfg_a_off_napot;
  cp_pmpcfg_rw01_rsv: cross priv_mode_m, pmpcfg0_csrrw, pmp0cfg_rw01;

  `include "general/RISCV_coverage_pmp_partial_match_coverpoints.svh"
  `ifdef UDB_MXLEN_64
    `ifdef UDB_PMP_NA4_SUPPORTED
      cp_na4_boundary: cross priv_mode_m, pmp0cfg_na4_xwr111, na4_dword_half, ld_sd_instr;
    `endif
    `ifdef UDB_PMP_TOR_SUPPORTED
      `ifdef UDB_PMP_GRANULARITY_2
        cp_tor_boundary: cross priv_mode_m, pmp1cfg_tor_xwr111, tor_4byte_region, tor_dword_half, ld_sd_instr;
      `endif
    `endif
  `endif

endgroup

function void pmp_Sm_sample(int hart, int issue, ins_t ins);

  logic [7:0] pmpcfg [63:0];
  logic [`UDB_MXLEN-1:0] pmpaddr [62:0];
  logic [16*`UDB_MXLEN-1:0] pack_pmpaddr;
  logic [29:0] pmpcfg_wr, pmpcfg_a;      // for first 15 Regions
  logic [14:0] pmpcfg_x, pmpcfg_l, pmp_hit;   // for first 15 Regions
  int pmp64_entry;
  int tor_entry;                              // TOR twins: see pmp_tor_entry
  logic [63:0] napot_ones;                    // pmpaddr[G-2:0], which read as one in NAPOT mode

  `ifdef UDB_MXLEN_32
      // Each pmpcfg CSR holds 4 region configs in 32-bit (4x 8-bit)
      for (int i = 0; i < 16; i++) begin
        logic [31:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(i));
        pmpcfg[i*4 + 0] = cfg_word[7:0];
        pmpcfg[i*4 + 1] = cfg_word[15:8];
        pmpcfg[i*4 + 2] = cfg_word[23:16];
        pmpcfg[i*4 + 3] = cfg_word[31:24];
      end
  `elsif UDB_MXLEN_64
      // Each pmpcfg CSR holds 8 region configs in 64-bit (8x 8-bit)
    for (int i = 0; i < 8; i++) begin
      logic [63:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(2*i));
      pmpcfg[i*8 + 0] = cfg_word[7:0];
      pmpcfg[i*8 + 1] = cfg_word[15:8];
      pmpcfg[i*8 + 2] = cfg_word[23:16];
      pmpcfg[i*8 + 3] = cfg_word[31:24];
      pmpcfg[i*8 + 4] = cfg_word[39:32];
      pmpcfg[i*8 + 5] = cfg_word[47:40];
      pmpcfg[i*8 + 6] = cfg_word[55:48];
      pmpcfg[i*8 + 7] = cfg_word[63:56];
    end
  `endif

  napot_ones = (`UDB_PMP_GRANULARITY > 3) ? (64'd1 << (`UDB_PMP_GRANULARITY - 3)) - 1 : '0;
  for (int j = 0; j < 63; j++) begin
    pmpaddr[j] = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0 + 12'(j));
    // A PMPCFG.A transition changes PMPADDR readback without an explicit
    // PMPADDR write event in RVVI. Restore only the bits architecturally
    // fixed to one in NAPOT mode at this grain; writable address bits stay intact.
    if (pmpcfg[j][4:3] == 2'b11)
      pmpaddr[j] |= napot_ones[`UDB_MXLEN-1:0];
  end

  for (int k = 0; k < 15; k++) begin  // Check for first 15 PMP regions
    // Match on code-size-invariant low bits (see PMP_PMPADDR_GRAINMASK): the region-under-test's
    // absolute address drifts with test code size, but its low bits are fixed.
    pmp_hit[k] = ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`STANDARD_REGION     & `PMP_PMPADDR_GRAINMASK))
              || ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`NON_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK));
  end

  pmp64_entry = 0;
  for (int k = 62; k >= 15; k--) begin
    if ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK)) pmp64_entry = k;
  end

  pack_pmpaddr = { get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR15)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR14)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR13)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR12)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR11)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR10)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR9)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR8)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR7)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR6)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR5)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR4)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR3)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR2)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR1)
                  ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0)
                };

  `ifdef UDB_MXLEN_32
    pmpcfg_wr = {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp14cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp13cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp12cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp7cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp6cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp5cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp4cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_xwr")[1:0]
          };
  `endif
  `ifdef UDB_MXLEN_64
    pmpcfg_wr = {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp14cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp13cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp12cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp7cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp6cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp5cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp4cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_xwr")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_xwr")[1:0]
          };
  `endif

  `ifdef UDB_MXLEN_32
    pmpcfg_x =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp14cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp13cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp12cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp7cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp6cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp5cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp4cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_xwr")[2]
          };
  `endif
  `ifdef UDB_MXLEN_64
    pmpcfg_x =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp14cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp13cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp12cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp7cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp6cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp5cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp4cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_xwr")[2],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_xwr")[2]
          };
  `endif

  `ifdef UDB_MXLEN_32
    pmpcfg_a =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp14cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp13cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp12cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp7cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp6cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp5cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp4cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_a")[1:0]
          };
  `endif
  `ifdef UDB_MXLEN_64
    pmpcfg_a =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp14cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp13cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp12cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp7cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp6cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp5cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp4cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_a")[1:0]
          };
  `endif

  `ifdef UDB_MXLEN_32
    pmpcfg_l =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp14cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp13cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp12cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp7cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp6cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp5cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp4cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_l")[0]
          };
  `endif
  `ifdef UDB_MXLEN_64
    pmpcfg_l =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp14cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp13cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp12cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp7cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp6cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp5cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp4cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_l")[0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_l")[0]
          };
  `endif
  tor_entry = pmp_tor_entry(pmpcfg, pmpaddr, `PMP_TOR_TWIN_BASE, `PMP_TOR_TWIN_TOP);
  PMP_Sm_cg.sample(ins, pmpcfg, pmpaddr, pack_pmpaddr, pmpcfg_wr, pmpcfg_a, pmpcfg_x, pmpcfg_l, pmp_hit, pmp64_entry,
                   tor_entry, (tor_entry == 0) ? 8'h00 : pmpcfg[tor_entry]);
endfunction

`ifdef U_SUPPORTED
covergroup PMP_U_cg with function sample(ins_t ins, logic [16*`UDB_MXLEN-1:0] pack_pmpaddr, logic [31:0] pmpcfg_a, logic [7:0] pmpcfg [63:0],logic [14:0] pmp_hit, logic [7:0] tor_cfg);
  option.per_instance = 0;
  `include  "general/RISCV_coverage_standard_coverpoints.svh"

  addr_in_region: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};
  }

  // Bins are relative to PMP_NAPOT_REGION_START (not PMP_REGION_START): the actual
  // NAPOT region-under-test sits g_napot-aligned to avoid swallowing the return-pad
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  addr_offset_napot: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_base    = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};           // Access exactly at the region base
    bins below_base    = {(`PMP_NAPOT_REGION_START - 4) & `PMP_ADDR_LOWMASK};         // Access 4 bytes below the region
    bins just_inside  = {(`PMP_NAPOT_REGION_START + 4) & `PMP_ADDR_LOWMASK};         // Access 4 bytes into the region
    bins highest_word = {(`PMP_NAPOT_REGION_START + `g_napot - 4) & `PMP_ADDR_LOWMASK};  // Access at the last word in region
    bins just_beyond  = {(`PMP_NAPOT_REGION_START + `g_napot) & `PMP_ADDR_LOWMASK};      // Access exactly at the end of the region
  }
  `endif

  addr_offset_na4: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_base  = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};     // Access exactly at the region base
    bins below_base  = {(`PMP_REGION_START - 4) & `PMP_ADDR_LOWMASK};  // Access below region base
    bins beyond_top  = {(`PMP_REGION_START + 4) & `PMP_ADDR_LOWMASK};  // Access beyond top of region
  }

  `ifdef UDB_PMP_TOR_SUPPORTED
    // if range is from `PMP_REGION_START to `PMP_REGION_START + `g
    addr_offset_tor: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins at_base    = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};           // Access exactly at the region base
      bins below_base    = {(`PMP_REGION_START - 4) & `PMP_ADDR_LOWMASK};         // Access 4 bytes below the base
      bins at_top      = {(`PMP_REGION_START + `g_tor) & `PMP_ADDR_LOWMASK};    // Access exactly at top of range
      bins highest_word = {(`PMP_REGION_START + `g_tor - 4) & `PMP_ADDR_LOWMASK}; // Access at the last word in region
    }
  `endif

  exec_instr: coverpoint ins.current.insn {
    wildcard bins jalr = {JALR};
  }

  read_instr: coverpoint ins.current.insn {
    wildcard bins lb  = {LB};
    wildcard bins lbu = {LBU};
    wildcard bins lh  = {LH};
    wildcard bins lhu = {LHU};
    wildcard bins lw  = {LW};
    `ifdef UDB_MXLEN_64
      wildcard bins lwu = {LWU};
      wildcard bins ld  = {LD};
    `endif
  }
  read_instr_lw: coverpoint ins.current.insn {
    wildcard bins lw  = {LW};
  }

  write_instr: coverpoint ins.current.insn {
    wildcard bins sb = {SB};
    wildcard bins sh = {SH};
    wildcard bins sw = {SW};
    `ifdef UDB_MXLEN_64
      wildcard bins sd = {SD};
    `endif
  }

  write_instr_sw: coverpoint ins.current.insn {
    wildcard bins sw = {SW};
  }

//-------------------------------------------------------

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  standard_region: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0) & `PMP_PMPADDR_GRAINMASK) {
    bins standard_region = {`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK};
  }
  `endif

  // Accesses to a NAPOT region that the tests place at PMP_NAPOT_REGION_START (cp_cfg_X/R/W and
  // cp_mprv_*). That base is g_napot-aligned, so the 8-byte ld/sd probes are naturally aligned at
  // every grain; PMP_REGION_START is only 4-byte aligned at PMP_GRANULARITY 2.
  addr_in_napot_region: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  legal_lxwr: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins cfg_1000 = {54'b????????????????????????????????????????10011000_100000};
    wildcard bins cfg_1001 = {54'b????????????????????????????????10011001????????_?10000};
    wildcard bins cfg_1011 = {54'b????????????????????????10011011????????????????_??1000};
    wildcard bins cfg_1100 = {54'b????????????????10011100????????????????????????_???100};
    wildcard bins cfg_1101 = {54'b????????10011101????????????????????????????????_????10};
    wildcard bins cfg_1111 = {54'b10011111????????????????????????????????????????_?????1};
    wildcard bins cfg_0000 = {54'b????????????????????????????????????????00011000_100000};
    wildcard bins cfg_0001 = {54'b????????????????????????????????00011001????????_?10000};
    wildcard bins cfg_0011 = {54'b????????????????????????00011011????????????????_??1000};
    wildcard bins cfg_0100 = {54'b????????????????00011100????????????????????????_???100};
    wildcard bins cfg_0101 = {54'b????????00011101????????????????????????????????_????10};
    wildcard bins cfg_0111 = {54'b00011111????????????????????????????????????????_?????1};
  }
  `endif

  pmpaddr_entries: coverpoint ins.current.insn[31:20] {
    bins pmpaddr0   = {CSR_PMPADDR0};
    bins pmpaddr1   = {CSR_PMPADDR1};
    bins pmpaddr2   = {CSR_PMPADDR2};
    bins pmpaddr3   = {CSR_PMPADDR3};
    bins pmpaddr4   = {CSR_PMPADDR4};
    bins pmpaddr5   = {CSR_PMPADDR5};
    bins pmpaddr6   = {CSR_PMPADDR6};
    bins pmpaddr7   = {CSR_PMPADDR7};
    bins pmpaddr8   = {CSR_PMPADDR8};
    bins pmpaddr9   = {CSR_PMPADDR9};
    bins pmpaddr10  = {CSR_PMPADDR10};
    bins pmpaddr11  = {CSR_PMPADDR11};
    bins pmpaddr12  = {CSR_PMPADDR12};
    bins pmpaddr13  = {CSR_PMPADDR13};
    bins pmpaddr14  = {CSR_PMPADDR14};
    bins pmpaddr15  = {CSR_PMPADDR15};
    bins pmpaddr16  = {CSR_PMPADDR16};
    bins pmpaddr17  = {CSR_PMPADDR17};
    bins pmpaddr18  = {CSR_PMPADDR18};
    bins pmpaddr19  = {CSR_PMPADDR19};
    bins pmpaddr20  = {CSR_PMPADDR20};
    bins pmpaddr21  = {CSR_PMPADDR21};
    bins pmpaddr22  = {CSR_PMPADDR22};
    bins pmpaddr23  = {CSR_PMPADDR23};
    bins pmpaddr24  = {CSR_PMPADDR24};
    bins pmpaddr25  = {CSR_PMPADDR25};
    bins pmpaddr26  = {CSR_PMPADDR26};
    bins pmpaddr27  = {CSR_PMPADDR27};
    bins pmpaddr28  = {CSR_PMPADDR28};
    bins pmpaddr29  = {CSR_PMPADDR29};
    bins pmpaddr30  = {CSR_PMPADDR30};
    bins pmpaddr31  = {CSR_PMPADDR31};
    bins pmpaddr32  = {CSR_PMPADDR32};
    bins pmpaddr33  = {CSR_PMPADDR33};
    bins pmpaddr34  = {CSR_PMPADDR34};
    bins pmpaddr35  = {CSR_PMPADDR35};
    bins pmpaddr36  = {CSR_PMPADDR36};
    bins pmpaddr37  = {CSR_PMPADDR37};
    bins pmpaddr38  = {CSR_PMPADDR38};
    bins pmpaddr39  = {CSR_PMPADDR39};
    bins pmpaddr40  = {CSR_PMPADDR40};
    bins pmpaddr41  = {CSR_PMPADDR41};
    bins pmpaddr42  = {CSR_PMPADDR42};
    bins pmpaddr43  = {CSR_PMPADDR43};
    bins pmpaddr44  = {CSR_PMPADDR44};
    bins pmpaddr45  = {CSR_PMPADDR45};
    bins pmpaddr46  = {CSR_PMPADDR46};
    bins pmpaddr47  = {CSR_PMPADDR47};
    bins pmpaddr48  = {CSR_PMPADDR48};
    bins pmpaddr49  = {CSR_PMPADDR49};
    bins pmpaddr50  = {CSR_PMPADDR50};
    bins pmpaddr51  = {CSR_PMPADDR51};
    bins pmpaddr52  = {CSR_PMPADDR52};
    bins pmpaddr53  = {CSR_PMPADDR53};
    bins pmpaddr54  = {CSR_PMPADDR54};
    bins pmpaddr55  = {CSR_PMPADDR55};
    bins pmpaddr56  = {CSR_PMPADDR56};
    bins pmpaddr57  = {CSR_PMPADDR57};
    bins pmpaddr58  = {CSR_PMPADDR58};
    bins pmpaddr59  = {CSR_PMPADDR59};
    bins pmpaddr60  = {CSR_PMPADDR60};
    bins pmpaddr61  = {CSR_PMPADDR61};
    bins pmpaddr62  = {CSR_PMPADDR62};
    bins pmpaddr63  = {CSR_PMPADDR63};
  }

  pmpcfg_entries: coverpoint ins.current.insn[31:20] {
    bins pmpcfg0   = {CSR_PMPCFG0};
    bins pmpcfg1   = {CSR_PMPCFG1};
    bins pmpcfg2   = {CSR_PMPCFG2};
    bins pmpcfg3   = {CSR_PMPCFG3};
    bins pmpcfg4   = {CSR_PMPCFG4};
    bins pmpcfg5   = {CSR_PMPCFG5};
    bins pmpcfg6   = {CSR_PMPCFG6};
    bins pmpcfg7   = {CSR_PMPCFG7};
    bins pmpcfg8   = {CSR_PMPCFG8};
    bins pmpcfg9   = {CSR_PMPCFG9};
    bins pmpcfg10  = {CSR_PMPCFG10};
    bins pmpcfg11  = {CSR_PMPCFG11};
    bins pmpcfg12  = {CSR_PMPCFG12};
    bins pmpcfg13  = {CSR_PMPCFG13};
    bins pmpcfg14  = {CSR_PMPCFG14};
    bins pmpcfg15  = {CSR_PMPCFG15};
  }

  mode_switch: coverpoint ins.current.insn {
    bins mret = {MRET};
  }

  csrrw: coverpoint ins.current.insn {
    wildcard bins csrrw  = {CSRRW};
  }

  mprv_mstatus: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mprv")[0]{}

  mpp_mstatus: coverpoint get_csr_field(ins.hart, ins.issue, `SAMPLE_BEFORE, CSR_MSTATUS, "mpp")[1:0] {
    bins U_mode = {2'b00};
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  lxwr: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0] {
    bins cfg_1000 = {8'b10011000};
    bins cfg_1111 = {8'b10011111};
    bins cfg_0000 = {8'b00011000};
    bins cfg_0111 = {8'b00011111};
  }
  `endif

  // pmpcfg_i.L = 0, pmpcfg_i.A = OFF, pmpcfg_i.XWR = 000, pmpaddr_i = all 1s
  cfg_A_off: coverpoint {get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0],get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0)} {
    bins region_off = {8'b00000000,{(`EFFECTIVE_PMPADDR + 1){1'b1}}};
  }

  // pmpcfg_i.L = 0, pmpcfg_i.A = NAPOT, all legal pmpcfg_i.XWR, pmpaddr_i = `STANDARD_REGION
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  cfg_A_napot: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins napot_lwxr_0000 = {54'b????????????????????????????????????????00011000_100000};
    wildcard bins napot_lwxr_0001 = {54'b????????????????????????????????00011001????????_?10000};
    wildcard bins napot_lwxr_0011 = {54'b????????????????????????00011011????????????????_??1000};
    wildcard bins napot_lwxr_0100 = {54'b????????????????00011100????????????????????????_???100};
    wildcard bins napot_lwxr_0101 = {54'b????????00011101????????????????????????????????_????10};
    wildcard bins napot_lwxr_0111 = {54'b00011111????????????????????????????????????????_?????1};
  }
  `endif

  `ifdef UDB_PMP_NA4_SUPPORTED
    // pmpcfg_i.L = 0, pmpcfg_i.A = NA4, all legal pmpcfg_i.XWR, pmpaddr_i = `NON_STANDARD_REGION
    cfg_A_na4: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
      wildcard bins na4_lwxr_0000 = {54'b????????????????????????????????????????00010000_100000};
      wildcard bins na4_lwxr_0001 = {54'b????????????????????????????????00010001????????_?10000};
      wildcard bins na4_lwxr_0011 = {54'b????????????????????????00010011????????????????_??1000};
      wildcard bins na4_lwxr_0100 = {54'b????????????????00010100????????????????????????_???100};
      wildcard bins na4_lwxr_0101 = {54'b????????00010101????????????????????????????????_????10};
      wildcard bins na4_lwxr_0111 = {54'b00010111????????????????????????????????????????_?????1};
    }
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    // pmpcfg_i.L = 0, pmpcfg_i.A = TOR, all legal pmpcfg_i.XWR, pmpaddr_i = `NON_STANDARD_REGION + `g, pmpaddr_i-1 = `NON_STANDARD_REGION
    // Each half of the six encodings uses entries 5, 3 and 1.
    cfg_A_tor: coverpoint {pmpcfg[1],pmpcfg[3],pmpcfg[5],pmp_hit[5:0]} {
      wildcard bins tor_lwxr_0000 = {30'b????????????????00001000_?10000};
      wildcard bins tor_lwxr_0001 = {30'b????????00001001????????_???100};
      wildcard bins tor_lwxr_0011 = {30'b00001011????????????????_?????1};
      wildcard bins tor_lwxr_0100 = {30'b????????????????00001100_?10000};
      wildcard bins tor_lwxr_0101 = {30'b????????00001101????????_???100};
      wildcard bins tor_lwxr_0111 = {30'b00001111????????????????_?????1};
    }
  `endif

//-------------------------------------------------------

  `ifdef UDB_PMP_TOR_SUPPORTED
    // TOR twins: the deciding entry is a TOR region over the same bytes as the NAPOT tests' region
    legal_lxwr_tor: coverpoint tor_cfg {
      bins cfg_1000 = {8'b10001000};
      bins cfg_1001 = {8'b10001001};
      bins cfg_1011 = {8'b10001011};
      bins cfg_1100 = {8'b10001100};
      bins cfg_1101 = {8'b10001101};
      bins cfg_1111 = {8'b10001111};
      bins cfg_0000 = {8'b00001000};
      bins cfg_0001 = {8'b00001001};
      bins cfg_0011 = {8'b00001011};
      bins cfg_0100 = {8'b00001100};
      bins cfg_0101 = {8'b00001101};
      bins cfg_0111 = {8'b00001111};
    }
    // cp_mprv_*_tor: entry 1, L = {0, 1}, XWR = {000, 111}
    lxwr_tor: coverpoint tor_cfg {
      bins cfg_1000 = {8'b10001000};
      bins cfg_1111 = {8'b10001111};
      bins cfg_0000 = {8'b00001000};
      bins cfg_0111 = {8'b00001111};
    }
    cp_cfg_X_tor: cross priv_mode_u, legal_lxwr_tor, exec_instr, addr_in_napot_region ;
    cp_cfg_R_tor: cross priv_mode_u, legal_lxwr_tor, read_instr, addr_in_napot_region ;
    cp_cfg_W_tor: cross priv_mode_u, legal_lxwr_tor, write_instr, addr_in_napot_region ;
    cp_mprv_tor_jalr: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr_tor, exec_instr, addr_in_napot_region ;
    cp_mprv_tor_lw: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr_tor, read_instr_lw, addr_in_napot_region ;
    cp_mprv_tor_sw: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr_tor, write_instr_sw, addr_in_napot_region ;
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_X: cross priv_mode_u, legal_lxwr, exec_instr, addr_in_napot_region ;
    cp_cfg_R: cross priv_mode_u, legal_lxwr, read_instr, addr_in_napot_region ;
    cp_cfg_W: cross priv_mode_u, legal_lxwr, write_instr, addr_in_napot_region ;
  `endif

  cp_cfg_A_off_jalr: cross priv_mode_u, cfg_A_off, exec_instr, addr_in_region ;
  cp_cfg_A_off_lw: cross priv_mode_u, cfg_A_off, read_instr_lw, addr_in_region ;
  cp_cfg_A_off_sw: cross priv_mode_u, cfg_A_off, write_instr_sw, addr_in_region ;

  // Access at start of region, start - 4, start + 4, highest word in region, just beyond top of the region
  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_A_napot_jalr: cross priv_mode_u, cfg_A_napot, exec_instr, addr_offset_napot ;
    cp_cfg_A_napot_lw: cross priv_mode_u, cfg_A_napot, read_instr_lw, addr_offset_napot ;
    cp_cfg_A_napot_sw: cross priv_mode_u, cfg_A_napot, write_instr_sw, addr_offset_napot ;
  `endif

  `ifdef UDB_PMP_NA4_SUPPORTED
    // Access at start of address, that address - 4, just beyond top of the region.
    cp_cfg_A_na4_jalr: cross priv_mode_u, cfg_A_na4, exec_instr, addr_offset_na4 ;
    cp_cfg_A_na4_lw: cross priv_mode_u, cfg_A_na4, read_instr_lw, addr_offset_na4 ;
    cp_cfg_A_na4_sw: cross priv_mode_u, cfg_A_na4, write_instr_sw, addr_offset_na4 ;
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    // Access at address, address-4, address-g, address-g-4.
    cp_cfg_A_tor_jalr: cross priv_mode_u, cfg_A_tor, exec_instr, addr_offset_tor ;
    cp_cfg_A_tor_lw: cross priv_mode_u, cfg_A_tor, read_instr_lw, addr_offset_tor ;
    cp_cfg_A_tor_sw: cross priv_mode_u, cfg_A_tor, write_instr_sw, addr_offset_tor ;
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_mprv_jalr: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr, exec_instr, standard_region, addr_in_napot_region ;
    cp_mprv_lw: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr, read_instr_lw, standard_region, addr_in_napot_region ;
    cp_mprv_sw: cross priv_mode_m, mprv_mstatus, mpp_mstatus, lxwr, write_instr_sw, standard_region, addr_in_napot_region ;
  `endif

  cp_pmpaddr_access_u: cross priv_mode_u, csrrw, pmpaddr_entries ;
  cp_pmpcfg_access_u: cross priv_mode_u, csrrw, pmpcfg_entries ;

  `include "general/RISCV_coverage_pmp_partial_match_coverpoints.svh"
  `ifdef UDB_MXLEN_64
    `ifdef UDB_PMP_NA4_SUPPORTED
      cp_na4_boundary: cross priv_mode_u, pmp0cfg_na4_xwr111, na4_dword_half, ld_sd_instr;
    `endif
    `ifdef UDB_PMP_TOR_SUPPORTED
      `ifdef UDB_PMP_GRANULARITY_2
        cp_tor_boundary: cross priv_mode_u, pmp1cfg_tor_xwr111, tor_4byte_region, tor_dword_half, ld_sd_instr;
      `endif
    `endif
  `endif

endgroup

function void pmp_U_sample(int hart, int issue, ins_t ins);

  logic [16*`UDB_MXLEN-1:0] pack_pmpaddr;
  logic [31:0] pmpcfg_a;      // for first 15 Regions
  logic [7:0] pmpcfg [63:0];
  logic [`UDB_MXLEN-1:0] pmpaddr [62:0];
  logic [14:0] pmp_hit;

  `ifdef UDB_MXLEN_32
      // Each pmpcfg CSR holds 4 region configs in 32-bit (4x 8-bit)
      for (int i = 0; i < 16; i++) begin
          logic [31:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(i));
          pmpcfg[i*4 + 0] = cfg_word[7:0];
          pmpcfg[i*4 + 1] = cfg_word[15:8];
          pmpcfg[i*4 + 2] = cfg_word[23:16];
          pmpcfg[i*4 + 3] = cfg_word[31:24];
      end
  `elsif UDB_MXLEN_64
      // Each pmpcfg CSR holds 8 region configs in 64-bit (8x 8-bit)
    for (int i = 0; i < 8; i++) begin
        logic [63:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(2*i));
        pmpcfg[i*8 + 0] = cfg_word[7:0];
        pmpcfg[i*8 + 1] = cfg_word[15:8];
        pmpcfg[i*8 + 2] = cfg_word[23:16];
        pmpcfg[i*8 + 3] = cfg_word[31:24];
        pmpcfg[i*8 + 4] = cfg_word[39:32];
        pmpcfg[i*8 + 5] = cfg_word[47:40];
        pmpcfg[i*8 + 6] = cfg_word[55:48];
        pmpcfg[i*8 + 7] = cfg_word[63:56];
    end
  `endif


  for (int j = 0; j < 63; j++) begin
    pmpaddr[j] = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0 + 12'(j));
  end

  for (int k = 0; k < 15; k++) begin  // Check for first 15 PMP regions
    pmp_hit[k] = ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK)) || ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`NON_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK));
  end

  pack_pmpaddr = {  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR15)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR14)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR13)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR12)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR11)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR10)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR9)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR8)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR7)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR6)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR5)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR4)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR3)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR2)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR1)
           ,get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0)
          };

  `ifdef UDB_MXLEN_32
    pmpcfg_a =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp15cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp14cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp13cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG3, "pmp12cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp7cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp6cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp5cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG1, "pmp4cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_a")[1:0]
          };
  `endif
  `ifdef UDB_MXLEN_64
    pmpcfg_a =  {
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp15cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp14cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp13cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp12cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp11cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp10cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp9cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG2, "pmp8cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp7cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp6cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp5cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp4cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp3cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp2cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp1cfg_a")[1:0],
          get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0, "pmp0cfg_a")[1:0]
          };
  `endif
  PMP_U_cg.sample(ins, pack_pmpaddr, pmpcfg_a, pmpcfg, pmp_hit,
                     pmp_tor_cfg(pmpcfg, pmpaddr, `PMP_TOR_TWIN_BASE, `PMP_TOR_TWIN_TOP));
endfunction
`endif

`ifdef ZAAMO_SUPPORTED
covergroup PMP_Zaamo_cg with function sample(ins_t ins,logic [7:0] pmpcfg [63:0],logic [14:0] pmp_hit, logic [7:0] tor_cfg);
  option.per_instance = 0;
  `include  "general/RISCV_coverage_standard_coverpoints.svh"

  rs1_in_region: coverpoint (ins.current.rs1_val & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_SPECIAL_REGION_START & `PMP_ADDR_LOWMASK};
  }

  atomic_intrs: coverpoint ins.current.insn {
    wildcard bins amoswap_w  = {AMOSWAP_W};
    wildcard bins amoadd_w   = {AMOADD_W};
    wildcard bins amoxor_w   = {AMOXOR_W};
    wildcard bins amoand_w   = {AMOAND_W};
    wildcard bins amoor_w    = {AMOOR_W};
    wildcard bins amomin_w   = {AMOMIN_W};
    wildcard bins amomax_w   = {AMOMAX_W};
    wildcard bins amominu_w  = {AMOMINU_W};
    wildcard bins amomaxu_w  = {AMOMAXU_W};
    `ifdef UDB_MXLEN_64
      wildcard bins amoswap_d  = {AMOSWAP_D};
      wildcard bins amoadd_d   = {AMOADD_D};
      wildcard bins amoxor_d   = {AMOXOR_D};
      wildcard bins amoand_d   = {AMOAND_D};
      wildcard bins amoor_d    = {AMOOR_D};
      wildcard bins amomin_d   = {AMOMIN_D};
      wildcard bins amomax_d   = {AMOMAX_D};
      wildcard bins amominu_d  = {AMOMINU_D};
      wildcard bins amomaxu_d  = {AMOMAXU_D};
    `endif
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  legal_lxwr: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins cfg_l000 = {54'b????????????????????????????????????????10011000_100000};
    wildcard bins cfg_l001 = {54'b????????????????????????????????10011001????????_?10000};
    wildcard bins cfg_l011 = {54'b????????????????????????10011011????????????????_??1000};
    wildcard bins cfg_l100 = {54'b????????????????10011100????????????????????????_???100};
    wildcard bins cfg_l101 = {54'b????????10011101????????????????????????????????_????10};
    wildcard bins cfg_l111 = {54'b10011111????????????????????????????????????????_?????1};
  }
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_RW: cross priv_mode_m, legal_lxwr, atomic_intrs, rs1_in_region;
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    // TOR twin: the deciding entry is a locked TOR region over the same bytes
    legal_lxwr_tor: coverpoint tor_cfg {
      bins cfg_l000 = {8'b10001000};
      bins cfg_l001 = {8'b10001001};
      bins cfg_l011 = {8'b10001011};
      bins cfg_l100 = {8'b10001100};
      bins cfg_l101 = {8'b10001101};
      bins cfg_l111 = {8'b10001111};
    }
    cp_cfg_RW_tor: cross priv_mode_m, legal_lxwr_tor, atomic_intrs, rs1_in_region;
  `endif

endgroup

function void pmp_Zaamo_sample(int hart, int issue, ins_t ins);

  logic [7:0] pmpcfg [63:0];
  logic [`UDB_MXLEN-1:0] pmpaddr [62:0];
  logic [14:0] pmp_hit;   // for first 15 Regions

  `ifdef UDB_MXLEN_32
    // Each pmpcfg CSR holds 4 region configs in 32-bit (4x 8-bit)
    for (int i = 0; i < 16; i++) begin
        logic [31:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(i));
        pmpcfg[i*4 + 0] = cfg_word[7:0];
        pmpcfg[i*4 + 1] = cfg_word[15:8];
        pmpcfg[i*4 + 2] = cfg_word[23:16];
        pmpcfg[i*4 + 3] = cfg_word[31:24];
    end
  `elsif UDB_MXLEN_64
    // Each pmpcfg CSR holds 8 region configs in 64-bit (8x 8-bit)
    for (int i = 0; i < 8; i++) begin
      logic [63:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(2*i));
      pmpcfg[i*8 + 0] = cfg_word[7:0];
      pmpcfg[i*8 + 1] = cfg_word[15:8];
      pmpcfg[i*8 + 2] = cfg_word[23:16];
      pmpcfg[i*8 + 3] = cfg_word[31:24];
      pmpcfg[i*8 + 4] = cfg_word[39:32];
      pmpcfg[i*8 + 5] = cfg_word[47:40];
      pmpcfg[i*8 + 6] = cfg_word[55:48];
      pmpcfg[i*8 + 7] = cfg_word[63:56];
    end
  `endif

  for (int j = 0; j < 63; j++) begin
    pmpaddr[j] = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0 + 12'(j));
  end

  for (int k = 0; k < 15; k++) begin  // Check for first 15 PMP regions
    pmp_hit[k] = ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`SPECIAL_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK)) || ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`SPECIAL_NON_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK));
  end

  PMP_Zaamo_cg.sample(ins, pmpcfg, pmp_hit, pmp_tor_cfg(pmpcfg, pmpaddr, `PMP_TOR_SPECIAL_BASE, `PMP_TOR_SPECIAL_TOP));
endfunction
`endif

`ifdef ZALRSC_SUPPORTED
covergroup PMP_Zalrsc_cg with function sample(ins_t ins,logic [7:0] pmpcfg [63:0],logic [14:0] pmp_hit, logic [7:0] tor_cfg);
  option.per_instance = 0;
  `include  "general/RISCV_coverage_standard_coverpoints.svh"

  // The region-under-test sits at a fixed offset inside a 0x4000-aligned .data block, but its
  // absolute address drifts with test code size, so match on the invariant low bits
  // (PMP_ADDR_LOWMASK) instead of the absolute PMP_REGION_START.
  rs1_in_region: coverpoint (ins.current.rs1_val & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_SPECIAL_REGION_START & `PMP_ADDR_LOWMASK};
  }

  atomic_intrs: coverpoint ins.current.insn {
    wildcard bins lr_w  = {LR_W};
    wildcard bins sc_w  = {SC_W};
    `ifdef UDB_MXLEN_64
      wildcard bins lr_d  = {LR_D};
      wildcard bins sc_d  = {SC_D};
    `endif
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  legal_lxwr: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins cfg_l000 = {54'b????????????????????????????????????????10011000_100000};
    wildcard bins cfg_l001 = {54'b????????????????????????????????10011001????????_?10000};
    wildcard bins cfg_l011 = {54'b????????????????????????10011011????????????????_??1000};
    wildcard bins cfg_l100 = {54'b????????????????10011100????????????????????????_???100};
    wildcard bins cfg_l101 = {54'b????????10011101????????????????????????????????_????10};
    wildcard bins cfg_l111 = {54'b10011111????????????????????????????????????????_?????1};
  }
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_RW: cross priv_mode_m, legal_lxwr, atomic_intrs, rs1_in_region;
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    // TOR twin: the deciding entry is a locked TOR region over the same bytes
    legal_lxwr_tor: coverpoint tor_cfg {
      bins cfg_l000 = {8'b10001000};
      bins cfg_l001 = {8'b10001001};
      bins cfg_l011 = {8'b10001011};
      bins cfg_l100 = {8'b10001100};
      bins cfg_l101 = {8'b10001101};
      bins cfg_l111 = {8'b10001111};
    }
    cp_cfg_RW_tor: cross priv_mode_m, legal_lxwr_tor, atomic_intrs, rs1_in_region;
  `endif

endgroup

function void pmp_Zalrsc_sample(int hart, int issue, ins_t ins);

  logic [7:0] pmpcfg [63:0];
  logic [`UDB_MXLEN-1:0] pmpaddr [62:0];
  logic [14:0] pmp_hit;   // for first 15 Regions

  `ifdef UDB_MXLEN_32
      // Each pmpcfg CSR holds 4 region configs in 32-bit (4x 8-bit)
      for (int i = 0; i < 16; i++) begin
          logic [31:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(i));
          pmpcfg[i*4 + 0] = cfg_word[7:0];
          pmpcfg[i*4 + 1] = cfg_word[15:8];
          pmpcfg[i*4 + 2] = cfg_word[23:16];
          pmpcfg[i*4 + 3] = cfg_word[31:24];
      end
  `elsif UDB_MXLEN_64
      // Each pmpcfg CSR holds 8 region configs in 64-bit (8x 8-bit)
    for (int i = 0; i < 8; i++) begin
        logic [63:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(2*i));
        pmpcfg[i*8 + 0] = cfg_word[7:0];
        pmpcfg[i*8 + 1] = cfg_word[15:8];
        pmpcfg[i*8 + 2] = cfg_word[23:16];
        pmpcfg[i*8 + 3] = cfg_word[31:24];
        pmpcfg[i*8 + 4] = cfg_word[39:32];
        pmpcfg[i*8 + 5] = cfg_word[47:40];
        pmpcfg[i*8 + 6] = cfg_word[55:48];
        pmpcfg[i*8 + 7] = cfg_word[63:56];
    end
  `endif

  for (int j = 0; j < 63; j++) begin
    pmpaddr[j] = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0 + 12'(j));
  end

  for (int k = 0; k < 15; k++) begin  // Check for first 15 PMP regions
    // Match on the code-size-invariant low bits; the absolute region address drifts with test size.
    pmp_hit[k] = ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`SPECIAL_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK)) ||
                 ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`SPECIAL_NON_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK));
  end

  PMP_Zalrsc_cg.sample(ins, pmpcfg, pmp_hit, pmp_tor_cfg(pmpcfg, pmpaddr, `PMP_TOR_SPECIAL_BASE, `PMP_TOR_SPECIAL_TOP));
endfunction
`endif

`ifdef ZCA_SUPPORTED
covergroup PMP_Zca_cg with function sample(ins_t ins, logic [7:0] pmpcfg [63:0], logic [14:0] pmp_hit, logic [`UDB_MXLEN-1:0] pmpaddr [62:0],
                                            logic [7:0] tor_cfg);
  option.per_instance = 0;
  `include  "general/RISCV_coverage_standard_coverpoints.svh"

  // The legal_lwrx and Zcb/Zcd/Zcf walks place their NAPOT region at PMP_NAPOT_REGION_START, which
  // is g_napot-aligned, so the 8-byte c.ld/c.sd/c.fld/c.fsd probes are naturally aligned at every grain.
  addr_in_napot_region: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins at_region = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};
  }

  exec_c_instr: coverpoint ins.current.insn[15:0] {
    wildcard bins c_jalr = {16'b1001_?????_?????_10};
  }

  uncompressed_jalr: coverpoint ins.prev.insn {
    wildcard bins jalr = {JALR};
  }

  read_c_instr: coverpoint ins.current.insn {
    wildcard bins c_lw   = {C_LW};
    wildcard bins c_lwsp = {C_LWSP};
    `ifdef UDB_MXLEN_64
      wildcard bins c_ld   = {C_LD};
      wildcard bins c_ldsp = {C_LDSP};
    `endif
    `ifdef ZCF_SUPPORTED
      wildcard bins c_flw   = {C_FLW};
      wildcard bins c_flwsp = {C_FLWSP};
    `endif
    `ifdef ZCD_SUPPORTED
      wildcard bins c_fld   = {C_FLD};
      wildcard bins c_fldsp = {C_FLDSP};
    `endif
    `ifdef ZCB_SUPPORTED
      wildcard bins c_lbu = {C_LBU};
      wildcard bins c_lh  = {C_LH};
      wildcard bins c_lhu = {C_LHU};
    `endif
  }

  write_c_instr: coverpoint ins.current.insn {
    wildcard bins c_sw   = {C_SW};
    wildcard bins c_swsp = {C_SWSP};
    `ifdef UDB_MXLEN_64
      wildcard bins c_sd   = {C_SD};
      wildcard bins c_sdsp = {C_SDSP};
    `endif
    `ifdef ZCF_SUPPORTED
      wildcard bins c_fsw   = {C_FSW};
      wildcard bins c_fswsp = {C_FSWSP};
    `endif
    `ifdef ZCD_SUPPORTED
      wildcard bins c_fsd   = {C_FSD};
      wildcard bins c_fsdsp = {C_FSDSP};
    `endif
    `ifdef ZCB_SUPPORTED
      wildcard bins c_sb = {C_SB};
      wildcard bins c_sh = {C_SH};
    `endif
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  legal_lxwr: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
    wildcard bins cfg_1000 = {54'b????????????????????????????????????????10011000_100000};
    wildcard bins cfg_1001 = {54'b????????????????????????????????10011001????????_?10000};
    wildcard bins cfg_1011 = {54'b????????????????????????10011011????????????????_??1000};
    wildcard bins cfg_1100 = {54'b????????????????10011100????????????????????????_???100};
    wildcard bins cfg_1101 = {54'b????????10011101????????????????????????????????_????10};
    wildcard bins cfg_1111 = {54'b10011111????????????????????????????????????????_?????1};
  }
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    addr_in_consecutive_regions: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins inside_first_region   = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};
      bins straddle_first_second = {(`PMP_REGION_START + `g_tor - 2) & `PMP_ADDR_LOWMASK};
      bins inside_second_region  = {(`PMP_REGION_START + `g_tor) & `PMP_ADDR_LOWMASK};
      bins straddle_second_third = {(`PMP_REGION_START + 2*`g_tor - 2) & `PMP_ADDR_LOWMASK};
    }
  `endif

  // Bins are relative to PMP_NAPOT_REGION_START (not PMP_REGION_START): the NAPOT region-under-test
  // sits g_napot-aligned to avoid swallowing the return-pad, same convention as PMPS's addr_offset_napot.
  addr_in_consecutive_regions_napot: coverpoint (ins.current.rs1_val & `PMP_ADDR_LOWMASK) {
    bins inside_first_region   = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};
    bins straddle_first_second = {(`PMP_NAPOT_REGION_START + `g_napot - 2) & `PMP_ADDR_LOWMASK};
    bins inside_second_region  = {(`PMP_NAPOT_REGION_START + `g_napot) & `PMP_ADDR_LOWMASK};
    bins straddle_second_third = {(`PMP_NAPOT_REGION_START + 2*`g_napot - 2) & `PMP_ADDR_LOWMASK};
  }

  `ifdef UDB_PMP_NA4_SUPPORTED
    addr_in_consecutive_na4: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins straddle_first_second = {(`PMP_REGION_START + 2) & `PMP_ADDR_LOWMASK};
      bins straddle_second_third = {(`PMP_REGION_START + 6) & `PMP_ADDR_LOWMASK};
    }
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    addr_adjacent_to_pmp_boundary_tor: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      bins just_below_pmp = {(`PMP_REGION_START - 2) & `PMP_ADDR_LOWMASK};          // 2 bytes before region start (possible straddle)
      bins at_start_pmp   = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};              // aligned to start of region
      bins at_end_pmp     = {(`PMP_REGION_START + `g_tor - 2) & `PMP_ADDR_LOWMASK};   // 2 bytes before end → straddles out
      bins just_above_pmp = {(`PMP_REGION_START + `g_tor) & `PMP_ADDR_LOWMASK};       // just outside region
    }
  `endif

  // Bins are relative to PMP_NAPOT_REGION_START (not PMP_REGION_START): see addr_in_consecutive_regions_napot.
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  addr_adjacent_to_pmp_boundary_napot: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
    bins just_below_pmp = {(`PMP_NAPOT_REGION_START - 2) & `PMP_ADDR_LOWMASK};          // 2 bytes before region start (possible straddle)
    bins at_start_pmp   = {`PMP_NAPOT_REGION_START & `PMP_ADDR_LOWMASK};              // aligned to start of region
    bins at_end_pmp     = {(`PMP_NAPOT_REGION_START + `g_napot - 2) & `PMP_ADDR_LOWMASK}; // 2 bytes before end → straddles out
    bins just_above_pmp = {(`PMP_NAPOT_REGION_START + `g_napot) & `PMP_ADDR_LOWMASK};     // just outside region
  }
  `endif

  `ifdef UDB_PMP_NA4_SUPPORTED
    addr_adjacent_to_na4_boundary: coverpoint (ins.current.eff_addr & `PMP_ADDR_LOWMASK) {
      // NA4 region (4 bytes): (PMP_REGION_START, PMP_REGION_START + 4)
      bins just_before_start     = {(`PMP_REGION_START - 2) & `PMP_ADDR_LOWMASK};
      bins at_the_top     = {`PMP_REGION_START & `PMP_ADDR_LOWMASK};
      bins at_the_bottom    = {(`PMP_REGION_START + 2) & `PMP_ADDR_LOWMASK};     // 2 bytes before end → straddles out
      bins just_below = {(`PMP_REGION_START + 4) & `PMP_ADDR_LOWMASK};     // just outside region
    }
  `endif

  // First three consecutive standard napot regions.
  // Region 0 -> LXWR 1111, Region 1 -> LXWR 1111, Region 2 -> LXWR 1000
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  cfg_consecutive_napot: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[23:0]) {
    bins locked_napot_regions = {24'b100110001001111110011111};
  }
  `endif

  // Region 0 is `STANDARD_REGION (PMP_NAPOT_REGION_START-based); regions 1/2 are consecutive g_napot
  // steps from that same base, not from PMP_REGION_START, to stay consistent with region 0.
  `ifdef UDB_PMP_NAPOT_SUPPORTED
  pmpaddr_consecutive_napot: coverpoint ( ((pmpaddr[2] & `PMP_PMPADDR_GRAINMASK) == (((((`PMP_NAPOT_REGION_START+2**(`k+4)) >> 2) | (2**`k - 1))) & `PMP_PMPADDR_GRAINMASK))   &&
                                          ((pmpaddr[1] & `PMP_PMPADDR_GRAINMASK) == (((((`PMP_NAPOT_REGION_START+2**(`k+3)) >> 2) | (2**`k - 1))) & `PMP_PMPADDR_GRAINMASK))   &&
                                          ((pmpaddr[0] & `PMP_PMPADDR_GRAINMASK) == (`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK))) {
    bins first_three_regions = {1};
  }
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  napot_region: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0) & `PMP_PMPADDR_GRAINMASK) {
    bins address = {`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK}; // NAPOT region with LXWR 1111
  }
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
  napot_setup: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0]) {
    bins napot_lxwr = {8'b10011111}; // NAPOT region with LXWR 1111
  }
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    // First three consecutive standard tor regions.
    // Region 0 -> LXWR 1111, Region 1 -> LXWR 1111, Region 2 -> LXWR 1000
    cfg_consecutive_tor: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)) {
      bins locked_tor_regions = {32'b10001000_10001111_10001111_00000000};
    }

    // PMP TOR regions configured as follows:
    // - Region 0: start at 0, end at `PMP_REGION_START + `g` (pmpaddr0)
    // - Region 1: start at `PMP_REGION_START + `g`, end at `PMP_REGION_START + 2*`g` (pmpaddr1)
    // - Region 2: start at `PMP_REGION_START + 2*`g`, end at `PMP_REGION_START + 3*`g` (pmpaddr2)
    pmpaddr_consecutive_tor: coverpoint ({((pmpaddr[3] & `PMP_PMPADDR_LOWMASK) == (((`PMP_REGION_START + 3*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) &&
                                          ((pmpaddr[2] & `PMP_PMPADDR_LOWMASK) == (((`PMP_REGION_START + 2*`g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) &&
                                          ((pmpaddr[1] & `PMP_PMPADDR_LOWMASK) == (((`PMP_REGION_START +   `g_tor) >> 2) & `PMP_PMPADDR_LOWMASK)) &&
                                          ((pmpaddr[0] & `PMP_PMPADDR_LOWMASK) == ((`PMP_REGION_START            >> 2) & `PMP_PMPADDR_LOWMASK))}) {
      bins first_three_region = {1};
    }

    tor_region: coverpoint ({ ((pmpaddr[1] & `PMP_PMPADDR_LOWMASK)==((`PMP_REGION_START + `g_tor)>>2 & `PMP_PMPADDR_LOWMASK)) && ((pmpaddr[0] & `PMP_PMPADDR_LOWMASK) == ((`PMP_REGION_START >> 2) & `PMP_PMPADDR_LOWMASK)) }) {
      bins address = {1};
    }

    tor_setup: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[15:8]) {
      bins tor_lxwr = { 8'b10001111}; // TOR region with LXWR 1111
    }
  `endif

  `ifdef UDB_PMP_NA4_SUPPORTED
    cfg_consecutive_na4: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[23:0]) {
      bins locked_na4_regions = {24'b100100001001011110010111};
    }

    // PMP0, PMP1, PMP2: NA4, L=1, XWR=111 — regions at PMP_REGION_START, PMP_REGION_START+4, PMP_REGION_START+8
    pmpaddr_consecutive_na4: coverpoint (((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR2) & `PMP_PMPADDR_LOWMASK) == (((`PMP_REGION_START + 8) >> 2) & `PMP_PMPADDR_LOWMASK)) &&
                                         ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR1) & `PMP_PMPADDR_LOWMASK) == (((`PMP_REGION_START + 4) >> 2) & `PMP_PMPADDR_LOWMASK)) &&
                                         ((get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0) & `PMP_PMPADDR_LOWMASK) == ((`PMP_REGION_START >> 2) & `PMP_PMPADDR_LOWMASK))) {
      bins first_three_regions = {1};
    }

    na4_region: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0) & `PMP_PMPADDR_LOWMASK) {
      bins address = {(`PMP_REGION_START >> 2) & `PMP_PMPADDR_LOWMASK}; // NA4 region with LXWR 1111
    }

    na4_setup: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0]) {
      bins na4_lxwr = { 8'b10010111}; // NA4 region with LXWR 1111
    }

  `endif

  cfg_consecutive_off: coverpoint (get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[23:0]) {
    bins locked_off_regions = {24'b100001111000011110000111};
  }

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cfg_R: cross priv_mode_m, legal_lxwr, addr_in_napot_region, read_c_instr {
      ignore_bins ig1 = binsof(addr_in_napot_region.at_region) && binsof(read_c_instr.c_lwsp);
      `ifdef UDB_MXLEN_64
        ignore_bins ig2 = binsof(addr_in_napot_region.at_region) && binsof(read_c_instr.c_ldsp);
      `endif
    }
    cp_cfg_W: cross priv_mode_m, legal_lxwr, addr_in_napot_region, write_c_instr;
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    // TOR twin: the deciding entry is a locked TOR region over the same bytes
    legal_lxwr_tor: coverpoint tor_cfg {
      bins cfg_1000 = {8'b10001000};
      bins cfg_1001 = {8'b10001001};
      bins cfg_1011 = {8'b10001011};
      bins cfg_1100 = {8'b10001100};
      bins cfg_1101 = {8'b10001101};
      bins cfg_1111 = {8'b10001111};
    }
    // read_c_instr without c.lwsp and c.ldsp, which cp_cfg_R leaves out at the region
    read_c_instr_tor: coverpoint ins.current.insn {
      wildcard bins c_lw   = {C_LW};
      `ifdef UDB_MXLEN_64
        wildcard bins c_ld   = {C_LD};
      `endif
      `ifdef ZCF_SUPPORTED
        wildcard bins c_flw   = {C_FLW};
        wildcard bins c_flwsp = {C_FLWSP};
      `endif
      `ifdef ZCD_SUPPORTED
        wildcard bins c_fld   = {C_FLD};
        wildcard bins c_fldsp = {C_FLDSP};
      `endif
      `ifdef ZCB_SUPPORTED
        wildcard bins c_lbu = {C_LBU};
        wildcard bins c_lh  = {C_LH};
        wildcard bins c_lhu = {C_LHU};
      `endif
    }
    cp_cfg_R_tor: cross priv_mode_m, legal_lxwr_tor, addr_in_napot_region, read_c_instr_tor;
    cp_cfg_W_tor: cross priv_mode_m, legal_lxwr_tor, addr_in_napot_region, write_c_instr;
  `endif

  `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_misaligned_napot: cross priv_mode_m, cfg_consecutive_napot, pmpaddr_consecutive_napot, addr_in_consecutive_regions_napot, exec_c_instr;
    cp_cret_napot: cross priv_mode_m, napot_setup, napot_region, exec_c_instr, addr_adjacent_to_pmp_boundary_napot;
  `endif

  `ifdef UDB_PMP_TOR_SUPPORTED
    cp_misaligned_tor: cross priv_mode_m, cfg_consecutive_tor, pmpaddr_consecutive_tor, addr_in_consecutive_regions, exec_c_instr;
    cp_cret_tor: cross priv_mode_m, tor_setup, tor_region, exec_c_instr, addr_adjacent_to_pmp_boundary_tor;
  `endif

  `ifdef UDB_PMP_NA4_SUPPORTED
    cp_misaligned_na4: cross priv_mode_m, cfg_consecutive_na4, pmpaddr_consecutive_na4, addr_in_consecutive_na4, exec_c_instr;
    cp_cret_na4: cross priv_mode_m, na4_setup, na4_region, exec_c_instr, addr_adjacent_to_na4_boundary;
  `endif

  cp_misaligned_off: cross priv_mode_m, cfg_consecutive_off, addr_in_consecutive_regions_napot, exec_c_instr;

endgroup

function void pmp_Zca_sample(int hart, int issue, ins_t ins);

  logic [7:0] pmpcfg [63:0];
  logic [`UDB_MXLEN-1:0] pmpaddr [62:0];
  logic [14:0] pmp_hit;   // for first 15 Regions

  `ifdef UDB_MXLEN_32
    // Each pmpcfg CSR holds 4 region configs in 32-bit (4x 8-bit)
    for (int i = 0; i < 16; i++) begin
      logic [31:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(i));
      pmpcfg[i*4 + 0] = cfg_word[7:0];
      pmpcfg[i*4 + 1] = cfg_word[15:8];
      pmpcfg[i*4 + 2] = cfg_word[23:16];
      pmpcfg[i*4 + 3] = cfg_word[31:24];
    end
  `elsif UDB_MXLEN_64
    // Each pmpcfg CSR holds 8 region configs in 64-bit (8x 8-bit)
    for (int i = 0; i < 8; i++) begin
      logic [63:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(2*i));
      pmpcfg[i*8 + 0] = cfg_word[7:0];
      pmpcfg[i*8 + 1] = cfg_word[15:8];
      pmpcfg[i*8 + 2] = cfg_word[23:16];
      pmpcfg[i*8 + 3] = cfg_word[31:24];
      pmpcfg[i*8 + 4] = cfg_word[39:32];
      pmpcfg[i*8 + 5] = cfg_word[47:40];
      pmpcfg[i*8 + 6] = cfg_word[55:48];
      pmpcfg[i*8 + 7] = cfg_word[63:56];
    end
  `endif

  for (int j = 0; j < 63; j++) begin
    pmpaddr[j] = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0 + 12'(j));
  end

  for (int k = 0; k < 15; k++) begin  // Check for first 15 PMP regions
    pmp_hit[k] = ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`STANDARD_REGION & `PMP_PMPADDR_GRAINMASK)) || ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`NON_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK));
  end

  PMP_Zca_cg.sample(ins, pmpcfg, pmp_hit, pmpaddr, pmp_tor_cfg(pmpcfg, pmpaddr, `PMP_TOR_TWIN_BASE, `PMP_TOR_TWIN_TOP));
endfunction
`endif

`ifdef PMP_HAS_ZICBO
`define PMPZICBO_REGION_SHIFT ((`UDB_PMP_GRANULARITY > 12) ? `UDB_PMP_GRANULARITY : 12)
`define PMPZICBO_PMPADDR_MASK ((2 ** (`PMPZICBO_REGION_SHIFT - 3)) - 1)
`define PMPZICBO_STANDARD_REGION ((`PMP_SPECIAL_REGION_START >> 2) | `PMPZICBO_PMPADDR_MASK)
// TOR twins bound the same page: pmpaddr[i-1] = base, pmpaddr[i] = base + page
`define PMPZICBO_TOR_TOP ((`PMP_SPECIAL_REGION_START + (2 ** `PMPZICBO_REGION_SHIFT)) >> 2)

covergroup PMP_Zicbo_cg with function sample(ins_t ins, logic [7:0] pmpcfg [63:0], logic [14:0] pmp_hit, logic [`UDB_MXLEN-1:0] pmpaddr [62:0],
                                              logic [7:0] tor_cfg);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

  `ifdef CBO_SUPPORTED
    `ifdef UDB_PMP_NAPOT_SUPPORTED
    pmpaddr_region: coverpoint ((pmpaddr[0] & `PMP_PMPADDR_GRAINMASK) ==
                                 (`PMPZICBO_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK)) {
        bins region = {1};
    }

    wr_combinations: coverpoint pmpcfg[0] {
        bins cfg_l000 = {8'b10011000};
        bins cfg_l001 = {8'b10011001};
        bins cfg_l011 = {8'b10011011};
    }
    `endif

    `ifdef UDB_PMP_TOR_SUPPORTED
    // TOR twins: the deciding entry is a locked TOR region over the same page
    wr_combinations_tor: coverpoint tor_cfg {
        bins cfg_l000 = {8'b10001000};
        bins cfg_l001 = {8'b10001001};
        bins cfg_l011 = {8'b10001011};
    }
    `endif
  `endif

  `ifdef ZICBOM_SUPPORTED
    cbo_clean_instr: coverpoint ins.current.insn {
        wildcard bins cbo_clean = {CBO_CLEAN};
    }

    cbo_flush_instr: coverpoint ins.current.insn {
        wildcard bins cbo_flush = {CBO_FLUSH};
    }

    cbo_inval_instr: coverpoint ins.current.insn {
        wildcard bins cbo_inval = {CBO_INVAL};
    }
  `endif

  `ifdef ZICBOZ_SUPPORTED
    cbo_zero_instr: coverpoint ins.current.insn {
        wildcard bins cbo_zero = {CBO_ZERO};
    }
  `endif

  `ifdef ZICBOP_SUPPORTED
    addr_in_region: coverpoint (ins.current.rs1_val & `PMP_ADDR_LOWMASK) {
        bins address = {`PMP_SPECIAL_REGION_START & `PMP_ADDR_LOWMASK};
    }

    prefetch_i_instr: coverpoint ins.current.insn {
        wildcard bins prefetch_i_instr = {PREFETCH_I};
    }

    prefetch_r_instr: coverpoint ins.current.insn {
        wildcard bins prefetch_r_instr = {PREFETCH_R};
    }

    prefetch_w_instr: coverpoint ins.current.insn {
        wildcard bins prefetch_w_instr = {PREFETCH_W};
    }

    `ifdef UDB_PMP_NAPOT_SUPPORTED
    // NAPOT regions 5, 4, 3, 2, 1, and 0.
    legal_lxwr: coverpoint {pmpcfg[0],pmpcfg[1],pmpcfg[2],pmpcfg[3],pmpcfg[4],pmpcfg[5],pmp_hit[5:0]} {
        wildcard bins cfg_l000 = {54'b????????????????????????????????????????10011000_100000};
        wildcard bins cfg_l001 = {54'b????????????????????????????????10011001????????_?10000};
        wildcard bins cfg_l011 = {54'b????????????????????????10011011????????????????_??1000};
        wildcard bins cfg_l100 = {54'b????????????????10011100????????????????????????_???100};
        wildcard bins cfg_l101 = {54'b????????10011101????????????????????????????????_????10};
        wildcard bins cfg_l111 = {54'b10011111????????????????????????????????????????_?????1};
    }

    cp_prefetch_w: cross priv_mode_m, legal_lxwr, prefetch_w_instr, addr_in_region;
    cp_prefetch_r: cross priv_mode_m, legal_lxwr, prefetch_r_instr, addr_in_region;
    cp_prefetch_i: cross priv_mode_m, legal_lxwr, prefetch_i_instr, addr_in_region;
    `endif

    `ifdef UDB_PMP_TOR_SUPPORTED
    // TOR twins: the deciding entry is a locked TOR region over the same page
    legal_lxwr_tor: coverpoint tor_cfg {
        bins cfg_l000 = {8'b10001000};
        bins cfg_l001 = {8'b10001001};
        bins cfg_l011 = {8'b10001011};
        bins cfg_l100 = {8'b10001100};
        bins cfg_l101 = {8'b10001101};
        bins cfg_l111 = {8'b10001111};
    }

    cp_prefetch_w_tor: cross priv_mode_m, legal_lxwr_tor, prefetch_w_instr, addr_in_region;
    cp_prefetch_r_tor: cross priv_mode_m, legal_lxwr_tor, prefetch_r_instr, addr_in_region;
    cp_prefetch_i_tor: cross priv_mode_m, legal_lxwr_tor, prefetch_i_instr, addr_in_region;
    `endif
  `endif

  `ifdef ZICBOZ_SUPPORTED
    `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cbo_zero:  cross priv_mode_m, wr_combinations, pmpaddr_region, cbo_zero_instr;
    `endif
    `ifdef UDB_PMP_TOR_SUPPORTED
    cp_cbo_zero_tor:  cross priv_mode_m, wr_combinations_tor, cbo_zero_instr;
    `endif
  `endif
  `ifdef ZICBOM_SUPPORTED
    `ifdef UDB_PMP_NAPOT_SUPPORTED
    cp_cbo_inval: cross priv_mode_m, wr_combinations, pmpaddr_region, cbo_inval_instr;
    cp_cbo_flush: cross priv_mode_m, wr_combinations, pmpaddr_region, cbo_flush_instr;
    cp_cbo_clean: cross priv_mode_m, wr_combinations, pmpaddr_region, cbo_clean_instr;
    `endif
    `ifdef UDB_PMP_TOR_SUPPORTED
    cp_cbo_inval_tor: cross priv_mode_m, wr_combinations_tor, cbo_inval_instr;
    cp_cbo_flush_tor: cross priv_mode_m, wr_combinations_tor, cbo_flush_instr;
    cp_cbo_clean_tor: cross priv_mode_m, wr_combinations_tor, cbo_clean_instr;
    `endif
  `endif

endgroup

function void pmp_Zicbo_sample(int hart, int issue, ins_t ins);

  logic [7:0] pmpcfg [63:0];
  logic [`UDB_MXLEN-1:0] pmpaddr [62:0];
  logic [14:0] pmp_hit;   // for first 15 Regions

  `ifdef UDB_MXLEN_32
    // Each pmpcfg CSR holds 4 region configs in 32-bit (4x 8-bit)
    for (int i = 0; i < 16; i++) begin
      logic [31:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(i));
      pmpcfg[i*4 + 0] = cfg_word[7:0];
      pmpcfg[i*4 + 1] = cfg_word[15:8];
      pmpcfg[i*4 + 2] = cfg_word[23:16];
      pmpcfg[i*4 + 3] = cfg_word[31:24];
    end
  `elsif UDB_MXLEN_64
    // Each pmpcfg CSR holds 8 region configs in 64-bit (8x 8-bit)
    for (int i = 0; i < 8; i++) begin
      logic [63:0] cfg_word = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0 + 12'(2*i));
      pmpcfg[i*8 + 0] = cfg_word[7:0];
      pmpcfg[i*8 + 1] = cfg_word[15:8];
      pmpcfg[i*8 + 2] = cfg_word[23:16];
      pmpcfg[i*8 + 3] = cfg_word[31:24];
      pmpcfg[i*8 + 4] = cfg_word[39:32];
      pmpcfg[i*8 + 5] = cfg_word[47:40];
      pmpcfg[i*8 + 6] = cfg_word[55:48];
      pmpcfg[i*8 + 7] = cfg_word[63:56];
    end
  `endif

  for (int j = 0; j < 63; j++) begin
    pmpaddr[j] = get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPADDR0 + 12'(j));
  end

  for (int k = 0; k < 15; k++) begin  // Check for first 15 PMP regions
    pmp_hit[k] = ((pmpaddr[k] & `PMP_PMPADDR_GRAINMASK) == (`PMPZICBO_STANDARD_REGION & `PMP_PMPADDR_GRAINMASK));
  end

  PMP_Zicbo_cg.sample(ins, pmpcfg, pmp_hit, pmpaddr,
                     pmp_tor_cfg(pmpcfg, pmpaddr, `PMP_TOR_SPECIAL_BASE, `PMPZICBO_TOR_TOP));
endfunction
`endif

`ifdef PMP_HAS_SV
covergroup PMP_Sv_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include  "general/RISCV_coverage_standard_coverpoints.svh"
    //pte permission for leaf PTEs
    `ifdef UDB_PMP_NAPOT_SUPPORTED
    PTE_i: coverpoint ins.current.pte_i[7:0] {
        wildcard bins leaflvl_u = {8'b11?11111};
        wildcard bins leaflvl_s = {8'b11?01111};
    }
    `endif
    `ifdef UDB_PMP_NAPOT_SUPPORTED
    PTE_d: coverpoint ins.current.pte_d[7:0] {
        wildcard bins leaflvl_u = {8'b11?11111};
        wildcard bins leaflvl_s = {8'b11?01111};
    }
    `endif

    `ifdef UDB_MXLEN_64
        PageType_i: coverpoint ins.current.page_type_i {
            `ifdef SV48_SUPPORTED
                bins sv48_tera = {2'b11} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
            `endif
            `ifdef SV39_SUPPORTED
                bins sv39_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
            `endif
    }
    `else
        PageType_i: coverpoint ins.current.page_type_i {
            bins sv32_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0] == 1'b1);
            bins sv32_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0] == 1'b1);
        }
    `endif

    `ifdef UDB_MXLEN_64
        PageType_d: coverpoint ins.current.page_type_d {
            `ifdef SV48_SUPPORTED
                bins sv48_tera = {2'b11} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
            `endif
            `ifdef SV39_SUPPORTED
                bins sv39_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
            `endif
    }
    `else
        PageType_d: coverpoint ins.current.page_type_d {
            bins sv32_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0] == 1'b1);
            bins sv32_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0] == 1'b1);
        }
    `endif

    // satp.mode for coverage of SV32, SV39, SV48 & SV57
        `ifdef UDB_MXLEN_64
        mode: coverpoint  get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] {
            `ifdef SV57_SUPPORTED
                bins sv57 = {4'b1010};
            `endif
            `ifdef SV48_SUPPORTED
                bins sv48 = {4'b1001};
            `endif
            `ifdef SV39_SUPPORTED
                bins sv39 = {4'b1000};
            `endif
        }
    `else
        mode: coverpoint  get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0] {
            bins sv32 = {1'b1};
        }
    `endif

    //For crosses with Read, write and execute accesses and their corresponding faults
    exec_acc: coverpoint ins.current.execute_access {
        bins set = {1};
    }
    read_acc: coverpoint ins.current.read_access {
        bins set = {1};
    }
    write_acc: coverpoint ins.current.write_access {
        bins set = {1};
    }

    load_acc_fault: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE) {
        bins load_acc_fault = {LOAD_ACCESS_FAULT};
    }
    store_acc_fault: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE) {
        bins store_acc_fault = {STORE_AMO_ACCESS_FAULT};
    }
    ins_acc_fault: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE) {
        bins ins_acc_fault  = {INSTRUCTION_ACCESS_FAULT};
    }

    lw: coverpoint ins.current.insn {
        wildcard bins lw = {LW};
    }
    sw: coverpoint ins.current.insn {
        wildcard bins sw = {SW};
    }
    jalr: coverpoint ins.prev.insn {
        wildcard bins jalr = {JALR};
    }

    `ifdef UDB_PMP_NAPOT_SUPPORTED
    PMP0_PTE: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0] {        // PMP permissions of PTE
        wildcard bins noread   = {8'b?????100};
    }
    `endif

    `ifdef UDB_PMP_NAPOT_SUPPORTED
        // pmp.2
        pmp0_pte_noread_s:  cross PageType_d, PMP0_PTE, load_acc_fault, priv_mode_s, lw;
        pmp0_pte_noread_u:  cross PageType_d, PMP0_PTE, load_acc_fault, priv_mode_u, lw;
        pmp0_pte_nowrite_s: cross PageType_d, PMP0_PTE, store_acc_fault, priv_mode_s, sw;
        pmp0_pte_nowrite_u: cross PageType_d, PMP0_PTE, store_acc_fault, priv_mode_u, sw;
        pmp0_pte_noexec_s:  cross PageType_i, PMP0_PTE, ins_acc_fault, priv_mode_s, jalr;
        pmp0_pte_noexec_u:  cross PageType_i, PMP0_PTE, ins_acc_fault, priv_mode_u, jalr;


        `ifdef UDB_PMP_NAPOT_SUPPORTED
        PMP0_PA: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[15:8] {       // PMP permissions of (translated) phys addr region
            wildcard bins noread   = {8'b?????100};
            wildcard bins nowrite  = {8'b?????101};
            wildcard bins noexe    = {8'b?????011};
        }
        `endif

        // pmp.1
        pmp0_PA_noread_s: cross PTE_d, PageType_d, PMP0_PA, load_acc_fault, priv_mode_s, read_acc {
            ignore_bins ig1 = binsof(PMP0_PA.nowrite);
            ignore_bins ig2 = binsof(PMP0_PA.noexe);
            ignore_bins ig3 = binsof(PTE_d.leaflvl_u);
        }
        pmp0_PA_noread_u: cross PTE_d, PageType_d, PMP0_PA, load_acc_fault, priv_mode_u, read_acc {
            ignore_bins ig1 = binsof(PMP0_PA.nowrite);
            ignore_bins ig2 = binsof(PMP0_PA.noexe);
            ignore_bins ig3 = binsof(PTE_d.leaflvl_s);
        }
        pmp0_PA_nowrite_s: cross PTE_d, PageType_d, PMP0_PA, store_acc_fault, priv_mode_s, write_acc {
            ignore_bins ig1 = binsof(PMP0_PA.noread);
            ignore_bins ig2 = binsof(PMP0_PA.noexe);
            ignore_bins ig3 = binsof(PTE_d.leaflvl_u);
        }
        pmp0_PA_nowrite_u: cross PTE_d, PageType_d, PMP0_PA, store_acc_fault, priv_mode_u, write_acc {
            ignore_bins ig1 = binsof(PMP0_PA.noread);
            ignore_bins ig2 = binsof(PMP0_PA.noexe);
            ignore_bins ig3 = binsof(PTE_d.leaflvl_s);
        }
        pmp0_PA_noexec_s: cross PTE_i, PageType_i, PMP0_PA, ins_acc_fault, priv_mode_s, exec_acc {
            ignore_bins ig1 = binsof(PMP0_PA.nowrite);
            ignore_bins ig2 = binsof(PMP0_PA.noread);
            ignore_bins ig3 = binsof(PTE_i.leaflvl_u);
        }
        pmp0_PA_noexec_u: cross PTE_i, PageType_i, PMP0_PA, ins_acc_fault, priv_mode_u, exec_acc {
            ignore_bins ig1 = binsof(PMP0_PA.nowrite);
            ignore_bins ig2 = binsof(PMP0_PA.noread);
            ignore_bins ig3 = binsof(PTE_i.leaflvl_s);
        }
    `endif

    `ifdef UDB_PMP_TOR_SUPPORTED
        // TOR twins: entry 1 is a TOR region over the same bytes (the page table, or the translated data page),
        // L = 0; entry 0 is OFF and holds the base
        PTE_i_s: coverpoint ins.current.pte_i[7:0] {
            wildcard bins leaflvl_s = {8'b11?01111};
        }
        PTE_i_u: coverpoint ins.current.pte_i[7:0] {
            wildcard bins leaflvl_u = {8'b11?11111};
        }
        PTE_d_s: coverpoint ins.current.pte_d[7:0] {
            wildcard bins leaflvl_s = {8'b11?01111};
        }
        PTE_d_u: coverpoint ins.current.pte_d[7:0] {
            wildcard bins leaflvl_u = {8'b11?11111};
        }
        PMP1_PTE_TOR: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[15:8] {
            bins noread = {8'b00001100};
        }
        PMP1_PA_TOR_noread: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[15:8] {
            bins noread = {8'b00001100};
        }
        PMP1_PA_TOR_nowrite: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[15:8] {
            bins nowrite = {8'b00001101};
        }
        PMP1_PA_TOR_noexec: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[15:8] {
            bins noexec = {8'b00001011};
        }

        pmp_tor_pte_noread_s:  cross PageType_d, PMP1_PTE_TOR, load_acc_fault, priv_mode_s, lw;
        pmp_tor_pte_noread_u:  cross PageType_d, PMP1_PTE_TOR, load_acc_fault, priv_mode_u, lw;
        pmp_tor_pte_nowrite_s: cross PageType_d, PMP1_PTE_TOR, store_acc_fault, priv_mode_s, sw;
        pmp_tor_pte_nowrite_u: cross PageType_d, PMP1_PTE_TOR, store_acc_fault, priv_mode_u, sw;
        pmp_tor_pte_noexec_s:  cross PageType_i, PMP1_PTE_TOR, ins_acc_fault, priv_mode_s, jalr;
        pmp_tor_pte_noexec_u:  cross PageType_i, PMP1_PTE_TOR, ins_acc_fault, priv_mode_u, jalr;

        pmp_tor_PA_noread_s:  cross PTE_d_s, PageType_d, PMP1_PA_TOR_noread, load_acc_fault, priv_mode_s, read_acc;
        pmp_tor_PA_noread_u:  cross PTE_d_u, PageType_d, PMP1_PA_TOR_noread, load_acc_fault, priv_mode_u, read_acc;
        pmp_tor_PA_nowrite_s: cross PTE_d_s, PageType_d, PMP1_PA_TOR_nowrite, store_acc_fault, priv_mode_s, write_acc;
        pmp_tor_PA_nowrite_u: cross PTE_d_u, PageType_d, PMP1_PA_TOR_nowrite, store_acc_fault, priv_mode_u, write_acc;
        pmp_tor_PA_noexec_s:  cross PTE_i_s, PageType_i, PMP1_PA_TOR_noexec, ins_acc_fault, priv_mode_s, exec_acc;
        pmp_tor_PA_noexec_u:  cross PTE_i_u, PageType_i, PMP1_PA_TOR_noexec, ins_acc_fault, priv_mode_u, exec_acc;
    `endif
endgroup

function void pmp_Sv_sample(int hart, int issue, ins_t ins);
    PMP_Sv_cg.sample(ins);
endfunction
`endif

`ifdef PMP_COVER_SVZICBO
covergroup PMP_SvZicbo_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include  "general/RISCV_coverage_standard_coverpoints.svh"

    // All PTE permissions
    PTE_s: coverpoint ins.current.pte_d[7:0] {
        wildcard bins leaflvl_s = {8'b11?01111};
    }
    PTE_u: coverpoint ins.current.pte_d[7:0] {
        wildcard bins leaflvl_u = {8'b11?11111};
    }

    `ifdef UDB_MXLEN_64
        PageType_d: coverpoint ins.current.page_type_d {
            `ifdef SV48_SUPPORTED
                bins sv48_tera = {2'b11} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
            `endif
            `ifdef SV39_SUPPORTED
                bins sv39_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
            `endif
    }
    `else
        PageType_d: coverpoint ins.current.page_type_d {
            bins sv32_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0] == 1'b1);
            bins sv32_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0] == 1'b1);
        }
    `endif

    store_acc_fault: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE) {
        bins store_acc_fault = {STORE_AMO_ACCESS_FAULT};
    }

    cbo_ins: coverpoint ins.current.insn {
        `ifdef ZICBOM_SUPPORTED
            wildcard bins any_zicbom_ins = {CBO_INVAL, CBO_CLEAN, CBO_FLUSH};
        `endif
        `ifdef ZICBOZ_SUPPORTED
            wildcard bins zicboz_ins = {CBO_ZERO};
        `endif
    }

    `ifdef UDB_PMP_NAPOT_SUPPORTED
    PMP_perm: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0] {
        wildcard bins rw_unset   = {8'b?????100};
    }
    `endif


    `ifdef UDB_PMP_NAPOT_SUPPORTED
        cp_PA_PMP_rw_unset_cbo_s:  cross PTE_s, PageType_d, PMP_perm, cbo_ins, store_acc_fault, priv_mode_s;
        cp_PA_PMP_rw_unset_cbo_u:  cross PTE_u, PageType_d, PMP_perm, cbo_ins, store_acc_fault, priv_mode_u;
        cp_PTE_PMP_rw_unset_cbo_s: cross PTE_s, PageType_d, PMP_perm, cbo_ins, store_acc_fault, priv_mode_s;
        cp_PTE_PMP_rw_unset_cbo_u: cross PTE_u, PageType_d, PMP_perm, cbo_ins, store_acc_fault, priv_mode_u;
    `endif

    `ifdef UDB_PMP_TOR_SUPPORTED
        // TOR twins: entry 1 is a TOR region (L = 0, XWR = 100) over the same bytes; entry 0 is OFF and holds the base
        PMP_perm_tor: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[15:8] {
            bins rw_unset = {8'b00001100};
        }
        cp_PA_PMP_rw_unset_cbo_s_tor:  cross PTE_s, PageType_d, PMP_perm_tor, cbo_ins, store_acc_fault, priv_mode_s;
        cp_PA_PMP_rw_unset_cbo_u_tor:  cross PTE_u, PageType_d, PMP_perm_tor, cbo_ins, store_acc_fault, priv_mode_u;
        cp_PTE_PMP_rw_unset_cbo_s_tor: cross PTE_s, PageType_d, PMP_perm_tor, cbo_ins, store_acc_fault, priv_mode_s;
        cp_PTE_PMP_rw_unset_cbo_u_tor: cross PTE_u, PageType_d, PMP_perm_tor, cbo_ins, store_acc_fault, priv_mode_u;
    `endif

endgroup

function void pmp_SvZicbo_sample(int hart, int issue, ins_t ins);
    PMP_SvZicbo_cg.sample(ins);
endfunction
`endif

`ifdef PMP_COVER_HSVZICBO
// PMP on the final supervisor physical address of a CBO from VS-mode and VU-mode, through a VS-stage or a G-stage
// kilopage
covergroup PMP_HSvZicbo_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include "general/RISCV_coverage_standard_coverpoints.svh"

    cbo: coverpoint ins.current.insn {
        `ifdef ZICBOM_SUPPORTED
            wildcard bins clean = {CBO_CLEAN};
            wildcard bins flush = {CBO_FLUSH};
            wildcard bins inval = {CBO_INVAL};
        `endif
        `ifdef ZICBOZ_SUPPORTED
            wildcard bins zero = {CBO_ZERO};
        `endif
    }
    // The superpage of the guest virtual address: VS-stage cases use VS_SV39/VS_SV32 data_va, and G-stage cases
    // SV39X4/SV32X4 data_va through a VS-stage identity superpage
    `ifdef UDB_MXLEN_64
        stage: coverpoint ins.current.rs1_val[63:30] {
            bins vs = {5};
            bins g  = {11};
        }
    `else
        stage: coverpoint ins.current.rs1_val[31:22] {
            bins vs = {'h241};
            bins g  = {'h341};
        }
    `endif
    `ifdef UDB_PMP_NAPOT_SUPPORTED
        // PMP entry 0 covers the test page with no permissions, or with read permission only
        pmp_xwr: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0] {
            bins none = {8'b00011000};
            bins r    = {8'b00011001};
        }

        cp_pmp: cross priv_mode_vs_vu, cbo, stage, pmp_xwr;
    `endif

    `ifdef UDB_PMP_TOR_SUPPORTED
        // TOR twin: entry 1 is a TOR region over the test page; entry 0 is OFF and holds the base
        pmp_xwr_tor: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[15:0] {
            bins none = {16'b00001000_00000000};
            bins r    = {16'b00001001_00000000};
        }

        cp_pmp_tor: cross priv_mode_vs_vu, cbo, stage, pmp_xwr_tor;
    `endif
endgroup

function void pmp_HSvZicbo_sample(int hart, int issue, ins_t ins);
    PMP_HSvZicbo_cg.sample(ins);
endfunction
`endif

`ifdef SVADU_SUPPORTED
covergroup PMP_Svadu_cg with function sample(ins_t ins);
    option.per_instance = 0;
    `include  "general/RISCV_coverage_standard_coverpoints.svh"

    PTE_Abit_unset_s_i: coverpoint ins.current.pte_i[7:0] {
        wildcard bins leaflvl_s = {8'b?0?01111};
    }
    PTE_Abit_unset_u_i: coverpoint ins.current.pte_i[7:0] {
        wildcard bins leaflvl_u = {8'b?0?11111};
    }
    PTE_Abit_unset_s_d: coverpoint ins.current.pte_d[7:0] {
        wildcard bins leaflvl_s = {8'b?0?01111};
    }
    PTE_Abit_unset_u_d: coverpoint ins.current.pte_d[7:0] {
        wildcard bins leaflvl_u = {8'b?0?11111};
    }
    PTE_Dbit_unset_s_d: coverpoint ins.current.pte_d[7:0] {
        wildcard bins leaflvl_s = {8'b01?0?111};
    }
    PTE_Dbit_unset_u_d: coverpoint ins.current.pte_d[7:0] {
        wildcard bins leaflvl_u = {8'b01?1?111};
    }

    `ifdef UDB_MXLEN_64
        PageType_i: coverpoint ins.current.page_type_i {
            `ifdef SV48_SUPPORTED
                bins sv48_tera = {2'b11} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
            `endif
            `ifdef SV39_SUPPORTED
                bins sv39_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
            `endif
        }
        PageType_d: coverpoint ins.current.page_type_d {
            `ifdef SV48_SUPPORTED
                bins sv48_tera = {2'b11} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
                bins sv48_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1001);
            `endif
            `ifdef SV39_SUPPORTED
                bins sv39_giga = {2'b10} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
                bins sv39_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[3:0] == 4'b1000);
            `endif
        }
    `else
        PageType_i: coverpoint ins.current.page_type_i {
            bins sv32_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0]);
            bins sv32_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0]);
        }
        PageType_d: coverpoint ins.current.page_type_d {
            bins sv32_mega = {2'b01} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0]);
            bins sv32_kilo = {2'b00} iff (get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_SATP, "mode")[0]);
        }
    `endif

    jalr: coverpoint ins.prev.insn {
        wildcard bins jalr = {JALR};
    }
    lw: coverpoint ins.current.insn {
        wildcard bins lw = {LW};
    }
    sw: coverpoint ins.current.insn {
        wildcard bins sw = {SW};
    }
    load_acc_fault: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE) {
        bins load_acc_fault = {LOAD_ACCESS_FAULT} iff (ins.current.trap);
    }
    store_acc_fault: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE) {
        bins store_acc_fault = {STORE_AMO_ACCESS_FAULT} iff (ins.current.trap);
    }
    ins_acc_fault: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MCAUSE) {
        bins ins_acc_fault  = {INSTRUCTION_ACCESS_FAULT} iff (ins.current.trap);
    }

    `ifdef UDB_MXLEN_64
        Svadu_enabled: coverpoint  get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFG, "adue")[0] {
            bins ADUE_set = {1'b1};
        }
    `else
        Svadu_enabled: coverpoint  get_csr_field(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_MENVCFGH, "adue")[0] {
            bins ADUE_set = {1'b1};
        }
    `endif

    `ifdef UDB_PMP_NAPOT_SUPPORTED
    PMP_pagetable: coverpoint  get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[7:0] {      // PMP permission of page table
        wildcard bins w_unset = {8'b??????01};
    }
    `endif

    `ifdef UDB_PMP_NAPOT_SUPPORTED
        Abit_unset_pmpW_unset_exec_s:  cross PTE_Abit_unset_s_i, PageType_i, Svadu_enabled, PMP_pagetable, jalr, ins_acc_fault, priv_mode_s;
        Abit_unset_pmpW_unset_exec_u:  cross PTE_Abit_unset_u_i, PageType_i, Svadu_enabled, PMP_pagetable, jalr, ins_acc_fault, priv_mode_u;
        Abit_unset_pmpW_unset_read_s:  cross PTE_Abit_unset_s_d, PageType_d, Svadu_enabled, PMP_pagetable, lw, load_acc_fault, priv_mode_s;
        Abit_unset_pmpW_unset_read_u:  cross PTE_Abit_unset_u_d, PageType_d, Svadu_enabled, PMP_pagetable, lw, load_acc_fault, priv_mode_u;
        Abit_unset_pmpW_unset_write_s: cross PTE_Abit_unset_s_d, PageType_d, Svadu_enabled, PMP_pagetable, sw, store_acc_fault, priv_mode_s;
        Abit_unset_pmpW_unset_write_u: cross PTE_Abit_unset_u_d, PageType_d, Svadu_enabled, PMP_pagetable, sw, store_acc_fault, priv_mode_u;
        Dbit_unset_pmpW_unset_write_s: cross PTE_Dbit_unset_s_d, PageType_d, Svadu_enabled, PMP_pagetable, sw, store_acc_fault, priv_mode_s;
        Dbit_unset_pmpW_unset_write_u: cross PTE_Dbit_unset_u_d, PageType_d, Svadu_enabled, PMP_pagetable, sw, store_acc_fault, priv_mode_u;
    `endif

    `ifdef UDB_PMP_TOR_SUPPORTED
        // TOR twins: entry 1 is a TOR region (L = 0, XWR = 101) over the page table; entry 0 is OFF and holds the base
        PMP_pagetable_tor: coverpoint get_csr_val(ins.hart, ins.issue, `SAMPLE_AFTER, CSR_PMPCFG0)[15:8] {
            bins w_unset = {8'b00001101};
        }
        Abit_unset_pmpW_unset_tor_exec_s:  cross PTE_Abit_unset_s_i, PageType_i, Svadu_enabled, PMP_pagetable_tor, jalr, ins_acc_fault, priv_mode_s;
        Abit_unset_pmpW_unset_tor_exec_u:  cross PTE_Abit_unset_u_i, PageType_i, Svadu_enabled, PMP_pagetable_tor, jalr, ins_acc_fault, priv_mode_u;
        Abit_unset_pmpW_unset_tor_read_s:  cross PTE_Abit_unset_s_d, PageType_d, Svadu_enabled, PMP_pagetable_tor, lw, load_acc_fault, priv_mode_s;
        Abit_unset_pmpW_unset_tor_read_u:  cross PTE_Abit_unset_u_d, PageType_d, Svadu_enabled, PMP_pagetable_tor, lw, load_acc_fault, priv_mode_u;
        Abit_unset_pmpW_unset_tor_write_s: cross PTE_Abit_unset_s_d, PageType_d, Svadu_enabled, PMP_pagetable_tor, sw, store_acc_fault, priv_mode_s;
        Abit_unset_pmpW_unset_tor_write_u: cross PTE_Abit_unset_u_d, PageType_d, Svadu_enabled, PMP_pagetable_tor, sw, store_acc_fault, priv_mode_u;
        Dbit_unset_pmpW_unset_tor_write_s: cross PTE_Dbit_unset_s_d, PageType_d, Svadu_enabled, PMP_pagetable_tor, sw, store_acc_fault, priv_mode_s;
        Dbit_unset_pmpW_unset_tor_write_u: cross PTE_Dbit_unset_u_d, PageType_d, Svadu_enabled, PMP_pagetable_tor, sw, store_acc_fault, priv_mode_u;
    `endif

endgroup

function void pmp_Svadu_sample(int hart, int issue, ins_t ins);
    PMP_Svadu_cg.sample(ins);
endfunction

`endif

function void pmp_sample(int hart, int issue, ins_t ins);
  pmp_Sm_sample(hart, issue, ins);
  `ifdef F_SUPPORTED
    pmp_F_sample(hart, issue, ins);
  `endif
  `ifdef S_SUPPORTED
    pmp_S_sample(hart, issue, ins);
  `endif
  `ifdef U_SUPPORTED
    pmp_U_sample(hart, issue, ins);
  `endif
  `ifdef ZAAMO_SUPPORTED
    pmp_Zaamo_sample(hart, issue, ins);
  `endif
  `ifdef ZALRSC_SUPPORTED
    pmp_Zalrsc_sample(hart, issue, ins);
  `endif
  `ifdef ZCA_SUPPORTED
    pmp_Zca_sample(hart, issue, ins);
  `endif
  `ifdef PMP_HAS_ZICBO
    pmp_Zicbo_sample(hart, issue, ins);
  `endif
  `ifdef ZILX_SUPPORTED
    pmp_Zilx_sample(hart, issue, ins);
  `endif
  `ifdef PMP_HAS_SV
    pmp_Sv_sample(hart, issue, ins);
  `endif
  `ifdef PMP_COVER_SVZICBO
    pmp_SvZicbo_sample(hart, issue, ins);
  `endif
  `ifdef PMP_COVER_HSVZICBO
    pmp_HSvZicbo_sample(hart, issue, ins);
  `endif
  `ifdef SVADU_SUPPORTED
    pmp_Svadu_sample(hart, issue, ins);
  `endif
endfunction
