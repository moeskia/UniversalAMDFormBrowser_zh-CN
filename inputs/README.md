# 原始构建输入

公开仓库只保存输入说明和 SHA-256 清单，不分发下列 BIOS/EFI 二进制。请自行取得原始文件并按目录放置；构建只读取这些输入。完整构建入口 `src/build.ps1` 会逐文件核对 [SHA256SUMS.txt](SHA256SUMS.txt)，不接受仅文件名相同但哈希不同的版本。

## UMAF：已核实的上游来源

- 上游：[DavidS95/Smokeless_UMAF](https://github.com/DavidS95/Smokeless_UMAF)。
- 固定提交：[`c003b126cab6e29b1d72d061d59cea9e721a6910`](https://github.com/DavidS95/Smokeless_UMAF/tree/c003b126cab6e29b1d72d061d59cea9e721a6910)，提交日期 2023-05-06（UTC）。
- 下载：[普通版 UniversalAMDFormBrowser.zip](https://raw.githubusercontent.com/DavidS95/Smokeless_UMAF/c003b126cab6e29b1d72d061d59cea9e721a6910/UniversalAMDFormBrowser.zip)。
- ZIP 大小：148,909 字节。
- ZIP SHA-256：`93b15e88cdc0f1d6f90ed41ffbab93f8b28d41f3bbefed9de2072fe01ba5b018`。

将 ZIP 内容按原层级解压到 `inputs/umaf/`。本项目使用的四个 EFI 已与该 ZIP 逐文件比对，SHA-256 全部一致。请使用上面的普通版，不要混用其他变体或自行替换新版文件。上游未提供独立 LICENSE 文件，本仓库不将其二进制重新授权为 MIT。

## BIOS：用户提供的精确输入

`bios/M6501RMAS.313` 为本次实现使用的原始 BIOS 胶囊，大小 33,556,480 字节，SHA-256：

```text
E0E2C51DA5B47B19809867339D331A341DE84E5443B39870C4936EA0CAB0454E
```

该文件由用户提供；本项目尚未核实其对应的 ASUS 官方下载 ZIP 或下载地址，不提供未经核实的镜像链接。补丁针对这份精确输入的布局与模块，不能套用其他版本。若没有匹配输入，仍可运行不依赖固件的字体测试与已提交截图校验。

## 所需目录

| 路径（相对于本目录） | 用途 |
| --- | --- |
| `bios/M6501RMAS.313` | 原始 BIOS 胶囊 |
| `umaf/UiApp.efi` | 原版通用界面 |
| `umaf/DisplayEngine.efi` | 原版显示引擎 |
| `umaf/SetupBrowser.efi` | 原版浏览器驱动 |
| `umaf/EFI/Boot/Bootx64.efi` | 原版 UMAF 启动器，构建后作为 `dist/zh-CN/BootCore.efi` |

不要将原始文件与构建输出混放。修改译文请编辑 `i18n/`，修改字体或构建逻辑请编辑 `src/`，成品输出到 `dist/`。输入二进制目录已被 `.gitignore` 排除。
