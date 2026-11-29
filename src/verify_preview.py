"""Compare QEMU text and console graphics with the source bitmap font."""
import json
from pathlib import Path

from PIL import Image

from unifont_bitmap import load_glyphs, narrow_rows, wide_rows

ROOT = Path(__file__).resolve().parent.parent
BLACK = (0, 0, 0)
BLUE = (0, 0, 152)
WHITE = (255, 255, 255)
pages = {name: Image.open(ROOT / f"docs/previews/umaf-{name}.png").convert("RGB")
         for name in ("main", "language", "device-manager", "ram-disk", "continue")}
labels = {
    "main": [
        ("选择语言", 264, 238, BLACK),
        ("<简体中文>", 528, 238, (152, 152, 152)),
        ("设备管理器", 264, 276, BLACK),
        ("启动管理器", 264, 295, BLACK),
        ("启动维护管理器", 264, 314, BLACK),
        ("继续", 264, 352, BLACK),
        ("重置", 264, 371, BLACK),
        ("此选项用于更改当前系统的语言", 800, 238, BLUE),
        ("►", 248, 276, BLACK),
    ],
    "language": [
        ("简体中文", 600, 390, WHITE),
        ("┌", 584, 371, (152, 152, 152)),
        ("┐", 680, 371, (152, 152, 152)),
        ("└", 584, 409, (152, 152, 152)),
        ("┘", 680, 409, (152, 152, 152)),
    ],
    "continue": [("继续", 264, 352, (152, 152, 152))],
    "device-manager": [
        ("设备管理器", 592, 124, WHITE),
        ("设备列表", 264, 181, BLUE),
        ("RAM 磁盘配置", 264, 238, BLACK),
        ("TLS 身份验证配置", 264, 257, BLACK),
        ("按 ESC 退出。", 264, 352, BLUE),
        ("►", 248, 200, BLACK),
        ("┌", 240, 105, WHITE),
        ("┐", 1032, 105, WHITE),
        ("└", 240, 143, WHITE),
        ("┘", 1032, 143, WHITE),
        ("Esc=退出", 768, 637, (152, 152, 152)),
    ],
    "ram-disk": [
        ("RAM 磁盘配置", 264, 238, (152, 152, 152)),
        ("按 <Enter> 添加或移除 RAM", 800, 181, BLUE),
        ("磁盘。", 800, 200, BLUE),
        ("Esc=退出", 768, 637, (152, 152, 152)),
    ],
}
results = []
for page, checks in labels.items():
    image = pages[page]
    for label, x, y, color in checks:
        offset = 0
        for char in label:
            codepoint = ord(char)
            if len(load_glyphs()[codepoint]) == 16:
                rows, width = narrow_rows(codepoint), 8
            else:
                left, right = wide_rows(codepoint)
                rows, width = [(a << 8) | b for a, b in zip(left, right)], 16
            for row, bits in enumerate(rows):
                for column in range(width):
                    actual = image.getpixel((x + offset + column, y + row)) == color
                    expected = bool(bits & (1 << (width - 1 - column)))
                    if actual != expected:
                        raise ValueError(f"Pixel mismatch: {page}, {label!r}, U+{codepoint:04X}, row={row}, column={column}")
            offset += width
        results.append({"page": page, "label": label, "exact_pixel_match": [[x, y]]})
report = ROOT / "docs/validation/font-pixels.json"
report.parent.mkdir(parents=True, exist_ok=True)
report.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(f"Verified {len(results)} text/graphics samples across {len(pages)} QEMU pages")
