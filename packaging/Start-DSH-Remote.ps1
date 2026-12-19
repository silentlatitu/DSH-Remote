# SPDX-License-Identifier: Apache-2.0
[CmdletBinding()]
param([switch]$LanOnly, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BridgeDir = Join-Path $Root 'bridge'
if (-not (Test-Path (Join-Path $BridgeDir 'bridge.py'))) {
    $ParentBridge = Join-Path (Split-Path -Parent $Root) 'bridge'
    if (Test-Path (Join-Path $ParentBridge 'bridge.py')) { $BridgeDir = $ParentBridge }
}
$AssetRoot = Split-Path -Parent $BridgeDir
$BridgePy = Join-Path $BridgeDir 'bridge.py'
$CentralTokenFile = Join-Path $env:LOCALAPPDATA 'DSH-Remote\bridge-token.txt'
$ApkPath = Join-Path $AssetRoot 'android\DSHRemote-debug.apk'
$RootApkPath = Join-Path $AssetRoot 'DSHRemote-debug.apk'

function Find-Python {
    foreach ($command in @('py.exe', 'python.exe', 'python3.exe')) {
        $found = Get-Command $command -ErrorAction SilentlyContinue
        if ($found) {
            if ($command -eq 'py.exe') { return @{Exe=$found.Source; Args=@('-3')} }
            return @{Exe=$found.Source; Args=@()}
        }
    }
    foreach ($hive in @('HKCU:\Software\Python\PythonCore', 'HKLM:\Software\Python\PythonCore')) {
        if (Test-Path $hive) {
            $install = Get-ChildItem $hive -ErrorAction SilentlyContinue | Sort-Object PSChildName -Descending | ForEach-Object {
                Get-ItemProperty "$($_.PSPath)\InstallPath" -ErrorAction SilentlyContinue
            } | Select-Object -First 1
            if ($install) {
                $exe = Join-Path $install.'(default)' 'python.exe'
                if (Test-Path $exe) { return @{Exe=$exe; Args=@()} }
            }
        }
    }
    return $null
}

function Get-DSHProcesses {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -in @('DSH NEXT.exe', 'DeepSeek Harness.exe')
    }
}

function Find-DSH {
    if ($env:DSH_EXE -and (Test-Path $env:DSH_EXE)) { return $env:DSH_EXE }
    $running = Get-DSHProcesses | Where-Object {$_.ExecutablePath} | Select-Object -First 1
    if ($running) { return $running.ExecutablePath }
    foreach ($name in @('DSH NEXT', 'DeepSeek Harness')) {
        $exe = "$name.exe"
        foreach ($candidate in @(
            (Join-Path $env:LOCALAPPDATA "Programs\$name\$exe"),
            (Join-Path $env:LOCALAPPDATA "$name\$exe"),
            (Join-Path $env:ProgramFiles "$name\$exe")
        )) { if (Test-Path $candidate) { return $candidate } }
    }
    foreach ($hive in @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*')) {
        foreach ($entry in (Get-ItemProperty $hive -ErrorAction SilentlyContinue)) {
            if ($entry.DisplayName -like '*DeepSeek Harness*' -or $entry.DisplayName -like '*DSH NEXT*') {
                foreach ($exe in @('DSH NEXT.exe', 'DeepSeek Harness.exe')) {
                    $candidate = Join-Path $entry.InstallLocation $exe
                    if ($entry.InstallLocation -and (Test-Path $candidate)) { return $candidate }
                }
            }
        }
    }
    return $null
}

function Find-Cloudflared {
    $bundled = Join-Path $BridgeDir 'cloudflared.exe'
    if (Test-Path $bundled) { return $bundled }
    $found = Get-Command cloudflared.exe -ErrorAction SilentlyContinue
    if ($found) { return $found.Source }
    return $null
}

function Get-Token {
    if (Test-Path $CentralTokenFile) { return (Get-Content $CentralTokenFile -Raw).Trim() }
    $legacy = Join-Path $BridgeDir 'bridge-token.txt'
    if (Test-Path $legacy) { return (Get-Content $legacy -Raw).Trim() }
    return ''
}

function Test-Bridge([string]$Token) {
    if (-not $Token) { return $false }
    try {
        $result = Invoke-RestMethod -Uri 'http://127.0.0.1:8770/api/ping' -Headers @{'X-Bridge-Token'=$Token} -TimeoutSec 2
        return [bool]$result.ok
    } catch { return $false }
}

function Ensure-Python {
    $python = Find-Python
    if ($python) { return $python }
    $answer = Read-Host '未找到 Python 3.10+，是否使用 winget 安装？[y/N]'
    if ($answer -eq 'y') {
        winget install --id Python.Python.3.12 --exact --accept-source-agreements --accept-package-agreements
        $python = Find-Python
    }
    if (-not $python) { throw '需要 Python 3.10 或更高版本。' }
    return $python
}

function Ensure-DSH {
    $exe = Find-DSH
    if (-not $exe) { throw '未找到 DSH NEXT / DeepSeek Harness。请先安装并登录，或设置 DSH_EXE 环境变量。' }
    if (-not (Get-DSHProcesses)) { Start-Process $exe }
    return $exe
}

function Ensure-Cloudflared {
    $existing = Find-Cloudflared
    if ($existing) { return $existing }
    $answer = Read-Host '未找到 cloudflared，是否下载到 bridge 目录？[y/N]'
    if ($answer -ne 'y') { return $null }
    $target = Join-Path $BridgeDir 'cloudflared.exe'
    Invoke-WebRequest 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile $target
    return $target
}

function Get-LanEndpoints {
    Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {
        $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*'
    } | Select-Object -ExpandProperty IPAddress -Unique
}

function Show-CheckEnv {
    $python = Find-Python
    $dsh = Find-DSH
    $cloud = Find-Cloudflared
    [pscustomobject]@{
        Python = if ($python) {$python.Exe} else {'未找到'}
        DSH = if ($dsh) {$dsh} else {'未找到'}
        Cloudflared = if ($cloud) {$cloud} else {'未找到（LanOnly 可忽略）'}
        Bridge = if (Test-Path $BridgePy) {$BridgePy} else {'未找到'}
        APK = if (Test-Path $ApkPath) {$ApkPath} elseif (Test-Path $RootApkPath) {$RootApkPath} else {'尚未构建'}
        Port8770 = [bool](Get-NetTCPConnection -LocalPort 8770 -State Listen -ErrorAction SilentlyContinue)
    } | Format-List
}

if (-not (Test-Path $BridgePy)) { throw "找不到 bridge.py：$BridgePy" }
if ($CheckOnly) { Show-CheckEnv; exit 0 }
Show-CheckEnv
$python = Ensure-Python
$dshExe = Ensure-DSH
$cloudflared = $null
if (-not $LanOnly) { $cloudflared = Ensure-Cloudflared }
if ($LanOnly) { $env:DSH_LAN_ONLY = '1' } else { Remove-Item Env:DSH_LAN_ONLY -ErrorAction SilentlyContinue }
$token = Get-Token
if (-not (Test-Bridge $token)) {
    $outLog = Join-Path $BridgeDir 'bridge.out.log'
    $errLog = Join-Path $BridgeDir 'bridge.err.log'
    $arguments = $python.Args + @($BridgePy)
    Start-Process -FilePath $python.Exe -ArgumentList $arguments -WorkingDirectory $BridgeDir -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    $ready = $false
    for ($i = 0; $i -lt 32; $i++) {
        Start-Sleep -Milliseconds 800
        $token = Get-Token
        if (Test-Bridge $token) { $ready = $true; break }
    }
    if (-not $ready) {
        if (Test-Path $outLog) { Get-Content $outLog -Tail 30 }
        if (Test-Path $errLog) { Get-Content $errLog -Tail 30 }
        throw 'bridge 启动失败。请检查 8770 端口和上方日志。'
    }
}
Write-Host "`nDSH Remote 已就绪" -ForegroundColor Green
Write-Host "令牌：$token"
$servers = @(Get-LanEndpoints | ForEach-Object {"http://${_}:8770"})
$servers | ForEach-Object { Write-Host "局域网：$_" }
$tunnelFile = Join-Path $BridgeDir 'tunnel_url.txt'
if (-not $LanOnly -and (Test-Path $tunnelFile)) {
    $remote = (Get-Content $tunnelFile -Raw).Trim()
    if ($remote) { Write-Host "远程：$remote"; $servers += $remote }
}
foreach ($base in $servers) {
    Write-Host "APK：$base/api/apk?t=$token"
}
$pair = "http://127.0.0.1:8770/pair"
Write-Host "配对页：$pair"
Start-Process $pair
