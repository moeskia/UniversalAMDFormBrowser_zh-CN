# UniversalAMDFormBrowser_zh-CN

Universal AMD Form Browser（UMAF）简体中文汉化工程，提供 UEFI 点阵字体、中文列宽与动态 HII 菜单修复，以及指定固件的重建工具。

Chinese localization and native bitmap font fixes for UMAF, with firmware patch scripts for the exact M6501RMAS.313 input documented below.

[![Checks](https://github.com/moeskia/UniversalAMDFormBrowser_zh-CN/actions/workflows/checks.yml/badge.svg)](https://github.com/moeskia/UniversalAMDFormBrowser_zh-CN/actions/workflows/checks.yml)

## 项目入口

**后续开发已转移至 [zedk_zh-CN](https://github.com/moeskia/zedk_zh-CN)。本仓库停止功能开发，保留历史实现与复现资料。** 新项目已将中文点阵字体、列宽修正和动态 HII 汉化移植到 zedk 的源码构建流程，并加入中文 Setup、UEFI Shell、命令帮助与编辑器界面。请从新项目的 `main` 分支获取后续更新。

| 项目 | 适用场景 | 使用入口 |
| --- | --- | --- |
| [zedk_zh-CN](https://github.com/moeskia/zedk_zh-CN) | 后续开发项目，基于 zedk / EDK II 源码构建中文 Setup 与 Shell，使用原生 `zh-CN` 资源 | [main 分支](https://github.com/moeskia/zedk_zh-CN/tree/main) · [验证记录](https://github.com/moeskia/zedk_zh-CN/blob/main/docs/VALIDATION.md) |
| 本仓库 | 复现既有 UMAF 二进制适配，以及固定 `M6501RMAS.313` 的 BIOS 汉化重建 | [准备与构建](#本地完整构建) · [U 盘测试](#u-盘实机复验) |

新项目的汉化实现已并入 `main`。zedk 是受 UMAF 启发的独立开源项目；本仓库保留原 UMAF 适配与指定固件重建流程。两套启动器、EFI 模块和构建产物独立，请整套使用各自项目的文件。

**快速导航：** [项目内容](#提供什么) · [U 盘测试](#u-盘实机复验) · [源码检查](#快速开始只检查源码与截图) · [完整构建](#本地完整构建) · [QEMU 预览](#qemu-预览) · [使用限制](#使用范围与限制)

**本仓库验证状态：已收到首轮 U 盘实机启动反馈，当前修复已通过文档列出的 QEMU/OVMF 回归，仍待实机复验；尚无实机刷写验证。** 仓库名中的 Universal 沿用 UMAF 名称，不表示固件补丁适用于所有 AMD 设备。

![UMAF 简体中文首页，QEMU/OVMF 实际抓帧](docs/previews/umaf-main.png)

[查看字体局部放大图](docs/previews/umaf-detail.png) · [语言列表截图](docs/previews/umaf-language.png) · [设备管理器回归截图](docs/previews/umaf-device-manager.png) · [RAM 磁盘说明截图](docs/previews/umaf-ram-disk.png) · [退出前高亮截图](docs/previews/umaf-continue.png) · [字体实现说明](docs/FONT-NOTES.md) · [更新记录](CHANGELOG.md) · [第三方来源与许可](THIRD_PARTY_NOTICES.md)

以上均为通用 UMAF 的 QEMU/OVMF 回归截图，不是修复后的实机复验记录。另提供指定原 BIOS 的 CBS/PBS 表单只读回放入口，见下文；它使用模拟内存，不执行 OEM 驱动。

## 提供什么

本仓库生成两类用途独立的产物。当前完整构建入口 `src/build.ps1` 会校验全部输入并同时生成两者：

| 产物 | 内容 | 适用范围 |
| --- | --- | --- |
| UMAF 中文启动包 | 通用界面译文、字体注入、运行时 HII 内存汉化、QEMU 预览入口 | 文档指定的原版 UMAF 输入；动态菜单取决于实机固件和精确译文命中情况 |
| 中文 BIOS 镜像 | HII/固定 PE 字符串及原生字体替换，生成 `.313` 和 `.rom` | 仅针对哈希完全一致的 `M6501RMAS.313`，不能直接套用到其他机型或版本 |

公开仓库包含源码、翻译表、字体源、测试和截图。**原始 BIOS、原版 EFI 模块、本地生成的 `dist/` 以及旧实现归档均不上传 Git。** 克隆后须按 [输入文件说明](inputs/README.md) 自行准备输入。当前没有随仓库附带可直接刷写的固件或预编译启动包。

## U 盘实机复验

将本地 `dist/zh-CN/` 内的内容完整复制到 FAT32 U 盘根目录，保留 `EFI/Boot/Bootx64.efi` 的层级；`BootCore.efi`、`UiApp.efi`、`DisplayEngine.efi` 和 `SetupBrowser.efi` 位于分区根目录。更新测试包时整体替换旧包，避免混用旧静态模块与新启动器。此测试不需要复制或刷写 `dist/firmware/` 中的镜像。

首轮先浏览并拍照检查语言选项、帮助文字换行、框线/箭头和设备管理器各项说明，不修改或保存设置。运行时汉化只对精确匹配的字符串生效；不同 BIOS 新增或变更的原文会保留原样，需要据实补充翻译与验证。

“继续”表示退出 UMAF，把控制权交回固件继续引导。正式 U 盘保留此行为；QEMU 预览没有系统盘，因此正常选择“继续”会结束预览并关闭 QEMU。预览脚本只在临时 FAT 中创建 `UMAF_PREVIEW` 标记，正式启动包不包含该文件。

## 快速开始：只检查源码与截图

这一步不需要 BIOS、EFI 输入、GCC 或 QEMU。需要 Python 3.12：

```powershell
git clone https://github.com/moeskia/UniversalAMDFormBrowser_zh-CN.git
cd UniversalAMDFormBrowser_zh-CN
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python src/verify_preview.py
```

自动检查覆盖字体、HII、列宽、运行时错误路径及已提交截图。私有固件完整构建、QEMU 回放和实机测试分别验证，不包含在普通源码检查中。

<details>
<summary>展开已完成的测试、探针与验证范围</summary>

Python 回归测试检查字形记录布局、UEFI 图形字符、全部译文字形覆盖、宽窄 run 与控制字符、HII 包重建、运行时映射的歧义处理，以及列宽和单项语言列表指令补丁的签名保护。本轮已完成 QEMU/OVMF 首页、语言列表、设备页和 RAM 说明回归，逐像素核对涵盖文字、箭头、边框四角、语言高亮值及单项语言弹窗，结果见 [font-pixels.json](docs/validation/font-pixels.json)。它验证当前截图，重新运行 QEMU 抓图后才能验证新构建的显示结果。

另有 `tests/runtime_hii_probe.c` 在 QEMU 中测试真实 HII 协议：既有包 `EARLY`、新包 `NEW`、增加包 `ADD`、未匹配 `UNKNOWN`、重建包 `NEW_STRING/SET_STRING`，以及退出恢复、外部更新保留和再次启动均已通过。本轮还验证 ID 60000/60001 的全文回退、两步精确尺寸分配、直接 `NewString/SetString` 后立即读取译文及数据库原文不变。`runtime_hii_read_probe.c` 逐项检查全部 3415 条回退、换行兼容、歧义保留、FontInfo 内存所有权、失败与重入；其他三个原生探针分别检查控制台、动态译文恢复和字体备份/回滚。协议探针和 QEMU 界面回归不能替代实体机验收，修复后的实机显示仍待复验。

指定 M6501RMAS.313 原 BIOS 的 **28 个未改动 en-US 字符串包、4912 条原始字符串**也已在真实 QEMU HII 中完成回放：4074 项文本翻译和 2 项中文名称宽度编码符合独立 CSV 期望，其中包含此前因 CRLF/LF 差异漏译的 45 条 CBS/PBS 说明。全部 4912 项通过两步精确读取和退出后原文恢复。记录见 [runtime-hii-firmware.json](docs/validation/runtime-hii-firmware.json)；该测试只回放字符串包，不执行 OEM 驱动，也不代表实际 CBS/PBS 页面的显示验收。

GitHub Actions 执行上述 Python 检查，并生成生产映射头、编译运行五个原生 C 探针；新增探针检查 OEM 表单的 ConfigAccess 拒写、Progress 所有权、部分注册回滚、清理重试及控制台模式边界。不执行私有输入的完整固件构建，也不启动或刷写设备。

</details>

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

脚本先验证所有输入的 SHA-256，再构建静态字符串包、修复已知 DisplayEngine 的列宽返回、生成全部翻译表所需字体、运行时 ID／完整原文双层映射和 EFI 包装器，最后生成 BIOS 镜像及两类产物的独立哈希清单。UMAF 启动包的清单覆盖 17 项交付文件，清单自身除外。GCC 的中间产物放在临时目录，避免中文工作路径下的输出问题。

输出位置：

```text
dist/
├─ zh-CN/
│  ├─ EFI/Boot/Bootx64.efi   点阵字体及运行时汉化启动器
│  ├─ BootCore.efi          原版 UMAF 启动器
│  ├─ UiApp.efi / DisplayEngine.efi / SetupBrowser.efi
│  ├─ Start-UMAF-Preview.cmd / .ps1
│  ├─ Start-OEM-Forms-Preview.cmd
│  ├─ oem_forms.py / oem_forms_preview.c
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

### 原 BIOS CBS/PBS 表单只读预览

双击 `dist/zh-CN/Start-OEM-Forms-Preview.cmd`。在仓库内默认读取 `inputs/bios/M6501RMAS.313`；独立启动包没有该输入时，会打开文件选择框。也可明确指定：

```powershell
./dist/zh-CN/Start-OEM-Forms-Preview.cmd -BiosPath 'D:/BIOS/M6501RMAS.313'
pwsh -NoProfile -File src/Start-UMAF-Preview.ps1 -OemForms -BiosPath 'D:/BIOS/M6501RMAS.313'
```

此模式还需要 x86_64 MinGW-w64 GCC 与 GNU-EFI 头文件；可传入与构建脚本相同的 `-EfiIncludePath`。`-QemuPath`、`-OvmfDirectory` 同样可用。从 `src/` 运行会使用已构建的 `dist/zh-CN`；普通 `Start-UMAF-Preview.cmd` 仍打开 UMAF 首页。

脚本校验交付清单与完整 BIOS SHA-256，只接受输入清单指定的原版 M6501RMAS.313。从固定固件卷提取未改动的 CBS/PBS Forms 和 en-US Strings，在新建临时目录生成私有数据头、JSON 报告并编译只读 EFI，仅替换临时 FAT 的 `BootCore.efi`。正式启动器继续提供字体与动态汉化，原始 BIOS、交付 EFI 和安装的 OVMF 不被覆盖。

注册的原表单为 CBS 84 页、PBS 24 页。**值由 IFR 默认值、合法选项或数值下限生成，全部是模拟内存值，不是实机读数或可靠的出厂默认值。** QEMU 窗口标题与启动提示明确标注 READ ONLY / SIMULATED VALUES。`RouteConfig` 拒绝写入，OEM 回调不执行；浏览器中临时改变控件值也不代表硬件设置生效。Esc 返回上级；退出 CBS 根页后进入 PBS，退出 PBS 根页后正常清理并关闭 QEMU。

每次运行打印独立的 `%TEMP%/UMAF_Preview_<随机ID>` 诊断目录，保存 `session.json`（PID、仅回环 QMP 端口、模式与参数）、`debug.log`、串口及 QEMU 日志；OEM 模式另有 `oem_forms_data.json`、编译日志和生成文件。脚本不自动删除旧会话。关闭对应 QEMU 后可手动删除该目录；它包含私有固件表单数据，不应提交或上传。

这是原始 IFR 只读回放，**不等于完整 ASUS BIOS 在 QEMU 启动成功**，不能验证内存训练、OEM 回调、参数保存或真实硬件行为。注册全部表单不代表每页均已视觉验收。

已通过 Windows PowerShell 5.1 的 CMD 入口、PowerShell 7 的源码入口以及普通预览退出回归，包含带空格的输入／临时路径；原 BIOS、正式 EFI、原版 OVMF 哈希均保持。43 项 Python 测试和新增原生探针通过。实际抓帧：[CBS 首页](docs/previews/oem-cbs-readonly.png)、[CPU 子页](docs/previews/oem-cbs-cpu-readonly.png)、[C-state 帮助](docs/previews/oem-cbs-help-readonly.png)、[PBS 首页](docs/previews/oem-pbs-readonly.png)；它们均使用模拟值，验证边界和哈希见 [oem-forms-preview.json](docs/validation/oem-forms-preview.json)。

### 通用界面抓图

重新抓取首页、语言列表、设备管理器及 RAM 磁盘说明截图，并验证文字和图形像素：

```powershell
pwsh -NoProfile -File src/capture.ps1
python src/verify_preview.py
```

`capture.ps1` 同样接受 `-QemuPath`、`-OvmfDirectory`。它使用独立临时目录及本机 TCP 端口 4620，原始 PPM 和串口日志保存在输出的临时目录；PNG 更新到 `docs/previews/`，单项语言列表截图为 `umaf-language.png`，设备管理器截图为 `umaf-device-manager.png`，选中 RAM 磁盘条目的说明截图为 `umaf-ram-disk.png`，退出前高亮截图为 `umaf-continue.png`。脚本核对确已选中“继续”，再按回车并检查 QEMU 在 15 秒内以退出码 0 结束。抓图仅移动高亮、不保存设置。逐像素检查针对当前 1280×800 界面布局，布局改变时应同步审查坐标。

## 已实现

覆盖通用界面汉化、原生点阵字体、中文双列宽度、动态 HII 菜单与说明、会话退出恢复，以及固定输入的 BIOS 重建。以下记录仅对应本仓库的 UMAF / 固件适配流程。

<details>
<summary>展开实现方式、精确统计与兼容边界</summary>

- 通用界面：重建 12 个 UiApp 和 4 个 DisplayEngine HII 字符串包，保留字符串 ID、包长度和模块大小；仅将 `fr-FR` 语言槽复用为 `zh-chs`，保留 legacy `fr`，避免重复语言标识造成回退。
- 中文发行版语言列表：只显示一个“简体中文”。`patch_ui_languages.py` 在已知 UiApp 签名保护下跳过读取平台语言枚举，改用内建单项 `zh-chs` 列表，保留内部兼容包；不修改固件语言变量，不再将英文兼容包和法语残留项列为可选语言。
- 指定 BIOS：修改 3 个固件卷内的 30 个 HII 包和 199 条固定长度 PE 界面字符串，翻译表覆盖 CBS、PBS、Setup、AOD、PCI、网络、诊断和恢复等模块。
- 原生点阵字体：GNU Unifont 18.0.01，按原始位图区分 8×16 窄字与 16×16 宽字，置入 8×19 / 16×19 UEFI 字格；文字顶部留 1 行、底部留 2 行，不缩放、不抗锯齿。框线和块图元延伸边缘以衔接 19 行字格。
- 字形布局修复：`EFI_WIDE_GLYPH` 的左右位图从偏移 3、22 开始，末尾偏移 41 的 3 字节才是填充。修复了旧布局导致的缺笔、残点和文字下移。
- U 盘字体覆盖：155 个窄字形、877 个宽字形，补齐 UEFI 必需的 50 个框线、块图元、三角和箭头，覆盖全部 888 个非 ASCII 译文字符；其中 11 个符号本来就是窄字，不能将 888 全部算作宽字。
- 控制台宽度：译文按宽、窄 run 插入 `FFF1` / `FFF0`，文本末尾复位为窄状态。为兼容旧 DisplayEngine 剥离宽度控制的输出路径，`runtime_console.h` 在调用实际 `ConOut.OutputString` 前依据 155/877 字形表补回宽窄标记；该兼容层与字体记录的宽度属性分别负责列宽传播和字形显示。
- OneOf 高亮值：旧 DisplayEngine 的打印返回宽度使用码点数，导致后续清屏覆盖双列中文。`patch_display_width.py` 在唯一已知原指令签名保护下作局部等长修复，保留实际显示列宽；UMAF 与配套 OVMF 两条路径的 A/B 验证已通过。未知、重复或已修补签名会拒绝处理，不作为其他版本的通用补丁。
- 动态 HII 兼容：U 盘静态包的剩余空间使用零计数 SKIP 块放在物理 END 前，保证固件后续 `NewString/SetString` 能正确读取新增值；仅作用于 `preserve_width=False` 分支，默认 OEM BIOS 重建布局保持不变。
- 动态菜单：优先使用 4240 条“字符串 ID + 完整原文”映射；另有 3415 条无歧义完整原文回退，支持固件改变 ID、运行中 `NewString/SetString` 生成或更新的条目及说明。会话内的 `HiiString.GetString` 读取层直接返回译文，首次尺寸查询即报告最终译文字节数；读取回退不改数据库原文。
- 严格匹配：ID 映射跳过 2 个歧义键，全文回退排除 110 个歧义原文及语言自名。只兼容 CRLF／CR／LF 换行差异，其他空格、大小写和标点必须一致；不使用关键词或模糊替换。未收录、歧义文本保留原文。汉化层不刷写 BIOS、不写配置变量；UMAF 自身的设置保存功能仍可能改变设备配置。
- 会话退出：撤销 HII 读取入口，恢复本会话写入的动态译文、原字体及控制台入口；不会覆盖后来由其他组件修改的字符串。原字体若与其他 HII 包混装，则在移除前拒绝启动，避免破坏旧句柄。
- 退出错误：若恢复前读取当前 HII 文本或写回原文失败，启动器会返回首个恢复错误并继续清理其他条目，预览不会将其当作成功退出关机；外部更新及已移除的包/语言继续保留或跳过。FontInfo 仅在最终译文缓冲足够后请求，缓冲不足时先返回准确所需大小。
- OEM BIOS 路径保持独立：本轮 U 盘修复未改变现有两份 BIOS 镜像及原生字体流程。该流程仍以 16×19 宽记录覆盖 888 个非 ASCII 译文字符，保持原包 299 个窄字形、1244 个宽字形的容量，不能与 U 盘新字体的 155/877 混用。

`i18n/` 共 49 个 CSV、5354 条数据行，包含空白项和不同包中的重复文本，不能理解为 5354 条独立译文。技术缩写、单位、变量及格式占位符按用途保留。

</details>

## 使用范围与限制

- 通用预览截图来自 UMAF + QEMU/OVMF；OEM 表单预览单独提取原 BIOS 的 CBS/PBS IFR 并使用模拟值，未启动完整 OEM 固件。已有首轮实机启动反馈，但本轮修复尚未完成实机复验，不能据此宣称所有实体机菜单已完成显示验收。
- 本轮通过的 QEMU 界面回归限于已列出的首页、语言列表、设备管理器和 RAM 说明。安全启动等 OVMF 专用菜单仍可能因未命中精确映射而保留英文；未知 OEM 文本同样不会被自动猜测翻译。
- 动态读取层覆盖经过 `HiiString.GetString` 的菜单与说明。绕过 HII 直接输出的 PE 文本不在此机制内；技术缩写 `AMD CBS`、`AMD PBS` 按现有译表保留。
- HII 读取入口仅在当前 UMAF 会话内有效，不支持其他组件将本入口保存为长期回调或同时串联另一套 `GetString` 拦截器。
- `.313` 为 33,556,480 字节，保留原始 0x800 字节胶囊头，未使用厂商私钥重新签名，不能视为官方更新器可接受的签名升级包。`.rom` 为剥离胶囊头的 33,554,432 字节（32 MiB）固件体。
- 本工程没有实机刷写验证，不提供通用刷写命令。错误固件或刷写方式可能导致设备无法启动；修改前应具备可验证的完整备份和硬件恢复条件。
- 预览会对临时副本中的 UiApp 断言入口、OVMF 帮助包及其 DisplayEngine 列宽指令打补丁；不改原始输入或磁盘上的 OVMF。顶部模拟硬件信息不是汉化菜单。
- 为保持固定包长，部分译文包含有意保留的尾随空格；不要批量清理翻译表空白或改动格式占位符。CSV 字段内的换行也是字符串内容，`.gitattributes` 已禁止对 CSV 自动转换行尾。

## 目录与维护

| 位置 | 用途 |
| --- | --- |
| `src/` | 当前构建、固件补丁、预览与验证源码 |
| `i18n/` | 通用界面及指定 BIOS 的翻译 CSV |
| `assets/` | 可核对哈希的 GNU Unifont 原始 HEX 点阵 |
| `tests/` | 字体、HII、列宽回归及协议探针；真实输入定位校验在缺少输入时跳过 |
| `inputs/` | 输入说明与哈希；二进制仅留本地 |
| `docs/previews/` | 当前 QEMU 抓帧与放大图 |
| `docs/validation/` | 已提交截图的像素校验记录 |
| `.github/workflows/` | 自动检查 |

旧实现、解包数据和研究脚本已在本地完整归档，不参与当前构建，也不进入公开 Git 历史。`archive/` 与 `dist/` 由 `.gitignore` 排除。

修改译文请说明模块、原文、译文及上下文，保留 CSV 列结构、字符串 ID 和占位符。涉及固件布局的修改须以对应输入重新构建和复解析；增加机型支持应建立独立输入清单和校验，不应直接复用当前固定偏移。提交问题时请附输入版本/哈希、相关菜单截图与复现步骤，避免上传整份 OEM 固件。

## 来源与许可

这是独立的社区汉化工程，与 UMAF 上游、AMD、ASUS 或 UEFI 厂商不存在官方隶属关系。

本仓库新增的构建/补丁/验证代码及原创文档按 [MIT License](LICENSE) 提供。GNU Unifont、原始界面字符串及第三方固件/模块不因根目录许可证而改变授权；字体版权、完整许可文本及精确上游来源见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。原始 BIOS 与 UMAF 二进制不随本仓库分发。
