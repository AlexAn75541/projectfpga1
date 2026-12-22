# VoiceBridge Chip Challenge 2026 — Round 1 Summary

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
