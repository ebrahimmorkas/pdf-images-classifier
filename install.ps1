# One-click installer for the PDF Row Classifier. Started by install.bat.
# Safe to run again: steps that are already done are skipped.
param([switch]$NoShortcut)      # used only for testing
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"          # makes downloads much faster in Windows PowerShell
$App = $PSScriptRoot
Set-Location $App
Start-Transcript -Path (Join-Path $App "install_log.txt") -Force | Out-Null

function Download($url, $out) {
    # curl.exe (built into Windows 10/11) retries and resumes; much faster than Invoke-WebRequest
    $curl = Join-Path $env:SystemRoot "System32\curl.exe"
    if (Test-Path $curl) {
        & $curl -L --fail --retry 10 --retry-delay 5 -C - -o $out $url
        if ($LASTEXITCODE -eq 0) { return }
        Remove-Item $out -ErrorAction SilentlyContinue
        & $curl -L --fail --retry 10 --retry-delay 5 -o $out $url        # once more from the start
        if ($LASTEXITCODE -eq 0) { return }
        Fail "Download failed: $url (curl code $LASTEXITCODE). Check the internet and run install.bat again."
    }
    Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing
}
# Share of the total setup time each step usually takes (the library download is the biggest)
$StepStart = @{ 1 = 0; 2 = 8; 3 = 12; 4 = 65; 5 = 97; 6 = 100 }
function Show-Overall($n, $text) {
    $pct = $StepStart[$n]
    $filled = [int][math]::Round($pct / 5)
    $bar = ("#" * $filled) + ("-" * (20 - $filled))
    Write-Host "  Overall progress: [$bar] $pct%" -ForegroundColor DarkCyan
    $ProgressPreference = "Continue"            # only inside this function: keeps downloads fast
    if ($n -ge 6) { Write-Progress -Id 1 -Activity "PDF Classifier setup" -Completed }
    else { Write-Progress -Id 1 -Activity "PDF Classifier setup - step $n of 5" -Status "$text  ($pct% done)" -PercentComplete $pct }
}
function Step($n, $text) {
    Write-Host ""; Write-Host "[$n/5] $text" -ForegroundColor Cyan
    Show-Overall $n $text
}
function Fail($text) {
    Write-Host ""; Write-Host "INSTALLATION FAILED: $text" -ForegroundColor Red
    Write-Host "Please send the file install_log.txt (in this folder) to whoever gave you this app."
    Stop-Transcript | Out-Null; exit 1
}

try {
    Write-Host "=== PDF Row Classifier - setup ===" -ForegroundColor Green
    Write-Host "This needs internet and downloads about 2 GB. It can take 10-30 minutes."

    # All app files must be next to this script. A common mistake is copying only install.bat /
    # install.ps1 out of the zip. If the setup zip is in this folder, extract it and continue from there.
    $needed = @("requirements.txt", "app\server.pyc", "app\gui.pyc", "assets\app.ico")
    $missing = @($needed | Where-Object { -not (Test-Path (Join-Path $App $_)) -and -not (Test-Path (Join-Path $App ($_ -replace '\.pyc$', '.py'))) })
    if ($missing.Count) {
        $zipFile = Get-ChildItem -Path $App -Filter "PDF-Classifier-Setup*.zip" -File -ErrorAction SilentlyContinue |
                   Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $zipFile) {
            Fail ("Some app files are missing next to install.bat: $($missing -join ', ').`n" +
                  "  Right-click PDF-Classifier-Setup.zip > 'Extract All...', open the extracted 'PDF Classifier'`n" +
                  "  folder and double-click install.bat inside it. (Do not copy only install.bat out of the zip.)")
        }
        $dest = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "PDF Classifier"
        Write-Host ""
        Write-Host "  App files are not next to install.bat - extracting $($zipFile.Name) to:" -ForegroundColor Yellow
        Write-Host "  $dest"
        $tmp = Join-Path $env:TEMP "PDF-Classifier-unzip"
        if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
        Expand-Archive -Path $zipFile.FullName -DestinationPath $tmp -Force
        $src = Get-ChildItem $tmp -Recurse -Filter "install.ps1" -File | Select-Object -First 1
        if (-not $src) { Fail "$($zipFile.Name) does not contain the app. Please ask for a new copy." }
        New-Item -ItemType Directory -Force $dest | Out-Null
        Copy-Item (Join-Path $src.DirectoryName "*") $dest -Recurse -Force
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "  Extracted. Continuing the setup from that folder..."
        Stop-Transcript | Out-Null
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $dest "install.ps1") @PSBoundParameters
        exit $LASTEXITCODE
    }

    # files copied from a zip/download are marked 'from internet' - unblock them
    Get-ChildItem -Path $App -Recurse -File | Unblock-File -ErrorAction SilentlyContinue

    # ---------------------------------------------------------------- 1. Python
    Step 1 "Python 3.12"
    $py = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
    if (Test-Path $py) {
        Write-Host "  Already installed."
    } else {
        $url = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"
        $exe = Join-Path $env:TEMP "python-3.12.10-amd64.exe"
        Write-Host "  Downloading Python from python.org..."
        Download $url $exe
        Write-Host "  Installing Python (no admin rights needed)..."
        $p = Start-Process -FilePath $exe -ArgumentList "/quiet","InstallAllUsers=0","PrependPath=0","Include_launcher=0","Include_test=0","Shortcuts=0" -PassThru
        $p.WaitForExit()
        Remove-Item $exe -ErrorAction SilentlyContinue
        if (-not (Test-Path $py)) { Fail "Python did not install (installer exit code $($p.ExitCode))." }
        Write-Host "  Python installed."
    }

    # ---------------------------------------------------------------- 2. private environment
    Step 2 "Private Python environment for this app"
    # kept in a short fixed path: PyTorch has very deep folders and Windows limits paths to 260 chars
    $venv = Join-Path $env:LOCALAPPDATA "PDFClassifier\venv"
    $venvPy = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path $venvPy)) {
        if (Test-Path $venv) { Remove-Item $venv -Recurse -Force }      # half-made from an earlier failed run
        & $py -m venv $venv
        if ($LASTEXITCODE -ne 0) { Fail "Could not create the environment." }
    }
    Write-Host "  Ready ($venv)."

    # ---------------------------------------------------------------- 3. libraries
    Step 3 "Installing components - the biggest download, this can take 10-20 minutes"
    & $venvPy -m pip install --upgrade pip --quiet --disable-pip-version-check
    Write-Host "  The download progress of each component is shown below (the largest one is about 200 MB)."
    & $venvPy -m pip install -r (Join-Path $App "requirements.txt") --progress-bar on --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) { Fail "Installing the libraries failed (see messages above)." }
    Write-Host "  Done."

    # ---------------------------------------------------------------- 4. AI models
    Step 4 "Downloading app data (about 1 GB)"
    & $venvPy -m app.download_models
    if ($LASTEXITCODE -ne 0) { Fail "Downloading the app data failed." }

    # ---------------------------------------------------------------- 5. shortcut
    Step 5 "Desktop shortcut"
    if ($NoShortcut) { Write-Host "  (skipped for test)" } else {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut((Join-Path $desktop "PDF Classifier.lnk"))
    # opens the app in its own window (pythonw = no black console window)
    $lnk.TargetPath = Join-Path $venv "Scripts\pythonw.exe"
    $lnk.Arguments = "-m app.gui"
    $lnk.WorkingDirectory = $App
    $lnk.IconLocation = Join-Path $App "assets\app.ico"
    $lnk.Description = "PDF Row Classifier (Tibb / Riyadat / Nazafat)"
    $lnk.Save()
    Write-Host "  'PDF Classifier' shortcut created on the Desktop."
    }

    Write-Host ""
    Show-Overall 6 "Finished"
    Write-Host "=== SETUP COMPLETE ===" -ForegroundColor Green
    Write-Host "Double-click 'PDF Classifier' on the Desktop to start the app."
    Stop-Transcript | Out-Null
    exit 0
} catch {
    Fail $_.Exception.Message
}
