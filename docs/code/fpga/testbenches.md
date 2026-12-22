# `fpga/tb/` — RTL Testbenches

**Sources:** [tb_audio.sv](../../../fpga/tb/tb_audio.sv) · [tb_i2c_lcd.sv](../../../fpga/tb/tb_i2c_lcd.sv) · [tb_transport.sv](../../../fpga/tb/tb_transport.sv) · [tb_vad.sv](../../../fpga/tb/tb_vad.sv) · **Index:** [docs/code/README.md](../README.md)

## Overview

| Testbench | Module Under Test | What It Verifies |
|---|---|---|
| `tb_audio.sv` | `vb_audio` | 16 kHz I²S clocking, 1-bit WS lead, left-slot mic capture, mono L+R playback |
| `tb_i2c_lcd.sv` | `i2c_lcd` | PCF8574 ACK/NACK, HD44780 init, 192 B double-buffered paging, space padding, bus-stall recovery |
| `tb_transport.sv` | `top` (`LCD_ENABLE=0`) | Full UART turn lifecycle, CRC errors, `LCD_TEXT`, `PLAY_PCM` backpressure, `ABORT`, timeouts |
| `tb_vad.sv` | `vb_session` | DC rejection, Auto-VAD onset, 256-sample pre-roll, 200 ms silence hangover, raw PCM preservation |

## How to Run

- **CLI (Vivado XSim):** `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\sim.ps1`
- **CLI (Linux Icarus):** `bash scripts/sim.sh`
- **Vivado GUI:** In `sim_1`, right-click a `tb_*` module → *Set as Top* → *Run Behavioral Simulation* → *Run All*.
