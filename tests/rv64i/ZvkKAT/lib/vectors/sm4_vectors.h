// sm4_vectors.h
// SM4 example from GB/T 32907-2016 (also in draft-ribose-cfrg-sm4-10, section A.1),
// Adapted from sm4-test-vectors.h in riscv-code-samples (zvk-vector-crypto).
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// SPDX-License-Identifier: Apache-2.0
//
// Modified by David Harris, 2026, for the RISC-V Architectural Tests:
//  - Arrays are const, the include guard and includes are removed, and the result of the 1,000,000-iteration case is left out.

#define SM4_BLOCK_SIZE 4

static const uint32_t gbt32907k1[SM4_BLOCK_SIZE] = {
    0x01234567, 0x89abcdef,
    0xfedcba98, 0x76543210};

static const uint32_t gbt32907m1[SM4_BLOCK_SIZE] = {
    0x01234567, 0x89abcdef,
    0xfedcba98, 0x76543210};

static const uint32_t gbt32907e1[SM4_BLOCK_SIZE] = {
    0x681edf34, 0xd206965e,
    0x86b3e94f, 0x536e4246};
