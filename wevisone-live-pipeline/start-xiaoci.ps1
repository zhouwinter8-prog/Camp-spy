param([switch]$Vision,[switch]$Pose,[int]$Port=18765,[int]$CompanionPort=8790,[int]$Seconds=300)
$ErrorActionPreference='Stop'
$projectPath=$PSScriptRoot
$companionPath=Join-Path (Split-Path -Parent $projectPath) 'companion-demo'
if (!(Test-Path -LiteralPath (Join-Path $companionPath 'server.mjs'))) { throw 'companion-demo must be next to wevisone-live-pipeline' }
$ownedCompanion=$null
try {
    try { $status=Invoke-RestMethod "http://127.0.0.1:$CompanionPort/api/status" -TimeoutSec 2 }
    catch {
        $env:PORT="$CompanionPort"
        $ownedCompanion=Start-Process -FilePath 'node' -ArgumentList @('--use-env-proxy','--env-file-if-exists=.env','server.mjs') -WorkingDirectory $companionPath -WindowStyle Hidden -PassThru
        for($attempt=0;$attempt -lt 40;$attempt++) {
            Start-Sleep -Milliseconds 250
            try { $status=Invoke-RestMethod "http://127.0.0.1:$CompanionPort/api/status" -TimeoutSec 1; break } catch {}
            if($ownedCompanion.HasExited){throw 'Xiaoci service exited before becoming ready'}
        }
    }
    if(!$status){throw 'Xiaoci service did not become ready'}
    if(!$status.configured){Write-Warning 'Configure LLM_API_KEY in companion-demo/.env to enable real companion replies.'}
    Write-Host "Xiaoci panel: http://127.0.0.1:$Port/companion"
    $bridgeArgs=@('-X','utf8','-m','assistant.input.server','--port',"$Port",'--seconds',"$Seconds",'--companion-url',"http://127.0.0.1:$CompanionPort",'--run-dir',(Join-Path $projectPath 'runtime/xiaoci'),'--session-id',('xiaoci-'+(Get-Date -Format yyyyMMdd)))
    if($Pose){$bridgeArgs+=@('--pose-backend','rtmpose');if(!$Vision){$bridgeArgs+=@('--pose-only','--mode','vision')}}
    elseif(!$Vision){$bridgeArgs+=@('--companion-only','--mode','voice')}
    if(!$Vision){$bridgeArgs+='--continuous-local'}
    Push-Location -LiteralPath $projectPath
    try { & python @bridgeArgs } finally { Pop-Location }
} finally {
    if($ownedCompanion -and !$ownedCompanion.HasExited){Stop-Process -Id $ownedCompanion.Id}
}
