//
// Copyright (c) 2023 Imperas Software Ltd., www.imperas.com
// Modified February 2024, jcarlin@hmc.edu
//
// SPDX-License-Identifier: Apache-2.0 WITH SHL-2.0
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//   http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
// either express or implied.
//
// See the License for the specific language governing permissions and
// limitations under the License.
//
//

typedef enum {
  INST_CAT_UNKNOWN = 0,
  INST_CAT_LOAD,
  INST_CAT_STORE,
  INST_CAT_AMO,      // reads and writes memory
  INST_CAT_ZERO      // cbo.zero: writes a cache block
} inst_category_t;

// Hazard coverage (cp_hazard_*): does the previous instruction write or read an operand of the current one?
// The x/f/v _wb flags mark registers that an instruction wrote, even with the same value. The test generator makes
// each write in a hazard change the value.

function bit hz_prev_writes_x(ins_t ins, string r);
  int idx = get_gpr_num(r);
  return idx > 0 && ins.prev.x_wb[idx];
endfunction

// Registers are compared by number: implicit operands are named "ra" and "sp", the others "x<n>".
function bit hz_prev_reads_x(ins_t ins, string r);
  int idx = get_gpr_num(r);
  return idx > 0 && ((ins.prev.has_rs1 && get_gpr_num(ins.prev.rs1) == idx) ||
                     (ins.prev.has_rs2 && get_gpr_num(ins.prev.rs2) == idx) ||
                     (ins.prev.has_rs3 && get_gpr_num(ins.prev.rs3) == idx));
endfunction

function bit hz_prev_writes_f(ins_t ins, string r);
  int idx = get_fpr_num(r);
  return idx >= 0 && ins.prev.f_wb[idx];
endfunction

function bit hz_prev_reads_f(ins_t ins, string r);
  return (ins.prev.has_fs1 && ins.prev.fs1 == r) ||
         (ins.prev.has_fs2 && ins.prev.fs2 == r) ||
         (ins.prev.has_fs3 && ins.prev.fs3 == r);
endfunction

function bit hz_prev_writes_v(ins_t ins, string r);
  int idx = get_vr_num(r);
  return idx >= 0 && ins.prev.v_wb[idx];
endfunction

function bit hz_prev_reads_v(ins_t ins, string r);
  return (ins.prev.has_vs1 && ins.prev.vs1 == r) ||
         (ins.prev.has_vs2 && ins.prev.vs2 == r) ||
         (ins.prev.has_vs3 && ins.prev.vs3 == r);
endfunction

// The previous instruction reads every register that the instruction before it wrote, and these are several and all
// changed value. That instruction is the same as the current one. The reader is vmv<n>r.v, vs<n>r.v or vsseg<nf>e<eew>.v.
function bit hz_prev_reads_result(ins_t ins);
  bit [31:0] insn = ins.prev.insn;
  bit [31:0] written = traceDataQ[ins.hart][ins.issue][`SAMPLE_PREV + 1].v_wb;
  bit [31:0] read;
  bit [31:0][VLEN-1:0] changes;
  int first, count, emul_log2;
  if (insn[31:25] == 7'b1001111 && insn[14:12] == 3'b011 && insn[6:0] == 7'b1010111) begin
    first = int'(insn[24:20]);
    count = int'(insn[17:15]) + 1;
  end else if (insn[28:25] == 4'b0001 && insn[6:0] == 7'b0100111 && insn[14:12] inside {3'b000, 3'b101, 3'b110, 3'b111}) begin
    first = int'(insn[11:7]);
    count = int'(insn[31:29]) + 1;
    if (insn[24:20] == 5'b00000) begin
      // EMUL = LMUL * EEW / SEW, where EEW is 8, 16, 32 or 64 for width 0, 5, 6 or 7
      emul_log2 = int'($signed(3'(get_csr_field(ins.hart, ins.issue, `SAMPLE_PREV, CSR_VTYPE, "vlmul")))) +
                  (insn[14:12] == 3'b000 ? 0 : int'(insn[13:12])) -
                  int'(get_csr_field(ins.hart, ins.issue, `SAMPLE_PREV, CSR_VTYPE, "vsew"));
      if (emul_log2 > 0) count = count << emul_log2;
    end else if (insn[24:20] != 5'b01000) return 0;
  end else return 0;
  read = 32'(((64'd1 << count) - 1) << first);
  if ($countones(written) < 2 || (written & ~read) != 0 ||
      traceDataQ[ins.hart][ins.issue][`SAMPLE_PREV + 1].insn != ins.current.insn) return 0;
  changes = traceDataQ[ins.hart][ins.issue][`SAMPLE_PREV + 1].v_wdata ^
            traceDataQ[ins.hart][ins.issue][`SAMPLE_PREV + 2].v_wdata;
  foreach (written[i]) if (written[i] && changes[i] == 0) return 0;
  return 1;
endfunction

// The previous instruction changed a field of a CSR (traceDataQ holds the state after each retired instruction)
function bit hz_prev_changed(ins_t ins, bit [11:0] addr, string field);
  return get_csr_field(ins.hart, ins.issue, `SAMPLE_PREV + 1, addr, field) !=
         get_csr_field(ins.hart, ins.issue, `SAMPLE_PREV, addr, field);
endfunction

// The previous instruction is a CSR instruction that reads (rd != x0) CSR a or its alias b
function bit hz_prev_reads_csr(ins_t ins, bit [11:0] a, bit [11:0] b);
  return ins.prev.insn[6:0] == 7'b1110011 && ins.prev.insn[14:12] != 3'b000 && ins.prev.insn[11:7] != 0 &&
         (ins.prev.insn[31:20] == a || ins.prev.insn[31:20] == b);
endfunction

// The instruction retired n before the current one is a vector load, store or arithmetic instruction (not vset{i}vl{i})
function bit hz_vector(ins_t ins, int n);
  bit [31:0] insn = traceDataQ[ins.hart][ins.issue][n].insn;
  return (insn[6:0] == 7'b1010111 && insn[14:12] != 3'b111) || insn[6:0] == 7'b1110111 ||
         (insn[6:0] inside {7'b0000111, 7'b0100111} && insn[14:12] inside {3'b000, 3'b101, 3'b110, 3'b111});
endfunction

// {prev writes, prev reads} of the memory the current instruction accesses: the same doubleword,
// or the same 64-byte block for a previous cbo.zero
function bit [1:0] hz_mem(ins_t ins);
  int unsigned granule = (ins.prev.inst_category == INST_CAT_ZERO) ? 6 : 3;
  bit same = (ins.prev.eff_addr >> granule) == (ins.current.eff_addr >> granule);
  return {same && ins.prev.inst_category inside {INST_CAT_STORE, INST_CAT_AMO, INST_CAT_ZERO},
          same && ins.prev.inst_category inside {INST_CAT_LOAD, INST_CAT_AMO}};
endfunction
