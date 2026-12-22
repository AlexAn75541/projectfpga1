# `fpga/vb_fifo.sv`

**Source:** [fpga/vb_fifo.sv](../../../fpga/vb_fifo.sv) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Synchronous block-RAM FIFO buffering 16-bit PCM audio samples between UART packet bursts and steady 16 kHz I²S clocks.

## Key Interfaces & Parameters

| Item | Description |
|---|---|
| `ADDR_W` | Depth = `2^ADDR_W` samples (`9` → 512 samples capture; `10` → 1,024 samples playback) |
| `push`, `pop`, `data_in` | Standard write/read controls (simultaneous push when full allowed only if `pop` occurs) |
| `data_out`, `level[ADDR_W:0]` | Show-ahead head sample and live occupancy count |

## How It Works

- Annotated with `(* ram_style = "block" *)` so Vivado infers BRAM.
- Prefetches `mem[rd_next]` every cycle and forwards `bypass_data` on a same-address write/read collision — independent of BRAM collision mode.

## Related & Verification

- Instantiated twice in [vb_session.sv.md](vb_session.sv.md) (`rec_fifo` and `play_fifo`).
- Exercised by `tb_transport` and `tb_vad` in [testbenches.md](testbenches.md).
