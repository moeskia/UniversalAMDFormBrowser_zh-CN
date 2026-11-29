import csv
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import hii_strings as hii
from uefi_text import console_text


def make_package():
    language = b"en-US\0"
    header_size = 0x2E + len(language)
    header = bytearray(header_size)
    struct.pack_into("<III", header, 0, 0x04000200, header_size, header_size)
    header[0x2E:] = language
    body = (b"\x14" + "English\0".encode("utf-16le") +
            b"\x21\x02\x00" +
            b"\x14" + "Unchanged\0".encode("utf-16le") + b"\0")
    data = bytes(header) + body
    return data + bytes(512 - len(data))


class ConsoleStringTests(unittest.TestCase):
    def assert_end_at_package_boundary(self, package):
        end_offset = package["string_info"] + sum(
            len(block["raw"]) for block in package["blocks"][:-1]
        )
        self.assertEqual(end_offset, package["length"] - 1)

    def test_console_padding_keeps_end_at_boundary(self):
        original = make_package()
        package = hii.parse_package(original, 0)
        used = package["string_info"] + sum(len(block["raw"]) for block in package["blocks"])
        for spare in (0, 1, 2, 3, 18, 19):
            with self.subTest(spare=spare):
                source = bytearray(original[:used] + bytes(spare))
                struct.pack_into("<I", source, 0, 0x04000000 | len(source))
                parsed = hii.parse_package(source, 0)
                rebuilt = hii.rebuild_package(source, parsed, {}, "en-US", preserve_width=False)
                result = hii.parse_package(rebuilt, 0)
                self.assertEqual(len(rebuilt), len(source))
                self.assertEqual(hii.string_texts(result), hii.string_texts(parsed))
                self.assert_end_at_package_boundary(result)
                if spare == 0:
                    self.assertEqual(rebuilt, source)
                if spare == 1:
                    self.assertEqual(result["header_size"], parsed["header_size"] + 1)
                self.assertEqual(hii.rebuild_package(source, parsed, {}, "en-US"), source)

    def test_rebuild_preserves_size_ids_and_language(self):
        original = make_package()
        package = hii.parse_package(original, 0)
        translations = {
            1: console_text("简体中文"),
            3: console_text("菜单 A"),
            7: console_text("设置 B"),
        }
        rebuilt = hii.rebuild_package(
            original, package, translations, "zh-chs",
            preserve_width=False, compact_ucs2=True,
        )
        self.assertEqual(len(rebuilt), len(original))
        parsed = hii.parse_package(rebuilt, 0)
        self.assertEqual(parsed["language"], "zh-chs")
        self.assertEqual(parsed["length"], package["length"])
        self.assert_end_at_package_boundary(parsed)
        self.assertEqual(hii.string_texts(parsed), {
            1: translations[1], 3: translations[3],
            4: "Unchanged", 7: translations[7],
        })
        self.assertEqual(original, make_package())

    def test_rebuild_rejects_overflow(self):
        original = make_package()
        with self.assertRaises(ValueError):
            hii.rebuild_package(
                original, hii.parse_package(original, 0),
                {1: console_text("中文" * 300)}, "zh-chs",
                preserve_width=False, compact_ucs2=True,
            )

    def test_usb_build_adds_platform_language_in_existing_slot(self):
        english = make_package()
        french = hii.rebuild_package(
            english, hii.parse_package(english, 0), {}, "fr-FR",
            preserve_width=False,
        )
        prefix = b"MZ" + bytes(14)
        original = prefix + english + french + b"UNCHANGED"
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "UiApp.efi"
            source.write_bytes(original)
            table = Path(directory) / "strings.csv"
            with table.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["module", "source_package", "target_package",
                                 "string_id", "source_text", "translation"])
                for string_id, text, translated in ((1, "English", "简体中文"),
                                                    (4, "Unchanged", "设置")):
                    writer.writerow([str(source), "0x10", "0x10", string_id, text, translated])
            output = Path(directory) / "output"
            hii.build([str(source)], table, output)
            result = (output / source.name).read_bytes()
        self.assertEqual(len(result), len(original))
        self.assertEqual(result[:16], prefix)
        self.assertTrue(result.endswith(b"UNCHANGED"))
        packages = hii.find_packages(result)
        self.assertEqual([p["language"] for p in packages], ["en-US", "zh-chs"])
        self.assertEqual([p["offset"] for p in packages], [16, 528])
        for package in packages:
            self.assertEqual(hii.string_texts(package), {
                1: console_text("简体中文"), 4: console_text("设置"),
            })

    def test_usb_build_does_not_duplicate_legacy_language_slots(self):
        english = make_package()
        package = hii.parse_package(english, 0)
        slots = [hii.rebuild_package(english, package, {}, language, preserve_width=False)
                 for language in ("en-US", "fr-FR", "en", "fr")]
        prefix = b"MZ" + bytes(10) + (4 + sum(map(len, slots))).to_bytes(4, "little")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "UiApp.efi"
            source.write_bytes(prefix + b"".join(slots))
            table = Path(directory) / "strings.csv"
            with table.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["module", "source_package", "target_package",
                                 "string_id", "source_text", "translation"])
                for offset in (16, 1040):
                    writer.writerow([str(source), hex(offset), hex(offset),
                                     1, "English", "简体中文"])
            output = Path(directory) / "output"
            hii.build([str(source)], table, output)
            result = (output / source.name).read_bytes()
        languages = [p["language"] for p in hii.find_packages(result)]
        self.assertEqual(languages, ["en-US", "zh-chs", "en", "fr"])
        self.assertEqual(len(languages), len(set(languages)))
        self.assertEqual(len(result), len(prefix) + sum(map(len, slots)))
        self.assertEqual(result[-512:], slots[-1])


if __name__ == "__main__":
    unittest.main()
