        "@INSTR@"     : begin
            ins.add_vs3(0);
            ins.add_rs1(1);
            ins.add_vs2(2);
            ins.add_vm(3);
            ins.add_v0();
            ins.current.inst_category = INST_CAT_STORE;
            ins.add_eff_addr();
        end
