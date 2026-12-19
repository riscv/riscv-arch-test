##################################
# trap_report.py
#
# Jordan Carlin jcarlin@hmc.edu April 2026
# SPDX-License-Identifier: Apache-2.0
#
# Decode trap signature region and generate a human-readable trap report
##################################

import struct
import subprocess
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

# Exception cause codes
EXCEPTION_CAUSES: dict[int, str] = {
    0: "Instruction address misaligned",
    1: "Instruction access fault",
    2: "Illegal instruction",
    3: "Breakpoint",
    4: "Load address misaligned",
    5: "Load access fault",
    6: "Store/AMO address misaligned",
    7: "Store/AMO access fault",
    8: "U-mode ecall",
    9: "S-mode ecall",
    10: "VS-mode ecall",
    11: "M-mode ecall",
    12: "Instruction page fault",
    13: "Load page fault",
    14: "Reserved Exception",
    15: "Store/AMO page fault",
    16: "Double trap",
    17: "Reserved Exception",
    18: "Software check",
    19: "Hardware error",
    20: "Instruction guest-page fault",
    21: "Load guest-page fault",
    22: "Virtual instruction",
    23: "Store/AMO guest-page fault",
}

# Interrupt cause codes without MSB
INTERRUPT_CAUSES: dict[int, str] = {
    0: "Reserved Interrupt",
    1: "Supervisor software interrupt",
    2: "Virtual supervisor software interrupt",
    3: "Machine software interrupt",
    4: "Reserved Interrupt",
    5: "Supervisor timer interrupt",
    6: "Virtual supervisor timer interrupt",
    7: "Machine timer interrupt",
    8: "Reserved Interrupt",
    9: "Supervisor external interrupt",
    10: "Virtual supervisor external interrupt",
    11: "Machine external interrupt",
    12: "Supervisor guest external interrupt",
    13: "Counter-overflow interrupt",
}

# Mode encoding from signature
MODE_NAMES: dict[int, str] = {
    0: "Unknown",
    1: "S/HS",
    2: "VS",
    3: "M",
}

# MPP field encoding
MPP_NAMES: dict[int, str] = {
    0: "U",
    1: "S",
    2: "reserved",
    3: "M",
}

# Canary values
TRAP_CANARY_32 = 0xD3A91F6C
TRAP_CANARY_64 = 0xD3A91F6C8B47E25D
END_CANARY_32 = 0x6F5CA309
END_CANARY_64 = 0x6F5CA309E7D4B281


@dataclass(frozen=True)
class TrapEntry:
    """A single decoded trap from the signature region."""

    index: int
    mode: str
    is_interrupt: bool
    cause: int
    cause_name: str
    xepc: int | None
    xip: int | None
    xtval: int | None
    mtval2: int | None
    xtinst: int | None
    xstatus_bits: int
    xie_bit: bool
    xip_bit: bool
    test_label: str | None


# Load, store and AMO faults: their xtval is the address the access touched
DATA_ACCESS_CAUSES = frozenset({4, 5, 6, 7, 13, 15, 21, 23})

# Data the test framework owns, as [begin label, end label) ranges. A test never faults on these
# on purpose: a fault there means a framework access the test did not intend, such as a signature
# update from a mode that cannot reach its temporary, and the check it belonged to never ran.
# The scratch area just below fp_sigupd_temp belongs to the tests, which fault on it deliberately.
FRAMEWORK_DATA_RANGES: tuple[tuple[str, str], ...] = (
    ("fp_sigupd_temp", "rvtest_data_begin"),
    ("begin_failure_scratch", "end_failure_scratch"),
    ("begin_signature", "fromhost"),
)


def _read_elf_symbols(elf_path: Path, names: set[str]) -> dict[str, int]:
    """Return the addresses of the named symbols from a little-endian ELF's .symtab."""
    data = elf_path.read_bytes()
    is64 = data[4] == 2
    if is64:
        shoff, shentsize, shnum = struct.unpack_from("<Q", data, 0x28)[0], *struct.unpack_from("<HH", data, 0x3A)
        sh_fmt, sym_fmt, sym_size = "<IIQQQQIIQQ", "<IBBHQQ", 24
    else:
        shoff, shentsize, shnum = struct.unpack_from("<I", data, 0x20)[0], *struct.unpack_from("<HH", data, 0x2E)
        sh_fmt, sym_fmt, sym_size = "<IIIIIIIIII", "<IIIBBH", 16
    sections = [struct.unpack_from(sh_fmt, data, shoff + i * shentsize) for i in range(shnum)]
    found: dict[str, int] = {}
    for sh in sections:
        if sh[1] != 2:  # SHT_SYMTAB
            continue
        str_off = sections[sh[6]][4]
        for off in range(sh[4], sh[4] + sh[5], sym_size):
            sym = struct.unpack_from(sym_fmt, data, off)
            name_off, value = sym[0], (sym[4] if is64 else sym[1])
            end = data.index(b"\0", str_off + name_off)
            name = data[str_off + name_off : end].decode()
            if name in names:
                found.setdefault(name, value)
    return found


def check_framework_data_traps(sig_path: Path, elf_path: Path, xlen: int) -> None:
    """Fail if the reference model took a load, store or AMO fault on framework data.

    The DUT takes the same fault, so the test passes while the check that made the access is lost.
    """
    trap_words = _parse_trap_words(sig_path, xlen)
    if not trap_words:
        return
    labels = {label for pair in FRAMEWORK_DATA_RANGES for label in pair}
    symbols = _read_elf_symbols(elf_path, labels)
    ranges = [
        (f"[{begin}, {end})", symbols[begin], symbols[end])
        for begin, end in FRAMEWORK_DATA_RANGES
        if {begin, end} <= symbols.keys()
    ]
    bad = [
        f"  trap #{entry.index}: {entry.cause_name} at xepc {_format_hex(entry.xepc or 0, xlen)}, "
        f"xtval {_format_hex(entry.xtval, xlen)} in {name}"
        for entry in _decode_all_traps(trap_words, xlen, [], {})
        if not entry.is_interrupt and entry.cause in DATA_ACCESS_CAUSES and entry.xtval is not None
        for name, lo, hi in ranges
        if lo <= entry.xtval < hi
    ]
    if bad:
        raise RuntimeError(
            f"{sig_path.name}: the reference model faulted on test framework data, "
            "so the checks that made these accesses never ran:\n" + "\n".join(bad)
        )


def _parse_symbol_table(nm_exe: Path, elf_path: Path) -> dict[int, str]:
    """Run nm on the ELF and return an address->label mapping for the text section."""
    result = subprocess.run(
        [str(nm_exe), "--numeric-sort", str(elf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return {}

    symbols: dict[int, str] = {}
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] in ("t", "T"):
            symbols[int(parts[0], 16)] = parts[2]
    return symbols


def _find_nearest_label(address: int, sorted_addrs: list[int], symbols: dict[int, str]) -> str | None:
    """Find the nearest preceding symbol for a given address."""
    if not sorted_addrs:
        return None
    idx = bisect_right(sorted_addrs, address) - 1
    if idx < 0:
        return None
    return symbols[sorted_addrs[idx]]


def _decode_cause(cause: int, xlen: int) -> tuple[bool, str]:
    """Decode xcause into (is_interrupt, cause_name)."""
    msb = 1 << (xlen - 1)
    is_interrupt = (cause & msb) != 0
    cause_code = cause & ~msb
    if is_interrupt:
        name = INTERRUPT_CAUSES.get(cause_code, f"Unknown interrupt ({cause_code:#x})")
    else:
        name = EXCEPTION_CAUSES.get(cause_code, f"Unknown exception ({cause_code:#x})")
    return is_interrupt, name


def _parse_trap_words(sig_path: Path, xlen: int) -> list[int] | None:
    """Parse the trap signature region from a .sig file. Returns None if no trap canary found."""
    trap_canary = TRAP_CANARY_32 if xlen == 32 else TRAP_CANARY_64
    end_canary = END_CANARY_32 if xlen == 32 else END_CANARY_64

    sig_text = sig_path.read_text()
    lines = [line.strip() for line in sig_text.splitlines() if line.strip()]
    values = [int(line, 16) for line in lines]

    # Find trap canary if present. Unpriv tests have no trap canary, so return None.
    try:
        trap_start = values.index(trap_canary)
    except ValueError:
        return None

    # Extract words after trap canary, up to end canary or end of file.
    # Note: a recorded word can equal the deadbeef fill pattern, so we cannot stop
    # at deadbeef. Instead, stop at the end canary.
    raw_region = values[trap_start + 1 :]

    # Find end canary
    try:
        end_idx = raw_region.index(end_canary)
        raw_region = raw_region[:end_idx]
    except ValueError:
        raise ValueError("End canary not found in trap signature region")

    # Do not strip trailing deadbeef here: the last entry can record that value.
    # The decode loop already rejects a standalone deadbeef as word0 via its
    # entry_size check.

    return raw_region


def _decode_all_traps(
    raw_words: list[int],
    xlen: int,
    sorted_addrs: list[int],
    symbols: dict[int, str],
) -> list[TrapEntry]:
    """Walk through raw trap signature words and decode each variable-length entry."""
    entries: list[TrapEntry] = []
    pos = 0
    index = 0

    while pos < len(raw_words):
        word0 = raw_words[pos]

        # Decode word 0 bitfields
        mode_raw = word0 & 0x3
        # Bits 5:2 hold the entry byte count. Convert to word count (REGWIDTH units).
        entry_bytes = word0 & 0x3C  # mask bits 5:2, keeping positional value = actual byte count
        regwidth = xlen // 8
        entry_size = entry_bytes // regwidth
        xie_bit = bool((word0 >> 11) & 1)
        xip_bit = bool((word0 >> 12) & 1)
        xstatus_bits = (word0 >> 13) & 0x3FFFF  # bits 30:13

        mode = MODE_NAMES.get(mode_raw, f"Unknown({mode_raw})")

        # Entry size should be 4 or 6 REGWIDTH words, and an exact multiple of
        # REGWIDTH: the deadbeef fill pattern otherwise truncates to a valid size.
        if entry_bytes % regwidth or entry_size not in (4, 6):
            break
        if pos + entry_size > len(raw_words):
            break

        # Word 1: xcause
        cause = raw_words[pos + 1]
        is_interrupt, cause_name = _decode_cause(cause, xlen)

        # Words 2+ depend on interrupt vs exception and entry size
        xepc: int | None = None
        xip_val: int | None = None
        xtval: int | None = None
        mtval2: int | None = None
        xtinst: int | None = None
        test_label: str | None = None

        if is_interrupt:
            xip_val = raw_words[pos + 2]
        else:
            # XEPC is recorded raw by the trap handler
            xepc = raw_words[pos + 2]
            test_label = _find_nearest_label(xepc, sorted_addrs, symbols)
        # Words 3-5 are the same for interrupts and exceptions
        xtval = raw_words[pos + 3]
        if entry_size == 6:
            mtval2 = raw_words[pos + 4]
            xtinst = raw_words[pos + 5]

        entries.append(
            TrapEntry(
                index=index,
                mode=mode,
                is_interrupt=is_interrupt,
                cause=cause,
                cause_name=cause_name,
                xepc=xepc,
                xip=xip_val,
                xtval=xtval,
                mtval2=mtval2,
                xtinst=xtinst,
                xstatus_bits=xstatus_bits,
                xie_bit=xie_bit,
                xip_bit=xip_bit,
                test_label=test_label,
            )
        )

        pos += entry_size
        index += 1

    return entries


def _format_hex(value: int, xlen: int) -> str:
    """Format a value as a hex string with appropriate width."""
    width = xlen // 4
    return f"0x{value:0{width}x}"


def _decode_xstatus(status_bits: int, mode: str) -> str:
    """Decode the encoded xstatus field stored in signature word0 bits 30:13.

    The trap handler packs mstatus[17:0] into bits [30:13] of word0, then applies
    a mask to clear xstatus bits 16:13 (XS,FS) 10:9 (VS) and unused bits 4,2,0.
    For M-mode traps, mstatus[39:38]/mstatush[7:6] (GVA, MPV) are OR'd into
    word0 bits [28:27] (xstatus 15:14). In the S/HS handler on a hypervisor build,
    hstatus[8:6] (SPVP, SPV, GVA) are OR'd into word0 bits [29:27] (xstatus 16:14).
    Bit 15 is therefore MPV on an M-mode entry and SPV on an S/HS one; ``mode`` is
    the entry's MODE_NAMES string. A VS-mode entry holds vsstatus, which has only the
    supervisor fields.
    """
    # Skip WPRI bit 0
    sie = (status_bits >> 1) & 1
    # Skip WPRI bit 2
    mie = (status_bits >> 3) & 1
    # Skip WPRI bit 4
    spie = (status_bits >> 5) & 1
    # Skip UBE bit 6 (not relevant to trap)
    mpie = (status_bits >> 7) & 1
    spp = (status_bits >> 8) & 1
    if mode == "VS":
        return f"SIE={sie}, SPIE={spie}, SPP={spp}"
    # Skip VS bits 9-10 (not relevant to trap)
    mpp = (status_bits >> 11) & 0x3
    # Skip FS bits 13-14 (not relevant to trap)
    # Skip XS bits 15-16 (not relevant to trap)
    mprv = (status_bits >> 17) & 1
    # Overlaid bits, xstatus[16:14]. Only meaningful on a hypervisor build: hstatus
    # [8:6] (SPVP, SPV, GVA) in the S/HS handler, mstatus GVA/MPV in M-mode.
    gva = (status_bits >> 14) & 1
    xpv = (status_bits >> 15) & 1
    spvp = (status_bits >> 16) & 1
    xpv_name = "MPV" if mode == "M" else "SPV"

    return (
        f"SIE={sie}, MIE={mie}, SPIE={spie}, MPIE={mpie}, "
        f"SPP={spp}, MPP={mpp} ({MPP_NAMES.get(mpp, '?')}), MPRV={mprv}, "
        f"GVA={gva}, {xpv_name}={xpv}, SPVP={spvp}"
    )


def _format_trap_report(entries: list[TrapEntry], test_name: str, xlen: int) -> str:
    """Format decoded trap entries into a human-readable report."""
    lines: list[str] = []
    lines.append(f"Trap Report: {test_name} (RV{xlen})")
    lines.append("=" * len(lines[0]))
    lines.append(f"Total traps recorded in signature: {len(entries)}")

    for entry in entries:
        lines.append("")
        kind = "Interrupt" if entry.is_interrupt else "Exception"
        lines.append(f"Trap #{entry.index}: {kind}")

        lines.append(f"  Mode:    {entry.mode}")
        lines.append(f"  XCAUSE:  {_format_hex(entry.cause, xlen)}  ({entry.cause_name})")

        if entry.xepc is not None:
            label_str = f"  ({entry.test_label})" if entry.test_label else ""
            lines.append(f"  XEPC:    {_format_hex(entry.xepc, xlen)}{label_str}")
        if entry.xtval is not None:
            lines.append(f"  XTVAL:   {_format_hex(entry.xtval, xlen)}")
        if entry.xip is not None:
            lines.append(f"  XIP:     {_format_hex(entry.xip, xlen)}")
        if entry.mtval2 is not None:
            # Word 4 is mtval2 in an M-mode entry and htval in an S/HS one.
            label = "MTVAL2" if entry.mode == "M" else "HTVAL "
            lines.append(f"  {label}:  {_format_hex(entry.mtval2, xlen)}")
        if entry.xtinst is not None:
            # Word 5 is mtinst in an M-mode entry and htinst in an S/HS one.
            label = "MTINST" if entry.mode == "M" else "HTINST"
            lines.append(f"  {label}:  {_format_hex(entry.xtinst, xlen)}")

        lines.append(f"  Status:  {_decode_xstatus(entry.xstatus_bits, entry.mode)}")
        lines.append(f"  XIE[cause]: {int(entry.xie_bit)}  XIP[cause]: {int(entry.xip_bit)}")

    lines.append("")
    return "\n".join(lines)


def generate_trap_report(sig_path: Path, xlen: int, elf_path: Path | None, nm_exe: Path | None) -> None:
    """Generate a trap report from a signature file.

    Decodes the trap signature region and writes a human-readable report.
    Silently skips if no trap canary is found (unprivileged tests).

    Args:
        sig_path: Path to the .sig file from the Sail reference model.
        xlen: XLEN (32 or 64).
        elf_path: Path to the .sig.elf for symbol table extraction.
        nm_exe: Path to the nm executable for reading the symbol table.
    """
    trap_words = _parse_trap_words(sig_path, xlen)
    if trap_words is None:
        return  # No trap canary — unprivileged test

    report_path = Path(f"{sig_path}.trap_report")
    test_name = sig_path.stem

    if not trap_words:
        report_path.write_text(f"Trap Report: {test_name} (RV{xlen})\nNo traps occurred.\n")
        return

    # Parse symbol table if elf is available
    symbols: dict[int, str] = {}
    if elf_path is not None and elf_path.exists() and nm_exe is not None:
        symbols = _parse_symbol_table(nm_exe, elf_path)

    sorted_addrs = sorted(symbols.keys())

    entries = _decode_all_traps(trap_words, xlen, sorted_addrs, symbols)
    report = _format_trap_report(entries, test_name, xlen)
    report_path.write_text(report)
