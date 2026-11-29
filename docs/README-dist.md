# UMAF 简体中文启动与预览包

这是本轮实机反馈修复后的 U 盘测试包，包含通用界面静态译文、点阵字体及运行时 HII 内存汉化。**本轮修复仍待实机复验，尚无实机刷写验证。** 它与工程 `dist/firmware/` 中的 OEM BIOS 镜像是两条独立路径。

## U 盘实机测试

将本目录内的内容完整复制到 FAT32 U 盘根目录，保留层级：

```text
U盘根目录/
├─ EFI/Boot/Bootx64.efi
├─ BootCore.efi
├─ UiApp.efi
├─ DisplayEngine.efi
├─ SetupBrowser.efi
├─ FONT-LICENSE-Unifont.txt
└─ FONT-COPYRIGHT-Unifont.txt
```

`BootCore.efi` 必须在 FAT 根目录，与 UiApp 和其他驱动同级。其余说明、校验清单和 Windows 预览脚本可以一并保留；`__pycache__` 不需要复制。更新时整体替换旧包，不要混用旧静态模块和新启动器。

从启动菜单选择 U 盘 UEFI 项。首轮只浏览、拍照检查语言项、说明换行、框线/箭头及设备管理器，不修改或保存设置。此测试不需要复制或刷写任何 `.313` / `.rom`。

汉化层在 RAM 中更新匹配的 HII 字符串，并在会话内读取菜单时返回译文；不刷写 BIOS、不写配置变量，但 UMAF 自身的设置保存功能仍可能改变设备配置。动态翻译先按“字符串 ID + 完整原文”匹配，再按无歧义完整原文回退，支持运行中新建、更新及 ID 改变的条目。只兼容 CRLF／CR／LF 换行差异；未收录及歧义项保留原文。

## Windows 中打开 QEMU 预览

双击 `Start-UMAF-Preview.cmd`，或在本目录执行：

```powershell
./Start-UMAF-Preview.cmd
```

需要 Python、`uefi_firmware==1.17`、QEMU 与 OVMF；实机从 U 盘启动不需要这些 Windows 依赖。QEMU 应在 PATH 中，脚本从其安装前缀的 `share/qemu` 查找配套 `OVMF_CODE_4M.fd` 和 `OVMF_VARS_4M.fd`。非标准位置可运行：

```powershell
pwsh -File Start-UMAF-Preview.ps1 -QemuPath 'C:/tools/qemu/qemu-system-x86_64.exe' -OvmfDirectory 'C:/tools/ovmf'
```

脚本先按 `SHA256SUMS.txt` 校验包内 17 项交付文件，再建立临时 FAT 和 OVMF 副本。UiApp 调试断言、OVMF 帮助包及 DisplayEngine 列宽指令的预览补丁只作用于临时副本，不改磁盘上的 OVMF。此入口显示通用界面；CBS/PBS 原表单请使用下面的只读预览入口。

“继续”表示退出 UMAF 并交回固件，正式 U 盘仍由固件继续引导。预览没有系统盘，所以正常选择“继续”会先清理会话并关闭 QEMU，避免落入 OVMF 自带的另一套界面。脚本仅在临时 FAT 创建 `UMAF_PREVIEW` 标记，正式目录和测试 ZIP 不含该标记；启动失败不会立即关窗。

## 原 BIOS CBS/PBS 表单只读预览

双击 `Start-OEM-Forms-Preview.cmd`，或运行：

```powershell
./Start-OEM-Forms-Preview.cmd -BiosPath 'D:/BIOS/M6501RMAS.313'
```

工程内默认读取 `inputs/bios/M6501RMAS.313`；独立包找不到该文件时弹出选择框。仅接受输入清单指定 SHA-256 的原版 BIOS。除普通预览依赖外，还需 PATH 中的 x86_64 MinGW-w64 GCC 和 GNU-EFI 头文件；非标准位置可给 `.cmd` 传入 `-EfiIncludePath`、`-QemuPath`、`-OvmfDirectory`。

此模式在临时目录提取未改动的 CBS/PBS Forms 和 en-US Strings，编译只读 EFI，仅替换临时 FAT 核心。CBS 84 页、PBS 24 页注册给 FormBrowser2；QEMU 窗口标题与启动提示标明只读／模拟值。**值来自 IFR 默认值、合法选项和数值下限生成的内存种子，不是实机读数或可靠的出厂默认值。** 配置提交被拒绝，不执行 OEM 驱动和硬件回调。Esc 返回上级；退出 CBS 根页后进入 PBS，再退出 PBS 根页即清理并关闭 QEMU。

原 BIOS、正式 EFI 和安装的 OVMF 保持不变；这不代表完整 OEM BIOS 已在 QEMU 启动，不能测试参数保存、内存训练或硬件行为。注册全部页也不代表逐页验收完成。

每次运行输出 `%TEMP%/UMAF_Preview_<随机ID>`。`session.json` 记录 PID、仅回环 QMP 端口和启动参数，`debug.log` 与 QEMU／串口日志用于排查；OEM 模式另有提取 JSON、编译日志和私有生成文件。关闭对应 QEMU 后可手动删除；脚本保留旧会话。请勿上传其中的固件数据。

已验证 CMD／Windows PowerShell 5.1、源码入口／PowerShell 7、带空格路径、CBS→PBS→正常退出和普通“继续”退出。视觉检查覆盖 CBS 首页、CPU 子页、C-state 帮助和 PBS 首页，未声称全部 108 页均已逐页验收。

## 包内文件

| 文件 | 作用 |
| --- | --- |
| `UiApp.efi`、`DisplayEngine.efi` | 通用界面静态 HII 译文，包含复用为 `zh-chs` 的语言槽 |
| `SetupBrowser.efi` | 原版浏览器驱动 |
| `EFI/Boot/Bootx64.efi` | 点阵字体及运行时内存汉化启动器 |
| `BootCore.efi` | 原版 UMAF 启动核心，必须保存在 FAT 根目录 |
| `Start-UMAF-Preview.cmd`、`.ps1` | Windows 下的普通 QEMU 预览入口及共享脚本 |
| `Start-OEM-Forms-Preview.cmd` | 原 BIOS CBS/PBS 表单只读预览入口 |
| `oem_forms.py`、`oem_forms_preview.c` | 哈希保护的原表单提取与模拟内存只读预览源码 |
| `patch_preview_ovmf.py`、`hii_strings.py`、`uefi_text.py` | 临时 OVMF 帮助包汉化所需源码 |
| `patch_display_width.py` | 已知 DisplayEngine 列宽返回的受签名保护局部修复 |
| `FONT-LICENSE-Unifont.txt` | 字体授权文本 |
| `FONT-COPYRIGHT-Unifont.txt` | 字体版权与来源 |
| `SHA256SUMS.txt` | 本包 17 项交付文件的 SHA-256 清单，清单自身除外 |

## 本轮修复

- 字体来自 GNU Unifont 18.0.01 原生点阵，按真实位图宽度分类，保存 155 个窄字形、877 个宽字形，覆盖全部 888 个非 ASCII 译文字符。11 个非 ASCII 符号本来就是窄字。
- 补齐 50 个 UEFI 必需框线/块/三角/箭头字符；框线和块图元延伸边缘至 19 行，避免字格间断线。普通文字仍顶 1、底 2 行留白，不缩放、不抗锯齿。
- 中文和 ASCII 之间插入 `FFF1` / `FFF0` 宽窄 run 控制，退出宽 run 后复位；针对旧 DisplayEngine 剥离宽度标记的路径，控制台兼容层按已注册字形表在实际输出前补回控制，使宽度状态传到下层控制台。
- 修复旧 DisplayEngine 打印返回码点数后过早清屏的问题，保留并返回实际显示列宽。UMAF 与配套 OVMF 路径的 A/B 验证已通过；只允许唯一已知原指令签名的局部等长修复，未知、重复或已修补签名会拒绝处理，不能直接套用其他模块版本。
- 仅将 UiApp/DisplayEngine 的 `fr-FR` 语言槽复用为 `zh-chs`，保留 legacy `fr`，避免重复语言标识造成回退；当前静态重建 12/4 个包，保留 ID、包长和模块大小。
- 首页语言列表只显示一个“简体中文”。构建时对已知 UiApp 作受签名保护的等长修改，跳过平台语言枚举读取并使用内建 `zh-chs` 单项列表；内部兼容包保留，不修改固件的 NVRAM 语言变量。此包不提供英文/法语界面切换。
- U 盘 HII 包在物理 END 前放置零计数 SKIP 填充，保留 END 于包末尾，兼容后续 `NewString/SetString`；不改变默认 OEM BIOS 重建布局。
- 运行时包含 4240 条 ID/完整原文映射及 3415 条无歧义全文回退，排除 2 个 ID 歧义键、110 个歧义原文及语言自名；不采用关键词或模糊替换。`GetString` 首次尺寸查询即返回最终译文大小，直接 `NewString/SetString` 更新后无需包通知即可读取中文，读取回退不改数据库原文。
- 退出时撤销 HII 读取入口、恢复本会话写入的动态译文和原字体，并撤销控制台兼容入口。恢复前核对当前文本，保留其他组件后来写入的新值；字体备份失败不会先删旧字体，安装失败会回滚已移除项。仅支持字体专用 HII 列表，发现混装列表时在移除前拒绝启动。
- r5 复核修正：固件拒绝恢复 HII 文本时返回错误，预览不再将其当作正常退出关机；调用者缓冲不足时先返回最终中文所需大小，再按需分配字体信息。两类异常均有故障注入测试。
- r6 二次复核修正：恢复前读取当前文本若因资源不足、设备错误等失败，同样返回首个错误并继续清理其他条目；保留外部更新，跳过已移除的包/语言和变长文本。补充读取失败及后续条目继续恢复的故障回归。r6 替代 r5。
- 宽字形左右位图仍从记录偏移 3、22 开始，3 字节 Pad 位于末尾偏移 41，避免旧记录布局造成的缺笔、残点和下移。

## 验证与限制

本包由根目录 `pwsh -File src/build.ps1` 生成，不要只改交付目录后假定下次构建会保留。真实 HII 协议的 `EARLY`、`NEW`、`ADD`、`UNKNOWN`、重建包及直接 `NEW_STRING/SET_STRING`、高 ID 全文回退和两步精确尺寸分配均已通过；另有全部 3415 条回退及控制台、字体、退出恢复边界探针。本轮已完成 QEMU 首页、语言列表、设备页和 RAM 说明回归，逐像素核对包含语言高亮值、箭头及边框；实机显示仍需用户复验。

指定 M6501RMAS.313 的 28 个原生字符串包也已在真实 QEMU HII 中回放：4912 条原始字符串全部通过译文读取及退出恢复，覆盖 4074 项文本翻译、2 项中文宽度编码，以及此前因换行差异漏译的 45 条 CBS/PBS 说明。这不是执行目标机驱动或菜单回调，仍需实机确认页面显示。

语言列表、设备管理器、首页及 RAM 磁盘说明公开截图均来自 QEMU/OVMF，源码工程中分别保存为 `umaf-language.png`、`umaf-device-manager.png`、`umaf-main.png`、`umaf-ram-disk.png`。抓图仅移动高亮、不保存设置。不同固件可能提供不同字符串、ID 和菜单，匹配不到的项会保留原文。本轮需要在目标机重新检查框线、箭头、语言、列宽及动态菜单。

通过回归的页面不代表所有菜单均已翻译：QEMU 内安全启动等 OVMF 专用菜单也可能保留未匹配英文，更不能据此保证未知 OEM 文本的完整汉化。

动态读取层覆盖经过 HII 的菜单和说明，绕过 HII 直接输出的 PE 文本不在此机制内；`AMD CBS`、`AMD PBS` 等技术缩写按译表保留。

本会话的读取入口不供其他模块保存为长期回调，也不支持叠加另一套 `GetString` 拦截器。恢复读取或写入失败时，启动器虽返回错误，仍不能保证这些字符串已恢复。

本轮没有改变原有两份 OEM BIOS 镜像及原生字体流程。OEM 中文 `.313` 保留原胶囊头但没有重新签名，不能当作官方签名升级包。Unifont 文本仅覆盖字体；其他第三方模块仍保留各自权利。
