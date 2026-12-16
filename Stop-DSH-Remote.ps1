$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BridgeDir = Join-Path $Root 'bridge'
if (-not (Test-Path (Join-Path $BridgeDir 'bridge.py'))) {
    $ParentBridge = Join-Path (Split-Path -Parent $Root) 'bridge'
    if (Test-Path (Join-Path $ParentBridge 'bridge.py')) { $BridgeDir = $ParentBridge }
}
$BridgePy = Join-Path $BridgeDir 'bridge.py'

$stopped = 0
try {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -and $_.CommandLine -like "*$BridgePy*" } |
        ForEach-Object {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
            $stopped++
        }
} catch { }

try {
    Get-Process -Name 'cloudflared' -ErrorAction SilentlyContinue | ForEach-Object {
        try { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue } catch { }
    }
} catch { }

Write-Host "已停止 bridge 进程 $stopped 个（DSH 本身不会被关闭）。"
