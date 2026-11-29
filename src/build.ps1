# 重建 UMAF 中文启动包与 BIOS 镜像，并生成各自的哈希清单。
# 用法：pwsh -File src/build.ps1
param([string]$EfiIncludePath)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Path $PSScriptRoot -Parent
$source = Join-Path $root 'inputs\umaf'
$dist = Join-Path $root 'dist\zh-CN'
if (Test-Path -LiteralPath (Join-Path $dist 'UMAF_PREVIEW')) { throw '正式启动包不能包含预览标记 UMAF_PREVIEW' }

foreach ($line in Get-Content -LiteralPath (Join-Path $root 'inputs\SHA256SUMS.txt')) {
    $expected, $relative = $line -split '  ', 2
    $path = Join-Path (Join-Path $root 'inputs') $relative
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "缺少原始输入：$relative；请按 inputs/README.md 准备文件。"
    }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $expected) {
        throw "原始输入哈希不符：$relative"
    }
}

$gcc = Get-Command 'gcc.exe' -CommandType Application -ErrorAction Stop
if (-not $EfiIncludePath) {
    $msysRoot = Split-Path (Split-Path (Split-Path $gcc.Source -Parent) -Parent) -Parent
    $EfiIncludePath = Join-Path $msysRoot 'usr\include\efi'
}
if (-not (Test-Path -LiteralPath (Join-Path $EfiIncludePath 'efi.h') -PathType Leaf)) {
    throw "未找到 GNU-EFI 头文件：$EfiIncludePath；请使用 -EfiIncludePath 指定包含 efi.h 的目录。"
}
$EfiIncludePath = (Resolve-Path -LiteralPath $EfiIncludePath).Path

# gcc 在中文路径下建不出输出文件，中间产物全放 ASCII 临时目录。
$tmp = Join-Path $env:TEMP ('umaf_build_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
New-Item -ItemType Directory -Force -Path $dist, (Join-Path $dist 'EFI\Boot') | Out-Null

try {
    # 1. 字符串包：en-US HII 包原位替换为中文（包长度、ID、偏移不变）
    Push-Location $source
    try {
        python (Join-Path $root 'src\hii_strings.py') build `
            --table (Join-Path $root 'i18n\zh-CN.csv') --out $tmp UiApp.efi DisplayEngine.efi
        if ($LASTEXITCODE -ne 0) { throw 'UMAF 字符串包构建失败' }
    } finally { Pop-Location }
    python (Join-Path $root 'src\patch_ui_languages.py') --input (Join-Path $tmp 'UiApp.efi') --output (Join-Path $tmp 'UiApp.efi')
    if ($LASTEXITCODE -ne 0) { throw '中文语言列表修复失败' }
    python (Join-Path $root 'src\patch_display_width.py') --input (Join-Path $tmp 'DisplayEngine.efi') --output (Join-Path $tmp 'DisplayEngine.efi')
    if ($LASTEXITCODE -ne 0) { throw '显示引擎列宽修复失败' }

    # 2. 字体包 + 包装器（Bootx64：注入字体后链式启动 BootCore.efi）
    $tables = @(Get-ChildItem -LiteralPath (Join-Path $root 'i18n') -Filter '*.csv' | Sort-Object Name | ForEach-Object { $_.FullName })
    python (Join-Path $root 'src\mkfont.py') --table $tables --out (Join-Path $tmp 'font_pkg.c')
    if ($LASTEXITCODE -ne 0) { throw '字体包构建失败' }
    python (Join-Path $root 'src\runtime_strings.py') --table $tables --out (Join-Path $tmp 'runtime_strings.h')
    if ($LASTEXITCODE -ne 0) { throw '运行时汉化映射构建失败' }
    Copy-Item (Join-Path $root 'src\wrap.c') (Join-Path $tmp 'wrap.c') -Force
    Copy-Item (Join-Path $root 'src\runtime_hii.h') $tmp -Force
    Copy-Item (Join-Path $root 'src\runtime_console.h') $tmp -Force
    Copy-Item (Join-Path $root 'src\runtime_font.h') $tmp -Force
    Push-Location $tmp
    try {
        # --no-insert-timestamp：去掉 PE 头时间戳，保证重复构建得到相同字节
        & $gcc.Source -nostdlib -ffreestanding -fno-stack-protector -mno-red-zone `
            -I $EfiIncludePath '-Wl,--subsystem,10' '-Wl,-e,efi_main' `
            '-Wl,--no-insert-timestamp' -o Bootx64.efi wrap.c font_pkg.c
        if ($LASTEXITCODE -ne 0) { throw 'EFI 包装器编译失败' }
        if (-not (Test-Path (Join-Path $tmp 'Bootx64.efi'))) { throw 'gcc 未产出 Bootx64.efi' }
    } finally { Pop-Location }

    # 3. 组装交付目录
    Copy-Item (Join-Path $tmp 'UiApp.efi'), (Join-Path $tmp 'DisplayEngine.efi') $dist -Force
    Copy-Item (Join-Path $tmp 'Bootx64.efi') (Join-Path $dist 'EFI\Boot\Bootx64.efi') -Force
    Copy-Item (Join-Path $source 'SetupBrowser.efi') $dist -Force
    Copy-Item (Join-Path $source 'EFI\Boot\Bootx64.efi') (Join-Path $dist 'BootCore.efi') -Force
    Copy-Item (Join-Path $root 'src\Start-UMAF-Preview.cmd'), (Join-Path $root 'src\Start-UMAF-Preview.ps1') $dist -Force
    Copy-Item (Join-Path $root 'src\patch_preview_ovmf.py'), (Join-Path $root 'src\hii_strings.py') $dist -Force
    Copy-Item (Join-Path $root 'src\uefi_text.py') $dist -Force
    Copy-Item (Join-Path $root 'src\patch_display_width.py') $dist -Force
    Copy-Item (Join-Path $root 'src\Start-OEM-Forms-Preview.cmd'), (Join-Path $root 'src\oem_forms.py'), (Join-Path $root 'src\oem_forms_preview.c') $dist -Force
    Copy-Item (Join-Path $root 'docs\FONT-LICENSE-Unifont.txt') $dist -Force
    Copy-Item (Join-Path $root 'docs\FONT-COPYRIGHT-Unifont.txt') $dist -Force
    Copy-Item (Join-Path $root 'docs\README-dist.md') (Join-Path $dist 'README.md') -Force
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}

# 4. 哈希清单
$order = @(
    'UiApp.efi', 'DisplayEngine.efi', 'SetupBrowser.efi', 'EFI/Boot/Bootx64.efi', 'BootCore.efi',
    'Start-UMAF-Preview.cmd', 'Start-UMAF-Preview.ps1', 'patch_preview_ovmf.py', 'hii_strings.py', 'uefi_text.py', 'patch_display_width.py',
    'Start-OEM-Forms-Preview.cmd', 'oem_forms.py', 'oem_forms_preview.c',
    'README.md', 'FONT-LICENSE-Unifont.txt', 'FONT-COPYRIGHT-Unifont.txt'
)
$lines = foreach ($rel in $order) {
    $path = Join-Path $dist ($rel -replace '/', '\')
    '{0}  {1}' -f (Get-FileHash $path -Algorithm SHA256).Hash, $rel
}
[IO.File]::WriteAllLines((Join-Path $dist 'SHA256SUMS.txt'), $lines, (New-Object System.Text.UTF8Encoding($false)))
$lines
"built $($order.Count) artifacts into $dist"

python (Join-Path $root 'src\patch_bios.py')
if ($LASTEXITCODE -ne 0) { throw 'BIOS 镜像构建失败' }
$firmware = Join-Path $root 'dist\firmware'
$firmwareHashes = foreach ($name in 'M6501RMAS.zh-CN.313', 'M6501RMAS.zh-CN.rom') {
    '{0}  {1}' -f (Get-FileHash -LiteralPath (Join-Path $firmware $name) -Algorithm SHA256).Hash, $name
}
[IO.File]::WriteAllLines((Join-Path $firmware 'SHA256SUMS.txt'), $firmwareHashes, (New-Object System.Text.UTF8Encoding($false)))
$firmwareHashes
