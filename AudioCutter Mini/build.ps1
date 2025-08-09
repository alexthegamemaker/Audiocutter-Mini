param(
  [switch]$OneFile
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  Write-Error 'Python not found on PATH. Install Python 3.10+ and ensure python is on PATH.'
}

python -m pip install --upgrade pip | Out-Null
python -m pip install -r requirements.txt | Out-Null
python -m pip install pyinstaller | Out-Null

$distDir = Join-Path $PSScriptRoot 'dist'
$buildDir = Join-Path $PSScriptRoot 'build'
if (Test-Path $distDir) { Remove-Item $distDir -Recurse -Force }
if (Test-Path $buildDir) { Remove-Item $buildDir -Recurse -Force }

$icon = ''
if (Test-Path (Join-Path $PSScriptRoot 'app.ico')) { $icon = "--icon app.ico" }

$onefileFlag = ''
if ($OneFile) { $onefileFlag = '--onefile' }

# Prepare optional add-data for vendor ffmpeg when building onefile so it's embedded
$vendorAddData = ''
if (Test-Path (Join-Path $PSScriptRoot 'vendor\ffmpeg\bin')) {
  $vendorAddData = "--add-data `"vendor\\ffmpeg\\bin;vendor/ffmpeg/bin`""
}

pyinstaller `
  --name "AudioCutterMini" `
  --noconfirm `
  --windowed `
  $onefileFlag `
  $icon `
  $vendorAddData `
  --add-data "README.md;." `
  app\main.py

# Optional: copy ffmpeg if vendor/ffmpeg/bin exists
# For one-folder builds, copy vendor ffmpeg alongside
if (-not $OneFile) {
  $vendorBin = Join-Path $PSScriptRoot 'vendor\ffmpeg\bin'
  if (Test-Path $vendorBin) {
    $targetDir = Join-Path $distDir 'AudioCutterMini'
    if (Test-Path $targetDir) {
      New-Item -Force -ItemType Directory (Join-Path $targetDir 'vendor\ffmpeg\bin') | Out-Null
      Copy-Item -Force (Join-Path $vendorBin '*') (Join-Path $targetDir 'vendor\ffmpeg\bin')
    }
  }
}

Write-Host "Build complete. See dist/ folder."


