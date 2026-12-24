# projectfpga1 serial protocol

Both peers use Windows FTDI serial at **921600 baud, 8N1, no RTS/CTS**. Audio is mono,
16,000 samples/s, signed 16-bit PCM little-endian, with no WAV header on the wire.
Capture consumes 320,000 UART bits/s with 8N1 before framing; 115200 cannot stream
the requested PCM. A 512-byte payload is 256 samples (16 ms); a full packet takes
about 5.7 ms over UART in one direction.

## Frame

| Field | Bytes | Encoding |
|---|---:|---|
| Sync | 2 | `A5 5A` |
| Type | 1 | See commands below |
| Turn | 1 | FPGA-issued identifier (wraps modulo 256) |
| Sequence | 2 | Unsigned, little-endian |
| Payload length | 2 | Unsigned, little-endian; 0–512 |
| Payload | 0–512 | Type-specific |
| CRC | 2 | Little-endian CRC-16/CCITT-FALSE (init `FFFF`, polynomial `1021`, no reflection, xorout zero) |

CRC covers the type, turn, sequence, length and payload, but not sync. It is an
error detector for serial corruption, not authentication. Do not act on a
payload before validating its full frame, expected direction, length, turn and
sequence. Discard corrupt/invalid data, bound waits for partial frames and
return to looking for sync. A payload may itself contain sync bytes.

## Commands

| Type | Direction | Meaning | Sequence / payload |
|---|---|---|---|
| `01` | FPGA → host | REC_START | 0 / empty |
| `02` | FPGA → host | REC_PCM | 1 onward / even 2–512 bytes |
| `03` | FPGA → host | REC_END | Next capture sequence / empty |
| `04` | FPGA → host | ERROR | 0 / one status byte |
| `05` | FPGA → host | ACK | Echoes PLAY_START (0), PLAY_PCM (1+), or PLAY_END sequence / empty |
| `06` | FPGA → host | PLAY_STARTED | 0 / empty |
| `07` | FPGA → host | WARMUP_START | 0 / empty (PTT pressed; 1.0 s warmup before recording) |
| `08` | FPGA → host | REPLAY_REQ | 0 / empty (`BTNR` pressed while idle to replay last translation) |
| `11` | Host → FPGA | LCD_TEXT | 0 / 1–192 printable ASCII bytes |
| `12` | Host → FPGA | PLAY_PCM | 1 onward / even 2–512 bytes |
| `13` | Host → FPGA | PLAY_END | Next playback sequence / empty |
| `14` | Host → FPGA | ABORT | 0 / empty |
| `15` | Host → FPGA | SET_MODE | 0 / 1 byte (`bit 0`: `0`=PTT, `1`=Auto-VAD; `bit 1`: `1`=host override) |
| `16` | Host → FPGA | PLAY_START | 0 / empty (host-initiated replay from idle; FPGA replies with `ACK` seq 0) |

All frames of one turn use its FPGA-issued identifier. A valid REC_START
begins a new capture. A gap, invalid size, or disconnect invalidates the turn:
do not send partial speech for inference. The FPGA uploads chunks during
recording and sends a final (possibly short) chunk before REC_END. The host
then calls STT, translation and TTS, sends text, and writes PCM. It waits for
each matching ACK before sending the next PCM frame or completing the end
marker. A timeout aborts instead of blindly retrying non-idempotent frames.
The FPGA acknowledges audio only after the validated bytes have been committed
to the playback buffer. Small prefill amortizes host scheduling jitter; short
replies start after PLAY_END. A disconnect or inference failure must not keep
the FPGA in WAIT or PLAY indefinitely.

PLAY_STARTED is a digital measurement marker, not an acoustic measurement.
Use it to estimate serial/inference/FPGA timing. For scoring, measure actual
last speech to speaker onset, including PTT release or VAD hangover, over five
sentences. Do not count REC_END arrival as physical end of speech.

## Golden frames

Spaces delimit bytes. All examples use turn `2A`:

```text
REC_START : A5 5A 01 2A 00 00 00 00 AA 05
REC_PCM   : A5 5A 02 2A 01 00 04 00 34 12 00 80 36 6C
ACK seq 1 : A5 5A 05 2A 01 00 00 00 BF 75
LCD Hello : A5 5A 11 2A 00 00 05 00 48 65 6C 6C 6F C6 46
```
