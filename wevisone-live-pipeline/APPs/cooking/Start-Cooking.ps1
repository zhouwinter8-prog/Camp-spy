$ErrorActionPreference = 'Stop'
$taskLaunchPath = Join-Path $PSScriptRoot 'launch.py'
$taskLinuxLaunch = & wsl.exe -d Ubuntu --exec wslpath -a $taskLaunchPath
if ($LASTEXITCODE -ne 0 -or -not $taskLinuxLaunch) { throw 'Could not locate the WSL project path.' }
$taskLinuxLaunch = ($taskLinuxLaunch | Select-Object -Last 1).Trim()
& wsl.exe -d Ubuntu --exec python3 $taskLinuxLaunch
if ($LASTEXITCODE -ne 0) { throw 'Cooking startup failed. See APPs/cooking/.runtime logs.' }
Start-Process 'http://127.0.0.1:18776/'
