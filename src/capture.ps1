param(
    [string]$QemuPath,
    [string]$OvmfDirectory
)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Path $PSScriptRoot -Parent
$work = Join-Path $env:TEMP ('umaf_capture_' + [guid]::NewGuid().ToString('N'))
$fat = Join-Path $work 'fat'
if (-not $QemuPath) {
    $qemu = Get-Command 'qemu-system-x86_64.exe' -CommandType Application -ErrorAction SilentlyContinue
    if (-not $qemu) { throw '未找到 QEMU；请加入 PATH 或使用 -QemuPath 指定程序路径。' }
    $QemuPath = $qemu.Source
}
if (-not (Test-Path -LiteralPath $QemuPath -PathType Leaf)) {
    throw "指定的 QEMU 程序不存在：$QemuPath"
}
$QemuPath = (Resolve-Path -LiteralPath $QemuPath).Path
if (-not $OvmfDirectory) {
    $OvmfDirectory = Join-Path (Split-Path (Split-Path $QemuPath -Parent) -Parent) 'share\qemu'
}
$ovmf = $OvmfDirectory
foreach ($name in 'OVMF_CODE_4M.fd', 'OVMF_VARS_4M.fd') {
    if (-not (Test-Path -LiteralPath (Join-Path $ovmf $name) -PathType Leaf)) {
        throw "未找到 OVMF 固件：$ovmf\$name；请使用 -OvmfDirectory 指定固件目录。"
    }
}
$port = 4620
New-Item -ItemType Directory -Path (Join-Path $fat 'EFI\Boot') -Force | Out-Null
Copy-Item -Recurse -Force (Join-Path $root 'dist\zh-CN\*') $fat
New-Item -ItemType File -Path (Join-Path $fat 'UMAF_PREVIEW') | Out-Null

# 断言入口只修改临时 FAT 副本。
$ui = Join-Path $fat 'UiApp.efi'
$bytes = [IO.File]::ReadAllBytes($ui)
if ($bytes[0x4EA] -ne 0x80) { throw 'UiApp.efi 的断言入口与预期不符' }
$bytes[0x4EA] = 0xC3
[IO.File]::WriteAllBytes($ui, $bytes)
Copy-Item (Join-Path $ovmf 'OVMF_VARS_4M.fd') (Join-Path $work 'OVMF_VARS.fd')
$code = Join-Path $work 'OVMF_CODE.fd'
Copy-Item (Join-Path $ovmf 'OVMF_CODE_4M.fd') $code
python (Join-Path $root 'src\patch_preview_ovmf.py') --input $code --output $code
if ($LASTEXITCODE -ne 0) { throw '临时 OVMF 汉化失败' }

$process = Start-Process $QemuPath -WindowStyle Hidden -PassThru -ArgumentList @(
    '-name', 'UMAF_Chinese_Capture', '-machine', 'q35', '-m', '1024', '-smp', '2',
    '-drive', "if=pflash,format=raw,unit=0,readonly=on,file=$code",
    '-drive', "if=pflash,format=raw,unit=1,file=$work\OVMF_VARS.fd",
    '-drive', "file=fat:rw:$fat,format=raw,media=disk", '-boot', 'order=d,menu=on',
    '-vga', 'std', '-display', 'none', '-monitor', "tcp:127.0.0.1:$port,server,nowait",
    '-nic', 'none', '-serial', "file:$work\serial.log", '-no-reboot')
try {
    for ($i = 0; $i -lt 80; $i++) {
        if ($process.HasExited) { throw 'QEMU 提前退出' }
        if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { break }
        Start-Sleep -Milliseconds 250
    }
    for ($frame = 1; $frame -le 26; $frame++) {
        if ($process.HasExited) { throw 'QEMU 抓帧期间退出' }
        $shot = Join-Path $work "frame$frame.ppm"
        $client = [Net.Sockets.TcpClient]::new('127.0.0.1', $port)
        try {
            $writer = [IO.StreamWriter]::new($client.GetStream())
            $writer.AutoFlush = $true
            $writer.WriteLine("screendump $shot")
            Start-Sleep -Milliseconds 300
        } finally { $client.Dispose() }
        Start-Sleep -Milliseconds 500
    }
    $deviceShot = Join-Path $work 'device-manager.ppm'
    $client = [Net.Sockets.TcpClient]::new('127.0.0.1', $port)
    try {
        $writer = [IO.StreamWriter]::new($client.GetStream())
        $writer.AutoFlush = $true
        $writer.WriteLine('sendkey ret')
        Start-Sleep -Seconds 1
        $languageShot = Join-Path $work 'language.ppm'
        $writer.WriteLine("screendump $languageShot")
        Start-Sleep -Milliseconds 500
        $writer.WriteLine('sendkey esc')
        Start-Sleep -Milliseconds 500
        $writer.WriteLine('sendkey down')
        Start-Sleep -Milliseconds 500
        $writer.WriteLine('sendkey ret')
        Start-Sleep -Seconds 3
        $writer.WriteLine("screendump $deviceShot")
        Start-Sleep -Milliseconds 500
        $writer.WriteLine('sendkey down')
        Start-Sleep -Milliseconds 300
        $writer.WriteLine('sendkey down')
        Start-Sleep -Milliseconds 500
        $ramShot = Join-Path $work 'ram-disk.ppm'
        $writer.WriteLine("screendump $ramShot")
        Start-Sleep -Milliseconds 500
        $writer.WriteLine('sendkey esc')
        Start-Sleep -Milliseconds 500
        for ($i = 0; $i -lt 3; $i++) {
            $writer.WriteLine('sendkey down')
            Start-Sleep -Milliseconds 300
        }
        Start-Sleep -Milliseconds 500
        $continueShot = Join-Path $work 'continue.ppm'
        $writer.WriteLine("screendump $continueShot")
        Start-Sleep -Milliseconds 500
        python -c "from PIL import Image; import sys; assert Image.open(sys.argv[1]).getpixel((264,352)) == (0,0,0), 'Continue was not selected'" $continueShot
        if ($LASTEXITCODE -ne 0) { throw '未选中“继续”，已取消退出回归' }
        $writer.WriteLine('sendkey ret')
        Start-Sleep -Seconds 1
    } finally { $client.Dispose() }
    if (-not $process.WaitForExit(15000)) {
        $client = [Net.Sockets.TcpClient]::new('127.0.0.1', $port)
        try {
            $writer = [IO.StreamWriter]::new($client.GetStream())
            $writer.AutoFlush = $true
            $writer.WriteLine("screendump $work\continue-failed.ppm")
            Start-Sleep -Milliseconds 500
        } finally { $client.Dispose() }
        throw "选择‘继续’后预览没有正常关闭；日志：$work"
    }
    if ($process.ExitCode -ne 0) { throw "预览退出码异常：$($process.ExitCode)" }
} finally {
    if (-not $process.HasExited) { $process | Stop-Process -Force }
}

$preview = Join-Path $root 'docs\previews'
New-Item -ItemType Directory -Path $preview -Force | Out-Null
@'
from pathlib import Path
from PIL import Image
import sys
image = Image.open(sys.argv[1])
output = Path(sys.argv[2])
image.save(output / 'umaf-main.png')
image.crop((240, 225, 1040, 400)).resize((1600, 350), Image.Resampling.NEAREST).save(output / 'umaf-detail.png')
Image.open(sys.argv[3]).save(output / 'umaf-device-manager.png')
Image.open(sys.argv[4]).save(output / 'umaf-ram-disk.png')
Image.open(sys.argv[5]).save(output / 'umaf-language.png')
Image.open(sys.argv[6]).save(output / 'umaf-continue.png')
'@ | python - $shot $preview $deviceShot $ramShot $languageShot $continueShot
if ($LASTEXITCODE -ne 0) { throw '预览图转换失败' }
"预览图：$preview\umaf-main.png"
"原始抓帧与日志：$work"
'已验证：选择“继续”后 QEMU 正常退出，退出码 0。'
