$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$sdk = $env:ANDROID_HOME
if (-not $sdk) { $sdk = $env:ANDROID_SDK_ROOT }
if (-not $sdk -or -not (Test-Path $sdk)) {
  $cands = @(
    (Join-Path $env:LOCALAPPDATA 'Android\Sdk'),
    'C:\Program Files (x86)\Android\android-sdk',
    'C:\Program Files\Android\android-sdk'
  )
  foreach ($c in $cands) {
    if ($c -and (Test-Path $c)) { $sdk = $c; break }
  }
}
if (-not $sdk -or -not (Test-Path $sdk)) {
  throw '未找到 Android SDK。请安装 Android SDK，并设置 ANDROID_HOME（或放到常见目录）；本软件运行不需要 SDK，只有重新编译 APK 才需要。'
}
$btDir = Join-Path $sdk 'build-tools'
if (-not (Test-Path $btDir)) { throw "Android SDK 缺少 build-tools：$btDir" }
$bt = Get-ChildItem $btDir -Directory | Sort-Object { try { [version]$_.Name } catch { [version]'0.0.0' } } -Descending | Select-Object -First 1
if (-not $bt) { throw "Android SDK 没有可用的 build-tools：$btDir" }
$bt = $bt.FullName
$jar = Join-Path $sdk 'platforms\android-36\android.jar'
if (-not (Test-Path $jar)) {
  $plat = Get-ChildItem (Join-Path $sdk 'platforms') -Directory -ErrorAction SilentlyContinue |
    Where-Object { Test-Path (Join-Path $_.FullName 'android.jar') } |
    Sort-Object { try { [version]($_.Name -replace '^android-', '') } catch { [version]'0.0.0' } } -Descending |
    Select-Object -First 1
  if (-not $plat) { throw "Android SDK 缺少 platforms/android-*/android.jar：$sdk" }
  $jar = Join-Path $plat.FullName 'android.jar'
}
$javacCmd = Get-Command javac.exe -ErrorAction SilentlyContinue
$javac = if ($javacCmd) { $javacCmd.Source } elseif ($env:JAVA_HOME) { Join-Path $env:JAVA_HOME 'bin\javac.exe' } else { '' }
if (-not $javac -or -not (Test-Path $javac)) { throw '未找到 javac。请安装 JDK 17+ 并设置 JAVA_HOME 或 PATH。' }
$keytool = Join-Path (Split-Path $javac) 'keytool.exe'
$zxing = Join-Path $root 'libs\zxing-core-3.5.3.jar'
if (-not (Test-Path $zxing)) { throw "缺少 ZXing core：$zxing" }
$build = Join-Path $root 'build'
$gen   = Join-Path $build 'gen'
$cls   = Join-Path $build 'classes'
$dex   = Join-Path $build 'dex'
Remove-Item -Recurse -Force $build -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $gen,$cls,$dex | Out-Null

Write-Host '[1/6] aapt2 compile + link'
& (Join-Path $bt 'aapt2.exe') compile --dir (Join-Path $root 'res') -o (Join-Path $build 'res.zip')
if ($LASTEXITCODE -ne 0) { throw 'aapt2 compile failed' }
& (Join-Path $bt 'aapt2.exe') link -o (Join-Path $build 'base.apk') --manifest (Join-Path $root 'AndroidManifest.xml') -I $jar --java $gen --min-sdk-version 24 --target-sdk-version 36 (Join-Path $build 'res.zip')
if ($LASTEXITCODE -ne 0) { throw 'aapt2 link failed' }

Write-Host '[2/6] javac'
$srcs = @(Get-ChildItem (Join-Path $root 'java') -Recurse -Filter *.java | ForEach-Object FullName)
$srcs += @(Get-ChildItem $gen -Recurse -Filter *.java | ForEach-Object FullName)
& $javac -source 17 -target 17 -encoding UTF-8 -classpath "$jar;$zxing" -d $cls @srcs
if ($LASTEXITCODE -ne 0) { throw 'javac failed' }

Write-Host '[3/6] d8'
$classFiles = @(Get-ChildItem $cls -Recurse -Filter *.class | ForEach-Object FullName)
& (Join-Path $bt 'd8.bat') --lib $jar --min-api 24 --output $dex @classFiles $zxing
if ($LASTEXITCODE -ne 0) { throw 'd8 failed' }

Write-Host '[4/6] 打包 dex 进 apk'
Copy-Item (Join-Path $build 'base.apk') (Join-Path $build 'withdex.apk') -Force
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open((Join-Path $build 'withdex.apk'), 'Update')
$dexFile = Get-ChildItem $dex -Filter 'classes*.dex'
foreach ($d in $dexFile) {
  $entry = $zip.CreateEntry($d.Name, [System.IO.Compression.CompressionLevel]::Optimal)
  $in = [System.IO.File]::OpenRead($d.FullName)
  $out = $entry.Open()
  $in.CopyTo($out)
  $out.Close(); $in.Close()
}
$zip.Dispose()

Write-Host '[5/6] zipalign'
& (Join-Path $bt 'zipalign.exe') -f -p 4 (Join-Path $build 'withdex.apk') (Join-Path $build 'aligned.apk')
if ($LASTEXITCODE -ne 0) { throw 'zipalign failed' }

Write-Host '[6/6] 签名'
$ks = Join-Path $root 'debug.keystore'
$ErrorActionPreference = 'Continue'
if (-not (Test-Path $ks)) {
  & $keytool -genkeypair -v -keystore $ks -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 -dname 'CN=DSH Remote, O=local, C=CN' 2>&1 | Out-Null
}
$ErrorActionPreference = 'Stop'
$apk = Join-Path $root 'DSHRemote-debug.apk'
& (Join-Path $bt 'apksigner.bat') sign --ks $ks --ks-pass pass:android --key-pass pass:android --ks-key-alias androiddebugkey --out $apk (Join-Path $build 'aligned.apk')
if ($LASTEXITCODE -ne 0) { throw 'apksigner failed' }
& (Join-Path $bt 'apksigner.bat') verify --print-certs $apk | Select-Object -First 4
Get-Item $apk | Select-Object Name,Length


