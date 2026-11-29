from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import patch_display_width as patch


class DisplayWidthPatchTests(unittest.TestCase):
    def test_umaf_changes_only_the_four_byte_width_instruction(self):
        source = b"prefix" + patch.UMAF_BEFORE + b"suffix"
        result = patch.patch_display_width(source)
        offset = len(b"prefix") + 12
        self.assertEqual(result[offset:offset + 4], bytes.fromhex("4d8d242f"))
        self.assertEqual(result[:offset], source[:offset])
        self.assertEqual(result[offset + 4:], source[offset + 4:])
        self.assertEqual(len(result), len(source))

    def test_ovmf_preserves_multiply_and_padding_instructions(self):
        source = b"prefix" + patch.OVMF_BEFORE + b"suffix"
        result = patch.patch_display_width(source)
        start = len(b"prefix")
        self.assertEqual(result[start + 8:start + 13], bytes.fromhex("4c8be79090"))
        self.assertEqual(result[start + 13:start + 17], source[start + 13:start + 17])
        self.assertEqual(result[start + 17:start + 20], bytes.fromhex("4d01fc"))
        self.assertEqual(result[:start + 8], source[:start + 8])
        self.assertEqual(result[start + 20:], source[start + 20:])
        self.assertEqual(len(result), len(source))

    def test_rejects_unknown_duplicate_mixed_and_already_patched_inputs(self):
        for data in (b"unknown", patch.UMAF_BEFORE * 2, patch.OVMF_BEFORE * 2,
                     patch.UMAF_BEFORE + patch.OVMF_BEFORE,
                     patch.UMAF_AFTER, patch.OVMF_AFTER,
                     patch.UMAF_BEFORE[:-1] + b"!"):
            with self.subTest(data=data.hex()):
                with self.assertRaises(ValueError):
                    patch.patch_display_width(data)

    @unittest.skipUnless((Path(__file__).resolve().parents[1] / "inputs/umaf/DisplayEngine.efi").is_file(),
                         "original UMAF input is not installed")
    def test_original_umaf_input_patch_is_exact(self):
        source = (Path(__file__).resolve().parents[1] / "inputs/umaf/DisplayEngine.efi").read_bytes()
        result = patch.patch_display_width(source)
        self.assertEqual(result, source[:0x9FD7] + bytes.fromhex("4d8d242f") + source[0x9FDB:])


if __name__ == "__main__":
    unittest.main()
