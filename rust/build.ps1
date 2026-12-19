# SPDX-License-Identifier: Apache-2.0
[CmdletBinding()]
param([switch]$Test)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$LocalCargoHome = Join-Path $Root '.cargo'
$LocalRustupHome = Join-Path $Root '.rustup'
if (-not $env:CARGO_HOME -and (Test-Path $LocalCargoHome)) { $env:CARGO_HOME = $LocalCargoHome }
if (-not $env:RUSTUP_HOME -and (Test-Path $LocalRustupHome)) { $env:RUSTUP_HOME = $LocalRustupHome }
$Cargo = if ($env:CARGO_HOME) { Join-Path $env:CARGO_HOME 'bin\cargo.exe' } else { '' }
if (-not $Cargo -or -not (Test-Path $Cargo)) { $Cargo = (Get-Command cargo.exe -ErrorAction Stop).Source }
if ($Test) {
    & $Cargo test --manifest-path (Join-Path $PSScriptRoot 'Cargo.toml')
    if ($LASTEXITCODE) { throw 'Rust 测试失败。' }
}
& $Cargo build --release --manifest-path (Join-Path $PSScriptRoot 'Cargo.toml')
if ($LASTEXITCODE) { throw 'Rust 构建失败。' }
$NativeDir = Join-Path $Root 'native'
New-Item $NativeDir -ItemType Directory -Force | Out-Null
$Executable = Join-Path $PSScriptRoot 'target\release\dsh-remote-native.exe'
& python (Join-Path $PSScriptRoot 'normalize_pe.py') $Executable
if ($LASTEXITCODE) { throw '原生模块时间戳标准化失败。' }
$Target = Join-Path $NativeDir 'dsh-remote-native.exe'
try {
    Copy-Item $Executable $Target -Force -ErrorAction Stop
    Remove-Item (Join-Path $NativeDir 'dsh-remote-native-new.exe') -ErrorAction SilentlyContinue
} catch {
    $Target = Join-Path $NativeDir 'dsh-remote-native-new.exe'
    Copy-Item $Executable $Target -Force
    Write-Warning "现有原生模块正在运行，新模块已写入 $Target；重启后替换。"
}
Write-Host "Native module: $Target"
Get-FileHash $Target -Algorithm SHA256
