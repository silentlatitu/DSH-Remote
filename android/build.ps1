# SPDX-License-Identifier: Apache-2.0
[CmdletBinding()]
param([switch]$Release, [switch]$LintOnly)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Sdk = $env:ANDROID_HOME
if (-not $Sdk) { $Sdk = $env:ANDROID_SDK_ROOT }
if (-not $Sdk) { $Sdk = Join-Path $env:LOCALAPPDATA 'Android\Sdk' }
if (-not (Test-Path $Sdk)) { throw '未找到 Android SDK。请设置 ANDROID_HOME，并安装 platforms;android-36 与 build-tools。' }
$BuildTools = Get-ChildItem (Join-Path $Sdk 'build-tools') -Directory | Sort-Object {[version]($_.Name -replace '[^0-9.].*$','')} -Descending | Select-Object -First 1
if (-not $BuildTools) { throw 'Android build-tools 未安装。' }
$Platform = Join-Path $Sdk 'platforms\android-36\android.jar'
if (-not (Test-Path $Platform)) { $Platform = Get-ChildItem (Join-Path $Sdk 'platforms\android-*\android.jar') | Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName }
if (-not $Platform) { throw 'Android platform android.jar 未安装。' }
$Aapt2 = Join-Path $BuildTools.FullName 'aapt2.exe'
$D8 = Join-Path $BuildTools.FullName 'd8.bat'
$ZipAlign = Join-Path $BuildTools.FullName 'zipalign.exe'
$Signer = Join-Path $BuildTools.FullName 'apksigner.bat'
$Jar = Join-Path $Root 'libs\zxing-core-3.5.3.jar'
if (-not (Test-Path $Jar)) { throw '缺少 android\libs\zxing-core-3.5.3.jar。' }
$Out = Join-Path $Root '.build'
if (Test-Path $Out) { Remove-Item $Out -Recurse -Force }
New-Item "$Out\compiled","$Out\classes","$Out\dex" -ItemType Directory | Out-Null
$JavaSources = Get-ChildItem (Join-Path $Root 'java') -Recurse -Filter '*.java' | ForEach-Object {$_.FullName}
if ($LintOnly) {
    & javac --release 17 -Xlint:all -cp "$Platform;$Jar" -d "$Out\classes" $JavaSources
    if ($LASTEXITCODE) { throw 'javac 检查失败。' }
    return
}
& $Aapt2 compile --dir (Join-Path $Root 'res') -o "$Out\compiled.zip"
if ($LASTEXITCODE) { throw 'aapt2 compile 失败。' }
& $Aapt2 link -o "$Out\unsigned.apk" -I $Platform --manifest (Join-Path $Root 'AndroidManifest.xml') --java "$Out\generated" --min-sdk-version 24 --target-sdk-version 36 "$Out\compiled.zip"
if ($LASTEXITCODE) { throw 'aapt2 link 失败。' }
& javac --release 17 -Xlint:all -encoding UTF-8 -cp "$Platform;$Jar" -d "$Out\classes" $JavaSources (Get-ChildItem "$Out\generated" -Recurse -Filter '*.java' | ForEach-Object {$_.FullName})
if ($LASTEXITCODE) { throw 'javac 失败。' }
& jar cf "$Out\classes.jar" -C "$Out\classes" .
& $D8 --release --min-api 24 --lib $Platform --output "$Out\dex" "$Out\classes.jar" $Jar
if ($LASTEXITCODE) { throw 'd8 失败。' }
Copy-Item "$Out\unsigned.apk" "$Out\packaged.apk"
& jar uf "$Out\packaged.apk" -C "$Out\dex" classes.dex
if ($LASTEXITCODE) { throw 'APK 打包失败。' }
& python (Join-Path $Root 'normalize_apk.py') "$Out\packaged.apk"
if ($LASTEXITCODE) { throw 'APK 时间戳标准化失败。' }
& $ZipAlign -f 4 "$Out\packaged.apk" "$Out\aligned.apk"
if ($LASTEXITCODE) { throw 'zipalign 失败。' }
$KeyStore = $env:DSH_KEYSTORE
$Alias = $env:DSH_KEY_ALIAS
$Password = $env:DSH_KEYSTORE_PASSWORD
if (-not $Release) {
    if (-not $KeyStore) {
        $DebugDir = Join-Path $Root '.debug-keystore'
        New-Item $DebugDir -ItemType Directory -Force | Out-Null
        $KeyStore = Join-Path $DebugDir 'debug.keystore'
        $Alias = 'androiddebugkey'
        $Password = 'android'
        if (-not (Test-Path $KeyStore)) {
            & keytool -genkeypair -v -keystore $KeyStore -storepass $Password -alias $Alias -keypass $Password -keyalg RSA -keysize 2048 -validity 10000 -dname 'CN=Android Debug,O=Android,C=US' | Out-Null
        }
    }
} elseif (-not $KeyStore -or -not $Alias -or -not $Password) {
    throw '发布构建需要 DSH_KEYSTORE、DSH_KEY_ALIAS、DSH_KEYSTORE_PASSWORD 环境变量。'
}
$Apk = Join-Path $Root 'DSHRemote-debug.apk'
& $Signer sign --ks $KeyStore --ks-key-alias $Alias --ks-pass "pass:$Password" --key-pass "pass:$Password" --out $Apk "$Out\aligned.apk"
if ($LASTEXITCODE) { throw 'APK 签名失败。' }
& $Signer verify --verbose $Apk
if ($LASTEXITCODE) { throw 'APK 签名验证失败。' }
Copy-Item $Apk (Join-Path (Split-Path -Parent $Root) 'DSHRemote-debug.apk') -Force
Write-Host "APK: $Apk"
Get-FileHash $Apk -Algorithm SHA256
