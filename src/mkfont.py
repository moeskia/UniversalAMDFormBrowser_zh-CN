"""从 GNU Unifont 原生点阵生成 HII 窄字形和宽字形包。

ASCII 使用 8×16 点阵，非 ASCII 使用 16×16 点阵，均不缩放。
字符集 = ASCII 0x20-0x7E + i18n/zh-CN.csv 中出现的全部非 ASCII 字符 + U+FFFD。

用法：python src/mkfont.py --table i18n/zh-CN.csv --out build/font_pkg.c
"""
import argparse
import csv
from pathlib import Path

from unifont_bitmap import narrow_rows, wide_rows


def load_charset(tables: list[Path]) -> list[str]:
    order: list[str] = []
    for table in tables:
        with table.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.reader(handle):
                for cell in row:
                    for ch in cell:
                        if 0x7E < ord(ch) <= 0xFFFF and ch not in order:
                            order.append(ch)
    return [chr(c) for c in range(0x20, 0x7F)] + order + ["\ufffd"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--table", required=True, nargs="+")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    chars = load_charset([Path(table) for table in args.table])

    # EFI_NARROW_GLYPH: UnicodeWeight(2) + Attributes(1) + GlyphCol1[19]，无 Pad
    narrow_chars = [ch for ch in chars if ord(ch) <= 0x7E]
    # EFI HII Simple Fonts 查找按 UnicodeWeight 有序；保持中文字形表可二分查找。
    wide_chars = sorted((ch for ch in chars if ord(ch) > 0x7E), key=ord)
    narrow = b"".join(ord(ch).to_bytes(2, "little") + b"\0" + narrow_rows(ord(ch)) for ch in narrow_chars)

    def wide_glyph(ch: str) -> bytes:
        left, right = wide_rows(ord(ch))
        # EFI_WIDE_GLYPH 的三字节 Pad 在位图末尾，不能放到 Attributes 后。
        return ord(ch).to_bytes(2, "little") + b"\0" + left + right + b"\0" * 3

    wide = b"".join(wide_glyph(ch) for ch in wide_chars)
    total = 8 + len(narrow) + len(wide)
    # 包头是单个 32 位字段：Length:24 | Type:8
    data = (total.to_bytes(4, "little")[:3] + bytes([0x07]) +
            len(narrow_chars).to_bytes(2, "little") + len(wide_chars).to_bytes(2, "little") + narrow + wide)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        handle.write(f"const unsigned char g_simple_font_pkg[{len(data)}] = {{\n")
        for i in range(0, len(data), 16):
            handle.write("    " + ",".join("0x%02x" % b for b in data[i:i + 16]) + ",\n")
        handle.write("};\n")
        handle.write(f"const unsigned int g_simple_font_pkg_len = {len(data)};\n")
    print(f"{out}: {len(narrow_chars)} narrow, {len(wide_chars)} wide Unifont bitmap glyphs, {len(data)} bytes")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
