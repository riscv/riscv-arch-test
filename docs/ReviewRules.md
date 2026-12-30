# Review rules for ACT changes

These rules are distilled from maintainer reviews of ACT PRs. Each is a default, not a law: report a departure when it
makes the change harder to read, maintain or trust, and say which rule it breaks. Every section can apply; [ACTBot.md](ACTBot.md)
lists the ones each kind of change needs at least.

## 1. Scope and hygiene

- One topic per PR. Flag unrelated changes and commits that belong to another PR.
- A test PR doesn't change shared framework code (`covergroupgen`, `testgen` data classes, `framework/`) unless the
  tests need it.
- Scan the diff for accidents:
  - characters garbled by an encoding round-trip (e.g. `─` → `â”€`);
  - a global rename that hit unrelated text;
  - whitespace, reflow or style churn in lines the PR doesn't otherwise change.
- Generator, testplan or template changes come with the regenerated files under `tests/` and `coverpoints/`. Hand
  edits to generated files are wrong even when CI would catch them.
- A refactor that shouldn't change behavior leaves the generated tests byte-identical. Ask about any difference.
- A merged or renamed suite, group or coverpoint is renamed everywhere: `ci.yaml` exclusions and their comments, norm
  yaml, testplans, `docs/ctp/src/profiles.adoc` and the CTP.
- No personal ignores in `.gitignore`. No incidental CI workflow changes.
- AGENTS.md holds project-wide guidance. Task-specific context goes in a doc that AGENTS.md links to.
- The PR description matches the diff and is short (AGENTS.md).

## 2. Comments and docstrings

- Comments describe the code as it is now. No history ("moved from", "previously", "now passes") and no account of
  alternatives that didn't work.
- Keep only what a later reader needs. Leave out simulator internals, language-syntax lessons, and details of other
  functions that will drift out of sync. Do keep the reason for anything that looks like an omission, such as a mask
  that drops bits or a variant that a sibling coverpoint has and this one lacks.
- Give the architectural reason for a choice, not a simulator's behavior. Simulator and core names belong in `ci.yaml`
  exclusions and config notes, not in tests, generators, coverpoints, testplans or norm yaml. The exceptions are a TODO's
  condition and the note on a Sail-gap guard (section 4). Leave out status that goes stale, such as whether CI runs a
  suite yet or a measured run time.
- One line is usually enough. Cut a comment that restates the next line, the macro it calls or the coverpoint name.
  Background that a reader does need (a measurement method, its assumptions) goes in the CTP, and the docstring points
  there.
- Use plain, literal words and short sentences. Say which mode takes the interrupt or which instruction writes the CSR,
  not "the flavor", "the twin", "poison" or "leaves it alone". When a comment covers several cases, list them
  one per line with the condition first.
- Name privilege modes in full: "S-mode", "HS-mode", "VU-mode", not "S" or "HS".
- Counts in comments, docstrings and testplans (bins, cases, files) must match the code. Leave a count out if it will
  drift.
- Delete comments that contradict the code, and cross-file "X is defined in Y" notes.
- A docstring says what a function does, not how, and names every argument correctly. It claims only what the test
  checks.
- Cite a normative rule by its name (`H_trans_cache`), not by an adoc file name.
- Explain magic numbers. A comment goes on the line it describes or the line before, not after.
- No commented-out code, except a disabled test or table entry under a TODO.
- A TODO needs an issue link or a stated condition for removing it. A change that meets the condition (a Sail upgrade,
  a new UDB parameter) removes the TODO, its workaround and its guard.
- A `ci.yaml` exclusion gets a short reason and an issue link against the simulator or DUT. Flag entries whose issue
  is closed.
- New files carry their author's copyright (or RVI's), not one copied from another file.
- Ask what vague words mean ("yet", "not supported", "sibling").

## 3. Code simplicity

- Inline indirection that does no work: one-line wrappers, constants used once, name-mapping dicts, aliases like
  `DRIVER = "Smode"`, functions that only forward their arguments, and gate aliases like
  `MISA_GATE = "UDB_MISA_CSR_IMPLEMENTED"`. Guards name the UDB parameter or `*_SUPPORTED` macro directly.
- Don't over-deduplicate. Many tiny helpers make the flow hard to follow; if a function can't be explained after
  reading it, ask for a rewrite. Real duplication across suites belongs in a `*Common.py`, and a helper useful to any
  suite in `testgen/asm/`. A `*Common.py` or small module with one user belongs in that user.
- Don't add an optional parameter or field to a shared function or dataclass for one caller when that caller can compose
  the result itself.
- Drop special cases that the general path already handles, and checks for input that can't occur. Keep the `raise` for
  an unhandled case.
- Prefer one uniform mechanism to a clever one per case: a fixed fill pattern rather than a computed one, a common list
  plus per-mode additions rather than a dict of lists keyed by mode.
- Replace near-identical loops or functions with one table of cases and one loop, using `itertools.product` for nested
  cases. Give a table with many columns, or mostly default values, a `NamedTuple` with defaults.
- Merge functions that differ only in data. Split a function when a flag changes most of its body or its description,
  and share the common steps through a helper instead.
- When every caller computes the same argument, compute it in the shared function. A parameter has one form, not
  "a macro name or an expression".
- Reuse what exists, for example:
  - `csr_walk_test` and `gen_csr_write_sigupd` (`testgen/asm/csr.py`), `load_constant` (`testgen/asm/helpers.py`);
  - the Sv and PMP helpers and the `TestData` register allocators;
  - `testgen/data/random.py` (seeded) and `testgen/data/edges.py`;
  - `gated` and `write64_csr` (`testgen/asm/helpers.py`), and `tsbi_call_or_direct` (`testgen/asm/tsbi.py`);
  - `encoding.h` constants, `LI()`/`LA()`, `DEFAULT_*_REG`, and the T-SBI calls;
  - existing coverpoints and coverpoint variants.
- Build one `lines.extend([...])` block rather than a chain of `append`/`extend` calls, with each assembly line in its
  own list element and a trailing comma.
- Types: `Literal` or `Enum` rather than validated strings; real defaults in the signature rather than `None` plus a
  later check; no annotations on constants whose type is obvious; no `from __future__ import annotations`; tuples
  rather than strings joined with a delimiter.
- Don't share mutable data between callers. Copy a list or set taken from the registry before changing it.
- Names are consistent and self-explanatory (`test_data`, not `td`). A function or chunk name matches its contents, a
  field that holds several values is plural, and a function used from another module has no leading underscore.
- Don't branch on coverpoint-name strings. Don't parse assembly or C macros with regexes; the preprocessor resolves
  macros as the test build sees them.
- Fail loudly: raise on a missing case rather than `continue` or returning an empty list.
- Allocate registers where they are used and release them there. Don't hard-code registers, even to match a shared
  helper; pass allocated registers into the helper instead.
- A helper returns its test chunks rather than mutating a list it was handed.
- A self-contained testcase is worth some repetition. Don't hoist setup out of a loop if that couples testcases.
- Don't use lazy imports to break import cycles; restructure the modules.

## 4. Test design

- A suite's boot define matches its kind and name:
  - M-mode suites boot with `BOOT_TO_MMODE` and test what needs M-mode (`m*deleg`, PMP, M-level interrupts). Their
    names start or end with `Sm` or contain `PMP`. Only they use `RVTEST_TSBI_GOTO_MMODE`.
  - Privileged suites boot with `BOOT_TO_SMODE` or `BOOT_TO_UMODE` and reach higher privilege only through T-SBI.
    Their names start with `Ss`, `Sv` or `Su`, or end with `S` or `U`.
  - Unprivileged suites have no boot define, make no T-SBI calls, and touch no CSRs other than the F and V user CSRs.
    They trap only where the instruction under test traps by design.
- An extension with its own privileged suite has one suite, with a group for each mode the tests start in: `_Sm` and
  `_SmH` boot to M-mode, `_S` and `_H` to S-mode, and `_U` to U-mode. Its hypervisor tests are a group of that suite
  (`Zicfilp_H`), not part of `H` or `Sm`. Tests of a base feature that only need another extension stay in the base
  suite (`Sm_F`).
- The testplan covers every feature the spec defines for the extension, with sensible crosses of what affects it. It
  doesn't test reserved encodings, CSRs, fields or values, or UNSPECIFIED behavior. Custom instruction and CSR space
  is out of scope, and suites about other features need not exercise XLEN or endianness.
- `required_extensions` is minimal. Omit extensions another listed one implies (Sstc implies S; S implies U and
  Zicsr). Don't list I when the test also makes sense on E. Omit `march_extensions` unless it differs.
- Use `forbidden_extensions` or a separate suite rather than an `#ifdef` around a whole file. Never generate a file
  that is entirely ifdef'd out.
- Guard on the exact feature, and not on something the suite already requires: Zve64x rather than Zvl64b,
  `UDB_MXLEN_64` for `sd`, `RVMODEL_*_ADDRESS` where one is used, `H_SUPPORTED` for VS-level interrupts. Extension
  macros have no `UDB_` prefix, and a derived macro must not be named `UDB_*`.
- Don't add an XLEN guard around something that already implies it: `SV39_SUPPORTED` and `SVNAPOT_SUPPORTED` imply RV64,
  and `SV32_SUPPORTED` implies RV32.
- Prefer modeling over gating. If Sail or UDB can't describe a legal configuration, the fix is a Sail option or UDB
  parameter, not an ACT gate that hides the behavior. Gate `prefetch.*` tests and
  coverpoints on Zicbop. Gate any other HINT only if the spec says it can behave differently.
- S- and U-mode test content doesn't guard on `STANDARD_SM_SUPPORTED`; T-SBI exists to hide a nonstandard M-mode.
- Privileged tests boot into their intended mode and use T-SBI for higher-privilege work. Mode changes use
  `RVTEST_TSBI_GOTO_*`, never the legacy `RVTEST_GOTO_*`. S- and U-mode suites take their traps in S-mode, not M-mode.
  Coverpoints that need M-mode go in an `*Sm` suite. If T-SBI falls short, fix it rather than working around it.
- Never weaken a test because a simulator disagrees. Keep the test and its coverage, exclude the failing config, and
  file an issue against the simulator.
- A test whose result depends on an extension Sail does not support yet runs only when the DUT does not have that
  extension (`#ifndef` on the extension's macro). There it matches Sail and hits its coverpoints. A DUT with the
  extension skips it: no errors, but the coverpoints stay unhit, which shows the DUT is not fully tested. The test
  carries a note saying what Sail must support before the guard can be removed. Don't write the state and skip the
  readback instead; that hides the gap.
- Test read-only-zero and reserved-but-defined bits rather than masking them out of walks.
- Every testcase checks its result with a signature update or the trap signature. Examples: the counter after a wrap;
  `rd` unchanged by a fence with `rd != x0`; the whole `cbo.zero` block and a little past it; memory and `rd`
  unchanged after a faulting access; both interrupts pending before a priority check. Writing a value and not
  reading it back is not a test.
- A test that something does not happen makes everything else ready for it to happen, so a wrong DUT gives a different
  result. For example, HS-mode doesn't take an interrupt that `hideleg` delegates to VS-mode, even with
  `sstatus.SIE = 1`, and an SRET uses one SPELP bit while the other holds the opposite value.
- Cover both outcomes of each condition: the access that faults and the similar one that doesn't, the interrupt that is
  taken and the one that stays pending.
- Loop over a field only in the modes where it has an effect, unless the test shows that the field is ignored.
- Watch for expected values tuned until a test passes rather than derived from the spec: values copied from one
  simulator's output, or a check loosened to match one DUT.
- A test never hangs: a bounded wait followed by a check, with margins for slow DUTs.
- A test passes on any legal DUT, not only the ones in CI. It doesn't write illegal values to WLRL fields or touch
  WPRI fields, and it waits for state that changes eventually (e.g. `mip` after a timer write) before relying on it.
  The wait belongs in the shared `RVTEST_*` macro that changes the state, so every caller gets it.
- WARL fields: a test writes only values that are legal for the config, so its result never depends on how the DUT
  legalizes an illegal one. This includes state set up on the way to something else. The exception is a 1-bit field,
  whose readback is known once the config says whether the bit is writable or read-only.
  - A CSR walk that reaches a reserved value of a multi-bit field lists the field in `warl_fields` of `csr_walk_test`,
    so only the legality of the readback is checked.
  - Any other test that must write a reserved or unsupported value also checks only that the readback is legal, unless
    the spec or a UDB parameter fixes the result. For example, a `satp` write with an unsupported MODE has no effect.
    Otherwise Sail can't predict the readback: a parameter that marks a value unsupported doesn't say what replaces it,
    and keeping the old value is as legal as any other choice. Don't compare the readback with Sail's or with a value
    derived from one legalization, and keep whatever depends on it (such as whether a later instruction traps) out of
    the signature.
  - A coverpoint for "field = X" is hit by writing X where X is legal, never by a pattern that only one legalization
    produces.
  - If no UDB parameter says which values are legal, that is a missing parameter; don't guess the legalization.
- Boot code writes only legal values, because every test inherits the state it leaves. Where the legal set depends on
  the config, the value comes from the UDB parameter, as xTVEC.MODE does from `UDB_*TVEC_MODES_*`. Setting a defined
  bit that is either writable or read-only (`*counteren`, `*stateen`, `*deleg`) is fine; reserved and custom bits stay 0.
- Don't add logic for an SXLEN, UXLEN or VSXLEN that differs from MXLEN; the tests don't support it.
- Each test file sets up any state it depends on beyond what `RVTEST_BOOT_TO_*` initializes. Enable the M-level
  `*stateen`/`*envcfg` bits before initializing H CSRs.
- Each testcase starts from the state its name claims. Watch for page tables, delegation or status bits left by an
  earlier case, which make a case silently repeat another one.
- Tests below M-mode don't change delegation that the test environment owns, such as `mideleg`. Leave a rule that needs
  it to the M-mode suite.
- Allow legal implementation variation: xtval may be 0, `mtval` may be read-only zero, xtinst may be 0 or the defined
  value, `misa` may be read-only zero, the image may be linked anywhere, unordered stores to one address have no
  defined winner. Use the UDB/Sail parameters that describe these choices, and where the spec allows a discrete set of
  outcomes, check that one of them happened. A check that tolerates a legal zero accepts it only from the DUT, not from
  the reference model.
- A testcase label sits right before the instruction under test. Testcases are numbered in execution order, with the
  same names on RV32 and RV64.
- Shared RV32/RV64 code is written once (`LREG`/`SREG`); only the XLEN-specific part goes under `#if`.
- No unexplained `nop`s. No mode switch when a chunk already starts in the right mode.
- Touch only the CSR bits a test needs (`csrs`/`csrc` of that field, `csrci` when the value fits). Don't redo setup
  the boot code already does.
- The generator implements every testplan item the change touches, and its output can reach every bin of the
  coverpoints it targets.
- A change updates its companions: coverpoints, `coverpoints/norm/*.yaml`, the CTP adoc in `docs/ctp/src/`, and for a
  new `RVMODEL_*` macro its documentation, added in the PR that first uses it.
- New suites use Python generators, not handwritten tests.
- DUTs define `RVMODEL_*` macros, never `RVTEST_*`.
- Trap-handler code is the same size under every option.
- No simulator-specific logic in `run_tests.py`.
- Watch test count and runtime: `testcases_per_file` and trap-signature size. Split a test that will run more than
  about 100,000 dynamic instructions into more files; don't cut its cases or thin its cross to make it shorter. Give
  each group of cases a split name (`_reg`, `_vs`); length-based splitting still applies within a group.
- Use the resources that the smallest legal config has, such as few PMP entries, and gate what needs more case by case.
- In `tests/env`: every failure path runs the trap epilogs before halting (`rvtest_fail_epilogs`, or the `_mmode` entry
  from the M-mode trap handler), and far jumps use `LA` and `jr` to a target that starts with a
  4-byte-aligned `lpad 0`. Update `docs/memory_map.md` when its labels change.
- A combination of DUT macros that can't work is an `#error` in `tests/env/check_defines.h` that says what to define.
- An access-fault test uses the `RVMODEL_ACCESS_FAULT_ADDRESS_<TYPE>` macro for its type of access. For a page
  table in the faulting region that is `_LOAD`, though the fault's cause still follows the original access.
- If most users' simulators can't run a new suite, add it to the default exclude list.
- UDB parameters come in three kinds, each with its own check:
  - those that affect only the trap handler;
  - those that affect only expected results, which work only if the UDB yaml and `sail.json` agree;
  - those that decide whether a test runs, which must guard both the test and its coverpoints.

  Each parameter the suite's extension defines is used, or mapped in `coverpoints/param/<Suite>.yaml`.

- Every name in an `#ifdef`, `` `ifdef`` or `defined()` is defined by some config, header or UDB parameter. An
  undefined name is usually a typo that silently drops code.

## 5. Coverpoints

- Read CSRs with `get_csr_val(ins.hart, ins.issue, <when>, CSR_X)` or
  `get_csr_field(ins.hart, ins.issue, <when>, CSR_X, "field")`, not `ins.current.csr[...]` or raw bit slices. Use
  decoded fields (`ins.current.vs1`), not `insn[19:15]`.
- Reuse the standard coverpoints (`priv_mode_s_u`, `priv_mode_m_s_u`). A new set of modes goes in
  `RISCV_coverage_standard_coverpoints.svh`, not in one covergroup.
- One coverpoint per signal, crossed, rather than a coverpoint of a concatenation, unless only some combinations are
  legal. Name encodings and causes (`EBREAK`, `LOAD_PAGE_FAULT`) rather than writing hex. Put conditions in the
  covergroup, not in extra arguments computed in the sample function (the PMP covergroups are an exception).
- A coverpoint samples every condition its testplan entry claims: the address accessed, the enabling CSR field, and
  whether the instruction trapped (`iff (ins.trap == 0)` when no fault is expected).
- Gate a covergroup and its `.sample()` call with the same macro, and coverpoints with the same macro as their
  test. The exception is a guard for a Sail gap, which goes on the test only (section 4).
- Name each coverpoint for what it matches. No duplicates, and consistent names across related suites.
- Write coverpoints inline in the covergroup. Don't hide coverpoint blocks, bin lists or gates in `` `define``
  macros.
- When one bin depends on the config, put the `` `ifdef`` around that bin, not around two copies of the coverpoint.
- Size constants and casts to the expression they meet, so RV32 and Verilator see the same widths. Cast a UDB mask
  macro to the width it is ANDed with (``16'(`UDB_MIDELEG_DELEGATABLE_MASK)``), compare a CSR field with a cause
  constant through `int'()`, and use a shift instead of a bit select when the index can exceed the CSR's width.
- A condition that matters in only one mode goes into the mode coverpoint (separate bins for that mode), not into a
  cross term that makes bins unreachable in the other modes.
- Gate coverpoints for a feature that exists only with an extension on that extension's macro. Don't gate them on
  whether Sail supports the extension: the coverpoint stays live so a test skipped for a Sail gap shows as a miss.
- A coverpoint that wants every value of its expression (both values of a 1-bit signal, all four of a 2-bit field)
  uses automatic bins, `coverpoint <expr> {}`, rather than listing each value as a bin.
- Never comment out a bin. `ignore_bins` is only for architecturally unreachable bins and needs a stated reason;
  never use it for a legal bin a tool can't reach yet. Prefer a single-bin coverpoint to `ignore_bins` in a cross.
- Don't add bins another test already covers trivially.
- Coverpoints cover stimulus, not expected results; tests check results. Where DUT timing varies, cover the attempt.
- Don't repeat an `iff` in a cross and in its component coverpoint.
- Flag crosses with many bins for little benefit, and suggest simpler coverpoints that still exercise the testplan.
- Tests name only covergroups that a coverpoint file defines.
- Guard vector-only exclusions with `ZVE32X_SUPPORTED`, so non-vector Ssstrict configs still test them.
- Keep `disassemble.svh` grouped by extension.

## 6. Spec claims, normative mapping and configs

- Verify every claim the change makes about the spec against the ISA manual, and quote it where a finding depends on
  it. Before accepting "simulator bug", check whether the behavior is legal. Before accepting "passes now", check
  which simulator versions CI pins.
- Normative mapping (`coverpoints/norm/*.yaml`): the coverpoints listed for a rule reasonably exercise it; about four
  at most, marked representative if more apply. Rules about loads, stores and fetches each list the coverpoints for that
  access, not one shared list. Every listed coverpoint exists. A missing rule that an existing
  coverpoint plainly covers should be added. A rule without a coverpoint, or with a gap in its coverage, gets a short
  explanation starting with one of the prefixes in `docs/ctp/src/strategy.adoc` (`No independent assertion:`,
  `Configuration requirement:`, `Needs test:`, `Needs infrastructure:`, `Out of scope:`), not "TODO".
- Names match across the testplan, coverpoints, generator, tests, normative mapping and CTP, and the CTP links to the
  suite's coverpoints and rules.
- Normative tags in the ISA manual make sense on their own (include "On RV32 systems" and the like), don't tag NOTEs,
  and follow naming conventions (hyphenated instruction names like `orc-b`, extension capitalization kept). A
  "should" meant as a requirement becomes "must". Add a summary only when the tagged text isn't clear on its own.
- Configs: the UDB yaml, `sail.json`, linker script, `run_cmd.txt` and the DUT must agree. A config claims an
  extension only if the DUT supports it. When fields are copied from another DUT, ask whether each was checked. When
  configs disagree, change the wrong one (usually not Sail's unless Sail's is wrong). Flag mistakes in `RVMODEL_*`
  macros rather than letting them produce wrong values.
