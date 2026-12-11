$ErrorActionPreference = 'Stop'
$pidFile = Join-Path $PSScriptRoot 'runtime/browser.pid'
if (Test-Path $pidFile) {
    $bridgeId = [int](Get-Content $pidFile)
    $bridge = Get-CimInstance Win32_Process -Filter "ProcessId = $bridgeId"
    if ($bridge -and $bridge.CommandLine -like '*simulation/browser_bridge.py*') {
        Stop-Process -Id $bridgeId
    }
}
$windowsPath = $PSScriptRoot.Replace('\', '/')
$pathOutput = & wsl.exe -d Ubuntu-24.04 --exec wslpath -a $windowsPath
if ($LASTEXITCODE -ne 0 -or -not $pathOutput) { throw 'Ubuntu-24.04 WSL is unavailable or the project path could not be resolved.' }
$linuxPath = ($pathOutput | Select-Object -Last 1).Trim()
& wsl.exe -d Ubuntu-24.04 -u root --exec bash "$linuxPath/stop_lab.sh"
if ($LASTEXITCODE -ne 0) { throw 'Lab stop failed. See runtime logs.' }
