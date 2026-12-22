# VoiceBridge Round 1

Vietnamese speech input and English speech/text output using a Digilent Basys 3 and a Windows 11 host. The default bring-up profile uses AMD Lemonade/FLM for Vietnamese recognition and a labeled source echo. Enable the local FLM translator below for Vietnamese → English; the source echo is not a translation. See [AGENTS.md](AGENTS.md) for verified status and remaining work, and [EXPECTED_BEHAVIOR.md](EXPECTED_BEHAVIOR.md) for full FPGA/host behavior and staged hardware verification steps.

```text
 INMP441 ── I²S ──► Basys 3 ── 921600 USB UART ──► Windows 11
                    PTT / VAD    framed 16 kHz PCM    vi-VN STT
                                                      vi → en translation
 LCD1602 ◄── I²C ── Basys 3 ◄── UART PCM + text ──── en-US TTS
 MAX98357 ◄─ I²S ──┘
     └── 8 Ω speaker
```

The FTDI link uses 8N1: raw audio alone consumes 320 kbit/s on the wire, so 115200 baud is insufficient. Capture streams while the user speaks rather than transferring the whole recording after release. Playback uses bounded prefill and acknowledgement of validated audio. See the [wire protocol](docs/protocol.md) for golden frames and turn semantics. The Windows host neither records from nor plays through a Windows audio device.

## Vivado on Windows

Install Vivado with Artix-7 support. The target is `xc7a35tcpg236-1` and the board clock is 100 MHz. Run from the project directory in Windows PowerShell:

```powershell
# If Vivado is not on PATH and is installed outside the known location:
# $env:VIVADO_BIN = 'C:\AMDDesignTools\2025.2\Vivado\bin'
.\scripts\sim.ps1
.\scripts\build.ps1 -Stage synth -Wiring jc
.\scripts\build.ps1 -Stage bitstream -Wiring jc
```

The default `jc` profile puts the amplifier on JC. Use `-Wiring legacy-ja` only with the legacy amp on JA's lower row. Do not use the original empty `.xpr`: the script creates `build/vivado-jc/project/project_voicebridge_1.xpr` from the tracked source. It also saves the routed timing and DRC reports, and writes `build/vivado-jc/voicebridge-jc.bit` if implementation and bitstream generation succeed. Check the reports, confirm the physical pin profile and power, then program the board through Vivado Hardware Manager. The build scripts never program the board.

## Wiring

See [WIRING_GUIDE.md](WIRING_GUIDE.md) for visual 2×6 Pmod header maps, system/power Mermaid diagram, and the pre-power safety checklist.

| Signal | Basys 3 header | FPGA pin | Direction at FPGA |
|---|---|---|---|
| INMP441 SCK | JA1 | J1 | Output |
| INMP441 WS | JA2 | L2 | Output |
| INMP441 SD | JA3 | J2 | Input |
| INMP441 L/R (low selects left) | JA4 | G2 | Output; alternatively tie mic L/R low and leave JA4 unconnected |
| INMP441 GND / VDD | JA5 / JA6 | — | Ground / 3.3 V power |
| LCD SCL | JB1 | A14 | Open-drain |
| LCD SDA | JB2 | A16 | Open-drain |
| LCD GND / VCC | JB5 / JB6 | — | Ground / 3.3 V power |
| MAX98357 GND / VIN | JC5 (legacy JA11) / external 5 V | — | Common ground / external power; leave Pmod 3.3 V unconnected to VIN |
| MAX98357 BCLK | JC1 (legacy JA7) | K17 (legacy H1) | Output |
| MAX98357 LRC | JC2 (legacy JA8) | M18 (legacy K2) | Output |
| MAX98357 DIN | JC3 (legacy JA9) | N17 (legacy H2) | Output |
| MAX98357 SD/EN | JC4 (legacy JA10) | P18 (legacy G3) | Output; do not connect to an amp module that pulls this signal to 5 V |
| Push-to-talk | BTNC | U18 | Active-high input |
| Reset | BTNU | T18 | Active-high input |
| Auto-VAD | SW0 | V17 | High = Auto, low = PTT |
| On-board 100 MHz | — | W5 | Input |
| On-board USB-UART | USB cable | A18 TX, B18 RX | 921600 baud, 8N1 |
| Status LEDs LD0–LD4 | On board | U16, E19, U19, V19, W18 | Recording/draining, processing, playing, fault, idle |

The LCD uses the common PCF8574 map (`RS`, `RW`, `E`, backlight on P0–P3; D4–D7 on P4–P7). Address and module details must match `fpga/i2c_lcd.v`. Long lines page across both rows.

- Verify the physical header orientation before applying power. The INMP441 is a 3.3 V device. Have a common ground between the Basys 3 and every peripheral.
- Put the LCD1602 backpack on JB. JB1 (`A14`) is SCL; JB2 (`A16`) is SDA. The backpack and its I²C pull-ups must be at **3.3 V**, not 5 V. A weak internal pull-up is not a substitute for appropriate external bus pull-ups. If the module needs 5 V logic, it cannot be wired directly.
- Power the MAX98357 from the external 5 V supply and bond its ground to the Basys 3 ground. Connect the 8 Ω speaker between the amp's two speaker outputs, not between an output and ground. Do not feed 5 V into a Pmod signal or power pin.

## Windows host setup

Use Windows Python 3.14 and the AMD Lemonade Server Windows installation. Start Lemonade on loopback and provision the FLM Whisper model once. Model downloads are explicit setup steps; the serial host does not download models automatically.

```powershell
py -3.14 -m venv server\.venv
.\server\.venv\Scripts\python.exe -m pip install -r server\requirements.txt
Copy-Item server\.env.example server\.env # optional; edit only for overrides
lemonade --no-discovery pull whisper-v3-turbo-FLM
lemonade --no-discovery load whisper-v3-turbo-FLM
.\program --ports
.\program --doctor
.\program --start
```

Use `--port COM7` if Windows assigns a different port. For reliable 921600-baud playback, set the FTDI port’s **Latency Timer** to **2 ms** in Device Manager → Ports → USB Serial Port → Properties → Port Settings → Advanced, if exposed by the VCP driver. Reopen the port after changing it. A default 16 ms receive timer can delay each ACK longer than the link's stop-and-wait playback budget for long replies. `--cli` runs without the dashboard. `--doctor` only inspects Windows port enumeration and local service/model readiness: it neither opens the port nor transcribes. `--backend mock` uses synthetic silence and must never be used for scoring. `--start` serves the read-only dashboard at `http://127.0.0.1:8765/`; keep it on loopback. The dashboard preserves diacritics; the board receives printable ASCII only.

### Enable Vietnamese → English locally

The initial placeholder speaks and displays the source (the LCD labels it `UNTRANSLATED`). For actual translation on the Windows test host, select the installed FLM chat model:

```powershell
# Run the pull command only if --doctor reports the model is not downloaded.
# lemonade --no-discovery pull nemotron3.5-bolt-e4b-FLM
$env:VOICEBRIDGE_TRANSLATION = 'lemonade'
$env:VOICEBRIDGE_TRANSLATION_MODEL = 'nemotron3.5-bolt-e4b-FLM'
$env:VOICEBRIDGE_SAPI_VOICE = 'Microsoft Zira Desktop' # or another installed English voice
.\program --doctor
.\program --start
```

Local calls never leave loopback. For a demo, make sure both FLM models are resident if supported and do a warm-up turn; cold start and backend contention can add seconds. A working model is not a latency guarantee. Windows SAPI runs in a persistent background worker outputting 16 kHz mono PCM directly to memory (never to a PC speaker), and `--doctor` reports which Lemonade models are currently loaded. Optional local TTS: provision `kokoro-v1` and set `VOICEBRIDGE_TTS=kokoro`. See [server/README.md](server/README.md) for configuration and recovery details.

Google Cloud is **opt-in**, never a silent fallback. With a billing-enabled project and the Speech-to-Text, Cloud Translation, and Text-to-Speech APIs enabled, supply a short-lived OAuth token via `GOOGLE_CLOUD_ACCESS_TOKEN` in the Windows process environment and, when required, set `GOOGLE_CLOUD_QUOTA_PROJECT`. Then run `.\program --start --backend google`. This mode sends audio and text outside the machine; only use it with the speakers’ permission. Do not write credentials into the repository or put them on the FPGA. Confirm with the judges before substituting the local stack for a Google requirement in the challenge brief.

## Module map

| File | Responsibility |
|---|---|
| `fpga/top.sv`, `fpga/vb_session.sv` | Pin integration, fixed-duration/auto recording, capture drain, reply, playback, timeout recovery, and LED status. |
| `fpga/vb_audio.sv` | Shared fractional I²S clocks at 16 kHz frame rate, left-slot mic input, mono playback into both amp slots. |
| `fpga/vb_uart.sv`, `fpga/vb_frame.sv` | UART byte transceivers; request/response serialization, length checking, and CRC. |
| `fpga/vb_fifo.sv` | PCM buffering; capture and playback proceed at independent UART/I²S rates. |
| `fpga/i2c_lcd.v` | Open-drain PCF8574 bus, HD44780 startup, bounded bus recovery, 16×2 pages. Default I²C address: `0x27`. |
| `server/__main__.py`, `program.cmd` | Windows CLI, serial/model diagnostics, and dashboard setup. |
| `server/bridge.py`, `server/protocol.py` | Single-owner serial runtime, frame decoding, turn timeouts, and playback flow control. |
| `server/speech.py`, `server/dashboard.py` | Local/opt-in cloud speech pipeline; localhost status and latency. |

## Demo verification

Check capture, English playback, LCD, PTT and VAD separately first. In PTT mode, hold BTNC while speaking and release it when finished. Auto-VAD uses DC rejection and a smoothed amplitude threshold, a short pre-roll, and about 200 ms of silence hangover; audio sent to STT remains unfiltered PCM. The FPGA caps recording at 15 seconds. Use PTT in a noisy room. For a latency run, pre-load the model(s), speak five fresh Vietnamese sentences, and time from physical end-of-speech to audible onset for each. Record correctness and the five latency results. Host stage timings and FPGA `PLAY_STARTED` help diagnose latency but do not include PTT release or VAD hangover before `REC_END`, and cannot verify audible onset. Simulation and successful routing are not substitutes for the physical test. With the persistent 16 kHz SAPI worker and readiness caching, warm synthetic host runs took 2.71–3.47 s (1.32–2.02 s STT, 1.36–1.44 s translation, 0.015–0.025 s TTS; down from 4.32 s with ~1.07 s TTS before optimization). If live latency exceeds the 3 s target, consider pulling a smaller local FLM translation model (e.g., `hy-mt3-flash-1.8b-FLM`) or overlapping STT with capture. The 3 s target and live accuracy are not yet verified.

## CI

Hosted GitHub Actions run Windows host tests and Ubuntu RTL simulation. The manual Windows Vivado workflow needs an up-to-date dedicated Windows runner with Node 24 action support, the `vivado` label, and a protected `vivado-build` environment. Run trusted `main` only on that runner; do not route pull requests to it or expose local serial hardware, credentials, or model-service state. CI artifacts are reports/bitstreams, not deployment or hardware verification.
