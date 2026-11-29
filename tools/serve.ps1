# Start a local static server for the site (if one isn't already running)
# and wait until it answers. Used by the VS Code "serve site" task.
param([int]$Port = 5173)

$root = Split-Path -Parent $PSScriptRoot
$url  = "http://127.0.0.1:$Port/"

function Test-Up {
    try { Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 2 | Out-Null; $true } catch { $false }
}

if (Test-Up) { Write-Host "Already serving $url"; exit 0 }

Start-Process python -ArgumentList "-m", "http.server", $Port, "--bind", "127.0.0.1" `
    -WorkingDirectory $root -WindowStyle Minimized

for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 250
    if (Test-Up) { Write-Host "Serving $url (close the minimized python window to stop)"; exit 0 }
}
Write-Error "Server did not start on port $Port"
exit 1
