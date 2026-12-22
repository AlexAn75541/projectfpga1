# VoiceBridge Round 1 — agent handoff

For the native Windows handoff, start with [docs/HANDOFF.md](docs/HANDOFF.md). For full FPGA/host expected behavior and the staged verification checklist, see [docs/EXPECTED_BEHAVIOR.md](docs/EXPECTED_BEHAVIOR.md). For visual pin maps, see [docs/WIRING_GUIDE.md](docs/WIRING_GUIDE.md). For competition rules and rubric, see [docs/CHALLENGE_SUMMARY.md](docs/CHALLENGE_SUMMARY.md).

Update **Current state** and **Next steps** before ending every work turn, even if interrupted or blocked. Record what changed, exact checks run and results, what is still unverified, and the next action. Replace stale entries; do not log credentials, transcripts, or recorded audio.

## Project rules

- Work in this project folder. Use the immediate parent only as a read-only reference for the legacy audio demo, wiring, and competition brief (read-only text copies are archived in `reference/demo_vivado/`). Keep generated Vivado outputs under `build/` and Rust build outputs under `gui/target/` out of Git.
- Target Windows 11 and Digilent Basys 3 (`xc7a35tcpg236-1`, 100 MHz). Do not use the empty legacy root `.xpr` as the build source.
- All live audio enters via INMP441 and exits via MAX98357. The Windows host does not use a microphone or speaker. The LCD I²C bus and its pull-ups must remain at 3.3 V.
- `docs/protocol.md` is the FPGA/host interface contract: 921600 8N1, signed 16-bit mono PCM LE at 16 kHz, bounded CRC-framed traffic with turn and sequence IDs. Update both sides and their tests for any protocol change.
- Default inference is local AMD Lemonade / FLM (`whisper-v3-turbo-FLM` + optional `VOICEBRIDGE_TRANSLATION=lemonade` with default `hy-mt3-flash-1.8b-FLM`). Google is explicit opt-in. Keep credentials in process environment variables, never in source, test fixtures, logs, or FPGA images.
- Measure the 3-second goal from physical end of speech to audible speaker output on the Basys 3. `REC_END` to `PLAY_STARTED` is only a digital diagnostic; simulation does not establish the competition score.

## Current state

- **Reorganized & cleaned repo:** Crucial documentation moved into `docs/` (`CHALLENGE_SUMMARY.md`, `EXPECTED_BEHAVIOR.md`, `HANDOFF.md`, `TODO.md`, `WIRING_GUIDE.md`, `protocol.md`); hardware-verified lab demo sources archived read-only in `reference/demo_vivado/` (not compiled by Vivado/sim scripts); disposable residues removed (`build/smoke/`, `xvlog.pb`, `.Xil/`, backup logs, and empty-project cache dirs; original root `project_voicebridge_1.xpr` kept untouched).
- **FPGA RTL & bitstreams:** Vivado 2025.2 XSim (`scripts/sim.ps1`) passed all 4 benches (`tb_audio`, `tb_i2c_lcd`, `tb_transport`, `tb_vad`) after archiving `reference/demo_vivado/`. JC: `build/vivado-jc/voicebridge-jc.bit` (2,192,127 B, +0.613/+0.044 ns). Legacy-JA: `build/vivado-legacy-ja/voicebridge-legacy-ja.bit` (2,192,127 B, +1.112/+0.046 ns, matches `reference/demo_vivado/` lower-JA amp wiring). Both have zero bitgen DRC errors. Full **Vivado GUI Guide** and **Project Structure** added to `README.md`.
- **Host CLI optimizations (`server/`):** Persistent 16 kHz mono PowerShell SAPI worker (eliminates per-turn startup + Python resampling), Lemonade readiness caching (invalidated on POST `SpeechError`), tightened translation prompt (`max_tokens: 160`), `--doctor` slot-limit & loaded/pinned model reporting, `--warmup` preload + pin command (`--no-pin` to opt out; strictly refuses non-downloaded/cloud models), `--watch-stdin` graceful exit for GUI wrappers, and `pipeline_ms` timing metric.
- **FLM model selection & benchmark (Lemonade 2026.51.5, FLM NPU v1.0.15):** `max_models = -1` (unlimited per type) configured in Lemonade; both `whisper-v3-turbo-FLM` and `hy-mt3-flash-1.8b-FLM` are loaded and **pinned** (`pinned: true`) against auto-eviction. Benchmarked `hy-mt3-flash-1.8b-FLM` (default in `server/config.py`, `server/.env.example`, and `gui/src/cli.rs`) vs `nemotron3.5-bolt-e4b-FLM` across 8 diverse Vietnamese sentences:
  - `hy-mt3-flash-1.8b-FLM`: cold load **8.2 s**, avg **321 ms** (min 214, med 343, max 452 ms; 40–46 tok/s; 8/8 `finish_reason=stop`, accurate clean English; coexists with `whisper-v3-turbo-FLM` on NPU).
  - `nemotron3.5-bolt-e4b-FLM` (fallback): cold load **26.5 s**, avg **1,347 ms** (min 1,010, max 1,801 ms; 14–15 tok/s).
  - Warm end-to-end host `Pipeline.run` (`whisper-v3-turbo-FLM` + `hy-mt3-flash-1.8b-FLM` + persistent SAPI): **1,399 ms / 1,358 ms / 1,370 ms** (`~1.04 s` STT, `~0.30–0.35 s` translation, `11–13 ms` TTS), down from the earlier **4.32 s** baseline (~68% reduction). Synthetic host timings only; live acoustic accuracy and ≤3 s physical latency remain open until the board is tested.
- **Native Windows Rust GUI (`gui/`, launcher `gui.cmd`):** Pure native desktop control panel using `eframe`/`egui` (`glow`) with **zero HTML/browser/WebView**; manages `--ports`, `--doctor`, `--warmup`, and live `--cli --watch-stdin` sessions with Unicode Vietnamese rendering (`Segoe UI`), color-coded `pipeline_ms`, and in-memory turn history.
- **Verification & repo sync:** `server/tests` (**23/23** OK), `compileall`, `pip check`, `gui` `cargo test` (**4/4** OK) & `cargo build --release`, `program.cmd --doctor`, `program.cmd --warmup`, Markdown link check, and `git diff --check` verified. Source repo `AlexAn75541/voicebridge-round-1` (`PRIVATE`); native `gh` has no `GH_TOKEN` by design.

## Next steps

1. When the Basys 3 hardware is available, physically confirm the MAX98357A Pmod header (`jc` vs `legacy-ja` — note `reference/demo_vivado/` wired lower JA), 3.3 V LCD I²C pull-ups on JB1/JB2, and external 5 V amp power / SD/EN voltage.
2. In Windows Device Manager, set `COM5` USB Serial Port **Latency Timer** from `16` ms to `2` ms.
3. Program the matching bitstream via **Vivado GUI Hardware Manager** (opening `build\vivado-jc\project\project_voicebridge_1.xpr` or `build\vivado-legacy-ja\project\project_voicebridge_1.xpr`, never the empty root `.xpr`) or `scripts\program.ps1 -Wiring <jc|legacy-ja>`.
4. Run `.\gui.cmd` (or `.\program.cmd --warmup` + `.\program.cmd --cli`) with `VOICEBRIDGE_TRANSLATION=lemonade` and follow [docs/EXPECTED_BEHAVIOR.md](docs/EXPECTED_BEHAVIOR.md) Stages D–F (mock test → live PTT/Auto-VAD/LCD/recovery → 5-sentence physical EOS → speaker onset timing).
