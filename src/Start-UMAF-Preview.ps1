param(
    [string]$QemuPath,
    [string]$OvmfDirectory,
    [switch]$OemForms,
    [string]$BiosPath,
    [string]$EfiIncludePath
)

$ErrorActionPreference = 'Stop'
$work = $null
$process = $null

function Show-Fatal([string]$Message) {
    Write-Host $Message -ForegroundColor Red
    if ($work) { Write-Host "诊断目录：$work" }
    exit 1
}

try {
    $source = $PSScriptRoot
    if (-not (Test-Path -LiteralPath (Join-Path $source 'BootCore.efi'))) {
        $source = Join-Path (Split-Path $PSScriptRoot -Parent) 'dist/zh-CN'
    }
    if (($BiosPath -or $EfiIncludePath) -and -not $OemForms) {
        throw '-BiosPath / -EfiIncludePath 仅用于 -OemForms 预览。'
    }
    $required = @(
        'EFI\Boot\Bootx64.efi',
        'BootCore.efi',
        'SetupBrowser.efi',
        'DisplayEngine.efi',
        'UiApp.efi',
        'patch_preview_ovmf.py',
        'hii_strings.py',
        'uefi_text.py',
        'patch_display_width.py',
        'SHA256SUMS.txt'
    )
    if ($OemForms) { $required += 'oem_forms.py', 'oem_forms_preview.c' }
    foreach ($item in $required) {
        if (-not (Test-Path -LiteralPath (Join-Path $source $item))) {
            throw "缺少文件：$item"
        }
    }
    $uiApp = Join-Path $source 'UiApp.efi'

    foreach ($line in Get-Content -LiteralPath (Join-Path $source 'SHA256SUMS.txt')) {
        if ($line -notmatch '^([0-9A-Fa-f]{64})  (.+)$') {
            throw 'SHA256SUMS.txt 格式错误。'
        }
        $path = Join-Path $source ($Matches[2] -replace '/', '\')
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "哈希清单中的文件缺失：$($Matches[2])"
        }
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $Matches[1]) {
            throw "文件哈希与 SHA256SUMS.txt 不符：$($Matches[2])"
        }
    }

    if (-not $QemuPath) {
        $qemu = Get-Command 'qemu-system-x86_64w.exe' -CommandType Application -ErrorAction SilentlyContinue
        if (-not $qemu) {
            $qemu = Get-Command 'qemu-system-x86_64.exe' -CommandType Application -ErrorAction SilentlyContinue
        }
        if (-not $qemu) {
            throw '未找到 QEMU；请加入 PATH 或使用 -QemuPath 指定程序路径。'
        }
        $QemuPath = $qemu.Source
    }
    if (-not (Test-Path -LiteralPath $QemuPath -PathType Leaf)) {
        throw "指定的 QEMU 程序不存在：$QemuPath"
    }
    $QemuPath = (Resolve-Path -LiteralPath $QemuPath).Path
    $python = Get-Command 'python.exe' -ErrorAction SilentlyContinue
    if (-not $python) {
        $python = Get-Command 'python' -ErrorAction SilentlyContinue
    }
    if (-not $python) {
        throw '未找到 Python 3，请安装 Python 并加入 PATH。'
    }
    & $python.Source -c 'import uefi_firmware' 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw '当前 Python 缺少 uefi_firmware 模块；请运行：python -m pip install uefi_firmware==1.17'
    }
    if (-not $OvmfDirectory) {
        $qemuDir = Split-Path -Path $QemuPath -Parent
        $OvmfDirectory = Join-Path (Split-Path -Path $qemuDir -Parent) 'share\qemu'
    }
    $ovmfDir = $OvmfDirectory
    $ovmfCode = Join-Path $ovmfDir 'OVMF_CODE_4M.fd'
    $ovmfVars = Join-Path $ovmfDir 'OVMF_VARS_4M.fd'
    if (-not (Test-Path -LiteralPath $ovmfCode) -or -not (Test-Path -LiteralPath $ovmfVars)) {
        throw "未找到 OVMF 固件：$ovmfDir；请使用 -OvmfDirectory 指定固件目录。"
    }

    if ($OemForms) {
        if (-not $BiosPath) {
            $repo = Split-Path $PSScriptRoot -Parent
            if ((Split-Path $repo -Leaf) -eq 'dist') { $repo = Split-Path $repo -Parent }
            $BiosPath = Join-Path $repo 'inputs/bios/M6501RMAS.313'
            if (-not (Test-Path -LiteralPath $BiosPath -PathType Leaf)) {
                Add-Type -AssemblyName System.Windows.Forms
                $dialog = New-Object System.Windows.Forms.OpenFileDialog
                try {
                    $dialog.Title = '选择原版 M6501RMAS.313（SHA-256 必须匹配）'
                    $dialog.Filter = 'ASUS BIOS (*.313)|*.313|所有文件 (*.*)|*.*'
                    if ($dialog.ShowDialog() -ne 'OK') { throw '未选择 BIOS，已取消预览。' }
                    $BiosPath = $dialog.FileName
                } finally { $dialog.Dispose() }
            }
        }
        if (-not (Test-Path -LiteralPath $BiosPath -PathType Leaf)) { throw "BIOS 文件不存在：$BiosPath" }
        $BiosPath = (Resolve-Path -LiteralPath $BiosPath).Path
        if ((Get-FileHash -LiteralPath $BiosPath -Algorithm SHA256).Hash -ne 'E0E2C51DA5B47B19809867339D331A341DE84E5443B39870C4936EA0CAB0454E') {
            throw 'BIOS SHA-256 不匹配；只接受 inputs/SHA256SUMS.txt 指定的原版 M6501RMAS.313。'
        }
        $gcc = Get-Command 'gcc.exe' -CommandType Application -ErrorAction SilentlyContinue
        if (-not $gcc) { throw 'OEM 表单预览需 x86_64 MinGW-w64 GCC，请将 gcc.exe 加入 PATH。' }
        if (-not $EfiIncludePath) {
            $msysRoot = Split-Path (Split-Path (Split-Path $gcc.Source -Parent) -Parent) -Parent
            $EfiIncludePath = Join-Path $msysRoot 'usr/include/efi'
        }
        if (-not (Test-Path -LiteralPath (Join-Path $EfiIncludePath 'efi.h') -PathType Leaf)) {
            throw "未找到 GNU-EFI 头文件：$EfiIncludePath；请用 -EfiIncludePath 指定目录。"
        }
        $EfiIncludePath = (Resolve-Path -LiteralPath $EfiIncludePath).Path
    }

    $work = Join-Path $env:TEMP ('UMAF_Preview_' + [guid]::NewGuid().ToString('N'))
    $fatRoot = Join-Path $work 'fat'
    New-Item -ItemType Directory -Path (Join-Path $fatRoot 'EFI\Boot') -Force | Out-Null

    Copy-Item -LiteralPath (Join-Path $source 'EFI') -Destination $fatRoot -Recurse -Force
    Copy-Item -LiteralPath (Join-Path $source 'BootCore.efi') -Destination $fatRoot -Force
    Copy-Item -LiteralPath (Join-Path $source 'SetupBrowser.efi') -Destination $fatRoot -Force
    Copy-Item -LiteralPath (Join-Path $source 'DisplayEngine.efi') -Destination $fatRoot -Force
    New-Item -ItemType File -Path (Join-Path $fatRoot 'UMAF_PREVIEW') | Out-Null

    # 预览副本只把 UiApp 的调试断言入口改为 ret；原文件保持不变。
    $uiBytes = [IO.File]::ReadAllBytes($uiApp)
    if ($uiBytes[0x4EA] -ne 0x80) {
        throw 'UiApp.efi 的断言入口与预期不符，已取消预览。'
    }
    $uiBytes[0x4EA] = 0xC3
    [IO.File]::WriteAllBytes((Join-Path $fatRoot 'UiApp.efi'), $uiBytes)

    if ($OemForms) {
        Write-Host '正在提取原 BIOS 的 CBS/PBS 表单并编译只读预览...' -ForegroundColor Cyan
        & $python.Source -B (Join-Path $source 'oem_forms.py') --bios $BiosPath --out (Join-Path $work 'oem_forms_data.h') > (Join-Path $work 'extract.log')
        if ($LASTEXITCODE -ne 0) { throw 'OEM 表单提取失败。' }
        Copy-Item -LiteralPath (Join-Path $source 'oem_forms_preview.c') -Destination $work
        Push-Location $work
        try {
            & $gcc.Source -Wall -Wextra -Werror -nostdlib -ffreestanding -fno-stack-protector -mno-red-zone `
                -I $EfiIncludePath '-Wl,--subsystem,10' '-Wl,-e,efi_main' '-Wl,--no-insert-timestamp' `
                -o oem_forms_preview.efi oem_forms_preview.c *> (Join-Path $work 'compile.log')
            if ($LASTEXITCODE -ne 0) { throw "OEM 预览编译失败，见 $work/compile.log" }
        } finally { Pop-Location }
        Copy-Item -LiteralPath (Join-Path $work 'oem_forms_preview.efi') -Destination (Join-Path $fatRoot 'BootCore.efi') -Force
    }

    $varsCopy = Join-Path $work 'OVMF_VARS.fd'
    Copy-Item -LiteralPath $ovmfVars -Destination $varsCopy -Force
    $ovmfCodeCopy = Join-Path $work 'OVMF_CODE.fd'
    Copy-Item -LiteralPath $ovmfCode -Destination $ovmfCodeCopy -Force
    & $python.Source (Join-Path $source 'patch_preview_ovmf.py') --input $ovmfCodeCopy --output $ovmfCodeCopy
    if ($LASTEXITCODE -ne 0) {
        throw 'OVMF 临时副本汉化失败，已取消预览。'
    }

    $listener = New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, 0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()
    $title = 'Smokeless_UMAF_Preview'
    if ($OemForms) { $title = 'OEM_CBS_PBS_READ_ONLY_SIMULATED_VALUES' }
    $qemuArgs = @(
        '-name', $title
        '-machine', 'q35'
        '-m', '1024'
        '-smp', '2'
        '-drive', "if=pflash,format=raw,unit=0,readonly=on,file=$ovmfCodeCopy"
        '-drive', "if=pflash,format=raw,unit=1,file=$varsCopy"
        '-drive', "file=fat:rw:$fatRoot,format=raw,media=disk"
        '-boot', 'order=d,menu=on'
        '-vga', 'std'
        '-display', 'gtk'
        '-monitor', 'none'
        '-qmp', "tcp:127.0.0.1:$port,server=on,wait=off"
        '-nic', 'none'
        '-serial', "file:$work\serial.log"
        '-debugcon', "file:$work/debug.log"
        '-global', 'isa-debugcon.iobase=0xe9'
        '-no-reboot'
    )

    Write-Host '正在启动 QEMU 预览窗口...' -ForegroundColor Cyan
    if ($OemForms) {
        Write-Host '原 BIOS 表单只读回放；数值为模拟值，不执行 OEM 驱动或硬件回调。' -ForegroundColor Yellow
        Write-Host 'Esc 返回上级；从 CBS 根页退出后进入 PBS，再从 PBS 根页退出即关闭预览。'
    } else {
        Write-Host '普通预览显示通用 EDK2 界面；CBS/PBS 请使用 Start-OEM-Forms-Preview.cmd。'
    }
    # Windows Start-Process 拼接参数数组，不自动保留含空格参数的边界。
    $quotedArgs = ($qemuArgs | ForEach-Object { '"' + $_ + '"' }) -join ' '
    $process = Start-Process -FilePath $QemuPath -ArgumentList $quotedArgs -PassThru `
        -RedirectStandardOutput (Join-Path $work 'qemu-stdout.log') -RedirectStandardError (Join-Path $work 'qemu-stderr.log')
    [ordered]@{
        mode = $(if ($OemForms) { 'oem-forms-read-only' } else { 'umaf' })
        pid = $process.Id; qmpPort = $port; work = $work; arguments = $qemuArgs
        bios = $(if ($OemForms) { $BiosPath } else { $null })
        wrapperSha256 = (Get-FileHash -LiteralPath (Join-Path $fatRoot 'EFI/Boot/Bootx64.efi')).Hash
    } | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $work 'session.json') -Encoding UTF8
    Write-Host "预览日志与临时文件：$work"
    Start-Sleep -Milliseconds 1500
    if ($process.HasExited) {
        throw "QEMU 启动失败（退出码 $($process.ExitCode)）；见 $work/qemu-stderr.log。"
    }
} catch {
    if ($process -and -not $process.HasExited) { Stop-Process -Id $process.Id -ErrorAction SilentlyContinue }
    Show-Fatal $_.Exception.Message
}
