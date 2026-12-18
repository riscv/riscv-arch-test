##################################
# asm/sections.py
#
# Assembly data section generation.
# jcarlin@hmc.edu 5 Oct 2025
# SPDX-License-Identifier: Apache-2.0
##################################

"""Assembly data section generation."""

from random import Random

from testgen.asm.helpers import to_hex
from testgen.constants import VECTOR_DATA_BYTES_PER_LINE, VLEN_MAX
from testgen.data.vector_data import (
    LENGTH_DATA_POOL_LABEL,
    VECTOR_RANDOM_DATA_FILE,
    VECTOR_RANDOM_DATA_LABEL,
    PooledVectorData,
    VectorData,
)


def generate_test_data_section(data_values: list[int], xlen: int, flen: int, vector_present: bool) -> str:
    """
    Generate the .data section containing all test values.

    Args:
        data_values: List of integer values for the data section
        xlen: Target XLEN (32 or 64)
        flen: Target FLEN (0, 32, or 64)
        vector_present: If vector is present, data should be 64-bit aligned

    Returns:
        Assembly code for the .data section
    """
    lines: list[str] = []

    # Use .word for 32-bit, .dword for 64-bit
    data_size = max(xlen, flen) if not vector_present else 64
    directive = ".word" if data_size == 32 else ".dword"  # TODO: handle Q extension

    for value in data_values:
        hex_value = to_hex(value, data_size)
        lines.append(f"{directive} {hex_value}")

    return "\n".join(lines)


def generate_test_string_section(data_strings: list[str]) -> str:
    """
    Generate the .data section containing all test strings.

    Args:
        data_strings: List of debug strings for the data section

    Returns:
        Assembly code for the .data section
    """
    return "\n".join(data_strings)


def generate_vector_data_section(vector_data_labels: list[tuple[str, VectorData, int]]) -> str:
    """
    Generate the .data section containing all vector data, aligned to eew

    Args:
        vector_data_labels: List of triples (label, data, eew) containing the vector data

    Returns:
        Assembly code for the .data section
    """
    lines: list[str] = []
    seen_labels: set[str] = set()

    for label, data, eew in vector_data_labels:
        if label in seen_labels:
            continue
        seen_labels.add(label)

        if label == VECTOR_RANDOM_DATA_LABEL:
            lines.append(f'#include "{VECTOR_RANDOM_DATA_FILE}"')
            continue

        if isinstance(data, PooledVectorData):
            if not data.load_bytes:
                # No setup load reads this operand (for example, vs1 when it is the same register as vs2)
                continue
            if LENGTH_DATA_POOL_LABEL not in seen_labels:
                seen_labels.add(LENGTH_DATA_POOL_LABEL)
                lines.extend(
                    [".balign 8", f"{LENGTH_DATA_POOL_LABEL}:", *pack_data_directives(".dword", list(data.pool), 64)]
                )
            lines.append(f".set {label}, {LENGTH_DATA_POOL_LABEL} + {data.assembly_offset()}")
            continue

        # Repack into .dword chunks
        if eew == 256:
            data = [(val >> (64 * i)) & (2**64 - 1) for val in data for i in range(4)]
            eew = 64

        directives = {8: ".byte", 16: ".short", 32: ".word", 64: ".dword", 128: ".octa"}
        directive = directives[eew]

        lines.append(f".balign {eew // 8}")

        lines.append(f"{label}:")
        lines.extend(pack_data_directives(directive, data, eew))

    return "\n".join(lines)


def pack_data_directives(directive: str, values: list[int], eew: int) -> list[str]:
    """
    Emit values as data directives holding VECTOR_DATA_BYTES_PER_LINE bytes per line. Elements narrower than 64
    bits are combined into little-endian .dword values, which lay out the same bytes in memory with shorter text.
    Elements left over after the last full doubleword keep their own directive.
    """
    if eew >= 64:
        return _data_lines(directive, values, eew)
    per_dword = 64 // eew
    full = len(values) - len(values) % per_dword
    dwords = [
        sum((values[i + k] & ((1 << eew) - 1)) << (k * eew) for k in range(per_dword))
        for i in range(0, full, per_dword)
    ]
    return _data_lines(".dword", dwords, 64) + _data_lines(directive, values[full:], eew)


def _data_lines(directive: str, values: list[int], eew: int) -> list[str]:
    per_line = max(1, VECTOR_DATA_BYTES_PER_LINE * 8 // eew)
    return [
        f"{directive} " + ", ".join(to_hex(value, eew) for value in values[i : i + per_line])
        for i in range(0, len(values), per_line)
    ]


def generate_vector_random_data() -> str:
    """
    Generates tests/env/vector_random_data.h, the random data shared by the vector load/store tests. It holds
    8*VLEN_MAX bytes after vector_ls_random_base and 2*VLEN_MAX bytes before it. Strided accesses reach at most
    2*VLEN_MAX bytes on either side of the label, and indexed accesses less than 4*VLEN_MAX bytes after it.
    """
    rng = Random("vector_random_data")
    header = [rng.randrange(2**64) for _ in range(2 * VLEN_MAX // 8)]
    base = [rng.randrange(2**64) for _ in range(8 * VLEN_MAX // 8)]
    return "\n".join(
        [
            "// Random data shared by the vector load/store tests. Generated by testgen; do not edit.",
            "// SPDX-License-Identifier: Apache-2.0",
            "",
            ".balign 8",
            "vector_ls_random_header:",
            *pack_data_directives(".dword", header, 64),
            f"{VECTOR_RANDOM_DATA_LABEL}:",
            *pack_data_directives(".dword", base, 64),
            "",
        ]
    )
