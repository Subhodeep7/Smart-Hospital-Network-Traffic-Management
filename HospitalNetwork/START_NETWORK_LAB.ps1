$ErrorActionPreference = 'Stop'
$windowsPath = $PSScriptRoot.Replace('\', '/')
$pathOutput = & wsl.exe -d Ubuntu-24.04 --exec wslpath -a $windowsPath
if ($LASTEXITCODE -ne 0 -or -not $pathOutput) { throw 'Ubuntu-24.04 WSL is unavailable or the project path could not be resolved.' }
$linuxPath = ($pathOutput | Select-Object -Last 1).Trim()
& wsl.exe -d Ubuntu-24.04 -u root --exec bash "$linuxPath/start_lab.sh"
if ($LASTEXITCODE -ne 0) { throw 'Lab startup failed. See HospitalNetwork/runtime logs.' }
$pidFile = Join-Path $PSScriptRoot 'runtime/browser.pid'
$bridgeRunning = $false
if (Test-Path $pidFile) {
    $bridgeId = [int](Get-Content $pidFile)
    $existingBridge = Get-CimInstance Win32_Process -Filter "ProcessId = $bridgeId"
    $bridgeRunning = $existingBridge -and $existingBridge.CommandLine -like '*simulation/browser_bridge.py*'
}
if (-not $bridgeRunning) {
    $pythonPath = (Get-Command python -ErrorAction Stop).Source
    $bridge = Start-Process -FilePath $pythonPath -ArgumentList @('simulation/browser_bridge.py', '--linux-root', ('"' + $linuxPath + '"')) -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $PSScriptRoot 'runtime/browser.log') -RedirectStandardError (Join-Path $PSScriptRoot 'runtime/browser-error.log') -PassThru
    $bridge.Id | Set-Content $pidFile
}
$ready = $false
for ($attempt = 0; $attempt -lt 20; $attempt++) {
    try {
        $health = Invoke-RestMethod 'http://127.0.0.1:8083/api/health' -TimeoutSec 5
        if ($health.status -eq 'UP') { $ready = $true; break }
    } catch { Start-Sleep -Seconds 1 }
}
if (-not $ready) { throw 'Browser bridge did not become ready. See runtime/browser-error.log.' }
Start-Process 'http://127.0.0.1:8083'
