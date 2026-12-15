# 把 DSH Remote 插件装到当前用户的 VS Code 扩展目录
$src = $PSScriptRoot
$pkg = Get-Content (Join-Path $src "package.json") -Raw | ConvertFrom-Json
$ver = $pkg.version
$extRoot = Join-Path $env:USERPROFILE ".vscode\extensions"
$dst = Join-Path $extRoot ("local.dsh-remote-" + $ver)

if (Test-Path $extRoot) {
  $rootFull = [System.IO.Path]::GetFullPath($extRoot).TrimEnd('\') + '\'
  $dstFull = [System.IO.Path]::GetFullPath($dst)
  Get-ChildItem -Directory $extRoot -Filter 'local.dsh-remote-*' -ErrorAction SilentlyContinue | ForEach-Object {
    $full = [System.IO.Path]::GetFullPath($_.FullName)
    # 只清理 extensions 目录下的旧版插件目录，且不动目标目录
    if ($full.StartsWith($rootFull, [System.StringComparison]::OrdinalIgnoreCase) -and $full -ne $dstFull) {
      Remove-Item -Recurse -Force $full
    }
  }
}

New-Item -ItemType Directory -Force -Path $dst | Out-Null
Copy-Item (Join-Path $src "package.json") $dst -Force
Copy-Item (Join-Path $src "extension.js") $dst -Force
Copy-Item (Join-Path $src "README.md") $dst -Force
Write-Host "已安装到 $dst"
Write-Host "请重启 VS Code（或 Reload Window）。令牌会自动读取 bridge\bridge-token.txt，无需手动配置。"
