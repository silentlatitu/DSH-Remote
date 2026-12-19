# SPDX-License-Identifier: Apache-2.0
[CmdletBinding()]
param([string]$Version = '')
$ErrorActionPreference = 'Stop'
$Root = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (-not $Version) { $Version = (Get-Content (Join-Path $Root 'VERSION.txt'))[0].Trim() }
$Dist = Join-Path $Root 'dist'
$Stage = Join-Path $Dist "DSH-Remote-$Version-win-android-public"
$Zip = "$Stage.zip"
if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
New-Item $Stage -ItemType Directory | Out-Null
$excludeNames = @('.git', '__pycache__', '.build', 'build', 'dist', '.idea', '.hvigor', '.android-sdk', '.venv', '.cargo', '.rustup', '.tools', 'target', '.ruff_cache', '.debug-keystore')
$excludeFiles = @('bridge-token.txt', 'tunnel_url.txt', 'file_roots.json', 'freelane.py', 'cloudflared.exe', 'dsh-remote-native-new.exe')
$excludeExtensions = @('.log', '.pyc', '.idsig', '.keystore', '.zip')
Get-ChildItem $Root -Recurse -File | ForEach-Object {
    $relative = $_.FullName.Substring($Root.Length).TrimStart('\')
    $parts = $relative -split '\\'
    if ($parts | Where-Object {$_ -in $excludeNames}) { return }
    if ($_.Name -in $excludeFiles -or $_.Extension -in $excludeExtensions -or $_.Name -eq 'keystore-password.txt') { return }
    $target = Join-Path $Stage $relative
    New-Item (Split-Path $target -Parent) -ItemType Directory -Force | Out-Null
    Copy-Item $_.FullName $target
}
if (Test-Path $Zip) { Remove-Item $Zip -Force }
Compress-Archive -Path $Stage -DestinationPath $Zip -CompressionLevel Optimal
$hash = Get-FileHash $Zip -Algorithm SHA256
"$($hash.Hash.ToLower())  $([IO.Path]::GetFileName($Zip))" | Set-Content "$Zip.sha256" -Encoding ascii
Write-Host $Zip
Write-Host "SHA-256: $($hash.Hash.ToLower())"
