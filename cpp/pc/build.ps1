# Build the DSH Remote native helper (Windows x64).
# Requires MinGW-w64 g++ (C:\Development Environment\mingw64\bin or PATH).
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
$out = Join-Path (Split-Path -Parent (Split-Path -Parent $root)) 'bridge\dshnative.exe'
$src = Join-Path $root 'screencapture.cpp'
& $gpp -O2 -std=c++17 -municode -DUNICODE -D_UNICODE -static -static-libgcc -static-libstdc++ -s $src -o $out -lgdiplus -lgdi32 -lole32
if ($LASTEXITCODE -ne 0) { throw 'C++ build failed' }
Get-Item $out | Select-Object FullName, Length
