"""Build private, unmodified BIOS HII packages and an independent CSV test oracle."""
from __future__ import annotations

import argparse
import csv
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uefi_firmware import AutoParser
import uefi_firmware.uefi as uefi

import hii_strings
import patch_bios
from uefi_text import console_text


def canonical(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def csv_rows() -> dict:
    aliases = {
        "CbsSetupDxeRMB": patch_bios.CBS_GUID,
        "AmdPbsSetupDxe": patch_bios.PBS_GUID,
        "Setup": patch_bios.SETUP_GUID,
        "AodDxe": patch_bios.AOD_GUID,
        "PciDynamicSetup": patch_bios.PCI_GUID,
    }
    groups = {}
    for table in sorted((ROOT / "i18n").glob("*.csv")):
        with table.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if "module" not in row or "string_id" not in row:
                    continue
                module = aliases.get(row["module"], row["module"])
                try:
                    module = str(uuid.UUID(module))
                except ValueError:
                    continue
                key = module, int(row["source_package"], 16)
                rows = groups.setdefault(key, {})
                string_id = int(row["string_id"])
                value = row["source_text"], row["translation"]
                if string_id in rows and rows[string_id] != value:
                    raise ValueError(f"conflicting CSV rows: {key} ID {string_id}")
                rows[string_id] = value
    return groups


def firmware_packages(bios: Path, groups: dict) -> list:
    original = bios.read_bytes()
    modules = {module for module, _ in groups}
    found = {}
    for offset, size, name in patch_bios.FV_LAYOUT:
        volume = original[offset:offset + size]
        if len(volume) != size:
            raise ValueError(f"firmware volume out of range: {name}")
        root = AutoParser(volume, search=False).parse()
        visited = set()

        def walk(obj) -> None:
            if id(obj) in visited:
                return
            visited.add(id(obj))
            if isinstance(obj, uefi.FirmwareFile):
                module = uefi.sguid(obj.guid).lower()
                if module in modules:
                    data = bytes(obj.data)
                    for package in hii_strings.find_packages(data):
                        if package["language"] != "en-US":
                            continue
                        key = module, package["offset"]
                        if key not in groups:
                            raise ValueError(f"no CSV oracle for original en-US package: {key}")
                        if key in found:
                            raise ValueError(f"duplicate original en-US package: {key}")
                        raw = data[package["offset"]:package["offset"] + package["length"]]
                        language_name = int.from_bytes(raw[44:46], "little")
                        strings = []
                        for string_id, source in sorted(hii_strings.string_texts(package).items()):
                            expected = source
                            newline_changed = False
                            row = groups[key].get(string_id)
                            # Language metadata and the known conflicting Confirm translations stay original.
                            if string_id != language_name and (string_id, source) != (25, "Confirm") and row:
                                csv_source, translation = row
                                if canonical(csv_source) != canonical(source):
                                    raise ValueError(f"CSV source differs: {key} ID {string_id}")
                                if translation:
                                    expected = console_text(translation)
                                    newline_changed = source != csv_source and expected != source
                            strings.append((string_id, source, expected, newline_changed))
                        found[key] = raw, strings
            for child in getattr(obj, "objects", ()) or ():
                walk(child)

        walk(root)
    if set(found) != set(groups):
        raise ValueError(f"CSV packages absent from BIOS: {sorted(set(groups) - set(found))}")
    if len(found) != 28:
        raise ValueError(f"expected 28 original en-US packages, found {len(found)}")
    return [(key, *found[key]) for key in sorted(found)]


def c_string(text: str) -> str:
    encoded = text.encode("utf-16le")
    return 'L"' + ''.join(f"\\x{int.from_bytes(encoded[i:i + 2], 'little'):04x}"
                            for i in range(0, len(encoded), 2)) + '"'


def write_fixture(packages: list, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    count = changed = newline_count = 0
    with output.open("w", encoding="ascii", newline="\n") as handle:
        handle.write("// Private BIOS input and CSV oracle; do not commit this generated header.\n")
        handle.write("typedef struct { UINT16 Id; const CHAR16 *Original; const CHAR16 *Expected; BOOLEAN NewlineChanged; } FIRMWARE_STRING;\n")
        handle.write("typedef struct { const char *Name; const UINT8 *Raw; UINTN RawSize; const FIRMWARE_STRING *Strings; UINTN StringCount; } FIRMWARE_PACKAGE;\n")
        for index, (_, raw, strings) in enumerate(packages):
            handle.write(f"static const UINT8 gFirmwareRaw{index}[] = {{\n")
            for start in range(0, len(raw), 24):
                handle.write("    " + ",".join(f"0x{byte:02x}" for byte in raw[start:start + 24]) + ",\n")
            handle.write(f"}};\nstatic const FIRMWARE_STRING gFirmwareStrings{index}[] = {{\n")
            for string_id, original, expected, newline_changed in strings:
                handle.write(f"    {{{string_id}, {c_string(original)}, {c_string(expected)}, {int(newline_changed)}}},\n")
                count += 1
                changed += original != expected
                newline_count += newline_changed
            handle.write("};\n")
        handle.write("static const FIRMWARE_PACKAGE gFirmwarePackages[] = {\n")
        for index, ((module, offset), _, strings) in enumerate(packages):
            handle.write(f'    {{"{module}@{offset:x}", gFirmwareRaw{index}, sizeof(gFirmwareRaw{index}), gFirmwareStrings{index}, {len(strings)}}},\n')
        handle.write("};\n")
        for name, value in (("PACKAGES", len(packages)), ("STRINGS", count),
                            ("TRANSLATIONS", changed), ("NEWLINE_TRANSLATIONS", newline_count)):
            handle.write(f"#define FIRMWARE_{name} {value}\n")
    print(f"{output}: {len(packages)} original en-US packages, {count} original strings, "
          f"{changed} translations, {newline_count} newline-canonicalized translations")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bios", type=Path, default=ROOT / "inputs/bios/M6501RMAS.313")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    write_fixture(firmware_packages(args.bios, csv_rows()), args.out)


if __name__ == "__main__":
    main()
