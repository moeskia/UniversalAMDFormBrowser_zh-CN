param(
    [string]$QemuPath,
    [string]$OvmfDirectory
)

$ErrorActionPreference = 'Stop'

function Show-Fatal([string]$Message) {
    Write-Host $Message -ForegroundColor Red
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show($Message, 'UMAF 预览', 'OK', 'Error') | Out-Null
    } catch {
        Read-Host '按 Enter 退出'
    }
    exit 1
}

try {
    $source = $PSScriptRoot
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
        throw '当前 Python 缺少 uefi_firmware 模块；请运行：python -m pip install uefi_firmware'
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

    Get-ChildItem -Path $env:TEMP -Directory -Filter 'UMAF_Preview_*' -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -lt (Get-Date).AddHours(-6) } |
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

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

    $varsCopy = Join-Path $work 'OVMF_VARS.fd'
    Copy-Item -LiteralPath $ovmfVars -Destination $varsCopy -Force
    $ovmfCodeCopy = Join-Path $work 'OVMF_CODE.fd'
    Copy-Item -LiteralPath $ovmfCode -Destination $ovmfCodeCopy -Force
    & $python.Source (Join-Path $source 'patch_preview_ovmf.py') --input $ovmfCodeCopy --output $ovmfCodeCopy
    if ($LASTEXITCODE -ne 0) {
        throw 'OVMF 临时副本汉化失败，已取消预览。'
    }

    $qemuArgs = @(
        '-name', 'Smokeless_UMAF_Preview'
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
        '-nic', 'none'
        '-serial', "file:$work\serial.log"
        '-no-reboot'
    )

    Write-Host '正在启动 QEMU 预览窗口...' -ForegroundColor Cyan
    Write-Host '提示：QEMU 只能显示通用 EDK2 界面，不包含 AMD PBS/CBS 菜单。' -ForegroundColor Yellow
    $process = Start-Process -FilePath $QemuPath -ArgumentList $qemuArgs -PassThru
    Start-Sleep -Milliseconds 1500
    if ($process.HasExited) {
        throw "QEMU 启动失败（退出码 $($process.ExitCode)）。"
    }
} catch {
    Show-Fatal $_.Exception.Message
}
