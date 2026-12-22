# `fpga/vb_uart.sv`

**Source:** [fpga/vb_uart.sv](../../../fpga/vb_uart.sv) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Byte-level 8N1 UART transmitter (`vb_uart_tx`) and receiver (`vb_uart_rx`) running at **921600 baud** from the 100 MHz system clock.

## Key Modules

| Module | Ports | Notes |
|---|---|---|
| `vb_uart_tx` | `data`, `valid`, `ready`, `txd` | Shifts start bit (`0`), 8 LSB-first data bits, stop bit (`1`) |
| `vb_uart_rx` | `rxd`, `data`, `valid`, `framing_error` | 2-FF `ASYNC_REG` RX sync, midpoint start-bit check, stop-bit validation |

## How It Works

- Uses fractional accumulator `100 MHz × 144 / 15625 = 921600 baud` with zero fabric-derived clocks.
- `vb_uart_rx` detects falling start edges, waits half a bit (`phase <= 7812`) to confirm the start bit is still low, samples 8 data bits, and pulses `valid` or `framing_error` on the stop bit.

## Related & Verification

- Used by [top.sv.md](top.sv.md) with [vb_frame.sv.md](vb_frame.sv.md).
- Verified end-to-end via `tb_transport` in [testbenches.md](testbenches.md).
