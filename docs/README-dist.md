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

汉化层仅修改 RAM 中的 HII 字符串，不刷写 BIOS、不写配置变量；但 UMAF 自身的设置保存功能仍可能改变设备配置。动态翻译只对“字符串 ID + 完整原文”精确匹配项生效，未命中及歧义项保留原文。

## Windows 中打开 QEMU 预览

双击 `Start-UMAF-Preview.cmd`，或在本目录执行：

```powershell
./Start-UMAF-Preview.cmd
```

需要 Python、`uefi_firmware==1.17`、QEMU 与 OVMF；实机从 U 盘启动不需要这些 Windows 依赖。QEMU 应在 PATH 中，脚本从其安装前缀的 `share/qemu` 查找配套 `OVMF_CODE_4M.fd` 和 `OVMF_VARS_4M.fd`。非标准位置可运行：

```powershell
pwsh -File Start-UMAF-Preview.ps1 -QemuPath 'C:/tools/qemu/qemu-system-x86_64.exe' -OvmfDirectory 'C:/tools/ovmf'
```

脚本先按 `SHA256SUMS.txt` 校验包内 14 项交付文件，再建立临时 FAT 和 OVMF 副本。UiApp 调试断言、OVMF 帮助包及 DisplayEngine 列宽指令的预览补丁只作用于临时副本，不改磁盘上的 OVMF。QEMU 不包含实体机的 AMD CBS/PBS 菜单。

“继续”表示退出 UMAF 并交回固件，正式 U 盘仍由固件继续引导。预览没有系统盘，所以正常选择“继续”会先清理会话并关闭 QEMU，避免落入 OVMF 自带的另一套界面。脚本仅在临时 FAT 创建 `UMAF_PREVIEW` 标记，正式目录和测试 ZIP 不含该标记；启动失败不会立即关窗。

## 包内文件

| 文件 | 作用 |
| --- | --- |
| `UiApp.efi`、`DisplayEngine.efi` | 通用界面静态 HII 译文，包含复用为 `zh-chs` 的语言槽 |
| `SetupBrowser.efi` | 原版浏览器驱动 |
| `EFI/Boot/Bootx64.efi` | 点阵字体及运行时内存汉化启动器 |
| `BootCore.efi` | 原版 UMAF 启动核心，必须保存在 FAT 根目录 |
| `Start-UMAF-Preview.cmd`、`.ps1` | Windows 下的 QEMU 预览入口 |
| `patch_preview_ovmf.py`、`hii_strings.py`、`uefi_text.py` | 临时 OVMF 帮助包汉化所需源码 |
| `patch_display_width.py` | 已知 DisplayEngine 列宽返回的受签名保护局部修复 |
| `FONT-LICENSE-Unifont.txt` | 字体授权文本 |
| `FONT-COPYRIGHT-Unifont.txt` | 字体版权与来源 |
| `SHA256SUMS.txt` | 本包 14 项交付文件的 SHA-256 清单，清单自身除外 |

## 本轮修复

- 字体来自 GNU Unifont 18.0.01 原生点阵，按真实位图宽度分类，保存 155 个窄字形、877 个宽字形，覆盖全部 888 个非 ASCII 译文字符。11 个非 ASCII 符号本来就是窄字。
- 补齐 50 个 UEFI 必需框线/块/三角/箭头字符；框线和块图元延伸边缘至 19 行，避免字格间断线。普通文字仍顶 1、底 2 行留白，不缩放、不抗锯齿。
- 中文和 ASCII 之间插入 `FFF1` / `FFF0` 宽窄 run 控制，退出宽 run 后复位；针对旧 DisplayEngine 剥离宽度标记的路径，控制台兼容层按已注册字形表在实际输出前补回控制，使宽度状态传到下层控制台。
- 修复旧 DisplayEngine 打印返回码点数后过早清屏的问题，保留并返回实际显示列宽。UMAF 与配套 OVMF 路径的 A/B 验证已通过；只允许唯一已知原指令签名的局部等长修复，未知、重复或已修补签名会拒绝处理，不能直接套用其他模块版本。
- 仅将 UiApp/DisplayEngine 的 `fr-FR` 语言槽复用为 `zh-chs`，保留 legacy `fr`，避免重复语言标识造成回退；当前静态重建 12/4 个包，保留 ID、包长和模块大小。
- 首页语言列表只显示一个“简体中文”。构建时对已知 UiApp 作受签名保护的等长修改，跳过平台语言枚举读取并使用内建 `zh-chs` 单项列表；内部兼容包保留，不修改固件的 NVRAM 语言变量。此包不提供英文/法语界面切换。
- U 盘 HII 包在物理 END 前放置零计数 SKIP 填充，保留 END 于包末尾，兼容后续 `NewString/SetString`；不改变默认 OEM BIOS 重建布局。
- 运行时包含当前 4240 条 ID/完整原文精确映射，跳过 2 个歧义键，处理已有及新增 HII 包；未匹配不改，不采用关键词模糊替换。
- 退出时恢复本会话的动态 HII 译文和原字体、撤销控制台兼容入口。恢复前核对当前文本，保留其他组件后来写入的新值；字体备份失败不会先删旧字体，安装失败会回滚已移除项。仅支持字体专用 HII 列表，发现混装列表时在移除前拒绝启动。
- 宽字形左右位图仍从记录偏移 3、22 开始，3 字节 Pad 位于末尾偏移 41，避免旧记录布局造成的缺笔、残点和下移。

## 验证与限制

本包由根目录 `pwsh -File src/build.ps1` 生成，不要只改交付目录后假定下次构建会保留。真实 HII 协议的 `EARLY`、`NEW`、`ADD`、`UNKNOWN` 及重建包 `NEW_STRING/SET_STRING` 探针已通过，并有控制台兼容边界探针。本轮已完成 QEMU 首页、语言列表、设备页和 RAM 说明回归，逐像素核对包含语言高亮值、箭头及边框；实机显示仍需用户复验。

语言列表、设备管理器、首页及 RAM 磁盘说明公开截图均来自 QEMU/OVMF，源码工程中分别保存为 `umaf-language.png`、`umaf-device-manager.png`、`umaf-main.png`、`umaf-ram-disk.png`。抓图仅移动高亮、不保存设置。不同固件可能提供不同字符串、ID 和菜单，匹配不到的项会保留原文。本轮需要在目标机重新检查框线、箭头、语言、列宽及动态菜单。

通过回归的页面不代表所有菜单均已翻译：QEMU 内安全启动等 OVMF 专用菜单也可能保留未匹配英文，更不能据此保证未知 OEM 文本的完整汉化。

本轮没有改变原有两份 OEM BIOS 镜像及原生字体流程。OEM 中文 `.313` 保留原胶囊头但没有重新签名，不能当作官方签名升级包。Unifont 文本仅覆盖字体；其他第三方模块仍保留各自权利。
