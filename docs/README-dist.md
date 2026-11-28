# UMAF 简体中文启动与预览包

这是本次点阵字体修复后的通用 UMAF 界面包。它与工程 `dist/firmware` 中的 OEM BIOS 镜像是两类独立产物。QEMU/OVMF 预览不包含实体机的 AMD CBS/PBS 菜单。

## 打开预览

双击 `Start-UMAF-Preview.cmd`，或在本目录执行：

```powershell
.\Start-UMAF-Preview.cmd
```

需要 Python、`uefi_firmware==1.17`、QEMU 与 OVMF。QEMU 可执行文件应在 PATH 中；脚本从 QEMU 安装前缀的 `share/qemu` 查找配套 `OVMF_CODE_4M.fd` 和 `OVMF_VARS_4M.fd`。非标准安装位置可运行 `pwsh -File Start-UMAF-Preview.ps1 -QemuPath 'C:/tools/qemu/qemu-system-x86_64.exe' -OvmfDirectory 'C:/tools/ovmf'`。

脚本先按 `SHA256SUMS.txt` 校验本包，再建立临时 FAT 和 OVMF 副本。UiApp 断言入口及 OVMF 帮助包的预览补丁只作用于临时副本。

## 包内文件

| 文件 | 作用 |
| --- | --- |
| `UiApp.efi`、`DisplayEngine.efi` | 已替换通用界面的 HII 字符串包 |
| `SetupBrowser.efi` | 原版浏览器驱动 |
| `EFI/Boot/Bootx64.efi` | 点阵字体注入包装器 |
| `BootCore.efi` | 原版 UMAF 启动器，必须保存在 FAT 根目录 |
| `Start-UMAF-Preview.cmd`、`.ps1` | QEMU 窗口预览入口 |
| `patch_preview_ovmf.py`、`hii_strings.py` | 临时 OVMF 帮助包汉化所需源码 |
| `FONT-LICENSE-Unifont.txt` | 字体授权文本 |
| `FONT-COPYRIGHT-Unifont.txt` | 字体版权与来源 |
| `SHA256SUMS.txt` | 本包其他交付文件的 SHA-256 清单 |

复制到 FAT32 U 盘时，应复制本目录内的全部内容并保留层级：`EFI/Boot/Bootx64.efi` 位于 EFI 子目录，`BootCore.efi`、UiApp 和其他驱动位于分区根目录。

## 字体与汉化实现

- 字符串包保留 ID、包长度和原始模块大小；多字符串块逐项重编码，译文尾部的空格填充有意保留。
- GNU Unifont 18.0.01 原生 ASCII 8×16、中文 16×16 点阵，放入 19 像素高的 UEFI 字格，不缩放、不抗锯齿。
- 宽字形记录中的左右位图从偏移 3 和 22 开始，3 字节填充在记录末尾。当前版本已修复旧布局造成的缺笔、残点和下移。
- 当前预览字体包含 95 个窄字形和 260 个宽字形。包装器注册字体后链式启动根目录的 `BootCore.efi`。

## 构建与验证资料

本包由工程根目录的 `pwsh -File src/build.ps1` 生成；不要在本目录修改源码后假定下次构建会保留改动。完整源码、原始输入、字体回归测试、截图和逐像素校验结果均在上级工程中。

当前 QEMU 截图来自通用 UMAF + OVMF，尚无实体设备启动或刷写验证。OEM BIOS 的中文 `.313` 保留原胶囊头但没有重新签名，不能当作官方签名升级包。

Unifont 授权文本仅覆盖字体；其他第三方模块仍保留各自权利。
