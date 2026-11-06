# tools\env.ps1 - Environment setup for PowerShell session
$WORKSPACE = "D:\VANET_Journal"
$env:OMNETPP_ROOT = ""
$env:SUMO_HOME = "$WORKSPACE\tools\sumo-1.20.0"
$env:VEINS_ROOT = "$WORKSPACE\tools\veins-5.3.1"
$env:PATH = "$WORKSPACE\tools\sumo-1.20.0\bin;$WORKSPACE\tools\omnetpp-6.0.3\bin;$WORKSPACE\.venv\Scripts;$env:PATH"

Write-Host "=== VANET Environment Loaded (PowerShell) ==="
Write-Host "WORKSPACE:    $WORKSPACE"
Write-Host "SUMO_HOME:    $env:SUMO_HOME"
Write-Host "OMNETPP_ROOT: $env:OMNETPP_ROOT (cleared)"
Write-Host "VEINS_ROOT:   $env:VEINS_ROOT"
Write-Host "Python:       $(Get-Command python -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)"

