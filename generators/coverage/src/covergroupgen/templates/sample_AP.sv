        "@INSTR@"     : begin
            ins.add_rd_pair(0);
            ins.add_rs2(1);
            ins.add_rs1(2);
            ins.current.inst_category = INST_CAT_AMO;
            ins.add_eff_addr();
        end
