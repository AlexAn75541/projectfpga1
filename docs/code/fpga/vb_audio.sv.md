# `fpga/vb_audio.sv`

**Source:** [fpga/vb_audio.sv](../../../fpga/vb_audio.sv) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Fractional I²S master generating shared 16 kHz audio clocks (`bclk`, `ws`) for both the INMP441 microphone input and MAX98357A speaker output.

## Key Interfaces & Signals

| Signal | Direction | Description |
|---|---|---|
| `bclk`, `ws` | Output | Shared Philips I²S clocks (no fabric-derived clocks) |
| `mic_sd` | Input | 2-FF synchronized serial data from INMP441 |
| `mic_sample[15:0]`, `mic_valid` | Output | Captured 16-bit mono left-channel sample |
| `play_sample[15:0]`, `play_req` | In / Out | Mono sample fetched at start of each left slot, duplicated to right |

## How It Works

- Uses a fractional phase accumulator (`100 MHz × 64 / 3125 = 2.048 MHz` half-ticks, 64 bits/frame = **16 kHz**).
- Updates `ws` and `din` on `bclk` falling edges; samples `mic_sd` on `bclk` rising edges (slots `1..16`, 1-bit `WS` lead per Philips I²S).
- Matches the electrical timing of the hardware-verified lab demo (`reference/demo_vivado/rtl/i2s_master.v`).

## Related & Verification

- Verified via `tb_audio` in [testbenches.md](testbenches.md).
