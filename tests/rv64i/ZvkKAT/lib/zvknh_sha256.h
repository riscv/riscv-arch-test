// zvknh_sha256.h
// SHA-256 compression function with Zvknha or Zvknhb, and Zvkb.
// Adapted from riscv-code-samples (zvk-vector-crypto).
//
// SPDX-FileCopyrightText: Copyright (c) 2022 by Rivos Inc.
// Licensed under the Apache License, Version 2.0, see LICENSE for details.
// SPDX-License-Identifier: Apache-2.0
//
// SHA-256/SHA-512 routines using the Zvknha/Zvknhb instructions (vsha2ms,
// vsha2cl, vsha2ch).
//
// The SHA-256 routines here require VLEN being a multiple of 128 bits.
// The SHA-512 routines here require VLEN being a multiple of 256 bits.
// When using vector units with smaller VLEN values, LMUL>1 should be used
// to present vector groups that contain multiples of 128bits/256bits.
// This is not being validated here.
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
//#####################################################################
// SHA-256 Routines
//#####################################################################
// sha256_block
//
// hash: current H value in "native" representation, with every uint32_t
//       word in little-endian order.
//          hash[0] = f
//          hash[1] = e
//          hash[2] = b
//          hash[3] = a
//          hash[4] = h
//          hash[5] = g
//          hash[6] = d
//          hash[7] = c
// block: pointer to the bytes to be hashed.
// round_constants: SHA256 round constants table.
//
// C/C++ Signature
//  extern "C" void
//  sha256_block(
//      uint32_t hash[8],                   // a0
//      const void* block,                  // a1
//      const uint32_t round_constants[64]  // a2
//  );
//
// Modified by David Harris, 2026, for the RISC-V Architectural Tests:
//  - Wrapped in a top-level __asm__ block so that a single-file C test can include the routines.
//  - Only the SHA-256 routine, with the SHA-256 constants from zvknh.h (SHA-512 is in zvknh_sha512.h).
//  - Comments describe the ratified extensions; comment typos fixed.

#ifndef ZVKNH_SHA256_H
#define ZVKNH_SHA256_H

#include <stdint.h>

void sha256_block(uint8_t *hash, const void *block, const void *round_constants);

#define sha256_digest_size 32
#define sha256_block_size 64
#define sha256_rounds 64

/* We do not need to byteswap those values as they are "native"
 * values. The hash and text bytes are interpreted as big-endian
 * when converting bytes<->words, so getting words requires
 * byteswapping in little-endian orders. This is not the case
 * for those words, which are in memory in the native (big) endianness.
 */
static const uint32_t kSha256RoundConstants[sha256_rounds] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5,  /* 0-3 */
    0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,  /* 4-7 */
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
    0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
    0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
    0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3,
    0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5,
    0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2   /* 60-63 */
};

/* We arrange the initial hash value to remove the need for byte-swapping
 * and re-arranging in the SHA logic.
 * The logic wants H0 (a), ... H7 (h) in the following order (listed
 * from most significant to least significant in each group of 4 32b values):
 *  {a,b,e,f} {h,g,d,c}
 *
 * So we want the constant array content arranged as:
 *   kHash[0] = f
 *   kHash[1] = e
 *   kHash[2] = b
 *   kHash[3] = a
 *
 *   kHash[4] = h
 *   kHash[5] = g
 *   kHash[6] = d
 *   kHash[7] = c
 *
 * Each constant is stored in the platform endianness, i.e., little endian.
 * The final hash value (updated values of a...h) needs to be byteswapped
 * (to big endian) and reordered to match the expected bit stream of SHA-2.
 */
static const uint32_t kSha256InitialHash[8] = {
    0x9b05688c,  /* [0]: H5 = f */
    0x510e527f,  /* [1]: H4 = e */
    0xbb67ae85,  /* [2]: H1 = b */
    0x6a09e667,  /* [3]: H0 = a */

    0x5be0cd19,  /* [4]: H7 = h */
    0x1f83d9ab,  /* [5]: H6 = g */
    0xa54ff53a,  /* [6]: H3 = d */
    0x3c6ef372,  /* [7]: H2 = c */
};

#define sha512_digest_size 64
#define sha512_block_size 128
#define sha512_rounds 80

/* We do not need to byteswap those values as they are "native"
 * values. The hash and text bytes are interpreted as big-endian
 * when converting bytes<->words, so getting words requires
 * byteswapping in little-endian orders. This is not the case
 * for those words, which are in memory in the native (big) endianness.
 */
static const uint64_t kSha512RoundConstants[sha512_rounds] = {
    0x428a2f98d728ae22, 0x7137449123ef65cd, 0xb5c0fbcfec4d3b2f, 0xe9b5dba58189dbbc,  /* 0-3 */
    0x3956c25bf348b538, 0x59f111f1b605d019, 0x923f82a4af194f9b, 0xab1c5ed5da6d8118,  /* 4-7 */
    0xd807aa98a3030242, 0x12835b0145706fbe, 0x243185be4ee4b28c, 0x550c7dc3d5ffb4e2,
    0x72be5d74f27b896f, 0x80deb1fe3b1696b1, 0x9bdc06a725c71235, 0xc19bf174cf692694,
    0xe49b69c19ef14ad2, 0xefbe4786384f25e3, 0x0fc19dc68b8cd5b5, 0x240ca1cc77ac9c65,
    0x2de92c6f592b0275, 0x4a7484aa6ea6e483, 0x5cb0a9dcbd41fbd4, 0x76f988da831153b5,
    0x983e5152ee66dfab, 0xa831c66d2db43210, 0xb00327c898fb213f, 0xbf597fc7beef0ee4,
    0xc6e00bf33da88fc2, 0xd5a79147930aa725, 0x06ca6351e003826f, 0x142929670a0e6e70,
    0x27b70a8546d22ffc, 0x2e1b21385c26c926, 0x4d2c6dfc5ac42aed, 0x53380d139d95b3df,
    0x650a73548baf63de, 0x766a0abb3c77b2a8, 0x81c2c92e47edaee6, 0x92722c851482353b,
    0xa2bfe8a14cf10364, 0xa81a664bbc423001, 0xc24b8b70d0f89791, 0xc76c51a30654be30,
    0xd192e819d6ef5218, 0xd69906245565a910, 0xf40e35855771202a, 0x106aa07032bbd1b8,
    0x19a4c116b8d2d0c8, 0x1e376c085141ab53, 0x2748774cdf8eeb99, 0x34b0bcb5e19b48a8,
    0x391c0cb3c5c95a63, 0x4ed8aa4ae3418acb, 0x5b9cca4f7763e373, 0x682e6ff3d6b2b8a3,
    0x748f82ee5defb2fc, 0x78a5636f43172f60, 0x84c87814a1f0ab72, 0x8cc702081a6439ec,
    0x90befffa23631e28, 0xa4506cebde82bde9, 0xbef9a3f7b2c67915, 0xc67178f2e372532b,
    0xca273eceea26619c, 0xd186b8c721c0c207, 0xeada7dd6cde0eb1e, 0xf57d4f7fee6ed178,  /* 64-67 */
    0x06f067aa72176fba, 0x0a637dc5a2c898a6, 0x113f9804bef90dae, 0x1b710b35131c471b,
    0x28db77f523047d84, 0x32caab7b40c72493, 0x3c9ebe0a15c9bebc, 0x431d67c49c100d4c,
    0x4cc5d4becb3e42b6, 0x597f299cfc657e2a, 0x5fcb6fab3ad6faec, 0x6c44198c4a475817,  /* 76-79 */
};

/* We arrange the initial hash value to remove the need for byte-swapping
 * and re-arranging in the SHA logic.
 * The logic wants H0 (a), ... H7 (h) in the following order (listed
 * from most significant to least significant in each group of 4 32b values):
 *  {a,b,e,f} {h,g,d,c}
 *
 * So we want the constant array content arranged as:
 *   kHash[0] = f
 *   kHash[1] = e
 *   kHash[2] = b
 *   kHash[3] = a
 *
 *   kHash[4] = h
 *   kHash[5] = g
 *   kHash[6] = d
 *   kHash[7] = c
 *
 * Each constant is stored in the platform endianness, i.e., little endian.
 * The final hash value (updated values of a...h) needs to be byteswapped
 * (to big endian) and reordered to match the expected bit stream of SHA-2.
 */
static const uint64_t kSha512InitialHash[sha512_digest_size / sizeof(uint64_t)] = {
    0x9b05688c2b3e6c1f,  /* [0]: H5 = f */
    0x510e527fade682d1,  /* [1]: H4 = e */
    0xbb67ae8584caa73b,  /* [2]: H1 = b */
    0x6a09e667f3bcc908,  /* [3]: H0 = a */

    0x5be0cd19137e2179,  /* [4]: H7 = h */
    0x1f83d9abfb41bd6b,  /* [5]: H6 = g */
    0xa54ff53a5f1d36f1,  /* [6]: H3 = d */
    0x3c6ef372fe94f82b,  /* [7]: H2 = c */
};

__asm__(
    ".pushsection .text\n"
    ".text\n"
    "\n"
    "######################################################################\n"
    "# SHA-256 Routines\n"
    "######################################################################\n"
    "\n"
    "# sha256_block\n"
    "#\n"
    "# hash: current H value in \"native\" representation, with every uint32_t\n"
    "#       word in little-endian order.\n"
    "#          hash[0] = f\n"
    "#          hash[1] = e\n"
    "#          hash[2] = b\n"
    "#          hash[3] = a\n"
    "#          hash[4] = h\n"
    "#          hash[5] = g\n"
    "#          hash[6] = d\n"
    "#          hash[7] = c\n"
    "# block: pointer to the bytes to be hashed.\n"
    "# round_constants: SHA256 round constants table.\n"
    "#\n"
    "# C/C++ Signature\n"
    "#  extern \"C\" void\n"
    "#  sha256_block(\n"
    "#      uint32_t hash[8],                   // a0\n"
    "#      const void* block,                  // a1\n"
    "#      const uint32_t round_constants[64]  // a2\n"
    "#  );\n"
    "#\n"
    ".balign 4\n"
    ".global sha256_block\n"
    "sha256_block:\n"
    "\n"
    "    # Register use in this function:\n"
    "    #\n"
    "    # SCALARS:\n"
    "    #  a0 (i.e., x10): initially the address of the first byte of `hash`,\n"
    "    #      modified during the logic.\n"
    "    #  a1: initially the address of the first byte of the message block,\n"
    "    #      modified during the initial load.\n"
    "    #  a2: initially the address of the first byte of the round constants\n"
    "    #      'Kt', incremented during the rounds.\n"
    "    #\n"
    "    # VECTORS\n"
    "    #  v10 - v13 (512-bits / 4*128 bits / 4*4*32 bits), hold the message\n"
    "    #             schedule words (Wt). They start with the message block\n"
    "    #             content (W0 to W15), then further words in the message\n"
    "    #             schedule generated via vsha2ms from previous Wt.\n"
    "    #   Initially:\n"
    "    #     v10 = W[  3:0] = { W3,  W2,  W1,  W0}\n"
    "    #     v11 = W[  7:4] = { W7,  W6,  W5,  W4}\n"
    "    #     v12 = W[ 11:8] = {W11, W10,  W9,  W8}\n"
    "    #     v13 = W[15:12] = {W15, W14, W13, W12}\n"
    "    #\n"
    "    #  v16 - v17 hold the working state variables (a, b, ..., h)\n"
    "    #    v16 = {a[t],b[t],e[t],f[t]}\n"
    "    #    v17 = {c[t],d[t],g[t],h[t]}\n"
    "    #   Initially:\n"
    "    #    v16 = {H5i-1, H4i-1, H1i-1 , H0i-1}\n"
    "    #    v17 = {H7i-i, H6i-1, H3i-1 , H2i-1}\n"
    "    #\n"
    "    #  v0 = masks for vrgather/vmerge. Single value during the 16 rounds.\n"
    "    #\n"
    "    #  v14 = temporary, Wt+Kt\n"
    "    #  v15 = temporary, Kt\n"
    "    #\n"
    "    #  v18/v19 = temporaries, in the epilogue, to re-arrange\n"
    "    #            and byte-swap v16/v17\n"
    "    #\n"
    "    #  v26/v27 = hold the initial values of the hash, byte-swapped.\n"
    "    #\n"
    "    #  v30/v31 = used to generate masks, vrgather indices.\n"
    "    #\n"
    "    # During most of the function the vector state is configured so that each\n"
    "    # vector is interpreted as containing four 32 bits (e32) elements (128 bits).\n"
    "\n"
    "    # Set vectors as 4 * 32 bits\n"
    "    #\n"
    "    # e32: vector of 32b/4B elements\n"
    "    # m1: LMUL=1\n"
    "    # ta: tail agnostic (don't care about those lanes)\n"
    "    # ma: mask agnostic (don't care about those lanes)\n"
    "    # x0 is not written, we known the number of vector elements, 4.\n"
    "    vsetivli x0, 4, e32, m1, ta, ma\n"
    "\n"
    "    # Load the 512-bits of the message block in v10-v13 and perform\n"
    "    # an endian swap on each 4 bytes element.\n"
    "    #\n"
    "    # If Zvkb is not implemented, one can use vrgather with the right index\n"
    "    # sequence. It requires loading in separate registers since the destination\n"
    "    # of vrgather cannot overlap the source.\n"
    "    #    # We generate the lane (byte) index sequence\n"
    "    #    #    v24 = [3 2 1 0   7 6 5 4  11 10 9 8   15 14 13 12]\n"
    "    #    # <https://oeis.org/A004444> gives us \"N ^ 3\" as a nice formula to generate\n"
    "    #    # this sequence. 'vid' gives us the N.\n"
    "    #    #\n"
    "    #    # We switch the vector type to SEW=8 temporarily.\n"
    "    #    vsetivli x0, 16, e8, m1, ta, ma\n"
    "    #    vid.v v24\n"
    "    #    vxor.vi v24, v24, 0x3\n"
    "    #    # Byteswap the bytes in each word of the text.\n"
    "    #    vrgather.vv v10, v20, v24\n"
    "    #    vrgather.vv v11, v21, v24\n"
    "    #    vrgather.vv v12, v22, v24\n"
    "    #    vrgather.vv v13, v23, v24\n"
    "    #    # Switch back to SEW=32\n"
    "    #    vsetivli x0, 4, e32, m1, ta, ma\n"
    "    vle32.v v10, (a1)\n"
    "    vrev8.v v10, v10\n"
    "    add a1, a1, 16\n"
    "    vle32.v v11, (a1)\n"
    "    vrev8.v v11, v11\n"
    "    add a1, a1, 16\n"
    "    vle32.v v12, (a1)\n"
    "    vrev8.v v12, v12\n"
    "    add a1, a1, 16\n"
    "    vle32.v v13, (a1)\n"
    "    vrev8.v v13, v13\n"
    "\n"
    "    # Load H[0..8] to produce\n"
    "    #  v26 = v16 = {a[t],b[t],e[t],f[t]}\n"
    "    #  v27 = v17 = {c[t],d[t],g[t],h[t]}\n"
    "    #\n"
    "    # To minimize per-block work, H is provided as {f,e,b,a, h,g,d,c}\n"
    "    # with the bytes in little endian order, i.e., not in NIST endianness\n"
    "    # or order.\n"
    "    vle32.v v16, (a0)\n"
    "    addi a0, a0, 16\n"
    "    vle32.v v17, (a0)\n"
    "    # Capture the initial H values in v26 and v27 to allow for computing\n"
    "    # the resulting H', since H' = H+{a',b',c',...,h'}.\n"
    "    vmv.v.v v26, v16\n"
    "    vmv.v.v v27, v17\n"
    "\n"
    "    # Set v0 up for the vmerge that replaces the first word (idx==0)\n"
    "    vid.v v0\n"
    "    vmseq.vi v0, v0, 0x0    # v0.mask[i] = (i == 0 ? 1 : 0)\n"
    "\n"
    "    # Overview of the logic in each \"quad round\".\n"
    "    #\n"
    "    # The code below repeats 16 times the logic implementing four rounds\n"
    "    # of the SHA-256 core loop as documented by NIST. 16 \"quad rounds\"\n"
    "    # to implementing the 64 single rounds.\n"
    "    #\n"
    "    #    # Load four word (u32) constants (K[t+3], K[t+2], K[t+1], K[t+0])\n"
    "    #    # Output:\n"
    "    #    #   v15 = {K[t+3], K[t+2], K[t+1], K[t+0]}\n"
    "    #    vl1re32.v v15, (a2)\n"
    "    #\n"
    "    #    # Increment word constant address by stride (16 bytes, 4*4B, 128b)\n"
    "    #    addi a2, a2, 16\n"
    "    #\n"
    "    #    # Add constants to message schedule words:\n"
    "    #    #  Input\n"
    "    #    #    v15 = {K[t+3], K[t+2], K[t+1], K[t+0]}\n"
    "    #    #    v10 = {W[t+3], W[t+2], W[t+1], W[t+0]}; // Vt0 = W[3:0];\n"
    "    #    #  Output\n"
    "    #    #    v14 = {W[t+3]+K[t+3], W[t+2]+K[t+2], W[t+1]+K[t+1], W[t+0]+K[t+0]}\n"
    "    #    vadd.vv v14, v15, v10\n"
    "    #\n"
    "    #    #  2 rounds of working variables updates.\n"
    "    #    #     v17[t+4] <- v17[t], v16[t], v14[t]\n"
    "    #    #  Input:\n"
    "    #    #    v17 = {c[t],d[t],g[t],h[t]}   \" = v17[t] \"\n"
    "    #    #    v16 = {a[t],b[t],e[t],f[t]}\n"
    "    #    #    v14 = {W[t+3]+K[t+3], W[t+2]+K[t+2], W[t+1]+K[t+1], W[t+0]+K[t+0]}\n"
    "    #    #  Output:\n"
    "    #    #    v17 = {f[t+2],e[t+2],b[t+2],a[t+2]}  \" = v16[t+2] \"\n"
    "    #    #        = {h[t+4],g[t+4],d[t+4],c[t+4]}  \" = v17[t+4] \"\n"
    "    #    vsha2cl.vv v17, v16, v14\n"
    "    #\n"
    "    #    #  2 rounds of working variables updates.\n"
    "    #    #     v16[t+4] <- v16[t], v16[t+2], v14[t]\n"
    "    #    #  Input\n"
    "    #    #   v16 = {a[t],b[t],e[t],f[t]}       \" = v16[t] \"\n"
    "    #    #       = {h[t+2],g[t+2],d[t+2],c[t+2]}   \" = v17[t+2] \"\n"
    "    #    #   v17 = {f[t+2],e[t+2],b[t+2],a[t+2]}   \" = v16[t+2] \"\n"
    "    #    #   v14 = {W[t+3]+K[t+3], W[t+2]+K[t+2], W[t+1]+K[t+1], W[t+0]+K[t+0]}\n"
    "    #    #  Output:\n"
    "    #    #   v16 = {f[t+4],e[t+4],b[t+4],a[t+4]}   \" = v16[t+4] \"\n"
    "    #    vsha2ch.vv v16, v17, v14\n"
    "    #\n"
    "    #    # Combine 2QW into 1QW\n"
    "    #    #\n"
    "    #    # To generate the next 4 words, \"new_v10\"/\"v14\" from v10-v13, vsha2ms needs\n"
    "    #    #     v10[0..3], v11[0], v12[1..3], v13[0, 2..3]\n"
    "    #    # and it can only take 3 vectors as inputs. Hence we need to combine\n"
    "    #    # v11[0] and v12[1..3] in a single vector.\n"
    "    #    #\n"
    "    #    # vmerge Vt4, Vt1, Vt2, V0\n"
    "    #    # Input\n"
    "    #    #  V0 = mask // first word from v12, 1..3 words from v11\n"
    "    #    #  V12 = {Wt-8, Wt-7, Wt-6, Wt-5}\n"
    "    #    #  V11 = {Wt-12, Wt-11, Wt-10, Wt-9}\n"
    "    #    # Output\n"
    "    #    #  Vt4 = {Wt-12, Wt-7, Wt-6, Wt-5}\n"
    "    #    vmerge.vvm v14, v12, v11, v0\n"
    "    #\n"
    "    #    # Generate next Four Message Schedule Words (hence allowing for 4 more rounds)\n"
    "    #    # Input\n"
    "    #    #  V10 = {W[t+ 3], W[t+ 2], W[t+ 1], W[t+ 0]}     W[ 3: 0]\n"
    "    #    #  V13 = {W[t+15], W[t+14], W[t+13], W[t+12]}     W[15:12]\n"
    "    #    #  V14 = {W[t+11], W[t+10], W[t+ 9], W[t+ 4]}     W[11: 9,4]\n"
    "    #    # Output (next four message schedule words)\n"
    "    #    #  v10 = {W[t+19],  W[t+18],  W[t+17],  W[t+16]}  W[19:16]\n"
    "    #    vsha2ms.vv v10, v14, v13\n"
    "    #\n"
    "    # BEFORE\n"
    "    #  v10 - v13 hold the message schedule words (initially the block words)\n"
    "    #    v10 = W[ 3: 0]   \"oldest\"\n"
    "    #    v11 = W[ 7: 4]\n"
    "    #    v12 = W[11: 8]\n"
    "    #    v13 = W[15:12]   \"newest\"\n"
    "    #\n"
    "    #  vt6 - vt7 hold the working state variables\n"
    "    #    v16 = {a[t],b[t],e[t],f[t]}   // initially {H5,H4,H1,H0}\n"
    "    #    v17 = {c[t],d[t],g[t],h[t]}   // initially {H7,H6,H3,H2}\n"
    "    #\n"
    "    # AFTER\n"
    "    #  v10 - v13 hold the message schedule words (initially the block words)\n"
    "    #    v11 = W[ 7: 4]   \"oldest\"\n"
    "    #    v12 = W[11: 8]\n"
    "    #    v13 = W[15:12]\n"
    "    #    v10 = W[19:16]   \"newest\"\n"
    "    #\n"
    "    #  v16 and v17 hold the working state variables\n"
    "    #    v16 = {a[t+4],b[t+4],e[t+4],f[t+4]}\n"
    "    #    v17 = {c[t+4],d[t+4],g[t+4],h[t+4]}\n"
    "    #\n"
    "    #  The group of vectors v10,v11,v12,v13 is \"rotated\" by one in each quad-round,\n"
    "    #  hence the uses of those vectors rotate in each round, and we get back to the\n"
    "    #  initial configuration every 4 quad-rounds. We could avoid those changes at\n"
    "    #  the cost of moving those vectors at the end of each quad-rounds.\n"
    "\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 0 (+0, Wt from oldest to newest in v10->v11->v12->v13)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v10\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v12, v11, v0\n"
    "    vsha2ms.vv v10, v14, v13  # Generate W[19:16]\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 1 (+1, v11->v12->v13->v10)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v11\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v13, v12, v0\n"
    "    vsha2ms.vv v11, v14, v10  # Generate W[23:20]\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 2 (+2, v12->v13->v10->v11)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v12\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v10, v13, v0\n"
    "    vsha2ms.vv v12, v14, v11  # Generate W[27:24]\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 3 (+3, v13->v10->v11->v12)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v13\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v11, v10, v0\n"
    "    vsha2ms.vv v13, v14, v12  # Generate W[31:28]\n"
    "\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 4 (+0, v10->v11->v12->v13)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v10\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v12, v11, v0\n"
    "    vsha2ms.vv v10, v14, v13  # Generate W[35:32]\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 5 (+1, v11->v12->v13->v10)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v11\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v13, v12, v0\n"
    "    vsha2ms.vv v11, v14, v10  # Generate W[39:36]\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 6 (+2, v12->v13->v10->v11)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v12\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v10, v13, v0\n"
    "    vsha2ms.vv v12, v14, v11  # Generate W[43:40]\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 7 (+3, v13->v10->v11->v12)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v13\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v11, v10, v0\n"
    "    vsha2ms.vv v13, v14, v12  # Generate W[47:44]\n"
    "\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 8 (+0, v10->v11->v12->v13)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v10\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v12, v11, v0\n"
    "    vsha2ms.vv v10, v14, v13  # Generate W[51:48]\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 9 (+1, v11->v12->v13->v10)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v11\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v13, v12, v0\n"
    "    vsha2ms.vv v11, v14, v10  # Generate W[55:52]\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 10 (+2, v12->v13->v10->v11)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v12\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v10, v13, v0\n"
    "    vsha2ms.vv v12, v14, v11  # Generate W[59:56]\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 11 (+3, v13->v10->v11->v12)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v13\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    vmerge.vvm v14, v11, v10, v0\n"
    "    vsha2ms.vv v13, v14, v12  # Generate W[63:60]\n"
    "\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 12 (+0, v10->v11->v12->v13)\n"
    "    # Note that we stop generating new message schedule words (Wt, v10-13)\n"
    "    # as we already generated all the words we end up consuming (i.e., W[63:60]).\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v10\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 13 (+1, v11->v12->v13->v10)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v11\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 14 (+2, v12->v13->v10->v11)\n"
    "    vl1re32.v v15, (a2)\n"
    "    addi a2, a2, 16\n"
    "    vadd.vv v14, v15, v12\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Quad-round 15 (+3, v13->v10->v11->v12)\n"
    "    vl1re32.v v15, (a2)\n"
    "    # No a2 increment needed.\n"
    "    vadd.vv v14, v15, v13\n"
    "    vsha2cl.vv v17, v16, v14\n"
    "    vslidedown.vi v14, v14, 2\n"
    "    vsha2cl.vv v16, v17, v14\n"
    "\n"
    "    #--------------------------------------------------------------------------------\n"
    "    # Compute the updated hash value H'\n"
    "    #   H' = H + {h',g',...,b',a'}\n"
    "    #      = {h,g,...,b,a} + {h',g',...,b',a'}\n"
    "    #      = {h+h',g+g',...,b+b',a+a'}\n"
    "    #\n"
    "    # v26 = {a,b,e,f}  (original values)\n"
    "    # v27 = {c,d,g,h}  (original values)\n"
    "    #\n"
    "    # v16 = {a',b',e',f'}\n"
    "    # v17 = {c',d',g',h'}\n"
    "\n"
    "    # H' = H+{a',b',c',...,h'}\n"
    "    vadd.vv v16, v26, v16\n"
    "    vadd.vv v17, v27, v17\n"
    "    # Save the hash\n"
    "    vse32.v v17, (a0)   # {c',d',g',h'}\n"
    "    addi a0, a0, -16\n"
    "    vse32.v v16, (a0)   # {a',b',e',f'}\n"
    "\n"
    "    ret\n"
    "\n"
    "# sha256_block\n"
    "\n"
    "######################################################################\n"
    "# SHA-512 Routines\n"
    "######################################################################\n"
    "\n"
    "# sha512_block\n"
    "#\n"
    "# hash: current H value in \"native\" representation, with every uint64_t\n"
    "#       word in little-endian order.\n"
    "#          hash[0] = f\n"
    "#          hash[1] = e\n"
    "#          hash[2] = b\n"
    "#          hash[3] = a\n"
    "#          hash[4] = h\n"
    "#          hash[5] = g\n"
    "#          hash[6] = d\n"
    "#          hash[7] = c\n"
    "# block: pointer to the bytes to be hashed.\n"
    "# round_constants: SHA512 round constants table.\n"
    "#\n"
    "# C/C++ Signature\n"
    "#  extern \"C\" void\n"
    "#  sha512_block(\n"
    "#      uint64_t hash[8],                   // a0\n"
    "#      const void* block,                  // a1\n"
    "#      const uint32_t round_constants[80]  // a2\n"
    "#  );\n"
    "#\n"
    ".popsection\n"
);

#endif // ZVKNH_SHA256_H
