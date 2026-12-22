# projectfpga1 Chip Challenge 2026 — Round 1 Summary

Concise reference distilled from the official Challenge Brief PDF and the lab hardware-verified demo guide (no binary PDF/DOCX files are committed).

## 1. Round 1 objective

Build a **Vietnamese → English voice translator** on a **Digilent Basys 3** (`xc7a35tcpg236-1`):
- Capture live Vietnamese speech via **INMP441** (I²S mic) connected to Basys 3.
- Stream audio over USB-UART to a laptop host for STT → VI→EN translation → English TTS.
- Play English speech through **MAX98357** (I²S amp) + **8 Ω speaker** and display English text on **LCD1602 (3.3 V I²C)**.

## 2. Hard rules

- **No laptop/phone mic or speaker** may be used for audio capture or playback.
- **No pre-recorded answers**; the pipeline must run automatically end-to-end without manual intervention mid-turn.
- **No public API keys / credentials** on the FPGA or in GitHub (**−10 points** penalty if leaked).
- **AI, open-source libraries, and organizer starter code are allowed**, provided every team member can explain each part during Q&A.
- **Competition brief specifies Google STT / Translation / TTS**; this repo defaults to local AMD Lemonade/FLM for offline safety and offers explicit opt-in `--backend google`. Confirm with judges before substituting local inference for a Google requirement.

## 3. Scoring rubric (100 pts + 5 bonus)

| Criterion | Points | Notes |
|---|---:|---|
| Working end-to-end product | 30 | All I/O working, no hangs during demo |
| Translation accuracy | 20 | 5 judge sentences × 4 pts each |
| Response latency | 10 | **≤ 3 s: 10** · 3–5 s: 6 · 5–8 s: 3 · > 8 s: 0 (avg of 5 sentences, physical EOS → speaker onset) |
| Hardware & build quality | 15 | Clean wiring, readable LCD, clear audio, optional enclosure |
| Creativity | 10 | Extra features / application ideas |
| Presentation & Q&A | 15 | Every member explains their part |
| **Bonus: Auto-VAD + noise filtering** | **+5** | Hands-free voice activity detection (`SW0 = 1` in this design) |

Tie-breaker: higher (`Working` + `Accuracy`) sum.

## 4. Official hardware kit & technical notes

| Part | Role | Key constraint from Brief / Demo guide |
|---|---|---|
| Digilent Basys 3 + micro-USB | FPGA, I²S, USB-UART, LCD I²C | Artix-7 `xc7a35tcpg236-1`, 100 MHz |
| INMP441 | I²S microphone | **3.3 V**, Pmod JA top row (`JA1–JA6`) |
| MAX98357A | I²S amplifier | **External 5 V** supply, **common GND**, never power from Pmod 3.3 V |
| 8 Ω speaker | Audio output | Wired across amp `+` / `-`, never to GND |
| LCD1602 3.3 V + I²C backpack | 16×2 text display | **3.3 V**, Pmod JB (`JB1=SCL`, `JB2=SDA`), no level shifter needed; ASCII only (no Vietnamese diacritics) |
| Lab 5 V DC PSU | Amp power | Common GND with Basys 3 |

## 5. Vòng 1 Compliance Matrix

| Rule / Criterion (Points) | Implementation | Verified Without Basys 3 (Now) | Left for Final Hardware Test |
|---|---|---|---|
| **No PC mic/speaker** (mandatory) | `fpga/vb_audio.sv`, `server/speech.py` (memory WAV only) | Verified in code & unit tests (`sapi_wave` writes to `MemoryStream`, never PC audio) | Confirm live INMP441 → MAX98357A audio path |
| **Fully automatic turn** (mandatory) | `fpga/vb_session.sv`, `server/bridge.py` | Verified in `tb_transport`, `test_bridge.py`, and real-NPU simulated-Basys3 check | Run hands-free demo on physical board |
| **No leaked API keys** (mandatory, −10 if leaked) | `server/config.py`, `server/speech.py`, `.gitignore`, `gui/src/cli.rs` | Verified via secret-pattern scans; Google credentials read from process env only | Keep keys out of screenshots/slides |
| **STT → Translation → TTS backend** (mandatory) | `server/speech.py` (local Lemonade FLM default; opt-in `--backend google`) | Verified live on Lemonade 2026.51.5 / FLM NPU v1.0.15 (`whisper-v3-turbo-FLM` + `hy-mt3-flash-1.8b-FLM` pinned + persistent 16 kHz SAPI) | Confirm with judges if local FLM is accepted or enable `--backend google` |
| **Working product** (30 pts) | `fpga/*.sv`, `fpga/i2c_lcd.v`, `server/*.py`, `gui/` | XSim 4/4 PASS, routed bitstreams (`jc`/`legacy-ja`) zero DRC errors, Python 23/23 OK, Rust GUI 4/4 OK + release build, simulated-Basys3 real-NPU turn PASS | End-to-end live turn, LCD display & hang-free demo |
| **Translation accuracy** (20 pts) | `hy-mt3-flash-1.8b-FLM` (prompt-injection guarded, `finish_reason=stop`) | 8/8 diverse Vietnamese sentences translated cleanly & accurately | Live 5 judge sentences through INMP441 mic |
| **Response latency ≤ 3 s** (10 pts) | Persistent 16 kHz SAPI + `hy-mt3-flash-1.8b-FLM` + pinned NPU + readiness cache | Warm host pipeline **1.36–1.40 s** (~1.6 s headroom under 3.0 s) | Measure 5 sentences physical EOS → audible onset |
| **Hardware & build quality** (15 pts) | `docs/WIRING_GUIDE.md`, `fpga/basys3*.xdc`, `i2c_lcd.v` (2 s paging, recovery) | Pin maps, timing slack (`+0.613/+1.112 ns`), and `tb_i2c_lcd` verified | Physical wiring neatness, speaker clarity, LCD readability |
| **Creativity** (10 pts) | Native Rust desktop GUI (`gui/`, zero HTML/WebView), `--warmup` pinning, loopback diagnostics, dual XDC profiles | Built, tested, and verified on Windows 11 | Demo during judging |
| **Presentation & Q&A** (15 pts) | `README.md`, `docs/code/` (per-file reference), `docs/EXPECTED_BEHAVIOR.md` | Complete per-file docs, 0 broken relative links | Team rehearsal before judging |
| **Bonus: Auto-VAD + noise filtering** (+5 pts) | `fpga/vb_session.sv` (`SW0=1`: 4-stage DC-rejection + smoothed envelope, 256-sample pre-roll, 200 ms hangover) | Verified in `tb_vad` (XSim & Icarus) | Verify hands-free triggering in room acoustics |
