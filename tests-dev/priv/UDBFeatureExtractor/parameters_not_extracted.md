# UDB parameters the feature extractor does not extract

The extractor prints a parameter only when the extension that defines it was detected and the
measurement was conclusive. `make_config.py` fills in the others and marks each `# assumed:`.

This file lists the parameters no probe measures on any hart, with the reason, and the parameters
that are measured only under some condition.

## Not measurable from a single hart in M-mode

- `MISALIGNED_MAX_ATOMICITY_GRANULE_SIZE`: atomicity of a misaligned access is only visible to
  another observer (a second hart or a device).
- `PMA_GRANULARITY`: the PMA map is a platform property with no CSR; finding region boundaries
  would mean probing arbitrary addresses, including device registers.
- `PRECISE_SYNCHRONOUS_EXCEPTIONS`: imprecision is defined as unpredictable state, which no probe
  can distinguish from a precise trap. `make_config.py` sets it false.
- `IMPRECISE_VECTOR_TRAP_SETTABLE`: the "privileged configuration bit" it refers to is not a
  standard CSR field, so there is nothing to write. `make_config.py` sets it false.
- `VFREDUSUM_FINAL_NODE_ELEMENT_BEHAVIOR` and `VFREDUSUM_INACTIVE_NODE_ELEMENT_BEHAVIOR`: the
  additive identity is -0.0 (+0.0 under RDN), chosen so that adding it never changes a non-NaN
  result (RVV 1.0 section 14.3), so copying and adding the identity give the same value; only a
  NaN payload could differ, which `VFREDUSUM_NAN` already measures.
- `QRID_WIDTH`: its extension, Smqosid, is not ratified, so the extractor does not look for it.
- `DCSR_MPRVEN_TYPE`, `DCSR_STEPIE_TYPE`, `DCSR_STOPCOUNT_TYPE`, `DCSR_STOPTIME_TYPE`: `dcsr` is
  accessible only in debug mode.
- `SDTRIG_BREAKPOINT_REENTRANCY` and `SDTRIG_ICOUNT_SELF_WRITE_SETS_PENDING`: both need a trigger to
  fire, in M-mode or on the instruction that writes it; a hart that gets either wrong would take
  a breakpoint the extractor cannot attribute, and could loop on it.

## Sail keys not measured

- `base.hpmcounter_increments_in_self_hpmevent_write` and `platform.event_selectors`: they need to
  know which event number counts what, and HPM event numbers are implementation-defined.
- `extensions.Zawrs.sto.is_nop`: `wrs.sto` may stall for a short time, so unlike `wrs.nto` a
  stall cannot be told from a slow retire.
- `platform.clock_frequency`, `instructions_per_tick`, `max_time_to_wait`, `wfi_is_nop`: timing of
  the model, not of the hart.
- The memory map (`memory.regions`, `clint`, the interrupt generator): it comes from the
  configuration's `link.ld` and `rvmodel_macros.h`, not from probing.

## Measured only under a condition

- `REPORT_VA_IN_{MTVAL,STVAL,VSTVAL}_ON_{LOAD,STORE_AMO}_MISALIGNED` and the `TINST_VALUE_ON_*_ADDRESS_MISALIGNED`
  values need a misaligned access that traps, so they are absent on a hart with `MISALIGNED_LDST`
  (and `MISALIGNED_AMO`) true. `REPORT_VA_IN_*_ON_INSTRUCTION_MISALIGNED` needs a hart without C.
- `MISALIGNED_LDST_EXCEPTION_PRIORITY` likewise needs a misaligned access that traps (a load, or an
  AMO when loads do not trap); `MISALIGNED_SPLIT_STRATEGY` needs one that does not.
- `LRSC_MISALIGNED_BEHAVIOR` applies only when misaligned AMOs trap.
- `extensions.H.implicit_vs_pte_access_sets_gstage_d` (Sail) needs H and Svadu: only hardware A/D
  updating lets the VS-stage walk set a clear G-stage D bit instead of faulting.
- `WFI_FINITE` and `ZAWRS_NTO_IS_NOP` need a machine timer that interrupts (the watchdog), which
  ends a wait that is still going after 2^16 mtime ticks (or the watchdog timeout, if shorter);
  without one the probe could wait forever. `wfi` in M-mode with nothing pending that has not
  resumed by then is reported as `WFI_FINITE` false, though it may only have a longer limit.
  `wrs.nto` with a reservation held is a no-op when it takes fewer than 50 cycles more than two
  back-to-back `mcycle` reads; it needs `mcycle`.
- `WFI_U_MODE` is probed only on a hart with S-mode; without S, `wfi` in U-mode may wait forever.
- `SDTRIG_MCONTROL6_MASKMAX6` needs NAPOT matching (`MATCH` 1) and a `tdata2` that clears a bit of
  an all-ones write; the field and chain probes use the first `mcontrol6` trigger, and the chain
  length needs trigger 0 to support `mcontrol6`.
- `SDTRIG_M_WRITABLE` and the other privilege-bit parameters are measured on an `mcontrol6`
  trigger only.
- `HW_MSTATUS_FS_DIRTY_UPDATE`/`HW_MSTATUS_VS_DIRTY_UPDATE` are left out when one instruction does
  not make the field Dirty: the UDB enum has no value for a hart that never updates it.
- `MSTATEEN0_P1P13_TYPE` is measured on RV32 only; UDB also has it on RV64 when SXLEN can be 32.
- `LRSC_FAIL_ON_NON_EXACT_LRSC` is measured with an `sc.w` inside an `lr.d` reservation, so RV64
  only; `LRSC_RESERVATION_STRATEGY` is measured only when a non-exact SC can succeed, and reports
  `custom` for a set size that is none of the enumerated ones (Sail's 8-byte granule, for example),
  or when an SC 4 KiB from the LR succeeds as well (no naturally-aligned region at all).
- `HPM_EVENTS` tries event numbers 0-255 on `mhpmevent3`; a hart that accepts more than 64 of them
  is taken to be passing the value through and the list is left undetermined.
- `TRAP_ON_UNIMPLEMENTED_INSTRUCTION` is reported (true) only when some extension probe's
  instruction raised an illegal-instruction exception; a hart implementing every probed extension
  gives nothing to observe.
- The fault-only-first, segment, misaligned-edge and VA-synonym parameters need Sv39 (RV64) or Sv32
  (RV32), whose tables fit the scratch area; a hart with only Sv48 or Sv57 leaves them undetermined.
- `REPORT_CAUSE_IN_VSTVAL_ON_SHADOW_STACK_SOFTWARE_CHECK` needs `ssp` accessible in VS-mode, which
  Sail refuses with a virtual-instruction exception even with both `SSE` bits set.

## Measured with a caveat

- `HW_MSTATUS_FS_DIRTY_UPDATE` and `HW_MSTATUS_VS_DIRTY_UPDATE` report `precise` whenever one
  instruction leaves the field Dirty; `imprecise` cannot be told apart.
- `MTVEC_ILLEGAL_WRITE_BEHAVIOR` reports `custom` whenever a reserved mode is not retained, which
  includes harts that legalize the mode field.
- `TINST_VALUE_ON_*` reports `always transformed standard instruction` when the value's opcode
  field is a load, store or AMO and `custom` for any other nonzero value.
- `REPORT_ENCODING_IN_VSTVAL_ON_VIRTUAL_INSTRUCTION` is checked in the tval of the mode that took
  the trap (HS or M), since a virtual-instruction exception is never taken in VS-mode.
- The `TINST_VALUE_ON_*CALL` values come from `mtinst`, since the ecalls reach M-mode.
- `REPORT_CAUSE_IN_*_ON_*_SOFTWARE_CHECK` is true when the tval is exactly 2 (landing pad) or 3
  (shadow stack).
- `VECTOR_LS_INDEX_MAX_EEW` is written as `XLEN` when the widest accepted index EEW equals XLEN,
  as the configuration yamls do, so a yaml that writes `"64"` on RV64 shows as a mismatch.
- `SUPPORT_FRACTIONAL_LMUL_BEYOND_REQUIRED` is the complement of `VILL_SET_ON_RESERVED_VTYPE`, and
  `RESERVED_VSET_X0X0_VILL_SET` needs `vill` to be settable through a reserved vtype first.
- `VFREDUSUM_NODE_ROUNDING_BEHAVIOR` comes from `vfredusum.vs` with `vl` 2 on three operands for
  which all three possible reduction trees give one result when the inner sum is rounded to SEW
  precision and another when it keeps 3 or more extra bits (one set per SEW: 16 with Zvfh, 32, 64
  with Zve64d). An inner node only 1 or 2 bits wider gives either, so `SEW_precision` can be
  reported for it; a wider exponent range alone cannot be seen; and only the node of a two-element
  reduction is tested.
- `ARCH_ID_VALUE` and `IMP_ID_VALUE` are printed only when `marchid`/`mimpid` read nonzero; a zero
  gives `MARCHID_IMPLEMENTED`/`MIMPID_IMPLEMENTED` false.
- `TRAP_ON_ILLEGAL_WLRL` writes the exception code 0x3FF, which no hart implements, to `mcause`.
- `FORCE_UPGRADE_CBO_INVAL_TO_FLUSH` is whether `menvcfg.CBIE` refuses the value 11, as UDB
  defines it, not whether a cache line is discarded.
