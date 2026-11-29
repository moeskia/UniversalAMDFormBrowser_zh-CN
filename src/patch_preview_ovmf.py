#!/usr/bin/env python3
"""Patch the copied OVMF DisplayEngine HII package for the local preview."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from uefi_firmware import AutoParser
import uefi_firmware.uefi as uefi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hii_strings
from uefi_text import console_text
from patch_display_width import patch_display_width

DISPLAY_ENGINE_GUID = "E660EA85-058E-4B55-A54B-F02F83A24707"
TRANSLATIONS = {2: "<回车>=选择条目", 3: "<回车>=完成条目",
                4: "Esc=退出条目", 5: "Esc=退出", 9: "=移动高亮"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = args.input.read_bytes()
    root = AutoParser(data, search=False).parse()
    target = DISPLAY_ENGINE_GUID.lower()
    found = []
    paths = []

    def walk(obj, path):
        if isinstance(obj, uefi.FirmwareFile) and uefi.sguid(obj.guid).lower() == target:
            found.append(obj)
            paths.append(path)
        for child in getattr(obj, "objects", ()) or ():
            walk(child, path + [obj])

    walk(root, [])
    if len(found) != 1:
        raise ValueError(f"expected one OVMF DisplayEngine, found {len(found)}")
    module = found[0]
    outer_fv = paths[0][1]
    package = next((p for p in hii_strings.find_packages(module.data)
                    if any(b.get("text") == "<Enter>=Select Entry"
                           for b in p["blocks"] if b["kind"] == "string")), None)
    if package is None:
        raise ValueError("OVMF DisplayEngine HII package not found")
    body = bytearray(patch_display_width(module.data))
    rebuilt = hii_strings.rebuild_package(body, package,
                                         {key: console_text(value) for key, value in TRANSLATIONS.items()},
                                         package["language"], preserve_width=False, compact_ucs2=True)
    body[package["offset"]:package["offset"] + package["length"]] = rebuilt
    module.regen(module._data[:module.header_size] + bytes(body))

    original_build = uefi.GuidDefinedSection.build

    def padded_build(section, generate_checksum=False, debug=False):
        result = original_build(section, generate_checksum, debug)
        return result if len(result) >= len(section._body) else result + section._body[len(result):]

    uefi.GuidDefinedSection.build = padded_build
    rebuilt_fv = outer_fv.build(generate_checksum=True)
    if len(rebuilt_fv) != len(data[:len(rebuilt_fv)]):
        raise ValueError("OVMF code volume size changed")
    output = bytearray(data)
    output[:len(rebuilt_fv)] = rebuilt_fv
    args.output.write_bytes(output)
    print("patched OVMF DisplayEngine help strings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
