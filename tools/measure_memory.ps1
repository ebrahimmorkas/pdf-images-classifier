# Measures the classifier server's memory: idle, while processing a PDF, and after it finishes.
# Usage: powershell -File tools\measure_memory.ps1 "path\to\file.pdf"
param([string]$Pdf)
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:HF_HUB_DISABLE_PROGRESS_BARS = "1"
$p = Start-Process -FilePath ".venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","app.server:app","--host","127.0.0.1","--port","8001" -PassThru -WindowStyle Hidden

function Tree {
    $all = Get-CimInstance Win32_Process
    $ids = @($p.Id); $added = $true
    while ($added) {
        $added = $false
        foreach ($x in $all) { if ($ids -contains $x.ParentProcessId -and $ids -notcontains $x.ProcessId) { $ids += $x.ProcessId; $added = $true } }
    }
    $ids
}
function MemMB {
    $ids = Tree
    $sum = 0; foreach ($i in $ids) { $q = Get-Process -Id $i -ErrorAction SilentlyContinue; if ($q) { $sum += $q.WorkingSet64 } }
    [math]::Round($sum / 1MB)
}
function CpuSec {
    $ids = Tree
    $sum = 0; foreach ($i in $ids) { $q = Get-Process -Id $i -ErrorAction SilentlyContinue; if ($q) { $sum += $q.CPU } }
    $sum
}

for ($i = 0; $i -lt 40; $i++) { try { Invoke-WebRequest http://127.0.0.1:8001/ -UseBasicParsing -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep 1 } }
Start-Sleep 2
"1. server started, idle            : $(MemMB) MB"
Invoke-WebRequest http://127.0.0.1:8001/api/config -UseBasicParsing | Out-Null
Start-Sleep 3
"2. after the web page opened       : $(MemMB) MB"

$job = Start-Job { param($f) curl.exe -s -N -F "file=@$f" -F "images_per_row=2" http://127.0.0.1:8001/api/classify } -ArgumentList (Resolve-Path $Pdf).Path
$peak = 0
while ($job.State -eq 'Running') { $m = MemMB; if ($m -gt $peak) { $peak = $m }; Start-Sleep 1 }
$res = Receive-Job $job; Remove-Job $job
"   rows processed: $(@($res | Where-Object { $_ -match '`"type`": `"row`"' }).Count), errors: $(@($res | Where-Object { $_ -match '`"type`": `"error`"' }) -join ' ')"
"3. peak while processing the PDF   : $peak MB"
"   processes during job vs now     : $((Tree).Count) now"
Start-Sleep 5
"4. 5 s after the PDF finished      : $(MemMB) MB"
$c1 = CpuSec; Start-Sleep 10; $c2 = CpuSec
"5. CPU used while idle (10 s)      : $([math]::Round($c2 - $c1, 2)) s"
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
