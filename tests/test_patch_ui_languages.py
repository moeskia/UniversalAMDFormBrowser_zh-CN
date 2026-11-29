import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import patch_ui_languages as patch


def fixture():
    data = bytearray(0x27CC0)
    data[:2] = b"MZ"
    data[patch.MENU_OFFSET:patch.MENU_OFFSET + len(patch.MENU_BEFORE)] = patch.MENU_BEFORE
    data[patch.LANGUAGES_OFFSET:patch.LANGUAGES_OFFSET + len(patch.LANGUAGES_BEFORE)] = (
        patch.LANGUAGES_BEFORE)
    data[-9:] = b"UNCHANGED"
    return bytes(data)


class LanguageMenuTests(unittest.TestCase):
    def assert_only_two_regions_changed(self, original):
        result = patch.patch_ui_languages(original)
        expected = bytearray(original)
        expected[0x7F85:0x7F8A] = bytes.fromhex("0f1f440000")
        expected[0x1DC70:0x1DC82] = b"zh-chs" + bytes(12)
        self.assertEqual(result, expected)
        self.assertEqual(len(result), len(original))
        self.assertEqual(result[patch.CACHE_OFFSET:patch.CACHE_OFFSET + 8], bytes(8))
        return result

    def test_only_call_and_literal_change(self):
        result = self.assert_only_two_regions_changed(fixture())
        self.assertEqual(result[0x7F96:0x7F98], bytes.fromhex("754e"))
        self.assertEqual(result[0x1DC70:].split(b"\0", 1)[0], b"zh-chs")

    def test_unknown_duplicate_shifted_or_missing_signatures_are_rejected(self):
        original = fixture()
        bad_code = bytearray(original)
        bad_code[patch.MENU_OFFSET] ^= 1
        bad_list = bytearray(original)
        bad_list[patch.LANGUAGES_OFFSET] ^= 1
        shifted_code = bytearray(original)
        shifted_code[patch.MENU_OFFSET] = 0
        shifted_code.extend(patch.MENU_BEFORE)
        shifted_list = bytearray(original)
        shifted_list[patch.LANGUAGES_OFFSET] = 0
        shifted_list.extend(patch.LANGUAGES_BEFORE)
        bad_cache = bytearray(original)
        bad_cache[patch.CACHE_OFFSET] = 1
        for data in (b"", bad_code, bad_list, shifted_code, shifted_list, bad_cache,
                     original + patch.MENU_BEFORE, original + patch.LANGUAGES_BEFORE,
                     original[:patch.CACHE_OFFSET]):
            with self.subTest(length=len(data), tail=bytes(data[-20:]).hex()):
                with self.assertRaises(ValueError):
                    patch.patch_ui_languages(bytes(data))

    def test_patched_and_partial_inputs_are_rejected(self):
        original = fixture()
        code_only = bytearray(original)
        code_only[0x7F85:0x7F8A] = bytes.fromhex("0f1f440000")
        list_only = bytearray(original)
        list_only[0x1DC70:0x1DC82] = b"zh-chs" + bytes(12)
        for data in (patch.patch_ui_languages(original), code_only, list_only):
            with self.subTest(data=bytes(data[0x7F85:0x7F8A]).hex()):
                with self.assertRaises(ValueError):
                    patch.patch_ui_languages(bytes(data))

    def test_original_umaf_input(self):
        source = ROOT / "inputs" / "umaf" / "UiApp.efi"
        if not source.is_file():
            self.skipTest("original UMAF input is not included in the repository")
        original = source.read_bytes()
        self.assertEqual(len(original), 163008)
        self.assert_only_two_regions_changed(original)


if __name__ == "__main__":
    unittest.main()
