# Builds dist\PDF-Classifier-Setup.zip - the file to copy to another computer.
# The program code is shipped compiled (no readable .py source, comments/docstrings removed)
# and the web page is embedded inside it. keywords.json / jamaats.json / activities.json / config.json stay editable.
# Usage: powershell -ExecutionPolicy Bypass -File tools\make_package.ps1
# Another Python 3.12 can be used with:  -Python C:\path\python.exe
param([string]$Python)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$py = if ($Python) { $Python } else { Join-Path $root ".venv\Scripts\python.exe" }          # Python 3.12 - same version the installer installs
$stage = Join-Path $env:TEMP "PDF-Classifier-stage\PDF Classifier"
$dist = Join-Path $root "dist"
$zip = Join-Path $dist "PDF-Classifier-Setup.zip"

if (Test-Path (Split-Path $stage -Parent)) { Remove-Item (Split-Path $stage -Parent) -Recurse -Force }
New-Item -ItemType Directory -Force (Join-Path $stage "app"), $dist | Out-Null

# 1. program code -> compiled
Copy-Item (Join-Path $root "app\*.py") (Join-Path $stage "app")
& $py (Join-Path $root "tools\build_ui_module.py") (Join-Path $root "static\index.html") (Join-Path $stage "app\_ui.py")
if ($LASTEXITCODE -ne 0) { throw "embedding the page failed" }
& $py -OO -m compileall -b -q (Join-Path $stage "app")
if ($LASTEXITCODE -ne 0) { throw "compiling failed" }
Remove-Item (Join-Path $stage "app\*.py")
Get-ChildItem $stage -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
$left = @(Get-ChildItem $stage -Recurse -Filter *.py)
if ($left.Count) { throw "readable source left in package: $($left.Name -join ', ')" }

# 2. settings, installer, launchers
foreach ($item in @("keywords.json", "jamaats.json", "activities.json", "requirements.txt", "install.bat", "install.ps1", "HOW TO INSTALL.txt")) {
    Copy-Item (Join-Path $root $item) -Destination $stage
}
# config.json: only the user-facing settings (technical defaults are inside the compiled code)
$full = Get-Content (Join-Path $root "config.json") -Raw -Encoding UTF8 | ConvertFrom-Json
[ordered]@{ images_per_row = $full.images_per_row; default_category = $full.default_category } |
    ConvertTo-Json | Out-File (Join-Path $stage "config.json") -Encoding ascii
Copy-Item (Join-Path $root "start.bat") (Join-Path $stage "Start in browser (backup).bat")
New-Item -ItemType Directory -Force (Join-Path $stage "assets") | Out-Null
Copy-Item (Join-Path $root "assets\app.ico"), (Join-Path $root "assets\logo.png") (Join-Path $stage "assets")

if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path $stage -DestinationPath $zip
"Package contents:"; Get-ChildItem $stage -Recurse -File | ForEach-Object { "  " + $_.FullName.Substring($stage.Length + 1) }
Remove-Item (Split-Path $stage -Parent) -Recurse -Force
"Created: $zip ($([math]::Round((Get-Item $zip).Length / 1KB)) KB)"
