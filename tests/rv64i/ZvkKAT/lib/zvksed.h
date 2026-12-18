// zvksed.h
// SM4 block encryption and decryption with Zvksed.
// Adapted from zvksed.s in riscv-code-samples (zvk-vector-crypto) for ACT: the routines are
// unchanged except as noted, and are wrapped in a top-level __asm__ block so that a
// single-file ACT C test can include them.
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// Licensed under the Apache License, Version 2.0, see LICENSE for details.
// SPDX-License-Identifier: Apache-2.0
//
// ShangMi Block Cipher (SM4) routines using the proposed Zvksed instructions
// (vsm3me.vv, vsm3c.vv).
//
// This code was developed to validate the design of the Zvksed extension,
// understand and demonstrate expected usage patterns.
//
// DISCLAIMER OF WARRANTY:
//  This code is not intended for use in real cryptographic applications,
//  has not been reviewed, even less audited by cryptography or security
//  experts, etc.
//
//  THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDER "AS IS" AND ANY EXPRESS
//  OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES
//  OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED.
//  IN NO EVENT SHALL THE COPYRIGHT HOLDER BE LIABLE FOR ANY DIRECT, INDIRECT,
//  INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
//  LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA,
//  OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
//  LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
//  NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE,
//  EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
//

#ifndef ZVKSED_H
#define ZVKSED_H

#include <stdint.h>

void zvksed_sm4_encode_vv(void *dest, const void *src, uint64_t length, const void *masterKey);
void zvksed_sm4_decode_vv(void *dest, const void *src, uint64_t length, const void *masterKey);

__asm__(
    ".pushsection .text\n"
    ".data\n"
    "# Function Key\n"
    "# Used for generating -1 round of round key {rk[-4], rk[-3], rk[-2], rk[-1]}\n"
    "FK: .word 0xA3B1BAC6, 0x56AA3350, 0x677D9197, 0xB27022DC\n"
    "\n"
    ".text\n"
    "# zvksed_sm4_encode_vv\n"
    "#\n"
    "# Encodes the plain text provided in 'src'.\n"
    "# 'master_key' contains an unexpanded 128 bit master key.\n"
    "# Result is placed in dst.\n"
    "# The length provided in 'n' shall be a multiple of 16B block size.\n"
    "#\n"
    "# This variant uses LMUL=1, processing a single vector register of text\n"
    "# during each iteration of the core encode loop. The round keys are kept\n"
    "# in vector registers (8 of them, one per round).\n"
    "#\n"
    "# This routine performs an initial round of key expansion prior to\n"
    "# key use in the core encoding loop. If the key is used for multiple\n"
    "# invocations of the encode/decode routines, it might be more efficient\n"
    "# to expand the key separately and pass in the address of the pre-expanded\n"
    "# key.\n"
    "#\n"
    "# C/C++ Signature\n"
    "#   extern \"C\" void\n"
    "#   zvksh_sm4_encode_vv(\n"
    "#       void* dst,         // a0\n"
    "#       const void* src,    // a1\n"
    "#       uint64_t n,    // a2\n"
    "#       uint32_t master_key[4]\n"
    "#   );\n"
    "#  a0=dest, a1=src, a2=n, a3=&master_key[0]\n"
    "#\n"
    ".balign 4\n"
    ".global zvksed_sm4_encode_vv\n"
    "zvksed_sm4_encode_vv:\n"
    "    vsetivli x0, 4, e32, m1, ta, ma\n"
    "\n"
    "    # Load the master key.\n"
    "    vle32.v v10, (a3)\n"
    "\n"
    "    # Load the FK.\n"
    "    # It's used during the key expansion phase.\n"
    "    la t6, FK\n"
    "    vle32.v v11, (t6)\n"
    "\n"
    "    # Stage -1 of key expansion, round_key rk{-3:-1}\n"
    "    vxor.vv v10, v10, v11\n"
    "\n"
    "    # Generate round keys.\n"
    "    vsm4k.vi v11, v10, 0\n"
    "    vsm4k.vi v12, v11, 1\n"
    "    vsm4k.vi v13, v12, 2\n"
    "    vsm4k.vi v14, v13, 3\n"
    "    vsm4k.vi v15, v14, 4\n"
    "    vsm4k.vi v16, v15, 5\n"
    "    vsm4k.vi v17, v16, 6\n"
    "    vsm4k.vi v18, v17, 7\n"
    "\n"
    "1:\n"
    "    # Load a 16B block of data to process.\n"
    "    vle32.v v1, (a1)\n"
    "\n"
    "    vsm4r.vv v1, v11    # with round key rk[0:3]\n"
    "    vsm4r.vv v1, v12    # with round key rk[4:7]\n"
    "    vsm4r.vv v1, v13    # with round key rk[8:11]\n"
    "    vsm4r.vv v1, v14    # with round key rk[12:15]\n"
    "    vsm4r.vv v1, v15    # with round key rk[16:19]\n"
    "    vsm4r.vv v1, v16    # with round key rk[20:23]\n"
    "    vsm4r.vv v1, v17    # with round key rk[24:27]\n"
    "    vsm4r.vv v1, v18    # with round key rk[28:31]\n"
    "\n"
    "    # Generate vector of [3, 2, 1, 0] indices.\n"
    "    # Use it to reverse the order of elements in the register.\n"
    "    vid.v v3\n"
    "    vxor.vi v3, v3, 3\n"
    "    vrgather.vv v10, v1, v3\n"
    "\n"
    "    # Save the ciphertext.\n"
    "    vse32.v v10, (a0)\n"
    "\n"
    "    add a2, a2, -16\n"
    "    add a1, a1, 16\n"
    "    bnez a2, 1b\n"
    "\n"
    "    ret\n"
    "\n"
    "# zvksed_sm4_decode_vv\n"
    "#\n"
    "# Decodes the cipher text provided in 'src'.\n"
    "# 'master_key' contains an unexpanded 128 bit master key.\n"
    "# Result is placed in dst.\n"
    "# The length provided in 'n' shall be a multiple of 16B block size.\n"
    "#\n"
    "# This variant uses LMUL=1, processing a single vector register of text\n"
    "# during each iteration of the core encode loop. The round keys are kept\n"
    "# in vector registers (8 of them, one per round).\n"
    "#\n"
    "# This routine performs an initial round of key expansion prior to\n"
    "# key use in the core encoding loop. If the key is used for multiple\n"
    "# invocations of the encode/decode routines, it might be more efficient\n"
    "# to expand the key separately and pass in the address of the pre-expanded\n"
    "# key.\n"
    "#\n"
    "# The only difference between decode and encode is that the round keys are\n"
    "# applied in the reversed order.\n"
    "#\n"
    "# C/C++ Signature\n"
    "#   extern \"C\" void\n"
    "#   zvksed_sm4_decode_vv(\n"
    "#       void* dst,         // a0\n"
    "#       const void* src,    // a1\n"
    "#       uint64_t n,    // a2\n"
    "#       uint32_t master_key[4]\n"
    "#   );\n"
    "#  a0=dest, a1=src, a2=n, a3=&master_key[0]\n"
    "#\n"
    ".balign 4\n"
    ".global zvksed_sm4_decode_vv\n"
    "zvksed_sm4_decode_vv:\n"
    "    vsetivli x0, 4, e32, m1, ta, ma\n"
    "\n"
    "    # Load the master key.\n"
    "    vle32.v v10, (a3)\n"
    "\n"
    "    # Load the FK.\n"
    "    # It's used during key expansion phase.\n"
    "    la t6, FK\n"
    "    vle32.v v11, (t6)\n"
    "\n"
    "    # Stage -1 of key expansion, round_key rk{-3:-1}\n"
    "    vxor.vv v10, v10, v11\n"
    "\n"
    "    # Generate round keys.\n"
    "    vsm4k.vi v11, v10, 0\n"
    "    vsm4k.vi v12, v11, 1\n"
    "    vsm4k.vi v13, v12, 2\n"
    "    vsm4k.vi v14, v13, 3\n"
    "    vsm4k.vi v15, v14, 4\n"
    "    vsm4k.vi v16, v15, 5\n"
    "    vsm4k.vi v17, v16, 6\n"
    "    vsm4k.vi v18, v17, 7\n"
    "\n"
    "    # Generate vector of [3, 2, 1, 0] indices.\n"
    "    # Use it to reverse the order of elements in the register.\n"
    "    vid.v v3\n"
    "    vxor.vi v3, v3, 3\n"
    "\n"
    "    # Reverse the order of elements in register.\n"
    "    vrgather.vv v4, v11, v3     # round_key[3:0]\n"
    "    vrgather.vv v5, v12, v3     # round_key[7:4]\n"
    "    vrgather.vv v6, v13, v3     # round_key[11:8]\n"
    "    vrgather.vv v7, v14, v3     # round_key[15:12]\n"
    "    vrgather.vv v8, v15, v3     # round_key[19:16]\n"
    "    vrgather.vv v9, v16, v3     # round_key[23:20]\n"
    "    vrgather.vv v10, v17, v3    # round_key[27:24]\n"
    "    vrgather.vv v11, v18, v3    # round_key[31:28]\n"
    "\n"
    "1:\n"
    "    # Load encoded text from 'src', 4B * 4 at a time\n"
    "    vle32.v v1, (a1)\n"
    "\n"
    "    vsm4r.vv v1, v11    # with round key rk[31:28]\n"
    "    vsm4r.vv v1, v10    # with round key rk[27:24]\n"
    "    vsm4r.vv v1, v9     # with round key rk[23:20]\n"
    "    vsm4r.vv v1, v8     # with round key rk[19:16]\n"
    "    vsm4r.vv v1, v7     # with round key rk[15:11]\n"
    "    vsm4r.vv v1, v6     # with round key rk[11:8]\n"
    "    vsm4r.vv v1, v5     # with round key rk[7:4]\n"
    "    vsm4r.vv v1, v4     # with round key rk[3:0]\n"
    "\n"
    "    # Reverse the order of elements in register.\n"
    "    vrgather.vv v10, v1, v3\n"
    "\n"
    "    # Save the plaintext.\n"
    "    vse32.v v10, (a0)\n"
    "\n"
    "    add a2, a2, -16\n"
    "    add a1, a1, 16\n"
    "    bnez a2, 1b\n"
    "    ret\n"
    ".popsection\n"
);

#endif // ZVKSED_H
