$ErrorActionPreference = 'Stop'
& wsl.exe -d Ubuntu-24.04 -u root --exec ip address replace 192.0.2.254/32 dev lo
if ($LASTEXITCODE -ne 0) { throw 'Could not configure the existing Linux loopback alias.' }
& wsl.exe -d Ubuntu-24.04 --exec python3 /home/mitra/Hospital_IoT_QoS_ns3_demo/Hospital_IoT_QoS_ns3_demo/scripts/start_services.py
if ($LASTEXITCODE -ne 0) { throw 'ns-3 services did not start. Inspect the project runtime logs.' }
$bridgePidFile = Join-Path $PSScriptRoot 'runtime/ns3-browser.pid'
$bridgeReady = $false
if (Test-Path $bridgePidFile) {
    $bridgeProcessId = [int](Get-Content $bridgePidFile)
    $bridgeProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $bridgeProcessId"
    $bridgeReady = $bridgeProcess -and $bridgeProcess.CommandLine -like '*browser_bridge.py*' -and $bridgeProcess.CommandLine -like '*8084*'
}
if (-not $bridgeReady) {
    $python = (Get-Command python).Source
    $bridge = Start-Process -FilePath $python -ArgumentList @('simulation/browser_bridge.py','--linux-root','/mnt/c/Users/mitra/Documents/Documents/ComputerNetworks_CaseStudy/HospitalNetwork','--port','8084','--backend-url','http://192.0.2.254:8080') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $PSScriptRoot 'runtime/ns3-browser.log') -RedirectStandardError (Join-Path $PSScriptRoot 'runtime/ns3-browser-error.log') -PassThru
    $bridge.Id | Set-Content $bridgePidFile
}
$ready = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    try {
        $status = Invoke-RestMethod 'http://127.0.0.1:8084/api/ns3/status' -TimeoutSec 5
        if ($status.available) { $ready = $true; break }
    } catch { Start-Sleep -Seconds 1 }
}
if (-not $ready) { throw 'ns-3 browser bridge is unavailable. See runtime/ns3-browser-error.log.' }
Start-Process 'http://127.0.0.1:8084/ns3.html'
