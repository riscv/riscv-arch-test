// SPDX-License-Identifier: Apache-2.0
    cp_custom_zilx_aliases: coverpoint {
        ins.current.insn[11:7] == ins.current.insn[19:15],
        ins.current.insn[19:15] == ins.current.insn[24:20],
        ins.current.insn[24:20] == 5'b00000
    } iff (ins.trap == 0) {
        bins shared_sources = {3'b010};
        bins shared_all = {3'b110};
        bins zero_base = {3'b001};
    }
