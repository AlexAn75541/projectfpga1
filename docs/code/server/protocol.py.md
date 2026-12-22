# `server/protocol.py`

**Source:** [server/protocol.py](../../../server/protocol.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Python implementation of the locked projectfpga1 serial framing protocol: sync `A5 5A`, header struct, CRC-16/CCITT-FALSE, and streaming resync parser.

## Key Symbols

| Symbol | Role |
|---|---|
| `Kind` | `IntEnum` of commands (`REC_START=0x01` .. `PLAY_STARTED=0x06`, `LCD_TEXT=0x11` .. `ABORT=0x14`) |
| `Frame` | Frozen dataclass `(kind, turn, seq, payload)` |
| `crc16(data)` | `binascii.crc_hqx(data, 0xFFFF)` (matches `vb_crc16_byte`) |
| `encode(frame)` | Validates `len(payload) <= 512` and packs `SYNC + header + payload + CRC` |
| `Parser(timeout)` | Incremental byte-stream decoder with partial-frame expiry and `discarded` counter |

## How It Works

- Discards leading noise, bad CRCs, and oversize headers (`> 512`) while preserving valid `A5 5A` sequences embedded inside payloads.
- Expires stalled partial candidates after `timeout` (`0.25 s`) so noise never locks the decoder.

## Related & Verification

- FPGA mirror: [../fpga/vb_frame.sv.md](../fpga/vb_frame.sv.md) · Wire spec: [../../protocol.md](../../protocol.md)
- Verified by `test_protocol.py` in [tests.md](tests.md).
