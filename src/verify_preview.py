"""Compare the QEMU home-page text pixels with the source bitmap font."""
import json
from pathlib import Path

from PIL import Image

from unifont_bitmap import wide_rows

ROOT = Path(__file__).resolve().parent.parent
image = Image.open(ROOT / "docs/previews/umaf-main.png").convert("RGB")
labels = [
    ("选择语言", 264, 238),
    ("设备管理器", 264, 276),
    ("启动管理器", 264, 295),
    ("启动维护管理器", 264, 314),
    ("继续", 264, 352),
    ("重置", 264, 371),
    ("此选项用于更改当前系统的语言", 800, 238),
]
results = []
for label, x, y in labels:
    color = (0, 0, 152) if x == 800 else (0, 0, 0)
    for index, char in enumerate(label):
        left, right = wide_rows(ord(char))
        for row in range(19):
            bits = (left[row] << 8) | right[row]
            for column in range(16):
                actual = image.getpixel((x + index * 16 + column, y + row)) == color
                expected = bool(bits & (1 << (15 - column)))
                if actual != expected:
                    raise ValueError(f"Pixel mismatch: {label!r}, U+{ord(char):04X}, row={row}, column={column}")
    results.append({"label": label, "exact_pixel_match": [[x, y]]})
report = ROOT / "docs/validation/font-pixels.json"
report.parent.mkdir(parents=True, exist_ok=True)
report.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Verified {len(results)} home-page labels against the source bitmap font")
