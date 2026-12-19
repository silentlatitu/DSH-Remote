# SPDX-License-Identifier: Apache-2.0
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BridgePy = Join-Path $Root 'bridge\bridge.py'
if (-not (Test-Path $BridgePy)) { $BridgePy = Join-Path (Split-Path -Parent $Root) 'bridge\bridge.py' }
$resolved = [System.IO.Path]::GetFullPath($BridgePy)
$processes = Get-CimInstance Win32_Process | Where-Object {
    $_.CommandLine -and $_.CommandLine.Contains($resolved) -and $_.ProcessId -ne $PID
}
foreach ($process in $processes) {
    Stop-Process -Id $process.ProcessId -Force
    Write-Host "已停止 bridge PID $($process.ProcessId)"
}
if (-not $processes) { Write-Host '没有运行中的 DSH Remote bridge。' }
