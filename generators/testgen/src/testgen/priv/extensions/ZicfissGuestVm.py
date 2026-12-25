# SPDX-License-Identifier: Apache-2.0

"""Guest translation layouts used by Zicfiss-specific PMP tests."""

from dataclasses import replace

from testgen.priv.extensions.sv.page_tables import SV39X4, VS_SV39

_G = SV39X4
# Keep the guest code reachable if vsatp is switched to Bare while hgatp remains active.
_VS = replace(VS_SV39, code_va=_G.code_va)
