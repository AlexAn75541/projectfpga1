# VoiceBridge completion checklist

Use [../AGENTS.md](../AGENTS.md) for the current handoff. Check an item only after its verification passes. Keep live-hardware results separate from simulation and compilation.

## FPGA, host, and documentation

- [x] Lock UART protocol, pin-profile design, and Windows/Vivado tool paths.
- [x] Pass standalone native XSim audio and LCD benches and Windows Python protocol tests.
- [x] Implement integrated Basys 3 recording, bounded UART turns, PTT/Auto-VAD, playback, LCD, and both pin profiles.
- [x] Implement the Windows launcher, FLM Whisper, labeled placeholder, local TTS, opt-in FLM translation and Google, and local dashboard.
- [x] Validate Windows launcher diagnostics and 23 host tests without opening the board port or using cloud credentials.
- [x] Format host `LCD_TEXT` as ordered `IN: <input> | OUT: <output>` (≤ 192 ASCII bytes with fair truncation; TTS speaks English output only; configurable via `VOICEBRIDGE_SCREEN_FORMAT=both|output`).
- [x] Optimize host speech latency (`hy-mt3-flash-1.8b-FLM` avg 321 ms + persistent 16 kHz SAPI 11–13 ms + `--warmup` + `pipeline_ms`); warm synthetic host pipeline: **1.36–1.40 s** (down from 4.32 s).
- [x] Build & test native Windows Rust desktop GUI (`gui/`, launcher `gui.cmd`, zero HTML/WebView).
- [x] Reorganize documentation into `docs/`, archive verified lab demo read-only in `reference/demo_vivado/`, clean workspace/build residues, and add Vivado GUI guide + project structure to `README.md`.
- [x] Pass all four RTL benches with Windows XSim and local Linux Icarus.
- [x] Generate JC bitstream and confirm worst setup +0.613 ns, worst hold +0.044 ns, and zero DRC errors at bitgen.
- [x] Generate legacy-JA bitstream and confirm worst setup +1.112 ns, worst hold +0.046 ns, and zero DRC errors at bitgen.
- [x] Document exact wiring, start/debug, model provisioning, Vivado build, and test instructions.

## Live validation and publication

- [ ] Confirm the chosen physical pinout; program and exercise the Basys 3 (record/play, LCD, PTT/Auto, and recovery).
- [ ] Identify the physical screen module once hardware arrives (LCD1602 I²C `0x27` vs `0x3F`, LCD2004 I²C, SSD1306 128×64 OLED I²C `0x3C`, or SPI TFT) and verify 3.3 V compatibility.
- [ ] Wire the confirmed screen to **Pmod JB** per [WIRING_GUIDE.md](WIRING_GUIDE.md); if not LCD1602 `0x27`, adjust `I2C_ADDR` or swap only the display driver behind `fpga/top.sv`'s `text_*` bus and rebuild in Vivado GUI.
- [ ] Confirm on the physical screen that both input and output text display cleanly in order (`IN:` → `OUT:`).
- [x] Smoke-test real FLM Whisper, FLM chat translation and SAPI WAV-to-PCM on Windows using ignored synthetic audio. Warm run: 4.32 s on the host; the transcript was not fully accurate. No live or contest result implied.
- [ ] Verify live Vietnamese recognition and English output, and record five end-of-speech to audible-onset measurements. Average target: ≤3 s.
- [x] Check staged files for credential patterns, recordings, and generated/legacy artifacts.
- [x] Publish reviewed sources to private `AlexAn75541/voicebridge-round-1`.
- [x] Verify both hosted jobs on the current workflow revision: [run 51028450259](https://github.com/AlexAn75541/voicebridge-round-1/actions/runs/51028450259).
- [x] Write the native Windows [Antigravity handoff](HANDOFF.md). The separate manual Vivado workflow needs a trusted dedicated runner; both profiles passed native Windows Vivado locally.
