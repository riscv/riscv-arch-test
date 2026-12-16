##################################
# cp_exceptionsv_masked_no_access.py
#
# Masked vector loads raise exceptions only for active elements. With the
# access-fault address in element 1, masking element 1 must complete without a
# trap, while activating it must trap with vstart=1.
#
# SPDX-License-Identifier: Apache-2.0
##################################

import math

from testgen.asm.helpers import write_sigupd
from testgen.constants import VLEN_MAX
from testgen.coverpoints.registry import add_coverpoint_generator
from testgen.coverpoints.vector.helpers import extract_coverpoint_sews
from testgen.data.state import TestData, return_testcase_registers
from testgen.data.test_chunk import TestChunk
from testgen.formatters.registry import format_instruction
from testgen.instructions.vector import get_base_lmul
from testgen.instructions.vector_params import generate_random_vector_params


@add_coverpoint_generator("cp_exceptionsv_masked_no_access")
def cp_exceptionsv_masked_no_access(
    instr_name: str, instr_type: str, coverpoint: str, test_data: TestData
) -> list[TestChunk]:
    sews, coverpoint = extract_coverpoint_sews(coverpoint)

    test_chunks: list[TestChunk] = []
    for sew in sews:
        lmul = get_base_lmul(instr_name, instr_type, sew)

        valid_label = f"masked_no_access_data_sew{sew}"
        if valid_label not in test_data.vector_labels:
            test_data.register_vector_data(valid_label, sew, elements=[0])

        for element1_active in (False, True):
            # v0[1:0] = 01 masks element 1; v0[1:0] = 10 activates it.
            mask_elements = [0] * math.ceil(VLEN_MAX / sew)
            mask_elements[0] = 2 if element1_active else 1
            case = "element1_active" if element1_active else "element1_masked"
            mask_label = f"masked_no_access_mask_{case}_sew{sew}"
            test_data.register_vector_data(mask_label, sew, elements=mask_elements)

            tc = test_data.begin_test_chunk()
            params = generate_random_vector_params(
                test_data,
                instr_name,
                instr_type,
                lmul,
                sew,
                masked=True,
                maskval=mask_label,
                rs1val_pointer=valid_label,
                rs2val=0,
                vl=2,
            )

            label_line = test_data.add_testcase(f"{case}_sew{sew}", coverpoint)
            setup, test, check = format_instruction(instr_name, instr_type, test_data, params)

            # Element 0 reads the valid data label; stride = FAULT - base puts
            # element 1 at the access-fault address. vstart is cleared because
            # it can still hold the faulting index after a previous trap.
            stride_setup = "\n".join(
                [
                    f"LI_FIXED_LEN (x{params.rs2}, RVMODEL_ACCESS_FAULT_ADDRESS_LOAD)",
                    f"sub x{params.rs2}, x{params.rs2}, x{params.rs1}",
                    "csrw vstart, x0",
                ]
            )
            # vstart must be read immediately after the load, before any other
            # vector instruction can complete and reset it.
            vstart_check = write_sigupd(None, test_data, "vstart")

            tc.code.extend(
                [
                    "#ifdef RVMODEL_ACCESS_FAULT_ADDRESS_LOAD",
                    setup,
                    stride_setup,
                    label_line,
                    test,
                    vstart_check,
                    check,
                    "#endif",
                ]
            )

            tc = test_data.end_test_chunk()
            return_testcase_registers(test_data, params)
            test_chunks.append(tc)

    return test_chunks
