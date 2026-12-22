# One-click installer for the PDF Row Classifier. Started by install.bat.
# Safe to run again: steps that are already done are skipped.
param([switch]$NoShortcut)      # used only for testing
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"          # makes downloads much faster in Windows PowerShell
$App = $PSScriptRoot
Set-Location $App
Start-Transcript -Path (Join-Path $App "install_log.txt") -Force | Out-Null

# Turn off "QuickEdit" for this window only: otherwise one click inside the window pauses
# the whole setup until a key is pressed, and it looks frozen.
try {
    Add-Type -Namespace Setup -Name Con -MemberDefinition @'
[DllImport("kernel32.dll")] public static extern System.IntPtr GetStdHandle(int h);
[DllImport("kernel32.dll")] public static extern bool GetConsoleMode(System.IntPtr h, out uint m);
[DllImport("kernel32.dll")] public static extern bool SetConsoleMode(System.IntPtr h, uint m);
'@
    $hIn = [Setup.Con]::GetStdHandle(-10); $mode = 0
    if ([Setup.Con]::GetConsoleMode($hIn, [ref]$mode)) {
        [void][Setup.Con]::SetConsoleMode($hIn, (($mode -bor 0x80) -band (-bnot 0x40)))   # EXTENDED_FLAGS on, QUICK_EDIT off
    }
} catch { }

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
function Get-FolderMB($dirs) {
    $bytes = 0L
    foreach ($d in $dirs) {
        if (-not (Test-Path $d)) { continue }
        $part = 0L
        try { foreach ($fi in ([IO.DirectoryInfo]$d).EnumerateFiles("*", [IO.SearchOption]::AllDirectories)) { $part += $fi.Length } }
        catch {   # a file being written right now can stop the fast count: count again, skipping it
            $part = (Get-ChildItem $d -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
        }
        $bytes += [int64]$part
    }
    return [int]($bytes / 1MB)
}
# Runs a program and, every 10 s, shows how much it has written into $dirs - so the window
# never looks frozen, even while the program itself prints nothing. Returns the exit code.
function Run-WithBar($exe, $argString, $dirs, $expectMB, $label, $step, $fromPct, $toPct) {
    $baseMB = Get-FolderMB $dirs
    $proc = Start-Process -FilePath $exe -ArgumentList $argString -NoNewWindow -PassThru
    [void]$proc.Handle                              # keeps the exit code readable after it finishes
    $t0 = Get-Date; $lastShown = -1
    while (-not $proc.WaitForExit(10000)) {
        $mb = (Get-FolderMB $dirs) - $baseMB
        $pct = [math]::Max(0, [math]::Min(99, [int](100 * $mb / $expectMB)))
        $mins = [int][math]::Floor(((Get-Date) - $t0).TotalMinutes)
        $ProgressPreference = "Continue"
        Write-Progress -Id 1 -Activity "PDF Classifier setup - step $step of 5" -PercentComplete ($fromPct + [int](($toPct - $fromPct) * $pct / 100)) `
            -Status "${label}: $pct% ($mb of ~$expectMB MB, $mins min so far)"
        $ProgressPreference = "SilentlyContinue"
        if ($pct -ge $lastShown + 5 -and $mb -gt 0) {
            $filled = [int][math]::Floor($pct / 5)
            Write-Host ("  ${label}: [" + ("#" * $filled) + ("-" * (20 - $filled)) + "] $pct%  ($mb of ~$expectMB MB, $mins min)") -ForegroundColor DarkCyan
            $lastShown = $pct
        }
    }
    if ($proc.ExitCode -eq 0) { Write-Host "  ${label}: [####################] 100%" -ForegroundColor DarkCyan }
    return $proc.ExitCode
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
    $pipNet = @("--timeout", "60", "--retries", "10", "--disable-pip-version-check")   # slow internet: wait, retry, never hang forever
    & $venvPy -m pip install --upgrade pip --quiet @pipNet
    Write-Host "  First the components are downloaded (a bar is shown for each one), then they are"
    Write-Host "  unpacked - pip itself prints nothing while unpacking, so the installer shows an"
    Write-Host "  'Installing' bar below. Please do not close the window."
    $pipLog = Join-Path $env:TEMP "PDFClassifier_pip_log.txt"
    Remove-Item $pipLog -ErrorAction SilentlyContinue
    $req = Join-Path $App "requirements.txt"
    $pipArgs = "-m pip install -r `"$req`" --progress-bar on --log `"$pipLog`" " + ($pipNet -join " ")
    # a complete install is about 1330 MB on disk (measured)
    $pipExit = Run-WithBar $venvPy $pipArgs @(Join-Path $venv "Lib\site-packages") 1330 "Installing" 3 12 65
    if ($pipExit -ne 0) {
        if (Test-Path $pipLog) {                     # put pip's own error details into install_log.txt
            Write-Host "  --- last lines of the pip log ---"
            Get-Content $pipLog -Tail 40 | ForEach-Object { Write-Host "  $_" }
        }
        Fail "Installing the libraries failed (exit code $pipExit). Check the internet and run install.bat again - it continues where it stopped."
    }
    Write-Host "  Done."

    # ---------------------------------------------------------------- 4. AI models
    Step 4 "Downloading app data (about 1.4 GB)"
    $hfHome = if ($env:HF_HOME) { $env:HF_HOME } else { Join-Path $env:USERPROFILE ".cache\huggingface" }
    $ocrHome = if ($env:EASYOCR_MODULE_PATH) { $env:EASYOCR_MODULE_PATH } else { Join-Path $env:USERPROFILE ".EasyOCR" }
    # already downloaded earlier -> finishes in seconds; a fresh download is about 1430 MB (measured)
    $dlExit = Run-WithBar $venvPy "-m app.download_models" @($hfHome, $ocrHome) 1430 "Downloading" 4 65 97
    if ($dlExit -ne 0) { Fail "Downloading the app data failed (exit code $dlExit). Check the internet and run install.bat again." }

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
