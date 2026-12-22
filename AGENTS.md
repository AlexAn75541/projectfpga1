# VoiceBridge Round 1 — agent handoff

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
- Vivado 2025.2 at `C:\AMDDesignTools\2025.2\Vivado\bin\vivado.bat`: `scripts/sim.ps1` and Icarus `bash scripts/sim.sh` each passed all four benches after pipelining the VAD. JC build produced `build/vivado-jc/voicebridge-jc.bit`: worst setup +0.613 ns, worst hold +0.044 ns, bitgen DRC zero errors. Legacy-JA build is in progress; see WSL `/tmp/voicebridge-tuned-build.log`. These are internal timing checks, not a measurement at the wired peripherals.
- Native Windows Python `-X utf8 -B -m unittest discover -s server/tests -q`: 21 tests passed; `pip check` clean. Windows `.\program --ports` sees COM5, and `--doctor` passes with local FLM translation enabled. The loopback dashboard was checked in Edge with mock data. Read-only JTAG enumeration found `xc7a35t`; no programming, live capture, or speaker playback yet.
- Lemonade 2026.51.5 with FLM NPU 1.0.15: Whisper and Nemotron downloaded. Local synthetic WAV → FLM STT → FLM translation → Windows SAPI produced 95,330 PCM bytes. Warm stage timings were 1.76 s STT, 1.44 s translation, 1.07 s TTS (4.32 s host pipeline, versus 54.81 s on the earlier cold/unoptimized run). The recognizer misheard the test's second clause. These are not acoustic measurements; the ≤3 s target and live accuracy remain open. Reusing the default CA trust store removed about 1.5 s startup cost per HTTP request without disabling verification.
- Git `main` initialized and source staged; no remote or upload. `git diff --cached --check`, staged filename checks, and a credential-pattern scan passed. Generated/legacy files, audio, env secrets and build artifacts are not staged.

## Next steps

1. Check the legacy-JA route/DRC/bitstream and record its exact results. Keep local bitstreams ignored.
2. Confirm the private GitHub owner/repo, commit the reviewed sources and verify hosted CI. Use the optional Vivado workflow only on a trusted dedicated runner.
3. Confirm the amp's actual header and 3.3 V compatibility for all signal pins before programming the correct image. Check capture, playback, LCD, both talk modes and fault recovery on the board. Measure five fresh acoustic turns; if still slow, compare a prewarmed TTS process or resident local TTS before changing the UART/FPGA protocol.
