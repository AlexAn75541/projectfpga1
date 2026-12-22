# VoiceBridge Round 1 — agent handoff

For the native Windows Antigravity handoff, start with [HANDOFF.md](HANDOFF.md). For full FPGA/host expected behavior and the staged verification checklist, see [EXPECTED_BEHAVIOR.md](EXPECTED_BEHAVIOR.md).

Update **Current state** and **Next steps** before ending every work turn, even if interrupted or blocked. Record what changed, exact checks run and results, what is still unverified, and the next action. Replace stale entries; do not log credentials, transcripts, or recorded audio.

## Project rules

- Work in this project folder. Use the immediate parent only as a read-only reference for the legacy audio demo, wiring, and competition brief. Keep generated Vivado outputs under `build/` and out of Git.
- Target Windows 11 and Digilent Basys 3 (`xc7a35tcpg236-1`, 100 MHz). Use native Windows Vivado/XSim from PowerShell, including when invoked from WSL. Do not use the empty legacy `.xpr` as the build source.
- All live audio enters via INMP441 and exits via MAX98357. The Windows host does not use a microphone or speaker. The LCD I²C bus and its pull-ups must remain at 3.3 V.
- `docs/protocol.md` is the FPGA/host interface contract: 921600 8N1, signed 16-bit mono PCM LE at 16 kHz, bounded CRC-framed traffic with turn and sequence IDs. Update both sides and their tests for any protocol change.
- Default inference is local AMD Lemonade / FLM Whisper with a labeled source echo. Select `VOICEBRIDGE_TRANSLATION=lemonade` for local Vietnamese → English. Google is explicit opt-in. Keep credentials in process environment variables, never in source, test fixtures, logs, or FPGA images.
- Measure the 3-second goal from physical end of speech to audible speaker output on the Basys 3. `REC_END` to `PLAY_STARTED` is only a digital diagnostic; simulation does not establish the competition score.

## Current state

- FPGA, LCD, UART bridge, Windows host, local dashboard, both XDC profiles and opt-in local/cloud speech adapters are implemented. Refer to `README.md`, `server/README.md`, and `todo.md`. The original empty `.xpr` and the parent demo were not modified.
- Vivado 2025.2 at `C:\AMDDesignTools\2025.2\Vivado\bin\vivado.bat`: `scripts/sim.ps1` and `bash scripts/sim.sh` (Icarus) each passed all four benches after pipelining the VAD. JC: `build/vivado-jc/voicebridge-jc.bit` (2,192,127 B), worst setup/hold +0.613/+0.044 ns, 1165 LUTs. Legacy-JA: `build/vivado-legacy-ja/voicebridge-legacy-ja.bit` (2,192,127 B), +1.112/+0.046 ns, 1169 LUTs. Both: 907 registers, 1 BRAM tile, zero bitgen DRC errors. These are internal timing checks, not a measurement at the wired peripherals.
- Host speech optimizations (`server/speech.py`, `server/__main__.py`, `server/tests/test_speech.py`): `server/speech.py` now uses a reusable persistent PowerShell SAPI worker outputting 16 kHz mono PCM16 directly (eliminating per-turn PowerShell startup and Python resampling), caches Lemonade model/system readiness per model/feature (invalidated on POST `SpeechError`), and tightens the translation prompt (`max_tokens: 160`); `server/__main__.py` reports currently loaded Lemonade models in `--doctor` and warms/closes the SAPI worker for `--start`/`--cli`.
- Added `scripts/program.ps1`: refuses to program unless `-Wiring jc` or `-Wiring legacy-ja` is explicitly supplied, and runs Vivado from `%TEMP%` so no stray logs land in the repo. Read-only `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\program.ps1 -ListOnly` detected `xc7a35t_0` on `Digilent/210183C09F67A` without programming.
- Native Windows verification: Python `-X utf8 -B -m unittest discover -s server/tests -v` passed **22/22** tests (1.07 s); `compileall -q server` passed; `pip check` clean; `program.cmd --ports` lists `COM5`; `program.cmd --doctor` exits 0 with local FLM translation enabled (and now shows loaded model state). FTDI `LatencyTimer` on `COM5` is currently `16` ms in the registry (still needs Device Manager change to `2` ms).
- Lemonade 2026.51.5 with FLM NPU 1.0.15: `whisper-v3-turbo-FLM` and `nemotron3.5-bolt-e4b-FLM` downloaded and warmed/loaded (cold load ~23.3 s STT, ~67.0 s translation). Optimized warm in-memory `Pipeline.run` timings: run 1 **2.71 s** total (1.32 s STT, 1.36 s translation, 0.025 s TTS), run 2 **3.47 s** total (2.02 s STT, 1.44 s translation, 0.015 s TTS), down from the earlier 4.32 s warm run (TTS dropped from ~1.07 s to 15–65 ms). Two direct warm VI→EN+TTS samples took 1.33 s / 1.51 s translate and 0.065 s / 0.044 s TTS. Optional download of smaller `hy-mt3-flash-1.8b-FLM` was stopped per user request and its partial cache removed. These are synthetic host timings, not acoustic competition scores; live accuracy and ≤3 s physical latency remain open.
- Source repo `AlexAn75541/voicebridge-round-1` (`PRIVATE`): both hosted jobs passed at `419e666` in run `51028450259`. Added `EXPECTED_BEHAVIOR.md` and cross-linked it from `AGENTS.md`, `HANDOFF.md`, and `README.md`. Native `gh` has no `GH_TOKEN` (by design; do not copy WSL credentials).

## Next steps

1. Physically confirm the MAX98357 Pmod header (`jc` vs `legacy-ja`), 3.3 V LCD I²C pull-ups, and external 5 V amp power / SD/EN voltage before programming.
2. In Windows Device Manager, set `COM5` USB Serial Port **Latency Timer** from `16` ms to `2` ms (Ports → USB Serial Port → Properties → Port Settings → Advanced).
3. Program the confirmed image with `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\program.ps1 -Wiring <jc|legacy-ja>`, start the host with local FLM translation enabled (`.\program.cmd --start`), and verify capture, playback, LCD, both talk modes (PTT/Auto-VAD), and fault recovery on the board.
4. Measure five fresh Vietnamese sentences from physical end-of-speech to audible speaker onset. If live latency exceeds ≤3 s (translation currently takes ~1.3–1.5 s), evaluate a smaller local FLM translation model (e.g., `hy-mt3-flash-1.8b-FLM`) or overlap STT with streamed capture.
