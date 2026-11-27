# 1) cancel test: start a job, disconnect after 25 s, check the worker process is gone
# 2) offline tests: run a PDF with the internet "refused" and "hanging", check it still works
Set-Location (Split-Path $PSScriptRoot -Parent)
$pdf = (Resolve-Path "samples\25-30\weekly sehhat report - 30.pdf").Path

function Start-Server {
    $p = Start-Process -FilePath ".venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","app.server:app","--host","127.0.0.1","--port","8001" -PassThru -WindowStyle Hidden
    for ($i = 0; $i -lt 40; $i++) { try { Invoke-WebRequest http://127.0.0.1:8001/ -UseBasicParsing -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep 1 } }
    $p
}
function Stop-Server($p) {
    Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
}
function Workers { @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*multiprocessing*spawn*' }).Count }

# ---- 1. cancel
$env:HTTPS_PROXY = $null; $env:HTTP_PROXY = $null
$p = Start-Server
$big = (Resolve-Path "samples\31-36\weekly report - 35.pdf").Path
$c = Start-Process curl.exe -ArgumentList "-s","-N","-o","NUL","-F","`"file=@$big`"","http://127.0.0.1:8001/api/classify" -PassThru -WindowStyle Hidden
Start-Sleep 25
"CANCEL: workers running mid-job: $(Workers)"
Stop-Process -Id $c.Id -Force          # simulate closing the browser tab
Start-Sleep 20
"CANCEL: workers running 20 s after disconnect: $(Workers)"
Stop-Server $p

# ---- 2. offline: refused and hanging
foreach ($case in @(@{n = "refused"; proxy = "http://127.0.0.1:9"}, @{n = "hanging"; proxy = "http://10.255.255.1:8080"})) {
    $env:HTTPS_PROXY = $case.proxy; $env:HTTP_PROXY = $case.proxy; $env:NO_PROXY = "127.0.0.1,localhost"
    $p = Start-Server
    $t = Get-Date
    $out = curl.exe -s -N --noproxy "*" -F "file=@$pdf" http://127.0.0.1:8001/api/classify
    $rows = @($out | Where-Object { $_ -match '"type": "row"' }).Count
    $err = @($out | Where-Object { $_ -match '"type": "error"' }) -join " "
    "OFFLINE ($($case.n)): rows=$rows time=$([math]::Round(((Get-Date) - $t).TotalSeconds))s errors=[$err]"
    Stop-Server $p
}
$env:HTTPS_PROXY = $null; $env:HTTP_PROXY = $null
