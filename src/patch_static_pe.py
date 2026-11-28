"""Patch fixed-size UTF-16 UI strings embedded in the diagnostic PE image."""
from __future__ import annotations

import csv
import re
from pathlib import Path

import hii_strings

def preserve_line_breaks(source: str, translation: str) -> str:
    source_breaks = re.findall(r"\r\n|\r|\n", source)
    translation_parts = re.split(r"\r\n|\r|\n", translation)
    if len(translation_parts) - 1 > len(source_breaks):
        raise ValueError("translation has more line breaks than its source")
    result = []
    for index, part in enumerate(translation_parts):
        result.append(part)
        if index < len(translation_parts) - 1:
            result.append(source_breaks[index])
    if len(translation_parts) - 1 < len(source_breaks):
        result.extend(source_breaks[len(translation_parts) - 1:])
    return "".join(result)


def _read_utf16_slot(data: bytes, offset: int) -> tuple[str, int]:
    values: list[int] = []
    pos = offset
    while pos + 1 < len(data):
        value = int.from_bytes(data[pos:pos + 2], "little")
        if value == 0:
            return "".join(map(chr, values)), pos + 2
        values.append(value)
        pos += 2
    raise ValueError(f"unterminated UTF-16 string at {offset:#x}")


def patch_module(module, table: Path) -> dict[str, int]:
    body = bytearray(module.data)
    rows = []
    with table.open(encoding="utf-8-sig", newline="") as handle:
        rows.extend(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"empty static PE translation table: {table}")
    seen: set[int] = set()
    records = []
    glyphs: set[int] = set()
    for row in rows:
        offset = int(row["offset"], 0)
        if offset in seen:
            raise ValueError(f"duplicate static PE offset: {offset:#x}")
        seen.add(offset)
        source, end = _read_utf16_slot(body, offset)
        if source != row["source_text"]:
            raise ValueError(
                f"static PE source mismatch at {offset:#x}: {source!r} != {row['source_text']!r}"
            )
        translation = row["translation"]
        if not translation:
            raise ValueError(f"missing static PE translation at {offset:#x}")
        translation = preserve_line_breaks(source, translation)
        hii_strings.check_placeholders(source, translation)
        if re.findall(r"\r\n|\r|\n", source) != re.findall(r"\r\n|\r|\n", translation):
            raise ValueError(
                f"static PE line-break mismatch at {offset:#x}"
            )
        if len(translation) > len(source):
            raise ValueError(
                f"static PE translation is wider at {offset:#x}: "
                f"{len(translation)} > {len(source)} UTF-16 code units"
            )
        records.append((offset, end, translation))
        glyphs.update(ord(char) for char in translation if ord(char) > 0x7F)
    assignments: dict[int, int] = {}
    for offset, end, translation in records:
        values = [ord(char) for char in translation]
        values.extend([0x20] * ((end - offset) // 2 - 1 - len(values)))
        values.append(0)
        for index, value in enumerate(values):
            position = offset + index * 2
            previous = assignments.get(position)
            if previous is None or previous == value:
                assignments[position] = value
            elif value == 0x20:
                continue
            elif previous == 0x20:
                assignments[position] = value
            else:
                raise ValueError(
                    f"conflicting overlapping static PE strings at {position:#x}: "
                    f"{previous:#x} != {value:#x}"
                )
    for position, value in assignments.items():
        body[position:position + 2] = value.to_bytes(2, "little")
    changed = len(records)
    module.regen(module._data[:module.header_size] + bytes(body))
    if not module.process():
        raise ValueError("patched diagnostic PE module failed to reparse")
    return {"strings": changed, "wide_glyphs": len(glyphs)}
