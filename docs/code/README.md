# Code Reference

Simple, one-file-per-module documentation for the entire **VoiceBridge Round 1** codebase.
← Back to [docs/README.md](../README.md) · [Project README](../../README.md)

## FPGA (`fpga/`)

| Doc | Source File | Summary |
|---|---|---|
| [fpga/top.sv.md](fpga/top.sv.md) | `fpga/top.sv` | Top-level integration, reset sync, LEDs, LCD generate |
| [fpga/vb_session.sv.md](fpga/vb_session.sv.md) | `fpga/vb_session.sv` | PTT/Auto-VAD, session FSM, watchdogs, fault codes |
| [fpga/vb_audio.sv.md](fpga/vb_audio.sv.md) | `fpga/vb_audio.sv` | Shared 16 kHz I²S clock generator & shifting |
| [fpga/vb_uart.sv.md](fpga/vb_uart.sv.md) | `fpga/vb_uart.sv` | Fractional 921600 8N1 UART TX/RX |
| [fpga/vb_frame.sv.md](fpga/vb_frame.sv.md) | `fpga/vb_frame.sv` | `A5 5A` CRC-16/CCITT-FALSE frame TX/RX |
| [fpga/vb_fifo.sv.md](fpga/vb_fifo.sv.md) | `fpga/vb_fifo.sv` | BRAM FIFO with 1-cycle prefetch bypass |
| [fpga/i2c_lcd.v.md](fpga/i2c_lcd.v.md) | `fpga/i2c_lcd.v` | Open-drain PCF8574 (`0x27`) HD44780 LCD driver |
| [fpga/constraints.md](fpga/constraints.md) | `fpga/basys3*.xdc` | Default `jc` vs alternate `legacy-ja` XDC pinouts |
| [fpga/testbenches.md](fpga/testbenches.md) | `fpga/tb/*.sv` | 4 standalone RTL simulation testbenches |

## Windows Host (`server/`)

| Doc | Source File | Summary |
|---|---|---|
| [server/\_\_main\_\_.py.md](server/__main__.py.md) | `server/__main__.py` | CLI flags (`--ports`, `--doctor`, `--warmup`, `--cli`, `--start`) |
| [server/config.py.md](server/config.py.md) | `server/config.py` | Frozen `Config`, `.env` + env precedence, validation |
| [server/ports.py.md](server/ports.py.md) | `server/ports.py` | Vivado-style Basys 3 auto-connect scoring & fallback resolution |
| [server/debug_log.py.md](server/debug_log.py.md) | `server/debug_log.py` | Verbose debug logging to `logs/` with secret redaction |
| [server/protocol.py.md](server/protocol.py.md) | `server/protocol.py` | Wire enums, CRC-16 codec, streaming resync `Parser` |
| [server/bridge.py.md](server/bridge.py.md) | `server/bridge.py` | Turn machine, `lcd_bytes`, `State`, `SerialWorker` |
| [server/speech.py.md](server/speech.py.md) | `server/speech.py` | Lemonade FLM, persistent 16 kHz SAPI, opt-in Google |
| [server/dashboard.py.md](server/dashboard.py.md) | `server/dashboard.py` | Optional loopback-only FastAPI status page |
| [server/tests.md](server/tests.md) | `server/tests/*.py` | 23 Python unit tests overview |

## Native Rust GUI (`gui/`)

| Doc | Source File | Summary |
|---|---|---|
| [gui/main.slint.md](gui/main.slint.md) | `gui/ui/main.slint` | Material Design 3 declarative UI layout (`material-1.1.0/`) |
| [gui/main.rs.md](gui/main.rs.md) | `gui/src/main.rs` | Rust 2024 Slint controller, event-driven updates (0% idle CPU) |
| [gui/cli.rs.md](gui/cli.rs.md) | `gui/src/cli.rs` | Typed enums, error handling & `--cli --watch-stdin` process bridge |

## Build & Tooling (`scripts/` + launchers)

| Doc | Source Files | Summary |
|---|---|---|
| [scripts/README.md](scripts/README.md) | `scripts/*`, `program.cmd`, `gui.cmd` | Vivado build/sim/JTAG scripts & Windows launchers |
