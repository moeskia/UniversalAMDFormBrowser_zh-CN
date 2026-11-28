#!/usr/bin/env python3
"""Patch visible HII strings and the native CJK font in the supplied BIOS image."""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from uefi_firmware import AutoParser
import uefi_firmware.uefi as uefi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hii_strings
import patch_bios_font
import patch_static_pe

FV_LAYOUT = [
    (0x1000800, 0x020000, "FV_01_128KB.fv"),
    (0x1050800, 0x480000, "FV_02_4608KB.fv"),
    (0x14D0800, 0x200000, "FV_03_2048KB.fv"),
    (0x16D0800, 0x1E0000, "FV_04_1920KB.fv"),
    (0x18B0800, 0x350000, "FV_05_3392KB.fv"),
    (0x1C00800, 0x200000, "FV_06_2048KB.fv"),
    (0x1E00800, 0x200000, "FV_07_2048KB.fv"),
]
CBS_GUID = "372079F5-0070-4907-922A-4C18A1F562A2"
PBS_GUID = "BBB77CB9-762D-436C-AC40-8EE4901C3446"
SETUP_GUID = "899407D7-99FE-43D8-9A21-79EC328CAC21"
AOD_GUID = "442BA91E-B0A8-499F-94F7-2E922C9AAE0D"
PCI_GUID = "2CE5604F-A982-4D2E-8FD0-D1600C2E1515"
DIAGNOSTIC_GUID = "8886FB0F-40A1-488E-B1AE-19A8945C1DAC"
HTTP_BOOT_GUID = "ECEBCB00-D9C8-11E4-AF3D-8CDCD426C973"
STATIC_UI_TABLES = [
    ("FV_03_2048KB.fv", DIAGNOSTIC_GUID, "i18n/pe-8886fb0f-zh-CN.csv"),
    ("FV_02_4608KB.fv", HTTP_BOOT_GUID, "i18n/pe-ecebcb00-zh-CN.csv"),
    ("FV_03_2048KB.fv", "183DD908-AE6D-4EBD-950F-25963EE0B388", "i18n/pe-183dd908-ae6d-4ebd-950f-25963ee0b388-zh-CN.csv"),
    ("FV_03_2048KB.fv", "142FA4BD-677B-4396-A8A9-B94198148604", "i18n/pe-142fa4bd-677b-4396-a8a9-b94198148604-zh-CN.csv"),
    ("FV_03_2048KB.fv", "C955E293-3386-4C8B-AE1C-CAC8BA3ED221", "i18n/pe-c955e293-3386-4c8b-ae1c-cac8ba3ed221-zh-CN.csv"),
    ("FV_02_4608KB.fv", "E4F61863-FE2C-4B56-A8F4-08519BC439DF", "i18n/pe-e4f61863-fe2c-4b56-a8f4-08519bc439df-zh-CN.csv"),
    ("FV_02_4608KB.fv", "9FB1A1F3-3B71-4324-B39A-745CBB015FFF", "i18n/pe-9fb1a1f3-3b71-4324-b39a-745cbb015fff-zh-CN.csv"),
    ("FV_05_3392KB.fv", "372079F5-0070-4907-922A-4C18A1F562A2", "i18n/pe-372079f5-0070-4907-922a-4c18a1f562a2-zh-CN.csv"),
    ("FV_05_3392KB.fv", "899407D7-99FE-43D8-9A21-79EC328CAC21", "i18n/pe-899407d7-99fe-43d8-9a21-79ec328cac21-zh-CN.csv"),
    ("FV_05_3392KB.fv", "442BA91E-B0A8-499F-94F7-2E922C9AAE0D", "i18n/pe-442ba91e-b0a8-499f-94f7-2e922c9aae0d-zh-CN.csv"),
    ("FV_05_3392KB.fv", "70E1A818-0BE1-4449-BFD4-9EF68C7F02A8", "i18n/pe-70e1a818-0be1-4449-bfd4-9ef68c7f02a8-zh-CN.csv"),
    ("FV_05_3392KB.fv", "28A03FF4-12B3-4305-A417-BB1A4F94081E", "i18n/pe-28a03ff4-12b3-4305-a417-bb1a4f94081e-zh-CN.csv"),
    ("FV_05_3392KB.fv", "8F4B8F82-9B91-4028-86E6-F4DB7D4C1DFF", "i18n/pe-8f4b8f82-9b91-4028-86e6-f4db7d4c1dff-zh-CN.csv"),
    ("FV_05_3392KB.fv", "C118F50D-391D-45F4-B3D3-11BC931AA56D", "i18n/pe-c118f50d-391d-45f4-b3d3-11bc931aa56d-zh-CN.csv"),
    ("FV_05_3392KB.fv", "A29A63E3-E4E7-495F-8A6A-07738300CBB3", "i18n/pe-a29a63e3-e4e7-495f-8a6a-07738300cbb3-zh-CN.csv"),
    ("FV_05_3392KB.fv", "0C8050B7-D2F0-42F8-852B-D1DEB2F2E9B0", "i18n/pe-0c8050b7-d2f0-42f8-852b-d1deb2f2e9b0-zh-CN.csv"),
]
CAPSULE_HEADER_SIZE = 0x800


def find_file(obj, guid: str):
    if isinstance(obj, uefi.FirmwareFile) and uefi.sguid(obj.guid).lower() == guid.lower():
        return obj
    for child in getattr(obj, "objects", ()) or ():
        found = find_file(child, guid)
        if found is not None:
            return found
    return None


def find_all_files(root, guid: str):
    matches = []
    visited = set()

    def walk(obj):
        if id(obj) in visited:
            return
        visited.add(id(obj))
        if isinstance(obj, uefi.FirmwareFile) and uefi.sguid(obj.guid).lower() == guid.lower():
            matches.append(obj)
        for child in getattr(obj, "objects", ()) or ():
            walk(child)

    walk(root)
    return matches


def read_translations(paths: list[Path]) -> dict[int, str]:
    result: dict[int, str] = {}
    seen: set[int] = set()
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                string_id = int(row["string_id"])
                if string_id in seen:
                    raise ValueError(f"duplicate string ID in translation tables: {string_id}")
                seen.add(string_id)
                translation = row["translation"]
                if not translation:
                    if row["source_text"].strip():
                        raise ValueError(f"missing translation in {path}: id {string_id}")
                    continue
                result[string_id] = translation
    return result


def patch_module(root, guid: str, package_offset: int, tables: list[Path],
                 compact_ucs2: bool = False, require_complete: bool = True) -> None:
    module = find_file(root, guid)
    if module is None:
        raise ValueError(f"FFS module not found: {guid}")
    body = bytearray(module.data)
    package = next((item for item in hii_strings.find_packages(body)
                    if item["offset"] == package_offset), None)
    if package is None:
        raise ValueError(f"HII package not found: {guid} at {package_offset:#x}")
    translations = read_translations(tables)
    source_texts = hii_strings.string_texts(package)
    skipped_ids = {string_id for block in package["blocks"]
                   if block["kind"] == "raw" and block["type"] in (0x21, 0x22)
                   for string_id in range(block["id"], block["id"] + block["count"])}
    last_id = max([*source_texts, *skipped_ids], default=0)
    rows = []
    for table in tables:
        with table.open(encoding="utf-8-sig", newline="") as handle:
            rows.extend(csv.DictReader(handle))
    seen = set()
    for row in rows:
        string_id = int(row["string_id"])
        if string_id in seen:
            raise ValueError(f"duplicate string ID in translation tables: {string_id}")
        seen.add(string_id)
        source = source_texts.get(string_id)
        if source is not None:
            normalize = lambda value: value.replace("\r\n", "\n").replace("\r", "\n")
            if normalize(row["source_text"]) != normalize(source):
                raise ValueError(f"source mismatch in translation tables for {guid} id {string_id}")
            if row["translation"]:
                hii_strings.check_placeholders(source, row["translation"])
        elif row["translation"]:
            if string_id not in skipped_ids and string_id <= last_id:
                raise ValueError(f"translation ID {string_id} is not a string or skipped ID in {guid}")
            hii_strings.check_placeholders(row["source_text"], row["translation"])
    missing = [string_id for string_id, text in source_texts.items()
               if text.strip() and string_id not in translations]
    if missing and require_complete:
        raise ValueError(f"missing translations for {guid}: {missing[:12]}")
    rebuilt = hii_strings.rebuild_package(
        body, package, translations, package["language"], compact_ucs2=compact_ucs2
    )
    rebuilt_package = hii_strings.parse_package(rebuilt, 0)
    rebuilt_texts = hii_strings.string_texts(rebuilt_package)
    for string_id, source in source_texts.items():
        expected = (hii_strings.fit_display_width(translations[string_id], source)
                    if string_id in translations else source)
        if rebuilt_texts.get(string_id) != expected:
            raise ValueError(f"rebuilt string mismatch for {guid} id {string_id}")
    for string_id, translation in translations.items():
        if string_id in source_texts:
            continue
        if rebuilt_texts.get(string_id) != translation:
            raise ValueError(f"supplemental string missing after rebuild for {guid} id {string_id}")
    body[package_offset:package_offset + package["length"]] = rebuilt
    module.regen(module._data[:module.header_size] + bytes(body))
    if not module.process():
        raise ValueError(f"failed to reparse patched module: {guid}")


def patch_firmware_table(roots: dict[str, object], table: Path) -> str:
    with table.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"empty firmware translation table: {table}")
    guids = {row["module"].strip().lower() for row in rows}
    offsets = {int(row["source_package"].strip(), 16) for row in rows}
    targets = {int(row["target_package"].strip(), 16) for row in rows}
    if len(guids) != 1 or len(offsets) != 1 or len(targets) != 1 or offsets != targets:
        raise ValueError(f"firmware table must map one GUID and one in-place package: {table}")
    guid = next(iter(guids))
    owners = [(name, root) for name, root in roots.items() if find_all_files(root, guid)]
    if len(owners) != 1:
        raise ValueError(f"expected one FV for {guid} in {table}, found {len(owners)}")
    name, root = owners[0]
    patch_module(root, guid, next(iter(offsets)), [table])
    return name


def build_fixed_guid_section(root):
    """Keep recompressed GUID sections at their original FFS size."""
    original_build = uefi.GuidDefinedSection.build

    def padded_build(section, generate_checksum=False, debug=False):
        result = original_build(section, generate_checksum, debug)
        if len(result) >= len(section._body):
            return result
        return result + section._body[len(result):]

    uefi.GuidDefinedSection.build = padded_build
    return root.build(generate_checksum=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("inputs/bios/M6501RMAS.313"))
    parser.add_argument("--output", type=Path, default=Path("dist/firmware/M6501RMAS.zh-CN.313"))
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parent.parent
    source = (root_dir / args.input).resolve() if not args.input.is_absolute() else args.input
    output = (root_dir / args.output).resolve() if not args.output.is_absolute() else args.output
    original = source.read_bytes()
    capsule_header_size = int.from_bytes(original[0x10:0x14], "little")
    capsule_image_size = int.from_bytes(original[0x18:0x1C], "little")
    if capsule_header_size != CAPSULE_HEADER_SIZE or capsule_image_size != len(original):
        raise ValueError("input is not the expected Aptio BIOS capsule")
    roots = {}
    original_volumes = {}
    for offset, size, filename in FV_LAYOUT:
        fv = original[offset:offset + size]
        if len(fv) != size:
            raise ValueError(f"firmware volume out of range: {filename}")
        roots[filename] = AutoParser(fv, search=False).parse()
        original_volumes[filename] = (offset, fv)

    root = roots["FV_05_3392KB.fv"]
    patch_module(root, CBS_GUID, 0x9210, [
        root_dir / "i18n/cbs-zh-CN-part1.csv",
        root_dir / "i18n/cbs-zh-CN-part2.csv",
        root_dir / "i18n/cbs-zh-CN-part3.csv",
    ])
    patch_module(root, PBS_GUID, 0x6660, [root_dir / "i18n/pbs-zh-CN.csv"])
    patch_module(root, SETUP_GUID, 0x1F67A, [root_dir / "i18n/setup-zh-CN.csv"],
                 compact_ucs2=True)
    patch_module(root, AOD_GUID, 0x1E740, [root_dir / "i18n/aod-zh-CN.csv"])
    patch_module(root, PCI_GUID, 0x8DAD, [root_dir / "i18n/pci-zh-CN.csv"])
    patched_volumes = {"FV_05_3392KB.fv"}
    firmware_tables = sorted((root_dir / "i18n").glob("firmware-*-zh-CN.csv"))
    for table in firmware_tables:
        patched_volumes.add(patch_firmware_table(roots, table))
    patch_module(roots["FV_03_2048KB.fv"],
                 "183DD908-AE6D-4EBD-950F-25963EE0B388", 0x1C4CF,
                 [root_dir / "i18n/locale-183dd908-zh-chs-zh-CN.csv"],
                 compact_ucs2=True, require_complete=False)
    patched_volumes.add("FV_03_2048KB.fv")
    patch_module(roots["FV_05_3392KB.fv"],
                 "899407D7-99FE-43D8-9A21-79EC328CAC21", 0x45865,
                 [root_dir / "i18n/locale-899407d7-zh-chs-zh-CN.csv"],
                 compact_ucs2=True, require_complete=False)
    patched_volumes.add("FV_05_3392KB.fv")
    static_reports = []
    for volume_name, guid, table_name in STATIC_UI_TABLES:
        static_reports.append(patch_static_pe.patch_module(
            find_file(roots[volume_name], guid), root_dir / table_name
        ))
        patched_volumes.add(volume_name)
    font_tables = sorted((root_dir / "i18n").glob("*.csv"))
    font_report = patch_bios_font.patch_font(root, font_tables)
    result = bytearray(original)
    for name in sorted(patched_volumes):
        offset, fv = original_volumes[name]
        rebuilt_fv = build_fixed_guid_section(roots[name])
        if len(rebuilt_fv) != len(fv):
            raise ValueError(f"{name} size changed: {len(fv):#x} -> {len(rebuilt_fv):#x}")
        result[offset:offset + len(fv)] = rebuilt_fv
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(result)
    raw_output = output.with_suffix(".rom")
    raw_output.write_bytes(result[capsule_header_size:])
    static_count = sum(report["strings"] for report in static_reports)
    print(f"{output} ({len(result)} bytes); patched {len(firmware_tables) + 7} HII packages in {len(patched_volumes)} volumes, {static_count} embedded UI strings, and {font_report['required_non_ascii_glyphs']} wide glyphs")
    print(f"{raw_output} ({len(result) - capsule_header_size} bytes); raw firmware body without the original signed capsule header")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
