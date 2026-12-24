# 1401 one-click preflight for Lenovo Legion R9000P 2024 (7945HX + RTX 4060 Laptop + MT7922)
# Checks + launches 1401.exe. Never erases a disk, never changes BIOS, never switches GPU mode.
# Does NOT check the USB stick (capacity/presence) - verify it in 1401's Create step.
# Only write: turn off Fast Startup, after the single confirmation (elevates only for that).
# NOTE: this file must stay UTF-8 with BOM + CRLF, or Windows PowerShell 5.1 garbles the Chinese.
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$app  = Join-Path $root '1401'
$exe  = Join-Path $app '1401.exe'
$manifestPath = Join-Path $app 'BUILD-MANIFEST.json'
$powerKey = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power'

function Say($t, $c='Gray') { Write-Host $t -ForegroundColor $c }
function Stop-With($msg, $code, $hint='') {
    Say "[停] $msg" 'Red'
    if ($hint) { Say $hint 'Yellow' }
    Read-Host '按回车退出'
    exit $code
}
trap { Say "[停] 预检脚本出错: $_" 'Red'; Say '把这个窗口截图回传, 不要当作通过。' 'Yellow'; Read-Host '按回车退出'; exit 3 }

Say ''
Say '=== 1401 一键预检 (R9000P 2024) ===' 'Cyan'
Say '[提醒] 本包目标 macOS 26 Tahoe; 本机 recipe 仍是 untested, 云端未真机验证, 不保证一次进桌面。第一次装当测试: 先备份, Windows 留主力。' 'Yellow'
Say '[提醒] 已知严重个案: 关机后无法 POST (#136)、U 盘变砖 (#233)、Apple ID 封锁 (#90), 概率未知。' 'Yellow'

# 1. Entry files exist (seconds). Full hash verification comes after the GPU gate,
#    so hybrid-mode users do not pay for hashing first.
foreach ($p in @($exe, (Join-Path $app 'engine\python\python.exe'), $manifestPath)) {
    if (-not (Test-Path -LiteralPath $p)) { Stop-With "包不完整, 缺: $p" 1 '先查 Windows 安全中心隔离区有没有隔离本包文件 (不要关杀毒); 没有就重新下载整个 zip 并核对 SHA256 后重新解压, 不要只拷单个文件。' }
}

# 1b. Path gate: Chinese/space/OneDrive/temp paths break Python/1401 in ways
#     a novice cannot read. Stop early with one clear instruction.
if ($root -match '[^\x00-\x7F]' -or $root -match ' ' -or $root -match 'OneDrive' -or $root -match '\\Temp\\' -or $root.Length -gt 80) {
    Stop-With "解压路径不合格: $root" 1 '把整个文件夹移到短英文路径再双击, 例如 C:\1401-oneclick-R9000P2024 (不要放桌面/文档同步目录, 不要在压缩包里直接双击)。'
}
Say '正在查硬件, 可能要十几秒, 不要关窗口...' 'Cyan'
# Read-only warnings only (never hard-stop on these).
try {
    $bat = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($bat -and $bat.BatteryStatus -eq 1) { Say '[提醒] 似乎没插电源: Build/写 U 盘/装机全程插电。' 'Yellow' }
    $freeGB = [math]::Round((Get-PSDrive $env:SystemDrive.TrimEnd(':')).Free / 1GB)
    if ($freeGB -lt 30) { Say "[提醒] 系统盘只剩约 $freeGB GB: Build 要下载恢复镜像, 先腾空间 (建议 >=30GB)。" 'Yellow' }
} catch {}

# 2. Hardware summary + hybrid-mode hard gate (the #1 silent failure).
$cpu  = (Get-CimInstance Win32_Processor | Select-Object -First 1).Name
$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name })
$net  = @(Get-PnpDevice -Class Net -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'OK' } | Where-Object { $_.InstanceId -match 'VEN_14C3' })
$wifiId = 'unknown'
$wifi = '未识别 (备有线, 不要指望 Wi-Fi)'
if (($net | ForEach-Object InstanceId) -match 'DEV_7922') { $wifiId = '7922'; $wifi = 'MT7922 (DEV_7922)' }
elseif (($net | ForEach-Object InstanceId) -match 'DEV_0616') { $wifiId = '0616'; $wifi = 'RZ616/MT7922 变体 (DEV_0616)' }
Say "$cpu | $($gpus -join ' + ') | Wi-Fi: $wifi"
if ($cpu -notmatch '7945HX') { Say '[提醒] 不是 7945HX, 本包的拯救者适配指南可能不适用。' 'Yellow' }
if ($wifiId -eq '7922') {
    Say '[提醒] DEV_7922: Build 时勾 Include experimental drivers 即把实验驱动启用进 EFI, 进桌面直接验证 (1401.app 里没有 WiFi 开关, 不要乱开里面的实验项); 不保证稳定, 备有线。' 'Yellow'
} elseif ($wifiId -eq '0616') {
    Say '[提醒] DEV_0616 (RZ616) 与 DEV_7922 同为 MT7922: AirportMtkWlan Tahoe 构建在 macOS 26 可匹配 (MinKernel 25.0.0, 不能混用 Sequoia 构建), Build 时勾 Include experimental drivers 即启用进 EFI, 进桌面直接验证 (1401.app 里没有 WiFi 开关); 不保证稳定, 安装全程插有线。' 'Yellow'
}
if ($gpus -match 'Radeon.*610M|AMD Radeon\(TM\) Graphics') {
    Stop-With '还在混合模式: 核显 610M 可见。macOS 内屏会黑/无加速, 现在扫描做的 EFI 不能用。' 2 `
        '先做: 联想电脑管家 (或 Lenovo Vantage/Legion Zone) -> 显卡工作模式 -> 独显直连 (dGPU), 重启 Windows, 再双击本脚本。不要在设备管理器禁用核显骗过预检, 那样扫出的 EFI 是假的。'
}
if ($gpus.Count -ne 1) {
    Stop-With "显示适配器不止一个 ($($gpus -join ' + ')), 仍是混合模式或驱动异常, 现在扫描做的 EFI 不能用。" 2 `
        '先做: 独显直连重启, 确认设备管理器只显示 RTX 4060 再双击本脚本。若多出的是串流/投屏虚拟显示适配器, 先卸载/禁用那个虚拟适配器 (不是核显) 再跑。'
}
if (-not ($gpus -match 'RTX 4060')) {
    Stop-With '没看到 RTX 4060, 独显直连可能没生效, 现在扫描做的 EFI 不能用。' 2 `
        '先做: 联想电脑管家 -> 显卡工作模式 -> 独显直连 (dGPU), 重启 Windows, 确认只显示 RTX 4060 再双击本脚本。'
}
Say '[ok] 未见核显, 只见 RTX 4060 (与独显直连相符; 是否真直连以联想管家显示为准)' 'Green'
$snd = @(Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'OK' } | Where-Object { $_.InstanceId -match 'HDAUDIO\\FUNC_01&VEN_10EC&DEV_0287' })
if ($snd.Count -gt 0) {
    Say '[ok] 声卡 ALC287 已识别 (待 Build 勾实验驱动+联网下载 SimpleHDA, Build 勾实验驱动即启用进 EFI, 进桌面直接验证扬声器/耳机/麦克风 (1401.app 里没有声卡开关))。' 'Green'
} else {
    Say '[提醒] 没识别到 ALC287 声卡 (HDAUDIO VEN_10EC DEV_0287): 原生音频路径不会启用, 模拟音频回落 NMXAudio, 内扬可能无声。先确认 Windows 里 Realtek 声卡正常再 Build。' 'Yellow'
}

# 3. Package integrity: FULL SHA256 of every manifest file, every run.
#    No hash cache: a size/mtime cache can bless a corrupted or swapped file.
#    This takes a while on a big package; that is intentional.
try { $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json }
catch { Stop-With "程序包校验读不到 manifest: $_" 1 '先查 Windows 安全中心隔离区有没有隔离本包文件 (不要关杀毒); 没有就重新下载整个 zip 并核对 SHA256 后重新解压, 不要只拷单个文件。' }
$props = @()
if ($manifest -and $manifest.files) { $props = @($manifest.files.PSObject.Properties) }
if ($props.Count -le 0) {
    Stop-With '程序包校验失败: manifest 里没有文件条目 (空清单不能算通过)。' 1 '先查 Windows 安全中心隔离区有没有隔离本包文件 (不要关杀毒); 没有就重新下载整个 zip 并核对 SHA256 后重新解压, 不要只拷单个文件。'
}
$names = @($props | ForEach-Object { ($_.Name -replace '\\', '/').TrimStart('./') })
if ($names -notcontains 'engine/python/python.exe') {
    Stop-With '程序包校验失败: manifest 里没有 engine/python/python.exe 条目。' 1 '请重新解压整个压缩包。'
}
$onDisk = @(Get-ChildItem -LiteralPath $app -Recurse -File -Force | ForEach-Object { $_.FullName.Substring($app.Length+1) -replace '\\','/' } | Where-Object { $_ -ne 'BUILD-MANIFEST.json' })
$extra = @($onDisk | Where-Object { $names -notcontains $_ })
if ($extra.Count -gt 0) {
    Stop-With "程序包校验失败: 包内有多余文件 $($extra[0]) 等 $($extra.Count) 个, 可能被塞入。" 1 "先把你自己放进 1401 文件夹的东西移出去再跑: $($extra[0..([math]::Min(4,$extra.Count-1))] -join ', '); 不是你放的就重新解压干净的压缩包。" 
}
if ($names -notcontains '1401.exe') {
    Stop-With '程序包校验失败: manifest 里没有 1401.exe 条目, 这不是完整的一键包。' 1 '先查 Windows 安全中心隔离区有没有隔离本包文件 (不要关杀毒); 没有就重新下载整个 zip 并核对 SHA256 后重新解压, 不要只拷单个文件。'
}
Say "校验程序包哈希中 ($($props.Count) 个文件, 每次全量, 不要关窗口, 插上电源)..." 'Cyan'
$hashStart = Get-Date
$i = 0
foreach ($prop in $props) {
    $i++
    if ($i % 10 -eq 0) { $el=[int]((Get-Date)-$hashStart).TotalSeconds; Write-Progress -Activity "校验程序包哈希 $i/$($props.Count) 已用 ${el}秒 不要关窗口" -PercentComplete (100 * $i / $props.Count) }
    $expected = "$($prop.Value)".Trim().ToLower()
    if ($expected -notmatch '^[0-9a-f]{64}$') {
        Write-Progress -Activity '校验程序包哈希' -Completed
        Stop-With "程序包校验失败: manifest 条目哈希格式不对 $($prop.Name)" 1 '先查 Windows 安全中心隔离区有没有隔离本包文件 (不要关杀毒); 没有就重新下载整个 zip 并核对 SHA256 后重新解压, 不要只拷单个文件。'
    }
    $f = Join-Path $app ($prop.Name -replace '/', '\')
    if (-not (Test-Path -LiteralPath $f)) {
        Write-Progress -Activity '校验程序包哈希' -Completed
        Stop-With "程序包校验失败: 缺 $($prop.Name)" 1 '先查 Windows 安全中心隔离区有没有隔离本包文件 (不要关杀毒); 没有就重新下载整个 zip 并核对 SHA256 后重新解压, 不要只拷单个文件。'
    }
    $actual = $null
    try { $actual = (Get-FileHash -LiteralPath $f -Algorithm SHA256 -ErrorAction Stop).Hash.ToLower() }
    catch {
        Write-Progress -Activity '校验程序包哈希' -Completed
        Stop-With "程序包校验失败: 读不到 $($prop.Name): $_" 1 '先查 Windows 安全中心隔离区有没有隔离本包文件 (不要关杀毒); 没有就重新下载整个 zip 并核对 SHA256 后重新解压, 不要只拷单个文件。'
    }
    if ($actual -ne $expected) {
        Write-Progress -Activity '校验程序包哈希' -Completed
        Stop-With "程序包校验失败: 哈希不符 $($prop.Name)" 1 '先查 Windows 安全中心隔离区有没有隔离本包文件 (不要关杀毒); 没有就重新下载整个 zip 并核对 SHA256 后重新解压, 不要只拷单个文件。'
    }
}
Write-Progress -Activity '校验程序包哈希' -Completed
Say "[ok] 程序包完整 ($($props.Count) 个文件哈希全对, 含 1401.exe)" 'Green'

# 4. Read-only state for the single confirmation (no prompts yet).
$hib = $null
try { $hib = (Get-ItemProperty $powerKey -Name HiberbootEnabled -ErrorAction Stop).HiberbootEnabled } catch {}
# BitLocker: unreadable (common without admin) is UNKNOWN, not "off".
# Treat unknown as possibly-on so the recovery key gets saved either way.
$blState = 'unknown'
try {
    $bl = Get-BitLockerVolume -MountPoint $env:SystemDrive -ErrorAction Stop
    if ($null -eq $bl) { $blState = 'unknown' }
    elseif ($bl.ProtectionStatus -eq 'On' -or $bl.VolumeStatus -ne 'FullyDecrypted') { $blState = 'on' }
    else { $blState = 'off' }
} catch { $blState = 'unknown' }

Say ''
Say '1401 打开后只点四步:' 'Cyan'
Say ' 1) Check this PC  2) Build the Mac setup (必须选 macOS 26 Tahoe, 不要默认的 macOS 15; 勾 Include experimental drivers)'
Say ' 3) Your BIOS steps  4) Create the macOS stick (选对 U 盘, 会整盘擦除)'
Say ' 注意: 预检不查 U 盘 (插没插、容量够不够都不查), 第 4 步自己核对是 >=16GB 可整盘擦除的 U 盘。'
Say ' 注意: UAC 不止一次 - 关快速启动弹一次 (如需), 1401.exe 本身以管理员运行还会再弹, 写 U 盘时也可能弹; 核对程序名再同意。'
Say ''
Say '一次确认 (脚本替不了你, 都是提醒+确认, 不是强制校验):' 'Cyan'
Say ' [ ] recipe untested 风险已知: 不保证一次进桌面, 第一次装当测试, Windows 保留主力, 退路是拔 U 盘+BIOS 改回。'
Say ' [ ] macOS 装独立 SSD/独立分区, 绝不抹 Windows 盘; 重要数据已备份。'
if ($blState -eq 'on') { Say ' [ ] BitLocker 开着: 恢复密钥已存到手机/纸上 (不要只存本机)。' 'Yellow' }
elseif ($blState -eq 'unknown') { Say ' [ ] BitLocker 状态读不到, 按可能开着处理: 恢复密钥已存到手机/纸上 (不要只存本机)。' 'Yellow' }
else { Say ' [ ] BitLocker 显示未开; 仍建议把恢复密钥存到手机/纸上, 改 BIOS 后可能要用到。' }
Say ' [ ] BIOS: Secure Boot/CSM/Fast Boot 关, Above 4G Decoding 开, Resizable BAR 开 (不要关 ReBAR); 找不到的开关记录下来, 不刷魔改 BIOS。'
Say ' [ ] 安装时插有线网络; 睡眠/亮度/240Hz 大概率不完整, 先以 60Hz 进桌面为成功。'
if ($wifiId -eq '7922') { Say ' [ ] DEV_7922: Build 勾实验驱动即启用进 EFI, 进桌面直接验证 Wi-Fi; Wi-Fi 不保证, 有线兜底。' 'Yellow' }
elseif ($wifiId -eq '0616') { Say ' [ ] DEV_0616 (RZ616): Build 勾实验驱动即启用进 EFI, 进桌面直接验证 Wi-Fi; Wi-Fi 不保证, 安装全程有线。' 'Yellow' }
else { Say ' [ ] Wi-Fi 未识别: 不要指望 macOS Wi-Fi, 全程有线。' 'Yellow' }
if ($null -ne $hib -and $hib -ne 0) { Say ' [ ] 同意关掉 Windows 快速启动 (会弹一次管理员确认; 关不掉脚本会停下, 不会继续启动 1401)。' 'Yellow' }
elseif ($null -eq $hib) { Say ' [ ] 快速启动状态读不到: 脚本会停下不启动 1401, 先手动关掉重启再来。' 'Yellow' }
function Confirm-Group($q) {
    $a = (Read-Host $q).Trim()
    if ($a -notmatch '^(y|yes|是)$') { Say '已取消, 没改任何东西。'; Read-Host '按回车退出'; exit 4 }
}
Confirm-Group '第1组: 备份已做、独立 SSD 已备、BitLocker 恢复密钥已存手机/纸上? (y/n)'
Confirm-Group '第2组: BIOS 已按上表改完 (Above 4G 开、Resizable BAR 开), 且改完能正常进 Windows? 没改先按 n 退出去改。 (y/n)'
$a26 = (Read-Host '第3组: Build 必须选 macOS 26 Tahoe 并勾 Include experimental drivers。输入 26 表示记住了').Trim()
if ($a26 -ne '26') { Say '已取消, 没改任何东西。记住: 选 macOS 26 + 勾实验驱动。'; Read-Host '按回车退出'; exit 4 }
Confirm-Group '同意关快速启动 (如需, 会弹管理员确认) 并启动 1401? (y/n)'

# 5. The only write, only after confirmation; elevate just for this.
#    Failure to turn Fast Startup off is a hard stop, not a warning.
if ($null -ne $hib -and $hib -ne 0) {
    $elev = $null
    try {
        $cmd = "Set-ItemProperty -Path '$powerKey' -Name HiberbootEnabled -Value 0 -ErrorAction Stop"
        $elev = Start-Process powershell.exe -Verb RunAs -Wait -PassThru -ErrorAction Stop `
            -ArgumentList "-NoProfile -ExecutionPolicy Bypass -Command `"$cmd`""
    } catch {
        Stop-With "关快速启动失败: 管理员确认被取消或启动失败: $_" 2 `
            '先自己关: 控制面板 -> 电源选项 -> 选择电源按钮的功能 -> 取消勾选"启用快速启动", 重启后再双击本脚本。'
    }
    if ($null -eq $elev) {
        Stop-With '关快速启动失败: 没拿到管理员进程, 不能当作已关。' 2 `
            '先自己关: 控制面板 -> 电源选项 -> 选择电源按钮的功能 -> 取消勾选"启用快速启动", 重启后再双击本脚本。'
    }
    if ($elev.ExitCode -ne 0) {
        Stop-With "关快速启动失败: 管理员进程退出码 $($elev.ExitCode)。" 2 `
            '先自己关: 控制面板 -> 电源选项 -> 选择电源按钮的功能 -> 取消勾选"启用快速启动", 重启后再双击本脚本。'
    }
    $hibAfter = $null
    try { $hibAfter = (Get-ItemProperty $powerKey -Name HiberbootEnabled -ErrorAction Stop).HiberbootEnabled } catch {}
    if ($hibAfter -ne 0) {
        Stop-With "快速启动还没关 (回读值: $hibAfter), 不继续启动 1401。" 2 `
            '先自己关: 控制面板 -> 电源选项 -> 选择电源按钮的功能 -> 取消勾选"启用快速启动", 重启后再双击本脚本。'
    }
    Say '[ok] 快速启动已关 (已回读确认)' 'Green'
} elseif ($null -eq $hib) {
    Stop-With '快速启动状态读不到, 不能当作已关, 不启动 1401。' 2 `
        '先自己关: 控制面板 -> 电源选项 -> 选择电源按钮的功能 -> 更改当前不可用的设置 -> 取消勾选"启用快速启动", 重启后再双击本脚本。'
}

# Read-only removable-disk list for the Create step (no writes here).
try {
    $rem = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=2' -ErrorAction SilentlyContinue)
    if ($rem.Count -gt 0) { Say "当前可移动磁盘 (Create 时对照, 拔掉备份盘只留目标 U 盘): $(($rem | ForEach-Object { $_.DeviceID + ' ' + [math]::Round($_.Size/1GB,1) + 'GB' }) -join ', ')" 'Cyan' }
    else { Say '[提醒] 没检测到 U 盘: Create 前插上 >=16GB 可整盘擦除的 U 盘 (16GB 显示约 14.xGB 正常)。' 'Yellow' }
} catch {}
try {
    $summary = @("预检摘要 (Check this PC 时对照)", "$cpu", "GPU: $($gpus -join ' + ')", "Wi-Fi: $wifi", "BitLocker: $blState", "Build 必须选 macOS 26 Tahoe + 勾 Include experimental drivers", "首次黑屏只有光标是已知现象, 不要强制关机; Recovery 终端: sh /Volumes/1401/NullMoth/finish-setup.sh")
    Set-Content -Path (Join-Path $root 'preflight-summary.txt') -Value $summary -Encoding UTF8
} catch {}
Say '接下来弹管理员确认 (UAC): 程序名 1401.exe, 点"是"。关快速启动时弹的 powershell.exe 也是预期的。' 'Yellow'
Say '[提醒] 首次进桌面大概率黑屏只有光标, 已知现象不要强制关机, 按手册 finish-setup 救援。' 'Yellow'

# 6. Launch 1401.exe (it requires administrator, so UAC pops again here).
#    Never print [ok] unless a live process is verified.
$prePids = @(Get-Process -Name '1401' -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$proc = $null
try {
    $proc = Start-Process -FilePath $exe -WorkingDirectory $app -Verb RunAs -PassThru -ErrorAction Stop
} catch {
    Stop-With "1401 没启动起来: $_" 3 '管理员确认 (UAC) 被取消也会这样。把这个窗口截图回传, 不要当作已启动。'
}
Start-Sleep -Seconds 3
$alive = $null
if ($null -ne $proc) {
    try {
        $proc.Refresh()
        if (-not $proc.HasExited) { $alive = $proc }
        else {
            Stop-With "1401 启动后立刻退出 (exit $($proc.ExitCode)), 没启动成功。" 3 '把这个窗口截图回传。'
        }
    } catch {
        if ($_.Exception.Message -match '立刻退出') { throw }
        $alive = $null
    }
}
if ($null -eq $alive) {
    # -Verb RunAs -PassThru can return $null even when UAC launched it;
    # only a verified running process counts as success.
    $found = @(Get-Process -Name '1401' -ErrorAction SilentlyContinue | Where-Object { $prePids -notcontains $_.Id } | Where-Object { try { $_.Path -eq $exe } catch { $false } })
    if ($found.Count -gt 0) { $alive = $found[0] }
}
if ($null -eq $alive) {
    Stop-With '没确认到 1401 进程在运行, 不能当作已启动。' 3 '看任务栏/UAC 是否还在等确认; 没有就把这个窗口截图回传。'
}
Say "[ok] 1401 已启动 (进程 $($alive.Id))。本窗口留着对照, 不要关:" 'Green'
Say ' 1) Check this PC (对照 preflight-summary.txt)' 'Cyan'
Say ' 2) Build: 选 macOS 26 Tahoe + 勾 Include experimental drivers; Create 前回核摘要, 不是 26 就停下重 Build' 'Cyan'
Say ' 3) Your BIOS steps 只复核 (已改过); 4) Create: 拔备份盘, 只留目标 U 盘, 三要素对齐才擦' 'Cyan'
Say ' 首次黑屏救援: Recovery 终端 sh /Volumes/1401/NullMoth/finish-setup.sh' 'Cyan'
Read-Host '全部做完再按回车关本窗口'
exit 0
