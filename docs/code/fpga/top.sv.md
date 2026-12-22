# `fpga/top.sv`

**Source:** [fpga/top.sv](../../../fpga/top.sv) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Top-level Basys 3 wrapper wiring the INMP441 microphone, MAX98357A amplifier, USB-UART, open-drain PCF8574 LCD, buttons, switch, and status LEDs.

## Key Interfaces & Parameters

| Item | Default / Type | Description |
|---|---|---|
| `LCD_ENABLE` | `1` | Instantiates `i2c_lcd` when `1`; leaves `lcd_scl`/`lcd_sda` Hi-Z when `0` |
| `DEBOUNCE_CLKS` | `1000000` | 10 ms `BTNC` debounce @ 100 MHz |
| `RECORD_MAX_SAMPLES` | `240000` | 15 s hard capture cap @ 16 kHz |
| `REPLY_TIMEOUT_SAMPLES` | `960000` | 60 s initial reply watchdog @ 16 kHz |
| `PLAY_GAP_SAMPLES` | `8000` | 0.5 s mid-playback packet gap watchdog @ 16 kHz |
| `led[4:0]` | Output | `LD0` rec/drain, `LD1` processing, `LD2` playing, `LD3` fault/`lcd_error`, `LD4` idle |

## How It Works

- Synchronizes active-high reset `rst_btn` (`BTNU`) with a 2-FF `ASYNC_REG` chain.
- Shares `mic_sck`/`mic_ws` with `amp_bclk`/`amp_lrc`; ties `mic_lr = 1'b0` (left slot) and `amp_sd = !rst`.
- Connects `vb_audio` ↔ `vb_session` ↔ `vb_frame_rx`/`vb_frame_tx` ↔ `vb_uart_rx`/`vb_uart_tx`.
- ORs `lcd_error` into `led[3]` (`LD3`) so a missing/NACKed LCD signals a fault without blocking audio or UART.

## Related & Verification

- Pinouts: [constraints.md](constraints.md)
- Verified via `tb_transport` in [testbenches.md](testbenches.md) (`LCD_ENABLE=0`).
