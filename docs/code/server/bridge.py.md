# `server/bridge.py`

**Source:** [server/bridge.py](../../../server/bridge.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Owns the single serial port connection, tracks turn state across recording → inference → stop-and-wait playback → draining, and publishes thread-safe snapshots.

## Key Symbols

| Symbol | Role |
|---|---|
| `lcd_bytes(text)` | Transliterates `đ/Đ → d/D`, strips combining diacritics, limits to 192 printable ASCII bytes |
| `State` | Thread-safe snapshot store (`phase`, `turn`, `transcript`, `output`, `timings_ms`, `error`, `frames_discarded`) |
| `Bridge` | Pure turn state machine (testable with fake clock & launcher) |
| `SerialWorker` | Background daemon thread resolving `auto`/fallback or manual `COM` (`921600 8N1`, no flow control) with 1 s reconnect loop |

## How It Works

- Runs speech inference on a worker thread so serial reads never block during STT/translation/TTS.
- Sends `LCD_TEXT` once inference finishes, then sends `PLAY_PCM` packets (≤ 512 B) **strictly stop-and-wait** for matching `ACK`s before advancing to `PLAY_END`.
- Never blindly retries `PLAY_PCM`; sends `ABORT` on capture gaps, inference timeout, speech error, or ACK timeout.
- Resets input buffer and framing parser on every reconnect.

## Related & Verification

- Verified by `test_bridge.py` in [tests.md](tests.md).
