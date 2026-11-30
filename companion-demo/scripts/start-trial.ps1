$ErrorActionPreference = 'Stop'
$trialRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $trialRoot
New-Item -ItemType Directory -Force .trial | Out-Null
function Start-TrialService($Port, $Arguments, $Directory, $Name) {
  if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) { return }
  Start-Process node -ArgumentList $Arguments -WorkingDirectory $Directory -WindowStyle Hidden -RedirectStandardOutput "$trialRoot/.trial/$Name.log" -RedirectStandardError "$trialRoot/.trial/$Name-error.log"
}
if (!(Test-Path "$trialRoot/bramble-app/trial-dist/index.html")) { throw 'Run pnpm exec expo export --platform web --output-dir trial-dist in bramble-app first.' }
Start-TrialService 3020 @('--env-file-if-exists=.env','scripts/trial-gateway.mjs') $trialRoot 'gateway'
if (!(Get-Process cloudflared -ErrorAction SilentlyContinue)) {
  Start-Process "$trialRoot/.tools/cloudflared.exe" -ArgumentList 'tunnel','--url','http://127.0.0.1:3020','--no-autoupdate' -WindowStyle Hidden -RedirectStandardOutput "$trialRoot/.trial/tunnel.log" -RedirectStandardError "$trialRoot/.trial/tunnel-error.log"
}
Write-Host 'Test URL appears in .trial/tunnel-error.log. Individual invitations: .trial/users.json'
