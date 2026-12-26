        "@INSTR@"     : begin
            ins.add_rs1(0);
            if ("@INSTR@" == "cbo.zero") ins.current.inst_category = INST_CAT_ZERO;
            ins.add_eff_addr();
        end
