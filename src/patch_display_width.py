#!/usr/bin/env python3
"""Fix the known legacy DisplayEngine PrintInternal column-count return."""
from __future__ import annotations

import argparse
from pathlib import Path


UMAF_BEFORE = bytes.fromhex(
    "4c89e1e80e6affff4c0faff84c8d24384901ef4c39bc2480000000")
UMAF_AFTER = bytes.fromhex(
    "4c89e1e80e6affff4c0faff84d8d242f4901ef4c39bc2480000000")
OVMF_BEFORE = bytes.fromhex(
    "4c89e1e815d0ffff4c8b6424284c0faff84901c44901ff4c39fd")
OVMF_AFTER = bytes.fromhex(
    "4c89e1e815d0ffff4c8be790904c0faff84d01fc4901ff4c39fd")


def patch_display_width(data: bytes) -> bytes:
    matches = [(before, after, data.find(before))
               for before, after in ((UMAF_BEFORE, UMAF_AFTER), (OVMF_BEFORE, OVMF_AFTER))
               if before in data]
    if len(matches) != 1 or data.count(matches[0][0]) != 1:
        raise ValueError("expected one known, unpatched DisplayEngine PrintInternal signature")
    before, after, offset = matches[0]
    # Keep the actual column count before the padding path changes its working register.
    return data[:offset] + after + data[offset + len(before):]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_bytes(patch_display_width(args.input.read_bytes()))
    print("patched DisplayEngine PrintInternal to return display columns")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
