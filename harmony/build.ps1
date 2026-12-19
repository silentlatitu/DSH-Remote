# SPDX-License-Identifier: Apache-2.0
[CmdletBinding()]
param([switch]$CheckOnly, [switch]$Release)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
if (-not $env:DEVECO_SDK_HOME) {
    $BundledSdk = Join-Path $env:ProgramFiles 'Huawei\DevEco Studio\sdk'
    if (Test-Path $BundledSdk) { $env:DEVECO_SDK_HOME = $BundledSdk }
}
$required = @(
    'AppScope\app.json5',
    'AppScope\resources\base\element\string.json',
    'AppScope\resources\base\media\app_icon.png',
    'entry\src\main\module.json5',
    'entry\src\main\ets\entryability\EntryAbility.ets',
    'entry\src\main\ets\pages\Index.ets',
    'entry\src\main\ets\common\ApiClient.ets',
    'entry\src\main\ets\common\Models.ets'
)
foreach ($path in $required) {
    if (-not (Test-Path (Join-Path $Root $path))) { throw "HarmonyOS 文件缺失：$path" }
}
Get-Content (Join-Path $Root 'AppScope\resources\base\element\string.json') -Raw | ConvertFrom-Json | Out-Null
Get-Content (Join-Path $Root 'entry\src\main\resources\base\element\string.json') -Raw | ConvertFrom-Json | Out-Null
Get-Content (Join-Path $Root 'entry\src\main\resources\base\element\color.json') -Raw | ConvertFrom-Json | Out-Null
Get-Content (Join-Path $Root 'entry\src\main\resources\base\profile\main_pages.json') -Raw | ConvertFrom-Json | Out-Null
Write-Host 'HarmonyOS 工程配置检查通过。'
if ($CheckOnly) { return }
$Hvigor = Get-Command hvigorw -ErrorAction SilentlyContinue
if (-not $Hvigor) {
    $candidate = Get-Command hvigor -ErrorAction SilentlyContinue
    if ($candidate) { $Hvigor = $candidate }
}
if (-not $Hvigor) {
    $bundled = Join-Path $env:ProgramFiles 'Huawei\DevEco Studio\tools\hvigor\bin\hvigorw.bat'
    if (Test-Path $bundled) { $Hvigor = @{Source = $bundled} }
}
if (-not $Hvigor) { throw '未找到 hvigor/hvigorw。请使用 DevEco Studio 安装 HarmonyOS SDK 后构建。' }
Push-Location $Root
try {
    & $Hvigor.Source --mode module -p module=entry@default -p product=default clean
    if ($LASTEXITCODE) { throw 'HarmonyOS clean 失败。' }
    & $Hvigor.Source --mode module -p module=entry@default -p product=default assembleHap
    if ($LASTEXITCODE) { throw 'HarmonyOS HAP 构建失败。' }
} finally {
    Pop-Location
}
$Hap = Get-ChildItem (Join-Path $Root 'entry\build') -Recurse -Filter '*.hap' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $Hap) { throw '构建完成但未找到 HAP 产物。' }
$PublicHap = Join-Path $Root 'DSHRemote-unsigned.hap'
Copy-Item $Hap.FullName $PublicHap -Force
& python (Join-Path (Split-Path -Parent $Root) 'android\normalize_apk.py') $PublicHap
if ($LASTEXITCODE) { throw 'HAP 时间戳标准化失败。' }
Write-Host "HAP: $PublicHap"
Get-FileHash $PublicHap -Algorithm SHA256
