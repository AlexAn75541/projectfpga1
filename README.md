<div align="center">

# projectfpga1

**Real-time Vietnamese → English voice translator on Digilent Basys 3 FPGA & Windows 11**

![Basys 3](https://img.shields.io/badge/FPGA-Basys%203%20(Artix--7)-blue)
![Vivado](https://img.shields.io/badge/Vivado-2025.2-orange)
![Platform](https://img.shields.io/badge/OS-Windows%2011-0078D6)
![Python](https://img.shields.io/badge/Host-Python%203.14-3776AB)
![Rust GUI](https://img.shields.io/badge/GUI-Slint%201.19%20Material%203-DEA584)
![Warm Latency](https://img.shields.io/badge/Host%20Latency-1.38%20s%20warm-2ea043)

[Quick Start](#quick-start) · [Wiring](#wiring-summary) · [Architecture](#architecture) · [Benchmarks](#benchmarks) · [Vivado GUI](#vivado-gui-guide) · [Structure](#project-structure) · [Docs](#documentation)

</div>

---

projectfpga1 captures Vietnamese speech from an **INMP441 I²S microphone** on a **Basys 3**, streams framed 16 kHz PCM over **921600-baud USB-UART** to a **Windows 11** host running local **AMD Lemonade / FLM NPU** models, and sends translated English speech + text back to the FPGA for playback on a **MAX98357A speaker** and display on a **3.3 V I²C LCD1602**.

> **Competition rule enforced:** All live audio enters through the INMP441 and exits through the MAX98357A. The Windows host **never** uses a PC microphone or speaker.

## Features

- **Hardware-first I²S pipeline** — Shared fractional 16 kHz I²S clocks, block-RAM FIFOs, CRC-16/CCITT-FALSE framed serial transport, and open-drain PCF8574 (`0x27`) LCD auto-paging.
- **Push-to-Talk & Auto-VAD** — Hold `BTNC` (`SW0=0`) or speak hands-free (`SW0=1`) with 256-sample pre-roll, DC rejection, smoothed envelope detection, and 200 ms silence hangover.
- **~1.38 s warm local host pipeline** — `whisper-v3-turbo-FLM` STT + `hy-mt3-flash-1.8b-FLM` VI→EN translation + persistent 16 kHz Windows SAPI worker (all pinned on NPU via Lemonade `max_models = -1`).
- **Native Material 3 Rust GUI (`gui.cmd`)** — Lightweight **Slint 1.19 + Material Design 3** desktop app (Rust 2024, **zero HTML/WebView**, **0% idle CPU**, Dark/Light toggle, full Vietnamese Unicode rendering, color-coded stage timings).
- **Opt-in Google Cloud** — Local inference is the default; Google Cloud (`--backend google`) never runs unless explicitly selected with a process-environment token.
- **Interactive Vivado 2025.2 workflow** — Pre-routed `jc` and `legacy-ja` projects with positive timing slack and zero bitgen DRC errors.

## Architecture

```mermaid
flowchart LR
  MIC["INMP441 Mic\n(3.3 V I2S)"] -->|"JA1–JA4"| FPGA["Basys 3 FPGA\nPTT / Auto-VAD\nBRAM FIFOs + CRC-16"]
  FPGA <-->|"USB-UART 921600 8N1\n(COM5, framed PCM16)"| HOST["Windows 11 Host\nprogram.cmd / gui.cmd"]
  HOST -->|"127.0.0.1:13305"| FLM["Lemonade FLM NPU\nwhisper-v3-turbo-FLM\nhy-mt3-flash-1.8b-FLM"]
  FLM --> TTS["Persistent 16 kHz\nWindows SAPI (RAM)"]
  TTS --> HOST
  FPGA -->|"JB1–JB2 (3.3 V I2C)"| LCD["LCD1602 (0x27)\n2x16 ASCII Paging"]
  FPGA -->|"JC1–JC4 (or JA7–JA10)"| AMP["MAX98357A (5 V)\n+ 8 Ohm Speaker"]
```

## Benchmarks

Measured on **Windows 11 · Lemonade 2026.51.5 · FLM NPU v1.0.15** across 8 diverse Vietnamese sentences (synthetic in-memory benchmark, not acoustic competition scores):

| Translation Model | Cold Load | Avg VI→EN | Speed | Warm E2E Host Pipeline (`STT + TR + TTS`) |
|---|---:|---:|---:|---:|
| **`hy-mt3-flash-1.8b-FLM`** *(default)* | **8.2 s** | **321 ms** | 40–46 tok/s | **1.36–1.40 s** (`1.04 s` + `0.30–0.35 s` + `11–13 ms`) |
| `nemotron3.5-bolt-e4b-FLM` *(fallback)* | 26.5 s | 1,347 ms | 14–15 tok/s | 2.71–3.47 s (`1.32–2.02 s` + `1.36–1.44 s` + `15–25 ms`) |

> Target is **≤ 3.0 s average** measured from **physical end-of-speech to audible speaker onset** across 5 fresh Vietnamese sentences on the Basys 3 (see [docs/EXPECTED_BEHAVIOR.md](docs/EXPECTED_BEHAVIOR.md#stage-f--5-sentence-physical-latency-test)).

## Quick Start

### 1. One-time Windows setup

```powershell
py -3.14 -m venv server\.venv
.\server\.venv\Scripts\python.exe -m pip install -r server\requirements.txt

# Pull both local FLM models into AMD Lemonade
lemonade --no-discovery pull whisper-v3-turbo-FLM
lemonade --no-discovery pull hy-mt3-flash-1.8b-FLM
```

> In **Device Manager → Ports → USB Serial Port (COM5) → Properties → Port Settings → Advanced**, set **Latency Timer** from `16 ms` to **`2 ms`** for reliable stop-and-wait playback on long replies.

### 2. Verify & warm up (no board needed)

```powershell
$env:PROJECTFPGA1_TRANSLATION = 'lemonade'
$env:PROJECTFPGA1_TRANSLATION_MODEL = 'hy-mt3-flash-1.8b-FLM'
$env:PROJECTFPGA1_SAPI_VOICE = 'Microsoft Zira Desktop'

.\program.cmd --ports             # List serial ports & highlight auto-detected Basys 3
.\program.cmd --devices           # List connected serial COM + USB/FPGA devices (--json optional)
.\program.cmd --doctor            # Check deps, auto/manual COM, Lemonade slots & pinned models
.\program.cmd --warmup            # Preload & pin both FLM models + warm 16 kHz SAPI (--no-pin to opt out)
.\program.cmd --cli --debug       # Verbose debug trace to stderr + gitignored logs/ folder
```

### 3. Run the host

```powershell
# Recommended: Native Windows Rust desktop GUI (zero HTML / WebView)
.\gui.cmd

# Or headless terminal CLI (auto-connects to Basys 3, falls back to --fallback-port COM5)
.\program.cmd --cli --fallback-port COM5

# Or pin an explicit COM port manually with verbose debug logging into logs/
.\program.cmd --cli --port COM5 --debug
```

*(Optional legacy loopback web view: `.\program.cmd --start` serves read-only status at `http://127.0.0.1:8765/`. For Google Cloud opt-in, see [server/README.md](server/README.md).)*

## Vivado GUI Guide

All FPGA work — **simulation, synthesis, implementation, bitstream generation, timing/DRC review, and board programming** — is run interactively in **Vivado 2025.2 GUI**. The host speech pipeline runs separately via `program.cmd` or `gui.cmd`.

### Open the project

In Vivado GUI click **File → Project → Open** and pick the `.xpr` matching your **physical MAX98357A header**:

| Wiring Profile | Open This `.xpr` | Generated Bitstream |
|---|---|---|
| **Default `jc`** (amp on **JC1–JC4**) | `build\vivado-jc\project\project_projectfpga1_1.xpr` | `build\vivado-jc\projectfpga1-jc.bit` |
| **Alternate `legacy-ja`** (amp on **JA7–JA10**, matches [lab demo](reference/demo_vivado/README.md)) | `build\vivado-legacy-ja\project\project_projectfpga1_1.xpr` | `build\vivado-legacy-ja\projectfpga1-legacy-ja.bit` |

> **Warning:** **Do NOT open** `project_projectfpga1_1.xpr` in the repository root — it is an empty legacy placeholder.

### Fresh clone (create project inside Vivado GUI)

1. **Create Project → RTL Project**, part **`xc7a35tcpg236-1`**.
2. **Design Sources:** add all 7 files in `fpga/` (`top.sv`, `vb_session.sv`, `vb_audio.sv`, `vb_uart.sv`, `vb_frame.sv`, `vb_fifo.sv`, `i2c_lcd.v`), set **`top`** as Top.
3. **Constraints:** add **one** XDC only — `fpga/basys3.xdc` (`jc`) **or** `fpga/basys3_legacy_ja.xdc` (`legacy-ja`).
4. **Simulation Sources:** add all 4 benches in `fpga/tb/` (`tb_audio.sv`, `tb_i2c_lcd.sv`, `tb_transport.sv`, `tb_vad.sv`).

### Flow Navigator steps

1. **Simulate:** Right-click a `tb_*` → *Set as Top* → **Run Simulation → Run Behavioral Simulation**.
2. **Build:** **Run Synthesis** → **Run Implementation** → **Generate Bitstream**.
3. **Inspect:** Open **Implemented Design** → verify positive WNS/WHS in **Timing Summary** and zero errors in **DRC**.
4. **Program:** **Open Hardware Manager → Open Target → Auto Connect** → **Program Device** with the matching `.bit` (leave Probes empty) → **Close Target** to free `COM5`.

## Wiring Summary

> **New to breadboards or want to wire everything in 5 minutes?**
> Start with the **[LEGO-Style Quick Wiring & DC Voltage Guide](docs/QUICK_WIRING_LEGO.md)** (visual blueprint + 5 quick assembly bags), or the full **[Component & Wiring Guide](docs/WIRING_GUIDE.md)** — it includes a **physical Basys 3 board orientation map**, **common-ground breadboard walkthrough**, **color-coded pin-by-pin instructions**, a **30-second pre-power smoke-prevention audit**, visual **2×6 Pmod diagrams**, and a **wiring troubleshooting table** (e.g., `LD3` on, blank LCD contrast, silent speaker, crackle).

| Peripheral | Pmod Header | Key Rule |
|---|---|---|
| **INMP441** microphone | `JA1–JA6` (`J1/L2/J2/G2`) | **3.3 V** only; `SD` has internal pulldown |
| **LCD1602** I²C (`0x27`) | `JB1–JB2, JB5–JB6` (`A14/A16`) | Open-drain, **3.3 V pull-ups only**; ordered `IN: ... \| OUT: ...` (swap guide in [WIRING_GUIDE.md](docs/WIRING_GUIDE.md)) |
| **MAX98357A** + 8 Ω speaker | `JC1–JC5` *(default)* or `JA7–JA11` *(`legacy-ja`)* | External **5 V** `VIN` + common `GND`; speaker across `+`/`-` |
| **Controls & LEDs** | On-board | `BTNU` reset · `BTNC` PTT · `SW0` `0`=PTT/`1`=VAD · `LD0–LD4` status |

## Project Structure

```text
project_projectfpga1_1/
├── README.md                 # You are here
├── AGENTS.md                 # Project rules, current state & next steps
├── program.cmd               # Windows CLI launcher
├── gui.cmd                   # Native Windows Rust GUI launcher
├── fpga/                     # Basys 3 RTL, XDC pin profiles & testbenches
│   ├── top.sv  vb_session.sv  vb_audio.sv  vb_uart.sv
│   ├── vb_frame.sv  vb_fifo.sv  i2c_lcd.v
│   ├── basys3.xdc  basys3_legacy_ja.xdc
│   └── tb/                   # 4 RTL simulation testbenches
├── server/                   # Python 3.14 serial host & speech pipeline
│   ├── __main__.py  config.py  ports.py  debug_log.py
│   ├── protocol.py  bridge.py  speech.py  dashboard.py
│   ├── requirements.txt  .env.example
│   └── tests/                # Unit tests (ports, debug_log, bridge, protocol, speech, dashboard)
├── gui/                      # Native Rust 2024 GUI (Slint 1.19 + Material 3, no HTML)
│   ├── Cargo.toml  build.rs  README.md
│   ├── ui/main.slint         # Material Design 3 declarative layout
│   ├── material-1.1.0/       # Vendored MIT Slint Material 3 components
│   └── src/                  # main.rs, cli.rs
├── scripts/                  # Vivado build/sim/JTAG automation scripts
├── docs/                     # Guides + simple per-file code reference
│   ├── README.md             # Docs hub
│   ├── CHALLENGE_SUMMARY.md  EXPECTED_BEHAVIOR.md  HANDOFF.md
│   ├── WIRING_GUIDE.md       protocol.md           TODO.md
│   └── code/                 # One short doc per source file (fpga/ server/ gui/ scripts/)
├── reference/demo_vivado/    # Read-only copy of lab-verified demo (not compiled)
├── .github/workflows/        # CI (Windows Python + Ubuntu Icarus; manual Vivado)
└── build/                    # Local generated Vivado projects & .bit (gitignored)
```

## Documentation

Browse the full hub at **[docs/README.md](docs/README.md)** or jump straight to a section:

| Guides | Per-File Code Reference |
|---|---|
| [LEGO Quick Wiring Guide](docs/QUICK_WIRING_LEGO.md) · [Detailed Wiring Guide](docs/WIRING_GUIDE.md) | [Code Reference Index](docs/code/README.md) |
| [Expected Behavior & Checklist](docs/EXPECTED_BEHAVIOR.md) | [FPGA RTL & XDC (`docs/code/fpga/`)](docs/code/README.md#fpga-fpga) |
| [Native Windows Handoff](docs/HANDOFF.md) | [Host Server (`docs/code/server/`)](docs/code/README.md#windows-host-server) |
| [Wire Protocol](docs/protocol.md) | [Native Rust GUI (`docs/code/gui/`)](docs/code/README.md#native-rust-gui-gui) |
| [Challenge Summary](docs/CHALLENGE_SUMMARY.md) | [Scripts & Launchers (`docs/code/scripts/`)](docs/code/scripts/README.md) |
| [Completion Checklist](docs/TODO.md) | [Verified Lab Demo Archive](reference/demo_vivado/README.md) |

## Verification

| Suite | Status |
|---|---|
| Vivado 2025.2 XSim (`scripts\sim.ps1`) | **4/4 PASS** (`tb_audio`, `tb_i2c_lcd`, `tb_transport`, `tb_vad`) |
| Routed bitstreams (`jc` / `legacy-ja`) | Positive slack (`+0.613 ns` / `+1.112 ns`), zero DRC errors |
| Python unit tests (`server/tests`) | **24/24 OK** (`compileall` & `pip check` clean) |
| Native Rust GUI (`gui/`) | **4/4 OK**, release `.exe` built cleanly (0 warnings) |
| Physical board testing | Pending hardware availability — see [docs/TODO.md](docs/TODO.md) |
