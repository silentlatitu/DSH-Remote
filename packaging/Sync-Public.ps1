# SPDX-License-Identifier: Apache-2.0
[CmdletBinding()]
param([string]$Destination = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'dsh-remote-github'))
$ErrorActionPreference = 'Stop'
$Root = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$Destination = [System.IO.Path]::GetFullPath($Destination)
if ($Destination -eq $Root -or $Destination.StartsWith($Root + '\')) { throw '公开目录必须位于主项目目录之外。' }
New-Item $Destination -ItemType Directory -Force | Out-Null
$excludeNames = @('.git', '__pycache__', '.build', 'build', 'dist', '.idea', '.hvigor', '.android-sdk', '.venv', '.cargo', '.rustup', '.tools', 'target', '.ruff_cache', '.debug-keystore', '.rust-tmp', '.test-tmp')
$excludeFiles = @('bridge-token.txt', 'tunnel_url.txt', 'file_roots.json', 'freelane.py', 'cloudflared.exe', 'dsh-remote-native-new.exe', 'security.json', '.local.properties', '.DS_Store')
$excludePatterns = @('audit*.jsonl', '*.tmp', 'native-screen-*.jpg')
$excludeExtensions = @('.log', '.pyc', '.idsig', '.keystore', '.zip')
$count = 0
Get-ChildItem $Root -Recurse -File | ForEach-Object {
    $relative = $_.FullName.Substring($Root.Length).TrimStart('\')
    $parts = $relative -split '\\'
    if ($parts | Where-Object {$_ -in $excludeNames}) { return }
    $name = $_.Name
    $patternHit = $false
    foreach ($pattern in $excludePatterns) { if ($name -like $pattern) { $patternHit = $true; break } }
    if ($name -in $excludeFiles -or $patternHit -or $_.Extension -in $excludeExtensions -or $name -eq 'keystore-password.txt') { return }
    $target = Join-Path $Destination $relative
    New-Item (Split-Path $target -Parent) -ItemType Directory -Force | Out-Null
    Copy-Item $_.FullName $target -Force
    $count++
}
Write-Host "已同步 $count 个公开文件到 $Destination"
