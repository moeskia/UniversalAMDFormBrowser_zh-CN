# 第三方来源与许可

核对日期：2026-11-29。根目录 [MIT License](LICENSE) 适用于本仓库新增的构建、补丁、验证代码及原创文档，不改变下列第三方材料的权利或许可。

## GNU Unifont 18.0.01

仓库包含 `assets/unifont-18.0.01.hex.gz`，用于直接读取原生点阵，未对该源文件作修改。

- [官方网站](https://unifoundry.com/unifont/index.html)
- [固定版本源文件](https://unifoundry.com/pub/unifont/unifont-18.0.01/font-builds/unifont-18.0.01.hex.gz)
- 文件大小：936,593 字节。
- SHA-256：`e66385c79a0b8b24a466f3129930e08a966a935b4bf3b28c6bb17a9df9bf791d`。

本地文件与上述官方文件逐字节一致。字体采用 SIL Open Font License 1.1 与 GNU GPL v2 或更新版本（附 GNU Font Embedding Exception）双重许可。完整上游文本保存在 [docs/FONT-LICENSE-Unifont.txt](docs/FONT-LICENSE-Unifont.txt)，与核对时的 [官方 LICENSE.txt](https://unifoundry.com/LICENSE.txt) 字节一致。

同版官方 [BDF 文件](https://unifoundry.com/pub/unifont/unifont-18.0.01/font-builds/unifont-18.0.01.bdf.gz) 头部列出的字体版权声明为：

```text
Copyright (C) 1998-2026 Roman Czyborra, Paul Hardy, Qianqian Fang,
Andrew Miller, Johnnie Weaver, David Corbett, Ælla Chiana Moskopp,
Rebecca Bettencourt, Minseo Lee, Ho-Seok Ee, et al.
```

生成的 UEFI 字体包含从 Unifont 提取的字形，仍须保留字体许可及版权说明；不能将字形作为本项目 MIT 代码重新授权。构建脚本会将完整字体许可文本与 [版权声明](docs/FONT-COPYRIGHT-Unifont.txt) 一并复制到本地 UMAF 启动包。

## Universal AMD Form Browser（UMAF）

参考上游为 [DavidS95/Smokeless_UMAF](https://github.com/DavidS95/Smokeless_UMAF)。本项目使用的四个输入 EFI，与固定提交 `c003b126cab6e29b1d72d061d59cea9e721a6910` 中的普通版 ZIP 完全匹配；精确下载地址、归档哈希及放置方式见 [inputs/README.md](inputs/README.md)。

上游 README 说明其为原始项目备份，UI 组件来自标准 edk2 包。核对时该仓库没有独立 LICENSE 文件，不应据此推定整包二进制可按本项目 MIT 许可再分发。本公开仓库不包含上述四个 EFI，也不包含由它们生成的启动包。

## OEM 固件与界面原文

`M6501RMAS.313` 是用户提供的输入，仅在本地读取。BIOS 固件、原始 EFI 模块、标识、商标及界面原文的权利属于各自权利人。翻译 CSV 为建立替换映射而保留界面原文；本项目仅对新增的翻译贡献主张相应权利，不以根目录许可证重新授权原文或固件。

公开仓库排除了 OEM 镜像、原始 EFI 模块、生成镜像与包含第三方二进制的历史归档。

## 外部构建和预览依赖

Python、`uefi_firmware`、Pillow、MSYS2/GCC、GNU-EFI、QEMU 和 OVMF 由使用者另行安装，不随本仓库分发，分别适用其各自许可证。`requirements.txt` 只声明 Python 依赖。
