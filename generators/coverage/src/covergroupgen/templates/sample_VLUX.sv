        "@INSTR@"     : begin
            ins.add_vd(0);
            ins.add_rs1(1);
            ins.add_vs2(2);
            ins.add_vm(3);
            ins.add_v0();
            ins.current.inst_category = INST_CAT_LOAD;
            ins.add_eff_addr();
        end
