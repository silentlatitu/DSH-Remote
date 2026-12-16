param(
    [switch]$CheckOnly,
    [switch]$NoStartDsh,
    [switch]$LanOnly
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BridgeDir = Join-Path $Root 'bridge'
if (-not (Test-Path (Join-Path $BridgeDir 'bridge.py'))) {
    $ParentBridge = Join-Path (Split-Path -Parent $Root) 'bridge'
    if (Test-Path (Join-Path $ParentBridge 'bridge.py')) { $BridgeDir = $ParentBridge }
}
$AssetRoot = Split-Path -Parent $BridgeDir
$BridgePy = Join-Path $BridgeDir 'bridge.py'
$TokenFile = Join-Path $BridgeDir 'bridge-token.txt'
$TunnelFile = Join-Path $BridgeDir 'tunnel_url.txt'
$ApkPath = Join-Path $AssetRoot 'android\DSHRemote-debug.apk'
$RootApkPath = Join-Path $AssetRoot 'DSHRemote-debug.apk'
$BridgeBase = 'http://127.0.0.1:8770'
$CentralTokenFile = Join-Path $env:LOCALAPPDATA 'DSH-Remote\bridge-token.txt'

function Ask-YesNo {
    param([string]$Prompt, [bool]$DefaultYes = $true)
    $suffix = '[y/N]'
    if ($DefaultYes) { $suffix = '[Y/n]' }
    $ans = Read-Host "$Prompt $suffix"
    if ([string]::IsNullOrWhiteSpace($ans)) { return $DefaultYes }
    return ($ans.Trim() -match '^(y|yes|是)$')
}

function Find-Python {
    $cands = @()
    $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { $cands += $cmd.Source }
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py -and $py.Source) {
        try {
            $p = & $py.Source -3 -c "import sys; print(sys.executable)" 2>$null
            if ($p) { $cands += ([string]($p | Select-Object -First 1)).Trim() }
        } catch { }
    }
    if ($env:LOCALAPPDATA) {
        $base = Join-Path $env:LOCALAPPDATA 'Programs\Python'
        if (Test-Path $base) {
            $dirs = Get-ChildItem $base -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending
            foreach ($d in $dirs) { $cands += (Join-Path $d.FullName 'python.exe') }
        }
    }
    $cands += 'C:\Python313\python.exe','C:\Python312\python.exe','C:\Python311\python.exe','C:\Python310\python.exe'
    $cands += 'C:\Program Files\Python313\python.exe','C:\Program Files\Python312\python.exe','C:\Program Files\Python311\python.exe','C:\Program Files\Python310\python.exe'
    foreach ($c in $cands) {
        if (-not $c) { continue }
        if (Test-Path $c) {
            try {
                $v = & $c -c "import sys; print(sys.version_info[0]*100+sys.version_info[1])" 2>$null
                if ($v) {
                    $first = [string]($v | Select-Object -First 1)
                    if ([int]$first.Trim() -ge 310) { return (Resolve-Path $c).Path }
                }
            } catch { }
        }
    }
    return $null
}

function Get-DSHProcesses {
    $list = @()
    foreach ($name in @('DSH NEXT', 'DeepSeek Harness')) {
        try { $list += @(Get-Process -Name $name -ErrorAction SilentlyContinue) } catch { }
    }
    return $list
}

function Find-DSH {
    $cands = @()
    if ($env:DSH_EXE) { $cands += ($env:DSH_EXE.Trim().Trim('"')) }
    try {
        Get-DSHProcesses | ForEach-Object {
            try { if ($_.Path) { $cands += $_.Path } } catch { }
        }
    } catch { }
    if ($env:LOCALAPPDATA) {
        $cands += (Join-Path $env:LOCALAPPDATA 'Programs\DSH NEXT\DSH NEXT.exe')
        $cands += (Join-Path $env:LOCALAPPDATA 'DSH NEXT\DSH NEXT.exe')
    }
    foreach ($b in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($b) {
            $cands += (Join-Path $b 'DSH NEXT\DSH NEXT.exe')
        }
    }
    if ($env:LOCALAPPDATA) {
        $cands += (Join-Path $env:LOCALAPPDATA 'Programs\DeepSeek Harness\DeepSeek Harness.exe')
        $cands += (Join-Path $env:LOCALAPPDATA 'DeepSeek Harness\DeepSeek Harness.exe')
    }
    foreach ($b in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($b) { $cands += (Join-Path $b 'DeepSeek Harness\DeepSeek Harness.exe') }
    }
    $regRoots = @(
        'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
    )
    foreach ($rp in $regRoots) {
        try {
            Get-ItemProperty $rp -ErrorAction SilentlyContinue |
                Where-Object { $_.DisplayName -like '*DeepSeek Harness*' -or $_.DisplayName -like '*DSH NEXT*' } |
                ForEach-Object {
                    if ($_.InstallLocation) {
                        $loc = [string]$_.InstallLocation
                        $loc = $loc.Trim().Trim('"')
                        $cands += (Join-Path $loc 'DSH NEXT.exe')
                        $cands += (Join-Path $loc 'DeepSeek Harness.exe')
                    }
                    if ($_.DisplayIcon) {
                        $icon = ([string]$_.DisplayIcon).Trim().Trim('"')
                        $icon = $icon.Split(',')[0].Trim().Trim('"')
                        if ($icon -like '*.exe') { $cands += $icon }
                    }
                }
        } catch { }
    }
    foreach ($c in $cands) {
        if ($c -and (Test-Path $c)) { return (Resolve-Path $c).Path }
    }
    return $null
}

function Find-Cloudflared {
    $local = Join-Path $BridgeDir 'cloudflared.exe'
    if (Test-Path $local) { return $local }
    $cmd = Get-Command cloudflared.exe -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { return $cmd.Source }
    return $null
}

function Get-Token {
    foreach ($p in @($CentralTokenFile, $TokenFile)) {
        if ($p -and (Test-Path $p)) {
            try { return ([string](Get-Content $p -Raw -ErrorAction Stop)).Trim() } catch { }
        }
    }
    return ''
}

function Test-Bridge {
    try {
        $headers = @{}
        $tok = Get-Token
        if ($tok) { $headers['X-Bridge-Token'] = $tok }
        $r = Invoke-WebRequest -UseBasicParsing -Uri "$BridgeBase/api/ping" -Headers $headers -TimeoutSec 2
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

function Ensure-Python {
    $py = Find-Python
    if ($py) { return $py }
    Write-Host ''
    Write-Host '未检测到 Python 3.10+。电脑端 bridge 需要 Python。' -ForegroundColor Yellow
    if (-not (Ask-YesNo '是否自动下载并安装 Python 3.13？' $true)) {
        throw '需要 Python 3.10+。请安装后重新运行本脚本。'
    }
    $installer = Join-Path $env:TEMP 'python-3.13.11-amd64.exe'
    try {
        Write-Host '正在下载 Python 3.13.11（约 28MB）...'
        Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.13.11/python-3.13.11-amd64.exe' -OutFile $installer -UseBasicParsing
        Write-Host '正在静默安装 Python（仅当前用户，约 1-2 分钟）...'
        Start-Process -FilePath $installer -ArgumentList '/quiet','InstallAllUsers=0','PrependPath=1','Include_pip=1' -Wait
    } catch {
        Write-Host "自动安装失败：$($_.Exception.Message)" -ForegroundColor Yellow
        if (Ask-YesNo '是否打开 Python 官方下载页手动安装？' $true) {
            Start-Process 'https://www.python.org/downloads/windows/'
        }
        throw 'Python 未安装。'
    }
    Start-Sleep -Seconds 3
    $py = Find-Python
    if (-not $py) {
        Write-Host '安装完成但仍未找到 Python，可能需要重新打开终端或手动安装。' -ForegroundColor Yellow
        if (Ask-YesNo '是否打开 Python 官方下载页？' $true) {
            Start-Process 'https://www.python.org/downloads/windows/'
        }
        throw 'Python 未就绪。'
    }
    return $py
}

function Ensure-DSH {
    $dsh = Find-DSH
    if ($dsh) { return $dsh }
    Write-Host ''
    Write-Host '未检测到 DeepSeek Harness（DSH）桌面程序，它是必需的 AI 后端。' -ForegroundColor Yellow
    if (-not (Ask-YesNo '是否下载并运行官方 Windows 安装包（约 310MB）？' $true)) {
        Write-Host '可从 https://deepseek.com/harness 下载安装，安装并登录后重新运行本脚本。'
        throw '需要 DeepSeek Harness。'
    }
    $installer = Join-Path $env:TEMP 'DSH-Desktop-Installer.exe'
    try {
        Write-Host '正在下载 DeepSeek Harness 官方安装包...'
        Invoke-WebRequest -Uri 'https://download.deepseek.com/desktop/dsh-latest-windows-x64.exe' -OutFile $installer -UseBasicParsing
        Write-Host '正在启动安装程序，请按安装向导操作（可能需要管理员权限）...'
        Start-Process -FilePath $installer -Wait
    } catch {
        Write-Host "下载或启动安装程序失败：$($_.Exception.Message)" -ForegroundColor Yellow
        if (Ask-YesNo '是否打开 DeepSeek Harness 官网手动下载？' $true) {
            Start-Process 'https://deepseek.com/harness'
        }
        throw '需要 DeepSeek Harness。'
    }
    Start-Sleep -Seconds 3
    $dsh = Find-DSH
    if (-not $dsh) {
        Write-Host '还没有检测到 DSH。请完成安装（或指定环境变量 DSH_EXE），然后重新运行本脚本。' -ForegroundColor Yellow
        if (Ask-YesNo '是否打开 DeepSeek Harness 官网？' $true) {
            Start-Process 'https://deepseek.com/harness'
        }
        throw 'DeepSeek Harness 未就绪。'
    }
    return $dsh
}

function Ensure-Cloudflared {
    $cf = Find-Cloudflared
    $local = Join-Path $BridgeDir 'cloudflared.exe'
    if ($cf) {
        if ($cf -ne $local) {
            try { Copy-Item -Path $cf -Destination $local -Force } catch { }
        }
        return $local
    }
    Write-Host ''
    Write-Host '未检测到 cloudflared。外网远程访问需要它；只用局域网可以跳过。' -ForegroundColor Yellow
    if (-not (Ask-YesNo '是否自动下载 cloudflared（约 55MB）？' $true)) {
        return $null
    }
    try {
        Write-Host '正在下载 cloudflared...'
        Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile $local -UseBasicParsing
        if (Test-Path $local) { return $local }
    } catch {
        Write-Host "cloudflared 下载失败：$($_.Exception.Message)" -ForegroundColor Yellow
    }
    if (Ask-YesNo '是否打开 cloudflared 下载页手动下载（下载后放到 bridge\cloudflared.exe）？' $true) {
        Start-Process 'https://github.com/cloudflare/cloudflared/releases/latest'
    }
    return $null
}

function Show-CheckEnv {
    $py = Find-Python
    $dsh = Find-DSH
    $cf = Find-Cloudflared
    $javac = Get-Command javac.exe -ErrorAction SilentlyContinue
    $sdk = $env:ANDROID_HOME
    if (-not $sdk) { $sdk = $env:ANDROID_SDK_ROOT }
    if (-not $sdk -or -not (Test-Path $sdk)) {
        foreach ($c in @((Join-Path $env:LOCALAPPDATA 'Android\Sdk'), 'C:\Program Files (x86)\Android\android-sdk', 'C:\Program Files\Android\android-sdk')) {
            if ($c -and (Test-Path $c)) { $sdk = $c; break }
        }
    }
    if ($py) { Write-Host "Python      : OK  $py" } else { Write-Host 'Python      : 缺失（需要 3.10+）' -ForegroundColor Yellow }
    if ($dsh) { Write-Host "DSH         : OK  $dsh" } else { Write-Host 'DSH         : 缺失（需要 DeepSeek Harness）' -ForegroundColor Yellow }
    if ($cf) { Write-Host "cloudflared : OK  $cf" } else { Write-Host 'cloudflared : 未安装（可选；不装则仅局域网）' -ForegroundColor Yellow }
    if (Test-Path $ApkPath) { Write-Host "Android APK : OK  $ApkPath" } else { Write-Host 'Android APK : 缺失' -ForegroundColor Red }
    if ($javac) { Write-Host "JDK         : OK  $($javac.Source)" } else { Write-Host 'JDK         : 未检测到（仅重新编译 APK 需要）' }
    if ($sdk) { Write-Host "Android SDK : $sdk" } else { Write-Host 'Android SDK : 未检测到（仅重新编译 APK 需要）' }
}

if ($CheckOnly) {
    Show-CheckEnv
    exit 0
}

Write-Host '============================================================' -ForegroundColor Cyan
Write-Host ' DSH Remote 启动器 / 环境检查' -ForegroundColor Cyan
Write-Host '============================================================' -ForegroundColor Cyan

$python = Ensure-Python
$dshPath = Ensure-DSH
if ($LanOnly) {
    Write-Host '已指定仅局域网模式，跳过 cloudflared。'
    $cloudflared = $null
} else {
    $cloudflared = Ensure-Cloudflared
}
if (-not $cloudflared) {
    $env:DSH_REMOTE_TUNNEL = '0'
} else {
    Remove-Item Env:DSH_REMOTE_TUNNEL -ErrorAction SilentlyContinue
}

if (-not $NoStartDsh) {
    $dshProc = Get-DSHProcesses
    if (-not $dshProc) {
        Write-Host '正在启动 DeepSeek Harness...'
        try { Start-Process -FilePath $dshPath } catch { Write-Host "启动 DSH 失败：$($_.Exception.Message)" -ForegroundColor Yellow }
        Start-Sleep -Seconds 4
    } else {
        Write-Host 'DeepSeek Harness 已在运行。'
    }
}

$env:DSH_EXE = $dshPath
if (-not (Test-Bridge)) {
    if (-not (Test-Path $BridgePy)) { throw "找不到 bridge：$BridgePy" }
    Write-Host '正在启动 bridge...'
    $outLog = Join-Path $BridgeDir 'bridge.out.log'
    $errLog = Join-Path $BridgeDir 'bridge.err.log'
    $argLine = '"' + $BridgePy + '"'
    try {
        Start-Process -FilePath $python -ArgumentList $argLine -WorkingDirectory $BridgeDir -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog | Out-Null
    } catch {
        Write-Host "启动 bridge 失败：$($_.Exception.Message)" -ForegroundColor Red
        throw
    }
    $ok = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 800
        if (Test-Bridge) { $ok = $true; break }
    }
    if (-not $ok) {
        Write-Host 'bridge 没有在 25 秒内就绪。' -ForegroundColor Red
        if (Test-Path $errLog) { Write-Host '--- bridge.err.log ---'; Get-Content $errLog -Tail 20 }
        if (Test-Path $outLog) { Write-Host '--- bridge.out.log ---'; Get-Content $outLog -Tail 20 }
        throw 'bridge 启动失败。'
    }
} else {
    Write-Host '检测到 bridge 已在运行，直接复用。'
}

Start-Sleep -Milliseconds 500
$token = Get-Token
if (-not $token) {
    Write-Host '没有读到 bridge 令牌，bridge 可能启动失败。' -ForegroundColor Red
    throw 'bridge 令牌缺失。'
}

# 等 quick tunnel 生成地址（cloudflared 启动需要几秒）
if ($cloudflared) {
    for ($i = 0; $i -lt 25; $i++) {
        if (Test-Path $TunnelFile) {
            $u = ''
            try { $u = ([string](Get-Content $TunnelFile -Raw -ErrorAction SilentlyContinue)).Trim() } catch { }
            if ($u -like 'https://*') { break }
        }
        Start-Sleep -Milliseconds 800
    }
}

$headers = @{ 'X-Bridge-Token' = $token }
$lanUrl = ''
$remoteUrl = ''
try {
    $ep = Invoke-RestMethod -Uri "$BridgeBase/api/endpoints" -Headers $headers -TimeoutSec 20
    if ($ep.endpoints) {
        foreach ($e in $ep.endpoints) {
            if ($e.type -eq 'lan' -and -not $lanUrl) { $lanUrl = $e.url }
            if ($e.type -eq 'remote' -and -not $remoteUrl) { $remoteUrl = $e.url }
        }
    }
} catch { }
if (-not $lanUrl) {
    try {
        $ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceAlias -notlike '*Loopback*' -and $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1).IPAddress
        if ($ip) { $lanUrl = "http://${ip}:8770" }
    } catch { }
}
if (-not $lanUrl) { $lanUrl = 'http://127.0.0.1:8770' }
if (-not $remoteUrl -and (Test-Path $TunnelFile)) {
    try { $remoteUrl = ([string](Get-Content $TunnelFile -Raw -ErrorAction SilentlyContinue)).Trim() } catch { }
}

Write-Host ''
Write-Host '============================================================' -ForegroundColor Green
Write-Host ' DSH Remote 已启动' -ForegroundColor Green
Write-Host '============================================================' -ForegroundColor Green
Write-Host "访问令牌 : $token"
Write-Host "局域网   : $lanUrl"
if ($remoteUrl) { Write-Host "远程     : $remoteUrl" } else { Write-Host '远程     : 未启用（仅局域网；装好 cloudflared 后会生成）' }
Write-Host ''
Write-Host '手机安装：把 android\DSHRemote-debug.apk 传到手机安装；首次需允许未知来源。'
Write-Host "手机浏览器下载 APK：$lanUrl/api/apk?t=$token"
if ($remoteUrl) { Write-Host "远程下载 APK：$remoteUrl/api/apk?t=$token" }
Write-Host ''
Write-Host '手机 App → 扫码连接：用手机 App 扫描电脑上打开的二维码，无需手动填地址和令牌。'
Write-Host '扫码连接页面：http://127.0.0.1:8770/pair（仅本机电脑可打开）'
Write-Host '手机 App → 手动连接：也可以填上面的服务器地址和访问令牌，测试连接后保存。'
Write-Host '为降低令牌泄露风险，启动器不再自动把令牌写入剪贴板；可用扫码配对页或手动复制。'
Write-Host '以后每次使用：双击 Start.bat；停止服务：双击 Stop.bat。'
try { Start-Process 'http://127.0.0.1:8770/pair' } catch { }

# 可选：如果电脑连了 adb，问一下是否自动安装 APK
$adb = Get-Command adb.exe -ErrorAction SilentlyContinue
if ($adb -and (Test-Path $ApkPath)) {
    try {
        $devs = & $adb.Source devices 2>$null | Select-Object -Skip 1 | Where-Object { $_ -match '\tdevice$' }
        if ($devs) {
            if (Ask-YesNo '检测到已连接的安卓设备，是否自动安装/更新 APK？' $true) {
                & $adb.Source install -r $ApkPath
            }
        }
    } catch { }
}
