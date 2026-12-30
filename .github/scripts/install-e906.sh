#!/usr/bin/env bash
# Copyright (c) 2026, Harvey Mudd College
# SPDX-License-Identifier: Apache-2.0
# Build a verilated XuanTie OpenE906 smart_run SoC testbench for CI.
# Usage: install-e906.sh <install-dir>
# Cache key derives from sha256(this file); bump the pins below to invalidate.

set -euo pipefail

INSTALL_DIR="${1:?Usage: install-e906.sh <install-dir>}"
E906_REPO="https://github.com/T-head-Semi/opene906.git"
E906_COMMIT="c5b878958e73e0b8f324a8132943f184a7831c07"
VERILATOR_VERSION="v5.052"
JOBS="${JOBS:-$(nproc)}"

mkdir -p "$INSTALL_DIR/bin"

# 1. Verilator from source
git clone --depth 1 --branch "$VERILATOR_VERSION" https://github.com/verilator/verilator.git "$INSTALL_DIR/verilator-src"
(
  cd "$INSTALL_DIR/verilator-src"
  autoconf
  ./configure --prefix="$INSTALL_DIR"
  make -j"$JOBS"
  make install
)
rm -rf "$INSTALL_DIR/verilator-src"
export PATH="$INSTALL_DIR/bin:$PATH"

# 2. Clone OpenE906 at the pinned commit
git init "$INSTALL_DIR/opene906"
(
  cd "$INSTALL_DIR/opene906"
  git remote add origin "$E906_REPO"
  git fetch --depth 1 origin "$E906_COMMIT"
  git checkout FETCH_HEAD
)

# 3. Patch the SoC testbench under smart_run/logical; the core RTL is not changed.
#    tb/tb.v:
#      - Load one image, mem.pat, into the instruction-bus SRAM. The vendor loader fills
#        only 256 KB, from case.pat, which truncates an ACT ELF, and then zeroes the data-bus
#        SRAM, which ACT does not use.
#      - Stop a runaway test after 20 M cycles (10 ns each) instead of 70 M.
#      - Declare the uart0_sout net, which Verilator rejects as an implicit net.
#      - Skip the no-retire watchdog on cycle 0. Verilator starts cycle_count at 0 instead
#        of X, so the watchdog would fire before reset.
#    mem/iahb_mem_ctrl.v:
#      - Enlarge the instruction-bus SRAM from 256 KB to 1 MB, the smallest instruction-bus
#        window the core supports, so that an ACT image and its stack fit.
#    -l because the repository's pre-commit hooks strip the vendor files' trailing whitespace.
patch -p1 -l -d "$INSTALL_DIR/opene906" <<'ACT_E906_TB_PATCH'
--- a/smart_run/logical/tb/tb.v
+++ b/smart_run/logical/tb/tb.v
@@ -35,7 +35,7 @@
 //clock period
 `define CLK_PERIOD          10
 `define TCLK_PERIOD         33
-`define MAX_RUN_TIME        700000000
+`define MAX_RUN_TIME        200000000
 `define clk           tb.clk
 `define rst_b         tb.rst_b
 // `include "../cpu/environment.h"
@@ -54,6 +54,7 @@
 wire jtg_tdo;

 wire uart0_sin;
+wire uart0_sout;
 wire [7:0]b_pad_gpio_porta;
 static integer FILE;
 //Clock Generator
@@ -105,43 +106,23 @@
 // Memory Initialization
 ///////////////////////////////////////
 integer i;
-reg [31:0] mem_data_size;
-reg [31:0] mem_inst_size;

-reg [31:0] mem_inst_temp [65536];
-reg [31:0] mem_data_temp [65536];
+reg [31:0] mem_image_temp [262144];

 initial
 begin
   $display("\t******START TO LOAD PROGRAM******\n");
-  $readmemh("./case.pat", mem_inst_temp);
-  $readmemh("./data.pat", mem_data_temp);
-
-
-  for(i=0;i<65536;i=i+1)
-  begin
-    `RTL_IAHBL_MEM.ram0.mem[i][7:0] = ((^mem_inst_temp[i][31:24]) === 1'bx ) ? 8'b0:mem_inst_temp[i][31:24];
-    `RTL_IAHBL_MEM.ram1.mem[i][7:0] = ((^mem_inst_temp[i][23:16]) === 1'bx ) ? 8'b0:mem_inst_temp[i][23:16];
-    `RTL_IAHBL_MEM.ram2.mem[i][7:0] = ((^mem_inst_temp[i][15: 8]) === 1'bx ) ? 8'b0:mem_inst_temp[i][15: 8];
-    `RTL_IAHBL_MEM.ram3.mem[i][7:0] = ((^mem_inst_temp[i][ 7: 0]) === 1'bx ) ? 8'b0:mem_inst_temp[i][ 7: 0];
-  end
+  for(i=0;i<262144;i=i+1)
+    mem_image_temp[i] = 32'b0;
+  $readmemh("mem.pat", mem_image_temp);

- for(i=0;i<=65536;i=i+1)
+  for(i=0;i<262144;i=i+1)
   begin
-    `RTL_DAHBL_MEM.ram0.mem[i][7:0]  = 8'b0;
-    `RTL_DAHBL_MEM.ram1.mem[i][7:0]  = 8'b0;
-    `RTL_DAHBL_MEM.ram2.mem[i][7:0]  = 8'b0;
-    `RTL_DAHBL_MEM.ram3.mem[i][7:0]  = 8'b0;
+    `RTL_IAHBL_MEM.ram0.mem[i][7:0] = mem_image_temp[i][31:24];
+    `RTL_IAHBL_MEM.ram1.mem[i][7:0] = mem_image_temp[i][23:16];
+    `RTL_IAHBL_MEM.ram2.mem[i][7:0] = mem_image_temp[i][15: 8];
+    `RTL_IAHBL_MEM.ram3.mem[i][7:0] = mem_image_temp[i][ 7: 0];
   end
-  for(i=0;i<=65536;i=i+1)
-  begin
-    `RTL_DAHBL_MEM.ram4.mem[i][7:0]  = 8'b0;
-    `RTL_DAHBL_MEM.ram5.mem[i][7:0]  = 8'b0;
-    `RTL_DAHBL_MEM.ram6.mem[i][7:0]  = 8'b0;
-    `RTL_DAHBL_MEM.ram7.mem[i][7:0]  = 8'b0;
-  end
-
-
 end
 ///////////////////////////////////////
 // Finish Condition Control
@@ -176,7 +157,7 @@
 begin
   if(!rst_b) //reset to zero
     retire_inst_in_period[31:0] <= 32'b0;
-  else if( (cycle_count[31:0] % `LAST_CYCLE) == 0)//check and reset retire_inst_in_period every 50000 cycles
+  else if( (cycle_count[31:0] != 0) && (cycle_count[31:0] % `LAST_CYCLE) == 0)//check and reset retire_inst_in_period every 50000 cycles
   begin
     if(retire_inst_in_period[31:0] == 0)begin
       $display("*************************************************************");
--- a/smart_run/logical/mem/iahb_mem_ctrl.v
+++ b/smart_run/logical/mem/iahb_mem_ctrl.v
@@ -42,7 +42,7 @@
 output  [1 :0]  mmc_lite_hresp;

 // &Regs; @23
-reg     [15:0]  addr_holding;
+reg     [17:0]  addr_holding;
 reg     [3 :0]  lite_mem_wen;
 reg             lite_read_bypass;
 reg             lite_read_bypass_vld;
@@ -89,11 +89,11 @@
 wire    [7 :0]  ram2_dout;
 wire    [7 :0]  ram3_din;
 wire    [7 :0]  ram3_dout;
-wire    [15:0]  ram_addr;
+wire    [17:0]  ram_addr;
 wire            ram_clk;
 wire    [3 :0]  ram_wen;

-parameter IMEM_WIDTH = 18;
+parameter IMEM_WIDTH = 20;

 // &Force("nonport","lite_mem_addr"); @27
 // &Force("nonport","lite_mem_cen"); @28
ACT_E906_TB_PATCH

# 4. Verilate. The vendor smart_run/Makefile supports only iverilog, VCS and irun. The
#    testbench uses delays, wait and force, so it needs --timing. sim.fl names the RTL through
#    ${CODE_BASE_PATH} and the testbench relative to smart_run/work. NO_MONITOR drops mnt.v,
#    which logs every retired instruction and the whole register file.
mkdir -p "$INSTALL_DIR/opene906/smart_run/work"
(
  cd "$INSTALL_DIR/opene906/smart_run/work"
  export CODE_BASE_PATH="$INSTALL_DIR/opene906/E906_RTL_FACTORY"
  verilator --timing --binary -j "$JOBS" -Wno-fatal -Wno-lint -Wno-style --top-module tb \
    -f ../logical/filelists/sim.fl \
    +define+NO_DUMP +define+NO_MONITOR -o Vtb
)

# 5. Install the testbench and the per-test runner
install -m 0755 "$INSTALL_DIR/opene906/smart_run/work/obj_dir/Vtb" "$INSTALL_DIR/bin/Vtb"
install -m 0755 "$(dirname "$0")/run-e906.sh" "$INSTALL_DIR/bin/run-e906.sh"
