#!/usr/bin/env python3
"""Restrict the known UMAF home-page language menu to Simplified Chinese."""
from __future__ import annotations

import argparse
from pathlib import Path


MENU_OFFSET = 0x7F74
MENU_BEFORE = bytes.fromhex(
    "4531c0488d15faf90100488d0d87570100e821e9ffff4883c420"
    "48833de2f9010000754e4c8d25d15c01004883ec204c89e1")
MENU_AFTER = MENU_BEFORE[:17] + bytes.fromhex("0f1f440000") + MENU_BEFORE[22:]
LANGUAGES_OFFSET = 0x1DC70
LANGUAGES_BEFORE = b"en;fr;en-US;fr-FR\0"
LANGUAGES_AFTER = b"zh-chs" + bytes(12)
CACHE_OFFSET = 0x27978


def patch_ui_languages(data: bytes) -> bytes:
    for offset, signature in ((MENU_OFFSET, MENU_BEFORE),
                              (LANGUAGES_OFFSET, LANGUAGES_BEFORE)):
        if data.count(signature) != 1 or data[offset:offset + len(signature)] != signature:
            raise ValueError("expected one known, unpatched UMAF language-menu signature")
    if data[CACHE_OFFSET:CACHE_OFFSET + 8] != bytes(8):
        raise ValueError("expected an empty UMAF language-list cache")
    output = bytearray(data)
    # Skip the firmware-list read; the existing null check allocates or reuses our default.
    output[MENU_OFFSET:MENU_OFFSET + len(MENU_BEFORE)] = MENU_AFTER
    output[LANGUAGES_OFFSET:LANGUAGES_OFFSET + len(LANGUAGES_BEFORE)] = LANGUAGES_AFTER
    return bytes(output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_bytes(patch_ui_languages(args.input.read_bytes()))
    print("patched UMAF home-page language menu to one zh-chs option")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
