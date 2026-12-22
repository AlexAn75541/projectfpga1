[CmdletBinding()]
param(
    [ValidateSet('synth','bitstream')][string]$Stage = 'bitstream',
    [ValidateSet('jc','legacy-ja')][string]$Wiring = 'jc',
    [ValidateRange(1,32)][int]$Jobs = 4
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'vivado-tools.ps1')
$root = Split-Path -Parent $PSScriptRoot
$out = Join-Path $root "build\vivado-$Wiring"
New-Item -ItemType Directory -Path $out -Force | Out-Null
$vivado = Get-VivadoTool vivado
$script = Join-Path $PSScriptRoot 'build.tcl'
$artifact = if ($Stage -eq 'bitstream') { "projectfpga1-$Wiring.bit" } else { 'synth.dcp' }
Push-Location -LiteralPath $out
try {
    # Never leave a previous image looking like the result of a failed rebuild.
    if (Test-Path -LiteralPath $artifact -PathType Leaf) { Remove-Item -LiteralPath $artifact }
    & $vivado -mode batch -nojournal -log build.log -source $script -tclargs $Wiring $Stage $Jobs
    if ($LASTEXITCODE -ne 0) { throw "Vivado failed ($LASTEXITCODE); see $out\build.log." }
    if (-not (Test-Path -LiteralPath $artifact -PathType Leaf)) { throw "Vivado did not emit $artifact." }
    Write-Output "Output: $(Join-Path $out $artifact)"
} finally {
    Pop-Location
}
