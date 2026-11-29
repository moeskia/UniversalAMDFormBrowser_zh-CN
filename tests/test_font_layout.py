import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from patch_bios_font import make_wide_glyphs, parse_font_package, read_needed_glyphs
from mkfont import UEFI_UI_GLYPHS
from unifont_bitmap import TOP_PADDING, load_glyphs, narrow_rows


class FontLayoutTests(unittest.TestCase):
    def check_wide_record(self, codepoint, record):
        source = load_glyphs()[codepoint]
        rows = ([int.from_bytes(source[y:y + 2], "big") for y in range(0, 32, 2)]
                if len(source) == 32 else [value << 4 for value in source])
        rows = [0] * TOP_PADDING + rows + [0] * (3 - TOP_PADDING)
        decoded = [(left << 8) | right for left, right in zip(record[3:22], record[22:41])]
        self.assertEqual(len(record), 44)
        self.assertEqual(int.from_bytes(record[:2], "little"), codepoint)
        self.assertEqual(decoded, rows, f"U+{codepoint:04X}")
        self.assertEqual(record[41:44], bytes(3))

    def test_preview_package(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "font.c"
            tables = sorted((ROOT / "i18n").glob("*.csv"))
            subprocess.run([sys.executable, str(ROOT / "src/mkfont.py"), "--table",
                            *map(str, tables), "--out", str(output)],
                           check=True, capture_output=True)
            package = bytes(int(value, 16) for value in
                            re.findall(r"0x([0-9a-f]{2})", output.read_text(encoding="utf-8")))
        narrow_count, _, narrow, wide = parse_font_package(package)
        narrow_codepoints = set()
        for start in range(0, len(narrow), 22):
            codepoint = int.from_bytes(narrow[start:start + 2], "little")
            narrow_codepoints.add(codepoint)
            self.assertEqual(narrow[start + 3:start + 22], narrow_rows(codepoint))
            self.assertEqual(len(load_glyphs()[codepoint]), 16)
        self.assertEqual(narrow_count, len(narrow_codepoints))
        self.assertTrue(set(range(0x20, 0x7F)) <= narrow_codepoints)
        self.assertTrue(UEFI_UI_GLYPHS <= narrow_codepoints)
        self.assertTrue(read_needed_glyphs(tables) <= narrow_codepoints | wide.keys())
        for codepoint, record in wide.items():
            self.assertEqual(record[2], 0x02)
            self.assertEqual(len(load_glyphs()[codepoint]), 32)
            self.check_wide_record(codepoint, record)

    def test_console_graphics_cells(self):
        for char in "─│┌┐└┘╔╗╚╝═║█░▲►▼◄←↑→↓":
            self.assertIn(ord(char), UEFI_UI_GLYPHS)
            self.assertEqual(len(narrow_rows(ord(char))), 19)
        self.assertEqual(narrow_rows(ord("│")), bytes([0x08]) * 19)
        self.assertEqual(narrow_rows(ord("█")), bytes([0xFF]) * 19)
        self.assertEqual(narrow_rows(ord("░")), bytes([0x22, 0x88]) * 9 + bytes([0x22]))

    def test_native_required_glyphs(self):
        required = read_needed_glyphs(sorted((ROOT / "i18n").glob("*.csv")))
        for codepoint, record in make_wide_glyphs(required).items():
            self.check_wide_record(codepoint, record)


if __name__ == "__main__":
    unittest.main()
