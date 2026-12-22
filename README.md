# VoiceBridge Round 1

Vietnamese speech input and English speech/text output using a **Digilent Basys 3** (`xc7a35tcpg236-1`, 100 MHz) and a **Windows 11** host.

```text
 INMP441 ── I²S ──► Basys 3 ── 921600 USB UART ──► Windows 11 host (CLI / Rust GUI)
                    PTT / VAD    framed 16 kHz PCM    whisper-v3-turbo-FLM (vi-VN STT)
                                                      hy-mt3-flash-1.8b-FLM (vi → en)
 LCD1602 ◄── I²C ── Basys 3 ◄── UART PCM + text ──── persistent 16 kHz SAPI (en-US TTS)
 MAX98357 ◄─ I²S ──┘
     └── 8 Ω speaker
```

The FTDI link uses 8N1: raw audio alone consumes 320 kbit/s on the wire, so 115200 baud is insufficient. Capture streams while the user speaks, and playback uses bounded prefill with stop-and-wait acknowledgements of validated audio. The Windows host **never** records from or plays through a PC microphone or speaker.

---

## Project Structure

```text
project_voicebridge_1/
├── README.md                    # Overview, structure, Vivado GUI & host quickstart
├── AGENTS.md                    # Project rules, current state, and next steps
├── program.cmd                  # Main Windows CLI launcher (--ports/--doctor/--warmup/--cli/--start)
├── gui.cmd                      # Native Windows Rust desktop GUI launcher (no HTML/WebView)
├── docs/                        # Crucial documentation & specifications
│   ├── CHALLENGE_SUMMARY.md     # Official Round 1 rules, scoring rubric & kit summary
│   ├── EXPECTED_BEHAVIOR.md     # Full FPGA/host behavior, LEDs & Stages A–F test checklist
│   ├── HANDOFF.md               # Native Windows handoff & verification evidence
│   ├── TODO.md                  # Completion checklist
│   ├── WIRING_GUIDE.md          # Visual 2×6 Pmod maps, Mermaid diagram & pin tables
│   └── protocol.md              # Locked UART frame format, commands & golden frames
├── fpga/                        # Active VoiceBridge RTL, constraints & testbenches
│   ├── top.sv                   # Top-level integration (LEDs, LCD, session, audio, UART)
│   ├── vb_session.sv            # PTT/Auto-VAD, session FSM, timeouts & fault codes
│   ├── vb_audio.sv              # Shared fractional I²S clocks (16 kHz mono)
│   ├── vb_uart.sv               # 921600 8N1 UART TX/RX
│   ├── vb_frame.sv              # CRC-16/CCITT-FALSE framed TX/RX
│   ├── vb_fifo.sv               # Block-RAM capture & playback FIFOs
│   ├── i2c_lcd.v                # Open-drain PCF8574 (0x27) HD44780 LCD driver
│   ├── basys3.xdc               # Default pinout: MAX98357 on Pmod JC1–JC4 (jc)
│   ├── basys3_legacy_ja.xdc     # Alternate pinout: MAX98357 on Pmod JA7–JA10 (legacy-ja)
│   └── tb/                      # 4 RTL testbenches (tb_audio, tb_i2c_lcd, tb_transport, tb_vad)
├── gui/                         # Native Windows Rust desktop GUI (eframe/egui + glow)
│   ├── Cargo.toml               # Zero HTML / browser / WebView dependencies
│   ├── README.md                # Rust GUI build, test & usage guide
│   └── src/
│       ├── main.rs              # Native control panel UI (Unicode Vietnamese + timings)
│       └── cli.rs               # Spawns/manages server CLI via --cli --watch-stdin
├── server/                      # Python 3.14 Windows serial & local speech host
│   ├── __main__.py              # CLI (--ports, --doctor, --warmup, --cli, --start)
│   ├── bridge.py                # Single-owner serial worker & turn state machine
│   ├── config.py                # Config loader & validation (default: hy-mt3-flash-1.8b-FLM)
│   ├── dashboard.py             # Optional loopback-only FastAPI view (--start)
│   ├── protocol.py              # CRC-16 framing & parser
│   ├── speech.py                # Lemonade FLM + persistent 16 kHz SAPI + opt-in Google
│   ├── requirements.txt         # Python dependencies
│   ├── .env.example             # Optional config overrides (never put secrets here)
│   ├── README.md                # Host configuration & recovery details
│   └── tests/                   # 23 unit tests (protocol, bridge, speech, dashboard)
├── scripts/                     # Build, simulation & optional JTAG helpers
│   ├── build.ps1 / build.tcl    # Recreate Vivado project & build jc/legacy-ja bitstreams
│   ├── sim.ps1 / sim.sh         # Run all 4 RTL benches (XSim / Icarus)
│   ├── program.ps1              # Read-only JTAG list (-ListOnly) or explicit -Wiring program
│   └── vivado-tools.ps1         # Vivado 2025.2 binary locator
├── reference/
│   └── demo_vivado/             # Read-only copy of hardware-verified lab demo (NOT compiled)
│       ├── README.md            # Key facts inferred & cross-checked against fpga/
│       ├── rtl/                 # basys3_mic_top.v, i2s_master.v, basys3_mic.xdc, etc.
│       ├── tb/                  # Original demo testbenches
│       └── python/              # Original song_cong.py / ghi_am_mp3.py / phat_mp3.py
├── .github/workflows/           # Hosted CI (Windows Python + Ubuntu Icarus; manual Vivado)
└── build/                       # Local generated Vivado projects, reports & .bit (gitignored)
    ├── vivado-jc/               # Default JC project/ & voicebridge-jc.bit
    ├── vivado-legacy-ja/        # Alternate legacy-JA project/ & voicebridge-legacy-ja.bit
    └── xsim/                    # Latest XSim simulation logs
```

> **Note:** `project_voicebridge_1.xpr` at the repo root is an **empty legacy placeholder** targeting the wrong project state — keep it untouched and **do not open it**.

## Documentation Index

| Document | Purpose |
|---|---|
| [docs/WIRING_GUIDE.md](docs/WIRING_GUIDE.md) | Visual 2×6 Pmod diagrams, Mermaid power diagram & pin tables |
| [docs/EXPECTED_BEHAVIOR.md](docs/EXPECTED_BEHAVIOR.md) | Full FPGA/host behavior, LED truth table & Stages A–F checklist |
| [docs/HANDOFF.md](docs/HANDOFF.md) | Verified Windows status & bring-up notes |
| [docs/CHALLENGE_SUMMARY.md](docs/CHALLENGE_SUMMARY.md) | Official Round 1 rules, scoring rubric & kit summary |
| [docs/protocol.md](docs/protocol.md) | Locked UART wire contract & golden frames |
| [docs/TODO.md](docs/TODO.md) | Completion checklist |
| [gui/README.md](gui/README.md) | Native Rust desktop GUI (no HTML/WebView) |
| [server/README.md](server/README.md) | Python host CLI configuration & troubleshooting |
| [reference/demo_vivado/README.md](reference/demo_vivado/README.md) | Hardware facts inferred from the verified lab demo |

---

## Vivado GUI Guide

All FPGA tasks (**simulation, synthesis, implementation, bitstream generation, timing/DRC inspection, and programming**) can be done interactively in **Vivado 2025.2 GUI**. The host speech pipeline is run separately via **CLI (`program.cmd`)** or the **Native Windows Rust GUI (`gui.cmd`)**.

### Option 1 — Open the pre-generated Vivado project (recommended)

In Vivado GUI, click **File → Project → Open** and choose the project matching your **physical MAX98357A header**:

| Wiring profile | Open this `.xpr` in Vivado GUI | Bitstream output |
|---|---|---|
| **Default `jc`** (amp on **JC1–JC4**) | `build\vivado-jc\project\project_voicebridge_1.xpr` | `build\vivado-jc\voicebridge-jc.bit` |
| **Alternate `legacy-ja`** (amp on **JA7–JA10**, matches [verified lab demo](reference/demo_vivado/README.md)) | `build\vivado-legacy-ja\project\project_voicebridge_1.xpr` | `build\vivado-legacy-ja\voicebridge-legacy-ja.bit` |

> **Do NOT open** `project_voicebridge_1\project_voicebridge_1.xpr` at the repo root — it is empty. Always pick the `.xpr` inside `build\vivado-jc\project\` or `build\vivado-legacy-ja\project\`.

### Option 2 — Create a Vivado project from scratch in GUI (fresh clone)

If `build\` does not exist yet on a new machine:

1. **Create Project → RTL Project** (uncheck "Specify sources at this time", or add below).
2. **Part:** `xc7a35tcpg236-1` (Digilent Basys 3).
3. **Add Sources → Design Sources:** add all 7 files from `fpga/`:
   - `fpga/top.sv`, `fpga/vb_session.sv`, `fpga/vb_audio.sv`, `fpga/vb_uart.sv`, `fpga/vb_frame.sv`, `fpga/vb_fifo.sv`, `fpga/i2c_lcd.v`
   - Right-click **`top`** → **Set as Top**.
4. **Add Sources → Constraints:** add **only one** XDC file matching your wiring:
   - `fpga/basys3.xdc` (MAX98357A on **JC1–JC4**), **OR**
   - `fpga/basys3_legacy_ja.xdc` (MAX98357A on **JA7–JA10**).
5. **Add Sources → Simulation Sources:** add all 4 testbenches from `fpga/tb/`:
   - `tb_audio.sv`, `tb_i2c_lcd.sv`, `tb_transport.sv`, `tb_vad.sv`.

### Running tasks inside Vivado GUI (Flow Navigator)

1. **Simulate:** Under **Simulation → Run Simulation → Run Behavioral Simulation** (right-click a `tb_*` module → *Set as Top* first to run each bench).
2. **Synthesize:** Click **Run Synthesis**.
3. **Implement:** Click **Run Implementation** (place & route).
4. **Generate Bitstream:** Click **Generate Bitstream**.
5. **Inspect Reports:** Open **Implemented Design** → check **Report Timing Summary** (confirm positive WNS/WHS), **Report DRC** (zero errors), and **Report Utilization**.
6. **Program Basys 3:**
   - **Open Hardware Manager → Open Target → Auto Connect** (detects `xc7a35t_0`).
   - Click **Program Device**, pick `build\vivado-jc\voicebridge-jc.bit` (or `voicebridge-legacy-ja.bit` if wired to lower JA), leave Probes blank, click **Program**.
   - **Close Target** when finished so the USB port is free for the host CLI/GUI.

*(If you also want to rebuild from scratch via script, `.\scripts\sim.ps1` and `.\scripts\build.ps1 -Stage bitstream -Wiring jc` generate the exact same projects under `build\`.)*

---

## Wiring Summary

See **[docs/WIRING_GUIDE.md](docs/WIRING_GUIDE.md)** for full visual 2×6 Pmod diagrams, Mermaid system/power diagram, and pre-power safety checks.

- **INMP441 mic (3.3 V):** `JA1` SCK (`J1`), `JA2` WS (`L2`), `JA3` SD (`J2`, pulldown), `JA4` L/R (`G2`, low), `JA5` GND, `JA6` 3.3 V.
- **LCD1602 I²C (3.3 V, PCF8574 `0x27`):** `JB1` SCL (`A14`, open-drain + 3.3 V pull-up), `JB2` SDA (`A16`, open-drain + 3.3 V pull-up), `JB5` GND, `JB6` 3.3 V.
- **MAX98357A amp + 8 Ω speaker:** external **5 V** to `VIN` + common GND (`JC5` or `JA11`), speaker across `+`/`-` (never to GND). **Default `jc`:** `JC1–JC4` (`K17/M18/N17/P18`). **Alternate `legacy-ja`:** `JA7–JA10` (`H1/K2/H2/G3`). Do **not** wire `SD/EN` to FPGA if pulled up to 5 V.
- **On-board controls:** `BTNU` (`T18`) reset · `BTNC` (`U18`) push-to-talk · `SW0` (`V17`) `0`=PTT / `1`=Auto-VAD · `LD0–LD4` recording / processing / playing / fault / idle.

---

## Windows Host Quickstart (CLI or Native Rust GUI)

### 1. One-time Python & Lemonade setup

```powershell
py -3.14 -m venv server\.venv
.\server\.venv\Scripts\python.exe -m pip install -r server\requirements.txt
lemonade --no-discovery pull whisper-v3-turbo-FLM
lemonade --no-discovery pull hy-mt3-flash-1.8b-FLM
```

For reliable 921600-baud playback on long replies, set the FTDI port's **Latency Timer** to **2 ms** in Device Manager → Ports → USB Serial Port → Properties → Port Settings → Advanced.

### 2. Run via CLI (`program.cmd`)

```powershell
.\program.cmd --ports

# Enable fast local Vietnamese -> English translation (hy-mt3-flash-1.8b-FLM):
$env:VOICEBRIDGE_TRANSLATION = 'lemonade'
$env:VOICEBRIDGE_TRANSLATION_MODEL = 'hy-mt3-flash-1.8b-FLM'
$env:VOICEBRIDGE_SAPI_VOICE = 'Microsoft Zira Desktop'

.\program.cmd --doctor   # Read-only check (slots, loaded/pinned state; no serial open)
.\program.cmd --warmup   # Preload & pin downloaded FLM models + warm 16 kHz SAPI (--no-pin to opt out)
.\program.cmd --cli      # Terminal JSON-line mode (no web server)
```

*(Note: `--start` launches the optional loopback-only web status page at `http://127.0.0.1:8765/`; use `--cli` or the native Rust GUI below for a zero-HTML workflow.)*

### 3. Run via Native Windows Rust GUI (`gui.cmd` — zero HTML/WebView)

```powershell
.\gui.cmd
```

See [gui/README.md](gui/README.md) for build/test instructions (`cargo test` / `cargo build --release`). The GUI manages `--ports`, `--doctor`, `--warmup`, and live `--cli --watch-stdin` sessions directly with full Vietnamese Unicode rendering and color-coded stage timings.

### Measured warm host latency (local FLM NPU, synthetic in-memory benchmark)

| Translation model | Cold load | Avg VI→EN (8 sentences) | Warm E2E host pipeline (`STT + TR + TTS`) |
|---|---:|---:|---:|
| **`hy-mt3-flash-1.8b-FLM` (default)** | **8.2 s** | **321 ms** | **1.36–1.40 s** (`1.04 s` STT + `0.30–0.35 s` TR + `11–13 ms` TTS) |
| `nemotron3.5-bolt-e4b-FLM` (fallback) | 26.5 s | 1,347 ms | 2.71–3.47 s (`1.32–2.02 s` STT + `1.36–1.44 s` TR + `15–25 ms` TTS) |

These are synthetic host timings, not physical acoustic scores. Measure five fresh Vietnamese sentences from **physical end-of-speech to audible speaker onset** (≤ 3.0 s target) once the board is available — see [docs/EXPECTED_BEHAVIOR.md](docs/EXPECTED_BEHAVIOR.md) Stage F.

### Optional Google Cloud (`--backend google`)

Google Cloud is **opt-in only**, never an automatic fallback. Supply `GOOGLE_CLOUD_ACCESS_TOKEN` (and optionally `GOOGLE_CLOUD_QUOTA_PROJECT`) in the process environment, never in source or `.env`. See [server/README.md](server/README.md).
