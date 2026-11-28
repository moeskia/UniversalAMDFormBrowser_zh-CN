# UniversalAMDFormBrowser_zh-CN

Universal AMD Form Browser（UMAF）简体中文汉化、UEFI 点阵字体修复与指定固件的重建工具。

Chinese localization and native bitmap font fixes for UMAF, with firmware patch scripts for the exact M6501RMAS.313 input documented below.

[![Checks](https://github.com/moeskia/UniversalAMDFormBrowser_zh-CN/actions/workflows/checks.yml/badge.svg)](https://github.com/moeskia/UniversalAMDFormBrowser_zh-CN/actions/workflows/checks.yml)

**当前阶段：公开源码与 QEMU/OVMF 预览，尚未进行实体设备启动或刷写验证。** 仓库名中的 Universal 沿用 UMAF 名称，不表示固件补丁适用于所有 AMD 设备。

![UMAF 简体中文首页，QEMU/OVMF 实际抓帧](docs/previews/umaf-main.png)

[查看字体局部放大图](docs/previews/umaf-detail.png) · [字体实现说明](docs/FONT-NOTES.md) · [更新记录](CHANGELOG.md) · [第三方来源与许可](THIRD_PARTY_NOTICES.md)

## 提供什么

本工程保留两条独立的本地构建流程：

| 产物 | 内容 | 适用范围 |
| --- | --- | --- |
| UMAF 中文启动包 | 通用界面译文、字体注入启动器、QEMU 预览入口 | 文档指定的原版 UMAF 输入；预览不包含实体机 CBS/PBS 菜单 |
| 中文 BIOS 镜像 | HII/固定 PE 字符串及原生字体替换，生成 `.313` 和 `.rom` | 仅针对哈希完全一致的 `M6501RMAS.313`，不能直接套用到其他机型或版本 |

公开仓库包含源码、翻译表、字体源、测试和截图。**原始 BIOS、原版 EFI 模块、本地生成的 `dist/` 以及旧实现归档均不上传 Git。** 克隆后须按 [输入文件说明](inputs/README.md) 自行准备输入。当前没有随仓库附带可直接刷写的固件或预编译启动包。

## 已实现

- 通用界面：从原始模块重建 7 个 UiApp 和 2 个 DisplayEngine HII 字符串包，保留字符串 ID、包长度和模块大小。
- 指定 BIOS：修改 3 个固件卷内的 30 个 HII 包和 199 条固定长度 PE 界面字符串，翻译表覆盖 CBS、PBS、Setup、AOD、PCI、网络、诊断和恢复等模块。
- 原生点阵字体：GNU Unifont 18.0.01，ASCII 使用 8×16、中文使用 16×16 点阵，置入 8×19 / 16×19 UEFI 字格；顶部留 1 行、底部留 2 行，不缩放、不抗锯齿。
- 字形布局修复：`EFI_WIDE_GLYPH` 的左右位图从偏移 3、22 开始，末尾偏移 41 的 3 字节才是填充。修复了旧布局导致的缺笔、残点和文字下移。
- 字形覆盖：预览字体为 95 个窄字形、260 个宽字形；原生 BIOS 字体覆盖译文所需的 888 个非 ASCII 字符，保持原包 299 个窄字形、1244 个宽字形的容量。

`i18n/` 共 49 个 CSV、5354 条数据行，包含空白项和不同包中的重复文本，不能理解为 5354 条独立译文。技术缩写、单位、变量及格式占位符按用途保留。

## 快速开始：只检查源码与截图

这一步不需要 BIOS、EFI 输入、GCC 或 QEMU。需要 Python 3.12：

```powershell
git clone https://github.com/moeskia/UniversalAMDFormBrowser_zh-CN.git
cd UniversalAMDFormBrowser_zh-CN
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python src/verify_preview.py
```

两项回归测试检查预览字体包与全部所需原生字形的记录布局、位图和末尾零填充。像素校验将已提交截图中 7 处首页菜单/说明与源点阵比较，结果保存在 [font-pixels.json](docs/validation/font-pixels.json)。它验证当前截图，重新运行 QEMU 抓图后才能验证新构建的显示结果。

GitHub Actions 执行上述 Python 检查，不执行私有输入的完整固件构建，也不启动或刷写设备。

## 本地完整构建

### 环境

- Windows、PowerShell 7 或 Windows PowerShell 5.1。脚本保留 UTF-8 BOM 以兼容 5.1。
- Python 3.12 与 `requirements.txt` 中固定版本的依赖。
- MSYS2 MinGW-w64 的 x86_64 GCC，以及 GNU-EFI 头文件；`python`、`gcc.exe` 放入 PATH。
- QEMU x86_64 与匹配的 `OVMF_CODE_4M.fd`、`OVMF_VARS_4M.fd`，仅预览/抓帧需要。

本机完成验证的版本为 Python 3.12.11、PowerShell 7.6.9 / Windows PowerShell 5.1、GCC 16.2.0、QEMU 11.1.3、`uefi_firmware==1.17`、`Pillow==11.3.0`。这是测试环境记录，不是最低版本承诺。固件处理依赖 `uefi_firmware` 1.17 的内部对象结构。

### 准备输入

按 [inputs/README.md](inputs/README.md) 放置 5 个原始文件：

```text
inputs/
├─ bios/M6501RMAS.313
├─ umaf/UiApp.efi
├─ umaf/DisplayEngine.efi
├─ umaf/SetupBrowser.efi
├─ umaf/EFI/Boot/Bootx64.efi
└─ SHA256SUMS.txt
```

UMAF 输入已与上游固定提交中的普通版 ZIP 逐文件核对。BIOS 输入以 [SHA-256 清单](inputs/SHA256SUMS.txt) 为准；文件名相同不代表内容相同。脚本不会下载这些二进制，也不会覆盖原始输入。

### 构建命令

在仓库根目录运行：

```powershell
python -m pip install -r requirements.txt
pwsh -NoProfile -File src/build.ps1
```

GNU-EFI 头文件默认从 PATH 中的 GCC 所在 MSYS2 安装根目录推导。非标准位置可显式指定：

```powershell
pwsh -NoProfile -File src/build.ps1 -EfiIncludePath 'C:/msys64/usr/include/efi'
```

脚本先验证所有输入的 SHA-256，再构建字符串包、字体和 EFI 包装器，最后生成 BIOS 镜像及两类产物的独立哈希清单。GCC 的中间产物放在临时目录，避免中文工作路径下的输出问题。

输出位置：

```text
dist/
├─ zh-CN/
│  ├─ EFI/Boot/Bootx64.efi   点阵字体注入包装器
│  ├─ BootCore.efi          原版 UMAF 启动器
│  ├─ UiApp.efi / DisplayEngine.efi / SetupBrowser.efi
│  ├─ Start-UMAF-Preview.cmd / .ps1
│  ├─ README.md
│  └─ SHA256SUMS.txt
└─ firmware/
   ├─ M6501RMAS.zh-CN.313
   ├─ M6501RMAS.zh-CN.rom
   └─ SHA256SUMS.txt
```

仅重建 BIOS 可运行 `python src/patch_bios.py`，但该命令不更新交付哈希清单；交付前应执行完整构建。

## QEMU 预览

完成构建后，双击 `dist/zh-CN/Start-UMAF-Preview.cmd`，或运行：

```powershell
./dist/zh-CN/Start-UMAF-Preview.cmd
```

预览脚本从 PATH 查找 QEMU，再从 QEMU 安装前缀查找 `share/qemu` 内的 OVMF。非标准安装位置可使用：

```powershell
pwsh -NoProfile -File dist/zh-CN/Start-UMAF-Preview.ps1 -QemuPath 'C:/tools/qemu/qemu-system-x86_64.exe' -OvmfDirectory 'C:/tools/ovmf'
```

重新抓取首页截图并验证：

```powershell
pwsh -NoProfile -File src/capture.ps1
python src/verify_preview.py
```

`capture.ps1` 同样接受 `-QemuPath`、`-OvmfDirectory`。它使用独立临时目录及本机 TCP 端口 4620，原始 PPM 和串口日志保存在输出的临时目录；PNG 更新到 `docs/previews/`。逐像素检查针对当前 1280×800 首页布局，布局改变时应同步审查坐标。

## 使用范围与限制

- 截图来自通用 UMAF + QEMU/OVMF，未包含 OEM BIOS 的实际 CBS/PBS 页面。不能据此宣称所有实体机菜单已完成显示验收。
- `.313` 为 33,556,480 字节，保留原始 0x800 字节胶囊头，未使用厂商私钥重新签名，不能视为官方更新器可接受的签名升级包。`.rom` 为剥离胶囊头的 33,554,432 字节（32 MiB）固件体。
- 本工程没有实机刷写验证，不提供通用刷写命令。错误固件或刷写方式可能导致设备无法启动；修改前应具备可验证的完整备份和硬件恢复条件。
- 将本地生成的启动包复制到 FAT32 分区时，保留整个目录结构。`BootCore.efi` 必须在 FAT 根目录，与 `UiApp.efi` 等文件同级；字体包装器位于 `EFI/Boot/Bootx64.efi`。
- 预览会对临时副本中的 UiApp 断言入口及 OVMF 帮助包打补丁；不改原始输入。顶部模拟硬件信息不是汉化菜单。
- 为保持固定包长，部分译文包含有意保留的尾随空格；不要批量清理翻译表空白或改动格式占位符。CSV 字段内的换行也是字符串内容，`.gitattributes` 已禁止对 CSV 自动转换行尾。

## 目录与维护

| 位置 | 用途 |
| --- | --- |
| `src/` | 当前构建、固件补丁、预览与验证源码 |
| `i18n/` | 通用界面及指定 BIOS 的翻译 CSV |
| `assets/` | 可核对哈希的 GNU Unifont 原始 HEX 点阵 |
| `tests/` | 不依赖原始固件的字体回归测试 |
| `inputs/` | 输入说明与哈希；二进制仅留本地 |
| `docs/previews/` | 当前 QEMU 抓帧与放大图 |
| `docs/validation/` | 已提交截图的像素校验记录 |
| `.github/workflows/` | 自动检查 |

旧实现、解包数据和研究脚本已在本地完整归档，不参与当前构建，也不进入公开 Git 历史。`archive/` 与 `dist/` 由 `.gitignore` 排除。

修改译文请说明模块、原文、译文及上下文，保留 CSV 列结构、字符串 ID 和占位符。涉及固件布局的修改须以对应输入重新构建和复解析；增加机型支持应建立独立输入清单和校验，不应直接复用当前固定偏移。提交问题时请附输入版本/哈希、相关菜单截图与复现步骤，避免上传整份 OEM 固件。

## 来源与许可

这是独立的社区汉化工程，与 UMAF 上游、AMD、ASUS 或 UEFI 厂商不存在官方隶属关系。

本仓库新增的构建/补丁/验证代码及原创文档按 [MIT License](LICENSE) 提供。GNU Unifont、原始界面字符串及第三方固件/模块不因根目录许可证而改变授权；字体版权、完整许可文本及精确上游来源见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。原始 BIOS 与 UMAF 二进制不随本仓库分发。
