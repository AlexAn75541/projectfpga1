# `scripts/` & Root Launchers

**Sources:** [build.ps1](../../../scripts/build.ps1) · [build.tcl](../../../scripts/build.tcl) · [sim.ps1](../../../scripts/sim.ps1) · [sim.sh](../../../scripts/sim.sh) · [program.ps1](../../../scripts/program.ps1) · [vivado-tools.ps1](../../../scripts/vivado-tools.ps1) · [program.cmd](../../../program.cmd) · [gui.cmd](../../../gui.cmd) · **Index:** [docs/code/README.md](../README.md)

## File Summary

| File | Platform | Purpose |
|---|---|---|
| `program.cmd` | Windows | Launches `server\.venv\Scripts\python.exe -X utf8 -B -m server` (fallback `py -3.14`) |
| `gui.cmd` | Windows | Starts `gui\target\release\voicebridge-gui.exe` (or `cargo run --release` if not built) |
| `scripts/vivado-tools.ps1` | Windows | Locates Vivado 2025.2 tools via `$env:VIVADO_BIN`, `PATH`, or `C:\AMDDesignTools\2025.2\Vivado\bin` |
| `scripts/sim.ps1` | Windows | Compiles and runs all 4 `fpga/tb/tb_*.sv` benches in Vivado XSim (`build\xsim\`) |
| `scripts/sim.sh` | Linux / CI | Same 4 benches under Icarus Verilog (`iverilog -g2012 -Wall`) |
| `scripts/build.ps1` | Windows | Runs `build.tcl` in `build\vivado-<jc\|legacy-ja>\`, clearing stale `.bit` first |
| `scripts/build.tcl` | Vivado Tcl | Recreates `project_voicebridge_1.xpr` from `fpga/`, synthesizes, routes, checks slack ≥ 0, writes `.bit` + reports |
| `scripts/program.ps1` | Windows | Read-only JTAG check (`-ListOnly`) or explicit `-Wiring jc\|legacy-ja` programming (runs Vivado from `%TEMP%`) |

> Note: Vivado interactive tasks (simulation, implementation, bitstream, Hardware Manager) can also be run directly in **Vivado GUI** — see [Vivado GUI Guide](../../../README.md#vivado-gui-guide).
