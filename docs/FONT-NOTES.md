# QEMU 中文预览：字体与字符串排查结论

记录时间：2026-11-28。**当前状态：`dist/zh-CN` 在 QEMU/OVMF 真实画面中完整显示中文，
无 `!`/`?` 占位符。** 字体来源为 GNU Unifont 18.0.01 的原生点阵字形。

## 当前实现

1. **保留 HII 字符串 ID**：`SIBT_STRINGS_UCS2` 块逐项替换，未修改的块原样保留；
   新增的表单引用 ID 使用 `SKIP2` 填充间隔。Setup 还会把连续无字体 UCS-2 单项块
   合并为标准多字符串块，以便在固定包长内容纳新增字符串。

2. **使用正确宽度字形**：ASCII 使用 8×16 单色点阵，中文使用 16×16 单色点阵，并置入 8×19/16×19 UEFI 字格。
   字符串包只在较短译文后补空格保持原有字符数；该填充不会压窄中文字形。

QEMU/OVMF 首页截图已确认中文选项、说明和底部帮助栏均可见，字符为正常全角宽度，
没有 `!` 占位或截断。固件原生字体包也以 16×19 宽字形保存全部 888 个所需非 ASCII 字符。

## 已达成（QEMU 真实画面验证）

`dist/zh-CN` 启动后的首页：

```
选择语言    ‹简体中文›    此选项用于更改当前系统的语言
▶ 设备管理器
▶ 启动管理器
▶ 启动维护管理器
继续
重置
```

无 `!`、无换行、无截断。验证方式：headless QEMU + monitor `screendump` 抓帧并目视检查；
底部帮助包也由预览脚本替换。

## 已验证的二进制格式

`EFI_HII_PACKAGE_HEADER` 是**单个 32 位字段**：`Length : 24`（低）| `Type : 8`（高）。

- 简单字体包头 = 8 字节（包头 4 + `NumberOfNarrowGlyphs` 2 + `NumberOfWideGlyphs` 2）。
- `EFI_NARROW_GLYPH` = 22 字节（`UnicodeWeight(2) + Attributes(1) + GlyphCol1[19]`，**无 Pad**）；
  `EFI_WIDE_GLYPH` = 44 字节：`UnicodeWeight(2) + Attributes(1) + GlyphCol1[19] + GlyphCol2[19] + Pad[3]`。
  左右位图分别从偏移 3、22 开始，末尾偏移 41 的 3 字节填充必须为零。将填充放到位图前会造成残点、缺笔和垂直错位。
- 字形每字节表示**一行**，`bit7` 为最左像素。
- 包列表 END = `0xDF000004`。
- 完整字体包：`Header(4) HdrSize(4) GlyphBlockOffset(4) Cell(10) FontStyle(4) FontName[]`，
  字形块 `GIBT_SKIP2(0x21)+UINT16`、`GIBT_GLYPH(0x10)+Cell+位图`、`GIBT_END(0x00)`。

按 12 字节包头或独立 END 字段实现会让固件在 `NewPackageList` 内死循环。

## 字形宽度

ASCII 使用 8×16 点阵并放入 8×19 窄字格；中文使用 16×16 点阵并放入 16×19 宽字格。
中文保持完整的双单元显示宽度，不做横向或纵向缩放。

## 当前字体来源

- 源字形：`assets/unifont-18.0.01.hex.gz`；ASCII 直接读取 8×16 位图，中文直接读取 16×16 位图。
- 字形单元：顶部留 1 行空白、底部留 2 行空白；位图不缩放、不抗锯齿。
- 字符集：预览字体由 `i18n/zh-CN.csv` 自动生成；BIOS 原生字体覆盖全部翻译表需要的 888 个非 ASCII 字符。
- 字体许可与嵌入条款见 `docs/FONT-LICENSE-Unifont.txt`。

## 交付实现：字体注入启动器

`dist/zh-CN/EFI/Boot/Bootx64.efi` 是 `src/wrap.c` 编译出的包装器，不修改任何 UMAF 模块：

1. `HiiDatabase->ListPackageLists(EFI_HII_PACKAGE_SIMPLE_FONTS)` 枚举现有 simple font 包列表；
2. `RemovePackageList` 逐个移除（控制台在 DXE 阶段注册的 ASCII-only 字体包）；
3. `NewPackageList` 注册 ASCII 8×19 窄字形与 CJK 16×19 宽字形；
4. 从 **FAT 根目录** 读取 `BootCore.efi`，`LoadImage` + `StartImage` 链式启动原启动器。

`BootCore.efi` 必须在 FAT 根目录（包装器按 `L"BootCore.efi"` 打开），
放在 `EFI\Boot\` 下会加载失败并回退到 UEFI Shell。

日常重建走 `pwsh -File src/build.ps1`，它会完成 UMAF 字符串包、字体包、包装器、BIOS 镜像与两类成品的哈希清单。脚本使用 MinGW-w64 GCC 直接产出 PE32+ EFI，并自动将中间产物放到临时目录，避免中文工作路径的输出问题。GNU-EFI 头文件默认从 PATH 中 GCC 所在的 MSYS2 根目录推导；其他安装位置可用 `-EfiIncludePath` 指定包含 `efi.h` 的目录。

## 验证工具（`src/`）

- `mkfont.py`：生成预览字体包，字符集从翻译表推导并区分窄/宽字形。
- `wrap.c`：字体注入包装器（即交付的 `Bootx64.efi`）。
- `capture.ps1`：把 `dist/zh-CN` 完整复制到临时 FAT、应用断言入口补丁，
  headless 启动 QEMU 并密集 `screendump` 抓帧。
- `verify_preview.py`：针对当前 1280×800 首页布局，将 7 处菜单/说明与源点阵逐像素比对，结果写入 `docs/validation/font-pixels.json`。

当前预览位于 `docs/previews/umaf-main.png` 和 `umaf-detail.png`。旧截图、字体候选图和识别实验均已随整理前完整快照归档。

## 已知限制

- QEMU/OVMF 不含 AMD CBS/PBS 菜单，通用界面验证不能代替实机验收。
- 预览脚本会临时把 `UiApp.efi` 偏移 `0x4EA` 的 `0x80` 改成 `0xC3`（跳过调试断言），
  只作用于临时副本，不改磁盘上的文件。
- `dist/zh-CN` 中 `UiApp.efi`/`DisplayEngine.efi` 的译文含尾随空格填充，属有意设计（保证列宽），
  不要当作多余空格清理。
