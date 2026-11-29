"""Build ID/text mappings and unambiguous exact-source fallbacks for HII."""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

from uefi_text import console_text

LANGUAGE_NAMES = frozenset(("English", "Standard English"))


def normalize_source(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def translation_rows(tables: list[Path]):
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
                yield string_id, source, console_text(translation)


def load_translations(tables: list[Path]) -> tuple[list[tuple[int, str, str]], list[tuple[int, str]]]:
    mappings = defaultdict(set)
    for string_id, source, translation in translation_rows(tables):
        mappings[string_id, source].add(translation)
    ambiguous = sorted(key for key, values in mappings.items() if len(values) != 1)
    result = sorted((string_id, source, next(iter(values)))
                    for (string_id, source), values in mappings.items()
                    if len(values) == 1 and next(iter(values)) != source)
    return result, ambiguous


def load_source_translations(tables: list[Path]) -> tuple[list[tuple[str, str]], list[str]]:
    mappings = defaultdict(set)
    for _, source, translation in translation_rows(tables):
        mappings[normalize_source(source)].add(translation)
    ambiguous = sorted(source for source, values in mappings.items() if len(values) != 1)
    # Include unchanged entries in ambiguity detection; dropping them can invent a safe fallback.
    result = sorted(((source, next(iter(values))) for source, values in mappings.items()
                     if len(values) == 1 and source not in LANGUAGE_NAMES
                     and normalize_source(next(iter(values))) != source),
                    key=lambda row: row[0].encode("utf-16-be"))
    return result, ambiguous


def c_string(text: str) -> str:
    encoded = text.encode("utf-16le")
    return 'L"' + ''.join(f"\\x{int.from_bytes(encoded[index:index + 2], 'little'):04x}"
                           for index in range(0, len(encoded), 2)) + '"'


def write_header(rows: list[tuple[int, str, str]], output: Path,
                 source_rows: list[tuple[str, str]] | None = None) -> None:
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
    by_text = {(normalize_source(source), translated): index
               for index, (_, source, translated) in enumerate(rows)}
    source_indexes = []
    seen = set()
    for source, translated in sorted(((normalize_source(source), translated)
                                      for source, translated in source_rows or []),
                                     key=lambda row: row[0].encode("utf-16-be")):
        if source in seen or source in LANGUAGE_NAMES or (source, translated) not in by_text:
            raise ValueError(f"invalid exact-source fallback: {source!r}")
        seen.add(source)
        source_indexes.append(by_text[source, translated])
    with output.open("w", encoding="ascii", newline="\n") as handle:
        handle.write("static const RT_TRANSLATION gRuntimeTranslations[] = {\n")
        for string_id, source, translation in rows:
            handle.write(f"    {{{string_id}, {c_string(source)}, {c_string(translation)}}},\n")
        handle.write("};\nstatic const UINT16 gRuntimeOffsets[] = {\n")
        for index in range(0, len(offsets), 16):
            handle.write("    " + ",".join(map(str, offsets[index:index + 16])) + ",\n")
        handle.write(f"}};\n#define RUNTIME_MAX_STRING_ID {max_id}\n")
        handle.write("// Source ordering and comparisons fold CRLF and CR to LF only.\n")
        handle.write("static const UINT16 gRuntimeSourceIndex[] = {\n")
        indexes = source_indexes or [0]
        for index in range(0, len(indexes), 16):
            handle.write("    " + ",".join(map(str, indexes[index:index + 16])) + ",\n")
        handle.write(f"}};\n#define RUNTIME_SOURCE_COUNT {len(source_indexes)}\n")
        source_bytes = max(max(len(source.encode("utf-16le")),
                               len(normalize_source(source).replace("\n", "\r\n").encode("utf-16le")))
                           for _, source, _ in rows) + 2
        handle.write(f"#define RUNTIME_SOURCE_BYTES {source_bytes}\n")
        handle.write(f"#define RUNTIME_TRANSLATION_BYTES {max(len(row[2].encode('utf-16le')) for row in rows) + 2}\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--table", nargs="+", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    tables = [Path(table) for table in args.table]
    rows, ambiguous = load_translations(tables)
    source_rows, ambiguous_sources = load_source_translations(tables)
    write_header(rows, Path(args.out), source_rows)
    print(f"{args.out}: {len(rows)} exact ID/text translations; {len(ambiguous)} ambiguous ID/text keys; "
          f"{len(source_rows)} exact-source fallbacks; {len(ambiguous_sources)} ambiguous sources skipped; "
          "language self-names excluded from fallback")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
