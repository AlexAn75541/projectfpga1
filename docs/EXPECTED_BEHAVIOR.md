# projectfpga1 — Expected Behavior & Verification Guide

This document defines the exact expected behavior of the **Basys 3 FPGA** (`xc7a35tcpg236-1`, 100 MHz), the **USB-UART protocol**, and the **Windows 11 host** — grounded directly in `fpga/`, `docs/protocol.md`, and `server/` — followed by an ordered checklist to verify everything from simulation through live hardware.

> For visual pin-by-pin wiring diagrams and Pmod header maps see [WIRING_GUIDE.md](WIRING_GUIDE.md). For project structure and Vivado GUI steps see [../README.md](../README.md). For the wire format and golden frames see [protocol.md](protocol.md). For current verified status see [../AGENTS.md](../AGENTS.md).

---

## 1. System invariants & electrical rules

| Invariant | Expected contract |
|---|---|
| Audio I/O ownership | All live audio **enters via INMP441** (I²S left slot, 16 kHz mono signed PCM16 LE) and **exits via MAX98357** (I²S mono duplicated to both left and right slots). The Windows host never opens a PC microphone or speaker. |
| Serial link | USB-UART (`A18` TX / `B18` RX) at **921600 baud, 8N1, no flow control**. Frames start with sync `A5 5A`, carry `type`, `turn` (mod 256), `seq` (LE u16), `len` (0–512 B), payload, and **CRC-16/CCITT-FALSE** (LE). FTDI VCP **Latency Timer** should be set to **2 ms** (default 16 ms delays stop-and-wait ACKs on long replies). |
| Default `jc` pinout | INMP441 on **JA1–JA4** (3.3 V, `L/R` driven low = left channel, `SD` has FPGA pulldown). LCD1602 I²C on **JB1 (SCL) / JB2 (SDA)** (open-drain, external **3.3 V pull-ups only**, PCF8574 default addr `0x27`). MAX98357 on **JC1–JC4** (external **5 V** power, common GND, speaker across the two amp outputs; do **not** feed 5 V into `SD/EN` or any Pmod pin). |
| Alternate `legacy-ja` pinout | Same as `jc`, except MAX98357 is on **JA7–JA10** (`H1`, `K2`, `H2`, `G3`). Program `build\vivado-legacy-ja\projectfpga1-legacy-ja.bit` **only** if physically wired to lower JA. |
| Privacy & backends | Default local inference never leaves `127.0.0.1:13305` (Lemonade) and never auto-downloads models. Google Cloud (`--backend google`) is explicit opt-in only via process environment token. `--backend mock` is synthetic silence for link testing only. |
| Latency metric | Competition target is **≤ 3.0 s average** from **physical end-of-speech to audible speaker onset** across 5 fresh Vietnamese sentences. Dashboard `REC_END → PLAY_STARTED` is a digital diagnostic only (excludes PTT release / VAD hangover and speaker onset). |

---

## 2. FPGA controls, reset state & status LEDs

### Controls

| Control | Pin | Behavior |
|---|---|---|
| `BTNU` (`rst_btn`) | `T18` | Active-high synchronous reset (2-FF synchronized). Resets FSM to `IDLE`, `turn` to `0`, clears FIFOs, pulls `amp_sd` low while held, restarts LCD initialization (~50 ms power-up wait). |
| `BTNC` (`ptt_btn`) | `U18` | Active-high push-to-talk (2-FF synchronized, **10 ms** debounce = `1,000,000` clocks @ 100 MHz). Active when `SW0 = 0`. |
| `SW0` (`mode_auto`) | `V17` | Talk mode select (2-FF synchronized): **`0` = PTT**, **`1` = Auto-VAD**. Switching `SW0` back to `0` during an Auto-VAD recording cleanly drains and ends that capture. |

### Status LEDs (`LD0`–`LD4`)

| LED | Pin | Signal condition (`fpga/top.sv`, `fpga/vb_session.sv`) | Meaning |
|---|---|---|---|
| `LD0` | `U16` | `state == RECORD \|\| state == DRAIN` | **Recording / draining** mic PCM to UART (`REC_PCM` / `REC_END`). |
| `LD1` | `E19` | `state == REPLY && !playing` | **Processing / waiting** for host STT → translation → TTS → audio prefill. |
| `LD2` | `U19` | `playing == 1` | **Playing** audio from `play_fifo` to MAX98357 until buffer drains. |
| `LD3` | `V19` | `fault_latched \|\| lcd_error` | **Fault indicator**. Latches on FPGA turn fault (`ERROR` codes `0x01`–`0x03`) until the next turn starts (or reset). Also lights continuously while the LCD I²C driver sees NACK/stall — **expected if no LCD is connected at `0x27`** and does **not** block audio or UART! |
| `LD4` | `W18` | `state == IDLE` | **Idle / ready** for the next turn. |

### FPGA `ERROR` status payload codes (`type = 0x04`)

| Byte | Cause |
|---|---|
| `0x01` | Capture FIFO overrun (`rec_fifo` full while recording). |
| `0x02` | Unexpected/malformed reply frame from host (bad CRC, wrong sequence, unexpected type/length). |
| `0x03` | Reply or playback timeout: no reply within **60 s** (`960,000` samples) of `REC_END`, or **0.5 s** (`8,000` samples) gap between `PLAY_PCM` packets during playback. |

### Expected power-on / post-reset state

- **LEDs:** `LD4` **ON**, `LD0`–`LD2` **OFF**. `LD3` **OFF** if a 3.3 V PCF8574 LCD1602 at `0x27` responds; `LD3` **ON** if LCD is absent, mis-addressed, or missing 3.3 V pull-ups.
- **Amp enable:** `amp_sd` driven **HIGH** (`!rst`).
- **LCD:** waits ~50 ms, runs HD44780 4-bit initialization (`0x30×3 → 0x20 → 0x28 → 0x08 → 0x01 → 0x06 → 0x0C`), backlight **ON**, blank display (no cursor/blink).

---

## 3. End-to-end turn lifecycle

### Mode A — Push-to-Talk (`SW0 = 0`)

1. **Press & hold `BTNC` (> 10 ms):**
   - FPGA increments `turn` (1, 2, … wrapping mod 256), clears `fault_latched` (`LD3` OFF unless `lcd_error`), turns `LD4` **OFF** and `LD0` **ON**.
   - Sends `REC_START` (`0x01`, `seq = 0`, empty).
   - Streams `REC_PCM` (`0x02`, `seq = 1, 2, …`, **512 B** = 256 samples = 16 ms each).
   - Host dashboard phase switches `idle → recording`.
2. **Release `BTNC`** (or automatic **15 s** FPGA cap = `240,000` samples):
   - FPGA enters `DRAIN`, flushes remaining samples in `rec_fifo` (last frame may be short, even 2–512 B), and sends `REC_END` (`0x03`, next `seq`, empty).
   - FPGA enters `REPLY`: `LD0` **OFF**, `LD1` **ON**.
   - Host records `capture_ms` and switches phase `recording → inference` (`queued → stt → translation → tts`).
3. **Host inference pipeline:**
   - **Default (`PROJECTFPGA1_TRANSLATION=placeholder`):** Runs FLM Whisper STT (`whisper-v3-turbo-FLM`), skips translation, prefixes LCD text with `UNTRANSLATED: `, shows `Local · no translation`.
   - **Local translation (`PROJECTFPGA1_TRANSLATION=lemonade`):** Runs FLM Whisper STT → FLM chat translation (`hy-mt3-flash-1.8b-FLM`, prompt-injection guarded, `max_tokens: 160`, rejects non-`stop` finish reasons; `nemotron3.5-bolt-e4b-FLM` optional fallback) → persistent Windows SAPI worker outputting **16 kHz mono PCM16 directly** to memory.
   - **`--backend mock`:** Skips all inference and returns `MOCK - NO TRANSLATION` with 50 ms of silence.
   - **`--backend google`:** Opt-in REST STT → Translate v2 → TTS (LINEAR16 16 kHz) using `GOOGLE_CLOUD_ACCESS_TOKEN`.
4. **Text & audio playback:**
   - Host sends `LCD_TEXT` (`0x11`, `seq = 0`, **1–192 printable ASCII bytes**). When translating, `PROJECTFPGA1_SCREEN_FORMAT=both` (default) sends ordered **`IN: <input> | OUT: <output>`** (fairly truncated with `...` only on overflowing sides so both stay visible in order; set `output` for translation only), while TTS speaks **only** the clean English `output`. Vietnamese diacritics are transliterated (`đ/Đ → d/D`, combining marks stripped); dashboard/GUI state preserves full Unicode.
   - **LCD paging:** text ≤ 32 chars shows statically across 2 rows (16 chars each, space-padded). Text > 32 chars auto-pages every **2 s** (`PAGE_MS = 2000`) and wraps back to page 0.
   - Host sends `PLAY_PCM` (`0x12`, `seq = 1, 2, …`, up to 512 B) **stop-and-wait**, waiting for matching `ACK` (`0x05`) before sending the next frame. FPGA ACKs only after committing bytes into `play_fifo` (1,024 samples deep = 64 ms).
   - Once **512 samples (32 ms)** are buffered — or immediately when `PLAY_END` arrives for shorter replies — FPGA begins I²S playback, emits `PLAY_STARTED` (`0x06`), turns `LD1` **OFF**, and `LD2` **ON**.
   - Host records `rec_end_to_play_started_ms` on `PLAY_STARTED`.
   - Host sends `PLAY_END` (`0x13`, next `seq`, empty). Upon `PLAY_END` ACK, host records `rec_end_to_play_end_ack_ms`, enters `draining`, then returns to `idle`.
   - FPGA stays in `REPLY` until `play_fifo` empties, then clears `playing` (`LD2` **OFF**) and returns to `IDLE` (`LD4` **ON**).

### Mode B — Auto-VAD (`SW0 = 1`)

- While `IDLE` with `SW0 = 1`, FPGA continuously keeps the latest **256 samples (16 ms)** in `rec_fifo` as pre-roll so the start of a word isn't clipped.
- VAD uses a pipelined DC-rejection filter and smoothed envelope (`voice_on ≥ 900`, `voice_hold ≥ 500`). After arming on quiet audio, **~96 samples (~6 ms)** above `voice_on` triggers `RECORD` (`LD4` OFF, `LD0` ON, `REC_START`).
- Recording stops automatically after **3,200 samples (~200 ms)** of silence below `voice_hold`, at the **15 s** max cap, or if `SW0` is flipped to `0`.
- Raw unfiltered PCM (never the DC-filtered VAD signal) is sent to STT.

### Dashboard (`http://127.0.0.1:8765/`)

- Loopback-only, read-only (`POST` returns 405, non-loopback `Host` returns 400, no disk logging of transcripts or audio).
- Polls `/api/state` every 500 ms and displays: backend label, port/baud/connection state, `phase / stage`, `turn`, `frames_discarded`, error text, `updated_at`, full Unicode **Transcript**, **Speech output**, and `timings_ms` (`capture_ms`, `stt_ms`, `translation_ms`, `tts_ms`, `rec_end_to_play_started_ms`, `rec_end_to_play_end_ack_ms`).

---

## 4. Fault & recovery behavior

| Scenario | Expected FPGA & host behavior |
|---|---|
| Host stopped or killed during `REPLY` | FPGA waits up to **60 s** (before audio) or **0.5 s** (mid-playback gap), sends `ERROR 0x03`, latches `LD3` **ON**, returns to `IDLE` (`LD4` **ON**). |
| Host inference timeout (> 50 s) or speech error | Host cancels in-flight HTTP/SAPI, sends `ABORT` (`0x14`), returns to `idle`, displays error on dashboard. FPGA immediately aborts reply, returns to `IDLE` (`LD4` **ON**). |
| Missing/delayed playback `ACK` (> 1 s) | Host never blindly retries `PLAY_PCM`; it sends `ABORT` (`0x14`), logs timeout, and returns to `idle`. |
| Bad/empty capture, gap in `REC_PCM`, or > 25 s capture | Host sends `ABORT` (`0x14`), discards partial turn without calling STT, returns to `idle`. |
| USB cable unplugged / reconnected | Host `SerialWorker` drops the active turn, switches dashboard to `disconnected`, retries opening `COM5` every 1 s, flushes RX buffer, resets frame parser, and resumes on the next `REC_START`. |
| In-place `BTNU` reset while host stays running | FPGA resets `turn` to `0` (next turn `1`). If the host was idle/recording and deduplicates turn ID `1`, press `BTNC` once more or restart the host. |
| LCD unplugged, wrong I²C address, or bus stall | `i2c_lcd` times out stuck lines in ~2 ms, releases open-drain `SCL`/`SDA` (`z`), sets `lcd_error` (`LD3` **ON**), and retries init every **100 ms**. Once the LCD responds, `LD3` clears automatically. Audio & UART continue unaffected. |

---

## 5. Step-by-step verification checklist

Run stages **A → F** in order. Do not skip Stage B before powering/programming the board.

### Stage A — Offline software & RTL checks

```powershell
# 1. RTL simulation (4 benches: tb_audio, tb_i2c_lcd, tb_transport, tb_vad)
.\scripts\sim.ps1

# 2. Windows host tests (expected: 23/23 OK), bytecode check, dependency check
.\server\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s server/tests -v
.\server\.venv\Scripts\python.exe -X utf8 -B -m compileall -q server
.\server\.venv\Scripts\python.exe -m pip check

# 3. Serial enumeration & Lemonade readiness (does NOT open COM5 or run inference)
.\program.cmd --ports
$env:PROJECTFPGA1_TRANSLATION = 'lemonade'
$env:PROJECTFPGA1_TRANSLATION_MODEL = 'hy-mt3-flash-1.8b-FLM'
$env:PROJECTFPGA1_SAPI_VOICE = 'Microsoft Zira Desktop'
.\program.cmd --doctor
.\program.cmd --warmup

# 4. Read-only JTAG detection (expected: PROJECTFPGA1_JTAG_DEVICES: xc7a35t_0)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\program.ps1 -ListOnly
```

- **Pass criteria:** all 4 XSim benches print `PASS`; 23/23 Python tests pass; `COM5` listed; `--doctor` exits 0 showing `whisper-v3-turbo-FLM` and `hy-mt3-flash-1.8b-FLM` downloaded; `--warmup` exits 0; JTAG detects `xc7a35t_0`.

### Stage B — Physical pre-power & host serial prep

- [ ] Confirm **MAX98357** header physically: **JC1–JC4** (`jc`) or **JA7–JA10** (`legacy-ja`).
- [ ] Confirm **INMP441** on **JA1–JA4**, **3.3 V** power, `L/R` tied low (or connected to JA4).
- [ ] Confirm **LCD1602** backpack on **JB1 (SCL) / JB2 (SDA)** with pull-ups to **3.3 V** (not 5 V).
- [ ] Confirm **MAX98357** external **5 V** supply, common GND with Basys 3, speaker across both amp outputs, and **SD/EN** not pulled to 5 V.
- [ ] In **Device Manager → Ports (COM & LPT) → USB Serial Port (COM5) → Properties → Port Settings → Advanced**, change **Latency Timer** from `16` ms to **`2` ms**.

### Stage C — Bitstream programming & power-on check

Program the matching image via CLI (or Vivado Hardware Manager opening `build\vivado-<profile>\project\project_projectfpga1_1.xpr` — **never** the empty root `project_projectfpga1_1.xpr`):

```powershell
# Use -Wiring legacy-ja ONLY if your amp is physically wired to JA7-JA10.
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\program.ps1 -Wiring jc
```

- [ ] `LD4` is **ON**, `LD0`–`LD2` are **OFF**.
- [ ] `LD3` is **OFF** (expected ON only if LCD is absent or mis-addressed).
- [ ] LCD backlight is **ON** and screen is blank/clean.
- [ ] Pressing `BTNU` briefly turns `LD4` back **ON** and re-initializes the LCD cleanly.

### Stage D — Mock loopback hardware sanity test (no NPU inference)

```powershell
.\program.cmd --start --backend mock
```

Open `http://127.0.0.1:8765/`.

- [ ] Dashboard shows `COM5 @ 921600 · connected` and `State: idle`.
- [ ] Hold `BTNC` for ~1 s (`SW0 = 0`): `LD4` OFF → `LD0` ON; dashboard shows `recording`.
- [ ] Release `BTNC`: `LD0` OFF → `LD1` ON → `LD2` ON briefly → `LD4` ON; dashboard shows `output: MOCK: silence test, no translation` and valid `capture_ms`, `rec_end_to_play_started_ms`, `rec_end_to_play_end_ack_ms`; `frames_discarded` stays `0` (or very low without rising).
- [ ] LCD displays `MOCK - NO TRANSLATION`.
- [ ] Stop with `Ctrl+C`.

### Stage E — Live local Vietnamese → English functional tests

```powershell
$env:PROJECTFPGA1_TRANSLATION = 'lemonade'
$env:PROJECTFPGA1_TRANSLATION_MODEL = 'hy-mt3-flash-1.8b-FLM'
$env:PROJECTFPGA1_SAPI_VOICE = 'Microsoft Zira Desktop'
.\program.cmd --warmup
.\program.cmd --cli
# Or launch the native Windows Rust GUI (no HTML/WebView): .\gui.cmd
```

Open `http://127.0.0.1:8765/`. Do **1 warm-up turn** first (cold FLM loads take ~23 s STT + ~67 s translation; subsequent turns stay warm).

- [ ] **PTT (`SW0 = 0`):** Hold `BTNC`, speak a short Vietnamese sentence into INMP441, release. Verify accurate Vietnamese **Transcript** on dashboard, natural English **Speech output** on dashboard + audible English from MAX98357 speaker, and clean ASCII English text on LCD.
- [ ] **Auto-VAD (`SW0 = 1`):** Speak without touching `BTNC`. Verify `LD0` turns ON shortly after speech onset, stops ~200 ms after silence, plays English reply, and returns to `LD4` ON.
- [ ] **Long reply paging:** Speak a longer sentence producing > 32 English chars. Verify LCD pages every **2 s** and speaker finishes cleanly without stutter or ACK timeout.
- [ ] **Fault recovery:** Press `Ctrl+C` while `LD1` is ON (or unplug/replug USB). Verify FPGA eventually returns to `LD4` ON (timeout `0x03`), and restarting `.\program.cmd --start` recovers cleanly on the next turn.

### Stage F — 5-sentence physical latency test

With both FLM models warm (`.\program.cmd --doctor` shows both loaded) and `COM5` Latency Timer at **2 ms**:

1. Speak **5 fresh Vietnamese sentences** (e.g., 2–5 s each) into the INMP441.
2. For each turn, time with a stopwatch/recording from **physical end-of-speech** to **first audible English syllable from the speaker**.
3. Record both the physical time and the dashboard diagnostics (`stt_ms`, `translation_ms`, `tts_ms`, `rec_end_to_play_started_ms`, transcript/translation correctness).

| Turn | Mode (`PTT`/`VAD`) | Physical EOS → audible onset (s) | `stt_ms` | `translation_ms` | `tts_ms` | `rec_end_to_play_started_ms` | Correct? |
|---:|---|---:|---:|---:|---:|---:|---|
| 1 | | | | | | | |
| 2 | | | | | | | |
| 3 | | | | | | | |
| 4 | | | | | | | |
| 5 | | | | | | | |

- **Target:** Average physical EOS → audible onset **≤ 3.0 s**.
- If warm host latency pushes the physical average above 3.0 s (currently `nemotron3.5-bolt-e4b-FLM` takes ~1.3–1.5 s warm), evaluate a smaller local FLM translation model (e.g., `hy-mt3-flash-1.8b-FLM`) or overlapping STT with streamed capture.
