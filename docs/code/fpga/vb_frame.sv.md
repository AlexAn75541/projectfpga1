# `fpga/vb_frame.sv`

**Source:** [fpga/vb_frame.sv](../../../fpga/vb_frame.sv) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Implements the projectfpga1 framed transport layer on the FPGA: sync detection (`A5 5A`), payload buffering, length/ASCII validation, byte-gap timeout, and CRC-16/CCITT-FALSE.

## Key Modules

| Module | Role |
|---|---|
| `vb_crc16_byte` | Combinational 1-byte CRC-16/CCITT-FALSE step (init `FFFF`, poly `1021`) |
| `vb_frame_rx` | Parses incoming frames, stores up to 512 B in distributed RAM, reports `frame_valid` / `bad_frame` / `ascii_only` |
| `vb_frame_tx` | Serializes outbound header, payload (pulled on demand via `payload_index`/`payload_take`), and little-endian CRC |

## How It Works

- Resyncs cleanly on `A5 5A`, rejects lengths `> 512` or bad CRCs immediately, and resets after `BYTE_TIMEOUT_CLKS` (`500000` clocks = 5 ms) of silence mid-frame.
- Tracks `ascii_only` (`0x20..0x7E`) for `LCD_TEXT` validation.
- When `hold_payload` is asserted during FIFO/LCD commits, the payload RAM stays locked while empty `ABORT` frames can still be decoded.

## Related & Verification

- Python mirror: [../server/protocol.py.md](../server/protocol.py.md) · Wire spec: [../../protocol.md](../../protocol.md)
- Verified via `tb_transport` in [testbenches.md](testbenches.md).
