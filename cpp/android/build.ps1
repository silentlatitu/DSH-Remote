# Build the phone-side C++ reference demo on the PC (MinGW-w64 g++).
# The phone itself still runs android/DSHRemote-debug.apk; this demo only
# exercises the same frame/zoom math as MainActivity.ZoomImageView.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$gpp = Get-Command g++.exe -ErrorAction SilentlyContinue
if (-not $gpp) {
  $cands = @(
    'C:\Development Environment\mingw64\bin\g++.exe',
    'C:\mingw64\bin\g++.exe',
    'C:\msys64\mingw64\bin\g++.exe'
  )
  foreach ($c in $cands) { if (Test-Path $c) { $gpp = $c; break } }
}
if (-not $gpp) { throw 'g++ not found. Install MinGW-w64 and add it to PATH.' }
$src = Join-Path $root 'screen_view.cpp'
$out = Join-Path $root 'screen_view_demo.exe'
& $gpp -O2 -std=c++17 -static -static-libgcc -static-libstdc++ -s $src -o $out
if ($LASTEXITCODE -ne 0) { throw 'C++ build failed' }
Get-Item $out | Select-Object FullName, Length
