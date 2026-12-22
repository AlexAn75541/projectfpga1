# `fpga/i2c_lcd.v`

**Source:** [fpga/i2c_lcd.v](../../../fpga/i2c_lcd.v) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Open-drain I²C master driving an HD44780 16×2 character LCD through a PCF8574 backpack (default address `7'h27`, 4-bit write mode) with bus-stall recovery and automatic paging.

## Key Parameters & Ports

| Item | Default | Description |
|---|---|---|
| `CLK_HZ` | `100000000` | System clock frequency (quarter-bit tick ≈ 400 kHz → ~100 kHz I²C) |
| `I2C_ADDR` | `7'h27` | PCF8574 7-bit I²C address |
| `PAGE_MS` | `2000` | Auto-paging dwell time when text > 32 characters |
| `scl`, `sda` | `inout` | Open-drain (`0` or `z` — **never** driven high; needs external **3.3 V** pull-ups) |
| `error` | Output | High after NACK or ~2 ms stall timeout; clears automatically after successful re-init |

## How It Works

- Uses PCF8574 mapping `P0=RS`, `P1=RW`, `P2=E`, `P3=Backlight`, `P4–P7=D4–D7`.
- Double-buffers up to 192 bytes in `text_mem` (atomic bank swap on `text_commit`).
- Pads short lines with spaces and pages every `PAGE_MS` across 2×16 cells for text > 32 bytes.
- Releases both lines on NACK/stall, waits 100 ms, and retries full HD44780 startup without affecting audio or UART.

## Related & Verification

- Verified via `tb_i2c_lcd` in [testbenches.md](testbenches.md).
