# `fpga/vb_session.sv`

**Source:** [fpga/vb_session.sv](../../../fpga/vb_session.sv) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Core turn state machine managing PTT/Auto-VAD recording, capture drain, LCD text staging, stop-and-wait playback buffering, watchdogs, and `ERROR` reporting.

## Key Interfaces & States

| Item | Values / Notes |
|---|---|
| FSM states | `IDLE (0)`, `RECORD (1)`, `DRAIN (2)`, `REPLY (3)`, `CLEAN (4)` |
| Commit sub-FSM | `NONE`, `WAIT_ROOM`, `COPY_PCM`, `COPY_LCD`, `COMMIT_LCD` |
| Fault codes (`0x04`) | `0x01` capture overrun · `0x02` bad reply frame/CRC/seq · `0x03` reply/playback timeout |
| VAD thresholds | `voice_on >= 900`, `voice_hold >= 500`, onset 96 samples (~6 ms), hangover 3,200 samples (~200 ms) |

## How It Works

- Debounces `BTNC` (PTT) and 2-FF syncs `SW0` (`mode_auto`).
- Runs a 4-stage pipelined DC-rejection + smoothed envelope detector for Auto-VAD while keeping **raw unfiltered PCM** for STT.
- In `IDLE` with `SW0=1`, keeps a rolling **256-sample (16 ms) pre-roll** inside `rec_fifo` (`ADDR_W=9`).
- Buffers playback in `play_fifo` (`ADDR_W=10`, 1,024 samples). Starts I²S playback + sends `PLAY_STARTED` after **512 samples (32 ms)** prefill or on `PLAY_END`.
- Holds `rx_hold` during FIFO/LCD commits so `vb_frame_rx` still accepts empty `ABORT` frames.

## Related & Verification

- Protocol contract: [../../protocol.md](../../protocol.md)
- Verified via `tb_transport` and `tb_vad` in [testbenches.md](testbenches.md).
