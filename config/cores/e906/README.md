<!--
Copyright (c) 2026, Harvey Mudd College
SPDX-License-Identifier: Apache-2.0
--->

# ACT Configuration for the XuanTie OpenE906

[OpenE906](https://github.com/T-head-Semi/opene906) is T-Head's open-source 32-bit, 5-stage
in-order microcontroller core. The configuration runs its `smart_run/` SoC testbench under
Verilator. `.github/scripts/install-e906.sh` pins the versions.

| Config                 | ISA                                   | Modes              |
| ---------------------- | ------------------------------------- | ------------------ |
| `e906-rv32imafc-u-pmp` | RV32IMAFC_Zicsr_Zifencei_Zicntr_Zihpm | M + U, 8 PMP, CLIC |

- E906 implements privileged specification 1.10. `Sm` is declared at 1.11.0, the lowest version UDB
  offers.
- Interrupts reach the core only through the CLIC, which UDB and Sail do not model.
- The release has no DSP (P) unit. The XuanTie custom instructions stay disabled, as at reset.

## Building and running

```bash
.github/scripts/install-e906.sh ~/e906-install
export PATH=~/e906-install/bin:$PATH
make e906-rv32imafc-u-pmp EXCLUDE_EXTENSIONS="$(.github/scripts/ci_config.py --exclusions config/cores/e906/ci.yaml)"
```

The install script builds Verilator and the testbench and installs the `run-e906.sh` runner. It
patches only the testbench, not the core; its comments list each change and the reason.

`ci.yaml` excludes the test groups that fail and gives the cause of each.
