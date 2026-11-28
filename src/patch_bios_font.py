"""Replace the firmware's existing AMI HII simple-font package in place."""
from __future__ import annotations

import csv
import struct
from pathlib import Path

import uefi_firmware.uefi as uefi
from unifont_bitmap import wide_rows

FONT_FILE_GUID = "DAC2B117-B5FB-4964-A312-0DCC77061B9B"
FONT_SUBTYPE_GUID = "A7FE7491-2C54-4F72-B80E-7649A8210193"
SIMPLE_FONTS_PACKAGE = 0x07
NARROW_GLYPH_SIZE = 22
WIDE_GLYPH_SIZE = 44
EXPECTED_NARROW_GLYPHS = 299
EXPECTED_WIDE_GLYPHS = 1244
def find_font_file(root):
    matches = []
    visited = set()

    def walk(item):
        if id(item) in visited:
            return
        visited.add(id(item))
        if isinstance(item, uefi.FirmwareFile) and uefi.sguid(item.guid).lower() == FONT_FILE_GUID.lower():
            matches.append(item)
        for child in getattr(item, "objects", ()) or ():
            walk(child)

    walk(root)
    if len(matches) != 1:
        raise ValueError(f"expected one FONT_FFS_FILE_GUID file, found {len(matches)}")
    return matches[0]


def read_needed_glyphs(translation_tables) -> set[int]:
    needed = set()
    for table in translation_tables:
        path = Path(table)
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or "translation" not in reader.fieldnames:
                raise ValueError(f"translation column missing: {path}")
            for row in reader:
                for char in row.get("translation", "") or "":
                    codepoint = ord(char)
                    if codepoint > 0x7F:
                        if codepoint > 0xFFFF or 0xD800 <= codepoint <= 0xDFFF:
                            raise ValueError(f"font package only supports BMP code points: U+{codepoint:04X}")
                        needed.add(codepoint)
    return needed


def parse_font_package(package: bytes) -> tuple[int, int, bytes, dict[int, bytes]]:
    if len(package) < 8 or package[3] != SIMPLE_FONTS_PACKAGE:
        raise ValueError("font asset is not an HII Simple Fonts package")
    declared_length = int.from_bytes(package[:3], "little")
    if declared_length != len(package):
        raise ValueError(f"Simple Fonts length mismatch: {declared_length:#x} != {len(package):#x}")
    narrow_count, wide_count = struct.unpack_from("<HH", package, 4)
    narrow_end = 8 + narrow_count * NARROW_GLYPH_SIZE
    expected_length = narrow_end + wide_count * WIDE_GLYPH_SIZE
    if expected_length != len(package):
        raise ValueError(f"Simple Fonts record size mismatch: {expected_length:#x} != {len(package):#x}")

    narrow = package[8:narrow_end]
    wide_records = {}
    previous = -1
    for index in range(wide_count):
        start = narrow_end + index * WIDE_GLYPH_SIZE
        record = package[start:start + WIDE_GLYPH_SIZE]
        codepoint = struct.unpack_from("<H", record)[0]
        if codepoint <= previous:
            raise ValueError(f"wide glyph weights are not strictly sorted at U+{codepoint:04X}")
        previous = codepoint
        wide_records[codepoint] = record
    if len(wide_records) != wide_count:
        raise ValueError("wide glyph weights are not unique")
    previous = -1
    for index in range(narrow_count):
        start = 8 + index * NARROW_GLYPH_SIZE
        codepoint = struct.unpack_from("<H", package, start)[0]
        if codepoint <= previous:
            raise ValueError(f"narrow glyph weights are not strictly sorted at U+{codepoint:04X}")
        previous = codepoint
    return narrow_count, wide_count, narrow, wide_records


def make_wide_glyphs(codepoints: set[int]) -> dict[int, bytes]:
    result = {}
    for codepoint in codepoints:
        left, right = wide_rows(codepoint)
        result[codepoint] = codepoint.to_bytes(2, "little") + b"\0" + left + right + b"\0" * 3
    return result


def patch_font(root, translation_tables) -> dict:
    module = find_font_file(root)
    sections = [section for section in module.sections if section.type == 0x18]
    if len(sections) != 1:
        raise ValueError(f"expected one freeform font section, found {len(sections)}")
    section = sections[0]
    freeform = section.parsed_object
    if freeform is None or uefi.sguid(freeform.guid).lower() != FONT_SUBTYPE_GUID.lower():
        raise ValueError("FONT_FFS_FILE_GUID has an unexpected freeform subtype GUID")
    old_package = freeform.data
    narrow_count, wide_count, narrow, existing = parse_font_package(old_package)
    if (narrow_count, wide_count) != (EXPECTED_NARROW_GLYPHS, EXPECTED_WIDE_GLYPHS):
        raise ValueError(
            f"unexpected original glyph counts: {narrow_count} narrow, {wide_count} wide"
        )
    required = read_needed_glyphs(translation_tables)
    if len(required) > wide_count:
        raise ValueError(f"need {len(required)} non-ASCII glyphs, capacity is {wide_count}")

    generated = make_wide_glyphs(required)
    remaining = wide_count - len(required)
    preserved = [codepoint for codepoint in existing if codepoint not in required]
    preserved.sort(key=lambda codepoint: (
        0 if not (0x3400 <= codepoint <= 0x9FFF or 0xF900 <= codepoint <= 0xFAFF) else 1,
        codepoint,
    ))
    kept = preserved[:remaining]
    records = {codepoint: record for codepoint, record in existing.items() if codepoint in kept}
    for codepoint, bitmap in generated.items():
        old = existing.get(codepoint)
        attributes = old[2:3] if old else b"\0"
        records[codepoint] = bitmap[:2] + attributes + bitmap[3:]

    if len(records) != wide_count:
        raise ValueError(f"wide glyph capacity not filled: {len(records)} != {wide_count}")
    wide = b"".join(records[codepoint] for codepoint in sorted(records))
    header = bytearray(old_package[:8])
    struct.pack_into("<HH", header, 4, narrow_count, wide_count)
    new_package = bytes(header) + narrow + wide
    if len(new_package) != len(old_package):
        raise ValueError(f"font package size changed: {len(old_package):#x} -> {len(new_package):#x}")
    parse_font_package(new_package)

    body = bytearray(module.data)
    section_offset, section_length = section.parsed_extent
    section_header_size = 8 if section.large_header else 4
    package_offset = section_offset + section_header_size + 16
    body[package_offset:package_offset + len(old_package)] = new_package
    if len(body) != len(module.data) or section_length != section.size:
        raise ValueError("font file section size changed unexpectedly")
    original_file_size = module.size
    module.regen(module._data[:module.header_size] + bytes(body))
    if not module.process() or module.size != original_file_size:
        raise ValueError("patched font FFS file failed to reparse or changed size")

    patched_sections = [item for item in module.sections if item.type == 0x18]
    if len(patched_sections) != 1 or uefi.sguid(patched_sections[0].parsed_object.guid).lower() != FONT_SUBTYPE_GUID.lower():
        raise ValueError("patched font section GUID did not survive FFS reparsing")
    patched_package = patched_sections[0].parsed_object.data
    parse_font_package(patched_package)
    if patched_package != new_package:
        raise ValueError("patched font package did not survive FFS reparsing")

    return {
        "file_guid": FONT_FILE_GUID,
        "subtype_guid": FONT_SUBTYPE_GUID,
        "package_length": len(new_package),
        "narrow_glyphs": narrow_count,
        "wide_glyphs": wide_count,
        "required_non_ascii_glyphs": len(required),
        "generated_glyphs": len(generated),
        "preserved_existing_wide_glyphs": len(kept),
        "ffs_file_size": original_file_size,
    }
