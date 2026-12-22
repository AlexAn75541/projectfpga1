[CmdletBinding()]
param([string]$Bench)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'vivado-tools.ps1')
$root = Split-Path -Parent $PSScriptRoot
$rtl = Join-Path $root 'fpga'
$work = Join-Path $root 'build\xsim'
New-Item -ItemType Directory -Path $work -Force | Out-Null
$rtlFiles = @(Get-ChildItem -LiteralPath $rtl -File | Where-Object Extension -In '.v', '.sv' | Sort-Object Name)
$benches = @(Get-ChildItem -LiteralPath (Join-Path $rtl 'tb') -File -Filter 'tb_*.sv' | Sort-Object Name)
if ($Bench) { $benches = @($benches | Where-Object BaseName -EQ $Bench) }
if (-not $rtlFiles -or -not $benches) { throw 'No matching RTL or testbench sources found.' }
$xvlog = Get-VivadoTool xvlog
$xelab = Get-VivadoTool xelab
$xsim = Get-VivadoTool xsim

Push-Location -LiteralPath $work
try {
    $sources = @(($rtlFiles + $benches) | ForEach-Object FullName)
    & $xvlog --sv @sources
    if ($LASTEXITCODE -ne 0) { throw "xvlog failed ($LASTEXITCODE)." }
    foreach ($tb in $benches) {
        $top = $tb.BaseName
        & $xelab --timescale 1ns/1ps $top -s $top
        if ($LASTEXITCODE -ne 0) { throw "xelab failed for $top ($LASTEXITCODE)." }
        $output = @(& $xsim $top -runall -log "$top.log")
        $exitCode = $LASTEXITCODE
        $output | Write-Output
        $pass = '^\s*(?:' + [regex]::Escape($top) + '\s+)?PASS\b'
        if ($exitCode -ne 0 -or ($output -match '^\s*(Fatal:|ERROR:|FAIL\b)') -or -not ($output -match $pass)) {
            throw "Simulation did not pass: $top ($exitCode)."
        }
    }
} finally {
    Pop-Location
}
