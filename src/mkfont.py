"""从 GNU Unifont 原生点阵生成 HII 窄字形和宽字形包。

按 Unifont 原生宽度保留 8×16 / 16×16 点阵，不缩放。
字符集包含 ASCII、UEFI 必需图形字符、所给翻译表的译文和 U+FFFD。

用法：python src/mkfont.py --table i18n/zh-CN.csv --out build/font_pkg.c
"""
import argparse
import csv
from pathlib import Path

from unifont_bitmap import load_glyphs, narrow_rows, wide_rows


# UEFI SimpleTextOut.h 中要求支持的框线、块图元、三角和箭头。
UEFI_UI_GLYPHS = {
    0x2500, 0x2502, 0x250C, 0x2510, 0x2514, 0x2518, 0x251C, 0x2524, 0x252C, 0x2534, 0x253C,
    *range(0x2550, 0x256D), 0x2588, 0x2591, 0x25B2, 0x25BA, 0x25BC, 0x25C4,
    0x2190, 0x2191, 0x2192, 0x2193,
}


def load_charset(tables: list[Path]) -> list[str]:
    codepoints = set(range(0x20, 0x7F)) | UEFI_UI_GLYPHS | {0xFFFD}
    for table in tables:
        with table.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                for ch in row["translation"]:
                    codepoint = ord(ch)
                    if codepoint > 0x7F:
                        if codepoint > 0xFFFF or 0xD800 <= codepoint <= 0xDFFF:
                            raise ValueError(f"font package only supports BMP code points: U+{codepoint:04X}")
                        codepoints.add(codepoint)
    return [chr(codepoint) for codepoint in sorted(codepoints)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--table", required=True, nargs="+")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    chars = load_charset([Path(table) for table in args.table])

    # EFI_NARROW_GLYPH: UnicodeWeight(2) + Attributes(1) + GlyphCol1[19]，无 Pad
    glyphs = load_glyphs()
    narrow_chars = [ch for ch in chars if len(glyphs[ord(ch)]) == 16]
    # EFI HII Simple Fonts 查找按 UnicodeWeight 有序；保持中文字形表可二分查找。
    wide_chars = [ch for ch in chars if len(glyphs[ord(ch)]) == 32]
    narrow = b"".join(ord(ch).to_bytes(2, "little") + b"\0" + narrow_rows(ord(ch)) for ch in narrow_chars)

    def wide_glyph(ch: str) -> bytes:
        left, right = wide_rows(ord(ch))
        # EFI_WIDE_GLYPH 的三字节 Pad 在位图末尾，不能放到 Attributes 后。
        return ord(ch).to_bytes(2, "little") + b"\x02" + left + right + b"\0" * 3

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
