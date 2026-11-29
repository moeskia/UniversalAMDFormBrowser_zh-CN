#!/usr/bin/env python3
"""Dump and rebuild UEFI HII string packages without moving any file offsets."""
from __future__ import annotations

import argparse
import csv
import re
import struct
import sys
from pathlib import Path

STRING_PACKAGE = 0x04
UCS2 = 0x14
SCSU = 0x10


def u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def parse_blocks(data: bytes, start: int, end: int) -> list[dict]:
    blocks: list[dict] = []
    pos = start
    string_id = 1
    while pos < end:
        block_start = pos
        kind = data[pos]
        pos += 1
        if kind == 0x00:
            blocks.append({"kind": "end", "raw": data[block_start:pos]})
            return blocks
        if kind in (SCSU, UCS2, 0x11, 0x15):
            font = kind in (0x11, 0x15)
            if font:
                pos += 1
            text_start = pos
            if kind in (SCSU, 0x11):
                nul = data.index(0, pos, end)
                text = data[pos:nul].decode("latin-1")
                pos = nul + 1
            else:
                nul = pos
                while nul + 1 < end and data[nul:nul + 2] != b"\0\0":
                    nul += 2
                text = data[pos:nul].decode("utf-16le")
                pos = nul + 2
            blocks.append({"kind": "string", "type": kind, "font": font, "id": string_id, "text": text,
                           "raw": data[block_start:pos], "slots": [(text_start, pos - text_start)]})
            string_id += 1
            continue
        if kind in (0x12, 0x13, 0x16, 0x17):
            font = kind in (0x13, 0x17)
            if font:
                pos += 1
            count = u16(data, pos)
            pos += 2
            texts = []
            slots = []
            for _ in range(count):
                item_start = pos
                if kind in (0x12, 0x13):
                    nul = data.index(0, pos, end)
                    texts.append(data[pos:nul].decode("latin-1"))
                    pos = nul + 1
                else:
                    nul = pos
                    while nul + 1 < end and data[nul:nul + 2] != b"\0\0":
                        nul += 2
                    texts.append(data[pos:nul].decode("utf-16le"))
                    pos = nul + 2
                slots.append((item_start, pos - item_start))
            blocks.append({"kind": "strings", "type": kind, "font": font, "id": string_id,
                           "texts": texts, "raw": data[block_start:pos], "slots": slots})
            string_id += count
            continue
        if kind == 0x20:
            pos += 4
            blocks.append({"kind": "raw", "type": kind, "id": string_id,
                           "payload": data[block_start + 1:pos], "raw": data[block_start:pos]})
            string_id += 1
            continue
        if kind == 0x21:
            count = u16(data, pos)
            pos += 2
            blocks.append({"kind": "raw", "type": kind, "id": string_id, "count": count,
                           "payload": data[block_start + 1:pos], "raw": data[block_start:pos]})
            string_id += count
            continue
        if kind == 0x22:
            count = data[pos]
            pos += 1
            blocks.append({"kind": "raw", "type": kind, "id": string_id, "count": count,
                           "payload": data[block_start + 1:pos], "raw": data[block_start:pos]})
            string_id += count
            continue
        if kind in (0x30, 0x31, 0x32):
            width = {0x30: 1, 0x31: 2, 0x32: 4}[kind]
            pos += width
            blocks.append({"kind": "raw", "type": kind, "payload": data[block_start + 1:pos],
                           "raw": data[block_start:pos]})
            continue
        raise ValueError(f"unsupported string block 0x{kind:02x} at 0x{block_start:x}")
    raise ValueError(f"string package at 0x{start:x} has no END block")


def parse_package(data: bytes, offset: int) -> dict:
    length = u32(data, offset) & 0xFFFFFF
    if data[offset + 3] != STRING_PACKAGE or length < 0x34 or offset + length > len(data):
        raise ValueError("not a string package")
    header_size = u32(data, offset + 4)
    string_info = u32(data, offset + 8)
    if header_size < 0x2E or header_size > 0x100 or string_info < header_size or string_info >= length:
        raise ValueError("invalid string package header")
    raw_lang = data[offset + 0x2E:offset + header_size].split(b"\0", 1)[0]
    if not raw_lang or not re.fullmatch(rb"[A-Za-z0-9-]+", raw_lang):
        raise ValueError("invalid language")
    blocks = parse_blocks(data, offset + string_info, offset + length)
    return {"offset": offset, "length": length, "header_size": header_size,
            "string_info": string_info, "language": raw_lang.decode("ascii"), "blocks": blocks}


def find_packages(data: bytes) -> list[dict]:
    packages = []
    for offset in range(len(data) - 0x34):
        if data[offset + 3] != STRING_PACKAGE:
            continue
        try:
            packages.append(parse_package(data, offset))
        except (ValueError, UnicodeError):
            continue
    return packages


def string_texts(package: dict) -> dict[int, str]:
    texts: dict[int, str] = {}
    for block in package["blocks"]:
        if block["kind"] == "string":
            texts[block["id"]] = block["text"]
        elif block["kind"] == "strings":
            texts.update({block["id"] + index: value
                          for index, value in enumerate(block["texts"])})
    return texts


def encode_block(block: dict, text=None) -> bytes:
    kind = block["type"]
    if block["kind"] == "end":
        return b"\0"
    if block["kind"] == "raw":
        return bytes([kind]) + block["payload"]
    if block["kind"] == "string":
        value = block["text"] if text is None else text
        prefix = bytes([kind]) + (b"\0" if block["font"] else b"")
        if kind in (SCSU, 0x11):
            return prefix + value.encode("latin-1") + b"\0"
        return prefix + value.encode("utf-16le") + b"\0\0"
    if block["kind"] == "strings":
        values = block["texts"] if text is None else text
        prefix = bytes([kind]) + (b"\0" if block["font"] else b"") + struct.pack("<H", len(values))
        if kind in (0x12, 0x13):
            return prefix + b"".join(value.encode("latin-1") + b"\0" for value in values)
        return prefix + b"".join(value.encode("utf-16le") + b"\0\0" for value in values)
    raise ValueError("unknown block")


def display_cells(text: str) -> int:
    return len(text)


def fit_display_width(text: str, original: str) -> str:
    return text + " " * max(0, display_cells(original) - display_cells(text))


def rebuild_package(data: bytes, package: dict, translations: dict[int, str], language: str,
                    preserve_width: bool = True, compact_ucs2: bool = False) -> bytes:
    lang_bytes = language.encode("ascii") + b"\0"
    header_size = max(package["header_size"], 0x2E + len(lang_bytes))
    header = bytearray(data[package["offset"]:package["offset"] + package["header_size"]])
    header.extend(b"\0" * (header_size - len(header)))
    header[0x2E:header_size] = b"\0" * (header_size - 0x2E)
    header[0x2E:0x2E + len(lang_bytes)] = lang_bytes
    struct.pack_into("<I", header, 4, header_size)
    struct.pack_into("<I", header, 8, header_size)
    body = bytearray()
    existing_ids = set()
    for block in package["blocks"]:
        if block["kind"] == "string":
            existing_ids.add(block["id"])
        elif block["kind"] == "strings":
            existing_ids.update(range(block["id"], block["id"] + len(block["texts"])))
        elif block["kind"] == "raw" and block["type"] == 0x20:
            existing_ids.add(block["id"])
        elif block["kind"] == "raw" and block["type"] in (0x21, 0x22):
            existing_ids.update(range(block["id"], block["id"] + block["count"]))
    last_id = max(existing_ids, default=0)
    unexpected = sorted(string_id for string_id in translations
                        if string_id <= last_id and string_id not in existing_ids)
    if unexpected:
        raise ValueError(f"translation IDs are not present in package: {unexpected[:12]}")
    appended_ids = sorted(string_id for string_id in translations if string_id > last_id)
    next_appended_id = last_id + 1
    for block in package["blocks"]:
        if block["kind"] == "string" and block["id"] in translations:
            value = translations[block["id"]]
            if preserve_width:
                value = fit_display_width(value, block["text"])
            body.extend(encode_block(block, value))
        elif block["kind"] == "strings":
            texts = list(block["texts"])
            changed = False
            for index in range(len(texts)):
                string_id = block["id"] + index
                if string_id in translations:
                    value = translations[string_id]
                    original = block["texts"][index]
                    texts[index] = fit_display_width(value, original) if preserve_width else value
                    changed = True
            body.extend(encode_block(block, texts) if changed else block["raw"])
        elif block["kind"] == "raw" and block["type"] in (0x21, 0x22):
            skipped = 0
            for string_id in range(block["id"], block["id"] + block["count"]):
                if string_id not in translations:
                    skipped += 1
                    continue
                while skipped:
                    count = min(skipped, 0xFFFF if block["type"] == 0x21 else 0xFF)
                    body.extend(bytes([block["type"]]) + (struct.pack("<H", count) if block["type"] == 0x21 else bytes([count])))
                    skipped -= count
                body.extend(encode_block({"kind": "string", "type": UCS2, "font": False,
                                         "text": ""}, translations[string_id]))
            while skipped:
                count = min(skipped, 0xFFFF if block["type"] == 0x21 else 0xFF)
                body.extend(bytes([block["type"]]) + (struct.pack("<H", count) if block["type"] == 0x21 else bytes([count])))
                skipped -= count
        elif block["kind"] == "end":
            for string_id in appended_ids:
                skip_count = string_id - next_appended_id
                if skip_count < 0:
                    raise ValueError(f"duplicate appended string ID: {string_id}")
                while skip_count:
                    count = min(skip_count, 0xFFFF)
                    body.extend(b"\x21" + struct.pack("<H", count))
                    skip_count -= count
                body.extend(encode_block({"kind": "string", "type": UCS2, "font": False,
                                         "text": ""}, translations[string_id]))
                next_appended_id = string_id + 1
            body.extend(block["raw"])
        else:
            body.extend(block["raw"])
    if compact_ucs2:
        parsed = parse_blocks(bytes(body), 0, len(body))
        compacted = bytearray()
        run = []

        def flush_run() -> None:
            if len(run) == 1:
                compacted.extend(run[0]["raw"])
            elif run:
                values = [block["text"] for block in run]
                compacted.extend(encode_block({"kind": "strings", "type": 0x16,
                                              "font": False, "texts": values}, values))
            run.clear()

        for block in parsed:
            if block["kind"] == "string" and block["type"] == UCS2 and not block["font"]:
                run.append(block)
            else:
                flush_run()
                compacted.extend(block["raw"])
        flush_run()
        body = compacted
    rebuilt = bytes(header) + bytes(body)
    if len(rebuilt) > package["length"]:
        raise ValueError(
            f"{language} package at 0x{package['offset']:x} needs {len(rebuilt):#x} bytes, "
            f"only {package['length']:#x} available")
    remaining = package["length"] - len(rebuilt)
    if preserve_width:
        return rebuilt + b"\0" * remaining

    # HII NewString appends before the physical END, so padding must precede it.
    if remaining == 1:
        header.append(0)
        header_size += 1
        struct.pack_into("<I", header, 4, header_size)
        struct.pack_into("<I", header, 8, header_size)
        remaining = 0
    padding = bytearray()
    if remaining % 2:
        padding.extend(b"\x21\0\0")
        remaining -= 3
    padding.extend(b"\x22\0" * (remaining // 2))
    return bytes(header) + bytes(body[:-1]) + bytes(padding) + b"\0"


def read_table(path: Path) -> dict[tuple[str, int], dict]:
    groups: dict[tuple[str, int], dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            module = row["module"].strip()
            source = int(row["source_package"].strip(), 16)
            string_id = int(row["string_id"].strip())
            translation = row["translation"]
            if translation == "":
                if row["source_text"].strip():
                    raise ValueError(f"missing translation: {module} {row['source_package']} id {string_id}")
                continue
            group = groups.setdefault((module, source), {"target": int(row["target_package"].strip(), 16)
                                                         if row["target_package"].strip() else None,
                                                         "translations": {}})
            group["translations"][string_id] = translation
    return groups


def check_placeholders(source: str, translation: str) -> None:
    patterns = [r"%(?:%|[0-9+\-#.]*[a-zA-Z](?:[A-Z]{1,2})?)", r"\{[^{}]*\}", r"\r", r"\n",
                r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b.", r"\t"]
    for pattern in patterns:
        if re.findall(pattern, source) != re.findall(pattern, translation):
            raise ValueError(f"placeholder mismatch: {source!r} -> {translation!r}")


def build(modules: list[str], table_path: Path, out_dir: Path) -> None:
    from uefi_text import console_text

    groups = read_table(table_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    for module in modules:
        source_path = Path(module)
        data = source_path.read_bytes()
        packages = find_packages(data)
        output = bytearray(data)
        changed = []
        for (table_module, source_offset), group in groups.items():
            if table_module != module or group["target"] is None:
                continue
            source_pkg = next((p for p in packages if p["offset"] == source_offset), None)
            target_pkg = next((p for p in packages if p["offset"] == group["target"]), None)
            if source_pkg is None or target_pkg is None:
                raise ValueError(f"package not found in {module}: {source_offset:#x} -> {group['target']:#x}")
            source_texts = string_texts(source_pkg)
            for string_id, translation in group["translations"].items():
                if string_id in source_texts:
                    check_placeholders(source_texts[string_id], translation)
            translations = {key: console_text(value) for key, value in group["translations"].items()}
            if target_pkg["offset"] == source_pkg["offset"]:
                rebuilt = rebuild_package(data, target_pkg, translations, source_pkg["language"],
                                          preserve_width=False)
            else:
                translations[1] = console_text("简体中文")
                rebuilt = rebuild_package(data, target_pkg, translations, "zh-CN",
                                          preserve_width=False)
            output[target_pkg["offset"]:target_pkg["offset"] + target_pkg["length"]] = rebuilt
            changed.append(target_pkg["offset"])
            next_package = next((p for p in packages if p["offset"] > source_pkg["offset"]), None)
            if next_package is not None and next_package["language"] == "fr-FR":
                localized = rebuild_package(data, next_package, translations, "zh-chs",
                                            preserve_width=False)
                start = next_package["offset"]
                output[start:start + next_package["length"]] = localized
                changed.append(start)
        target_path = out_dir / source_path.name
        target_path.write_bytes(output)
        print(f"{module} -> {target_path} ({len(changed)} string packages rewritten)")


def cmd_dump(args) -> None:
    modules = args.modules
    rows = []
    for module in modules:
        data = Path(module).read_bytes()
        packages = find_packages(data)
        for index, package in enumerate(packages):
            if package["language"] != "en-US":
                continue
            target = package
            for string_id, source_text in sorted(string_texts(package).items()):
                rows.append({"module": module, "source_package": f"0x{package['offset']:x}",
                             "target_package": f"{target['offset']:#x}",
                             "string_id": string_id, "source_text": source_text,
                             "translation": "", "note": ""})
    with Path(args.out).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["module", "source_package", "target_package",
                                                    "string_id", "source_text", "translation", "note"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} strings to {args.out}")


def cmd_check(args) -> None:
    for module in args.modules:
        data = Path(module).read_bytes()
        packages = find_packages(data)
        print(f"{module}: {len(packages)} string packages")
        for package in packages:
            texts = len(string_texts(package))
            print(f"  {package['language']:6} off=0x{package['offset']:x} len=0x{package['length']:x} strings={texts}")


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True)
    dump = sub.add_parser("dump")
    dump.add_argument("--out", required=True)
    dump.add_argument("modules", nargs="+")
    dump.set_defaults(func=cmd_dump)
    check = sub.add_parser("check")
    check.add_argument("modules", nargs="+")
    check.set_defaults(func=cmd_check)
    build_cmd = sub.add_parser("build")
    build_cmd.add_argument("--table", required=True)
    build_cmd.add_argument("--out", required=True)
    build_cmd.add_argument("modules", nargs="+")
    build_cmd.set_defaults(func=lambda a: build(a.modules, Path(a.table), Path(a.out)))
    args = parser.parse_args()
    try:
        args.func(args)
    except (ValueError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
