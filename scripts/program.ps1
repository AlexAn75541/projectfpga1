[CmdletBinding()]
param(
    [ValidateSet('jc', 'legacy-ja')][string]$Wiring,
    [switch]$ListOnly
)

$ErrorActionPreference = 'Stop'
if (-not $ListOnly -and -not $Wiring) {
    throw "Refusing to program without explicit -Wiring jc or -Wiring legacy-ja. Physically confirm the MAX98357 Pmod header, 3.3 V LCD pull-ups, and external 5 V amp power first, or pass -ListOnly for read-only JTAG detection."
}

. (Join-Path $PSScriptRoot 'vivado-tools.ps1')
$vivado = Get-VivadoTool vivado
$root = Split-Path -Parent $PSScriptRoot
$tmpTcl = [System.IO.Path]::Combine([System.IO.Path]::GetTempPath(), "projectfpga1-jtag-$([System.Guid]::NewGuid().ToString('N')).tcl")

try {
    if ($ListOnly) {
        $tcl = @'
open_hw_manager
connect_hw_server -allow_non_jtag
open_hw_target
set devices [get_hw_devices]
puts "PROJECTFPGA1_JTAG_DEVICES: $devices"
close_hw_target
disconnect_hw_server
close_hw_manager
'@
    } else {
        $bitPath = Join-Path $root "build\vivado-$Wiring\projectfpga1-$Wiring.bit"
        if (-not (Test-Path -LiteralPath $bitPath -PathType Leaf)) {
            throw "Bitstream not found: $bitPath. Run .\scripts\build.ps1 -Stage bitstream -Wiring $Wiring first."
        }
        $bitTcl = (Resolve-Path -LiteralPath $bitPath).Path -replace '\\', '/'
        $tcl = @"
open_hw_manager
connect_hw_server -allow_non_jtag
open_hw_target
set target_dev [get_hw_devices xc7a35t*]
if {![llength `$target_dev]} {
    error "No xc7a35t JTAG device found."
}
set dev [lindex `$target_dev 0]
current_hw_device `$dev
refresh_hw_device -update_hw_probes false `$dev
set_property PROGRAM.FILE {$bitTcl} `$dev
set_property PROBES.FILE {} `$dev
set_property FULL_PROBES.FILE {} `$dev
program_hw_devices `$dev
puts "PROJECTFPGA1_PROGRAMMED: `$dev ($Wiring)"
close_hw_target
disconnect_hw_server
close_hw_manager
"@
    }

    Set-Content -LiteralPath $tmpTcl -Value $tcl -Encoding ASCII
    Push-Location -LiteralPath ([System.IO.Path]::GetTempPath())
    try {
        & $vivado -mode batch -nojournal -nolog -source $tmpTcl
        if ($LASTEXITCODE -ne 0) {
            throw "Vivado hardware manager command failed ($LASTEXITCODE)."
        }
    } finally {
        Pop-Location
    }
} finally {
    if (Test-Path -LiteralPath $tmpTcl -PathType Leaf) {
        Remove-Item -LiteralPath $tmpTcl -Force -ErrorAction SilentlyContinue
    }
}
