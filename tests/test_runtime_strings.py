import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from runtime_strings import c_string, load_translations, write_header
from uefi_text import console_text


class RuntimeStringTests(unittest.TestCase):
    def test_ambiguous_keys_and_exact_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            table = Path(directory) / "strings.csv"
            with table.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["module", "string_id", "source_text", "translation"])
                writer.writerows([
                    ["A", 2, "Confirm", "确认"],
                    ["B", 2, "Confirm", "确定"],
                    ["B", 3, "Confirm", "确认"],
                    ["B", 4, "Text ", "文本 "],
                    ["B", 5, "Text\r\nNext", "文本\r\n下一行"],
                ])
            rows, ambiguous = load_translations([table])
        self.assertEqual(ambiguous, [(2, "Confirm")])
        self.assertIn((3, "Confirm", console_text("确认")), rows)
        self.assertIn((4, "Text ", console_text("文本 ")), rows)
        self.assertIn((5, "Text\r\nNext", console_text("文本\r\n下一行")), rows)

    def test_device_list_mappings_and_header(self):
        rows, ambiguous = load_translations(sorted((ROOT / "i18n").glob("*.csv")))
        mapping = {(string_id, source): translation for string_id, source, translation in rows}
        self.assertIn((1, "English"), ambiguous)
        self.assertEqual(mapping[2, "RAM Disk Configuration"], console_text("RAM 磁盘配置"))
        self.assertEqual(mapping[3, "Press <Enter> to add/remove RAM disks."],
                         console_text("按 <Enter> 添加或移除 RAM 磁盘。"))
        self.assertNotIn((2, "RAM Disk Configuration "), mapping)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "runtime_strings.h"
            write_header(rows, output)
            header = output.read_text(encoding="ascii")
        self.assertIn("#define RUNTIME_MAX_STRING_ID 1270", header)
        self.assertIn(c_string("RAM Disk Configuration"), header)
        self.assertIn("static const UINT16 gRuntimeOffsets[]", header)


if __name__ == "__main__":
    unittest.main()
