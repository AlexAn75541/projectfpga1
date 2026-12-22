# Dot-source from a script; VIVADO_BIN may point to the Windows Vivado bin directory.
function Get-VivadoTool {
    param([Parameter(Mandatory)][string]$Name)
    if ($env:VIVADO_BIN) {
        $override = Join-Path $env:VIVADO_BIN "$Name.bat"
        if (-not (Test-Path -LiteralPath $override -PathType Leaf)) {
            throw "VIVADO_BIN does not contain $Name.bat: $override"
        }
        return (Resolve-Path -LiteralPath $override).Path
    }
    $launcher = Get-Command "$Name.bat" -CommandType Application -ErrorAction SilentlyContinue
    if ($launcher) { return $launcher.Source }
    $installed = 'C:\AMDDesignTools\2025.2\Vivado\bin'
    $candidate = Join-Path $installed "$Name.bat"
    if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    throw "Cannot find $Name.bat. Set VIVADO_BIN to your Vivado bin directory."
}
