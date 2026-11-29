"""Build exact string-ID/source-text mappings for the in-memory HII translator."""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

from uefi_text import console_text


def load_translations(tables: list[Path]) -> tuple[list[tuple[int, str, str]], list[tuple[int, str]]]:
    mappings = defaultdict(set)
    for table in tables:
        with table.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if "module" not in row or "string_id" not in row:
                    continue
                source, translation = row["source_text"], row["translation"]
                if not source.strip() or not translation.strip():
                    continue
                string_id = int(row["string_id"])
                if not 0 < string_id <= 0xFFFF or "\0" in source or "\0" in translation:
                    raise ValueError(f"invalid HII string in {table}: {string_id}")
                mappings[string_id, source].add(console_text(translation))
    ambiguous = sorted(key for key, values in mappings.items() if len(values) != 1)
    result = sorted((string_id, source, next(iter(values)))
                    for (string_id, source), values in mappings.items()
                    if len(values) == 1 and next(iter(values)) != source)
    return result, ambiguous


def c_string(text: str) -> str:
    return 'L"' + ''.join(f"\\x{ord(char):04x}" for char in text) + '"'


def write_header(rows: list[tuple[int, str, str]], output: Path) -> None:
    if not rows:
        raise ValueError("no runtime translations")
    output.parent.mkdir(parents=True, exist_ok=True)
    max_id = max(row[0] for row in rows)
    offsets = []
    position = 0
    for string_id in range(max_id + 2):
        while position < len(rows) and rows[position][0] < string_id:
            position += 1
        offsets.append(position)
    if len(rows) > 0xFFFF:
        raise ValueError("too many runtime translations")
    with output.open("w", encoding="ascii", newline="\n") as handle:
        handle.write("static const RT_TRANSLATION gRuntimeTranslations[] = {\n")
        for string_id, source, translation in rows:
            handle.write(f"    {{{string_id}, {c_string(source)}, {c_string(translation)}}},\n")
        handle.write("};\nstatic const UINT16 gRuntimeOffsets[] = {\n")
        for index in range(0, len(offsets), 16):
            handle.write("    " + ",".join(map(str, offsets[index:index + 16])) + ",\n")
        handle.write(f"}};\n#define RUNTIME_MAX_STRING_ID {max_id}\n")
        handle.write(f"#define RUNTIME_SOURCE_BYTES {(max(len(row[1]) for row in rows) + 1) * 2}\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--table", nargs="+", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    rows, ambiguous = load_translations([Path(table) for table in args.table])
    write_header(rows, Path(args.out))
    print(f"{args.out}: {len(rows)} exact ID/text translations; {len(ambiguous)} ambiguous keys skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
