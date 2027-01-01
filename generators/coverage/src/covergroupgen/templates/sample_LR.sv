        "@INSTR@"     : begin
            ins.add_rd(0);
            ins.add_rs1(1);
            ins.current.inst_category = INST_CAT_LOAD;
            ins.add_eff_addr();
        end
