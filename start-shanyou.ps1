param([switch]$Pose,[switch]$Vision,[int]$Port=18765,[int]$CompanionPort=8790)
$launchArgs=@{Port=$Port;CompanionPort=$CompanionPort}
if($Pose){$launchArgs.Pose=$true}
if($Vision){$launchArgs.Vision=$true}
& (Join-Path $PSScriptRoot 'wevisone-live-pipeline/start-xiaoci.ps1') @launchArgs
