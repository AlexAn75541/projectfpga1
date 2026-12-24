# projectfpga1 — agent handoff

For the native Windows handoff, start with [docs/HANDOFF.md](docs/HANDOFF.md). For full FPGA/host expected behavior and the staged verification checklist, see [docs/EXPECTED_BEHAVIOR.md](docs/EXPECTED_BEHAVIOR.md). For visual pin maps, see [docs/WIRING_GUIDE.md](docs/WIRING_GUIDE.md). For competition rules and rubric, see [docs/CHALLENGE_SUMMARY.md](docs/CHALLENGE_SUMMARY.md).

Update **Current state** and **Next steps** before ending every work turn, even if interrupted or blocked. Record what changed, exact checks run and results, what is still unverified, and the next action. Replace stale entries; do not log credentials, transcripts, or recorded audio.

## Project rules

- Work in this project folder. Use the immediate parent only as a read-only reference for the legacy audio demo, wiring, and competition brief (read-only text copies are archived in `reference/demo_vivado/`). Keep generated Vivado outputs under `build/` and Rust build outputs under `gui/target/` out of Git.
- Target Windows 11 and Digilent Basys 3 (`xc7a35tcpg236-1`, 100 MHz). Do not use the empty legacy root `.xpr` as the build source.
- All live audio enters via INMP441 and exits via MAX98357. The Windows host does not use a microphone or speaker. The LCD I²C bus and its pull-ups must remain at 3.3 V.
- `docs/protocol.md` is the FPGA/host interface contract: 921600 8N1, signed 16-bit mono PCM LE at 16 kHz, bounded CRC-framed traffic with turn and sequence IDs. Update both sides and their tests for any protocol change.
- Default inference is local AMD Lemonade / FLM (`whisper-v3-turbo-FLM` + optional `PROJECTFPGA1_TRANSLATION=lemonade` with default `hy-mt3-flash-1.8b-FLM`). Google is explicit opt-in. Keep credentials in process environment variables, never in source, test fixtures, logs, or FPGA images.
- Measure the 3-second goal from physical end of speech to audible speaker output on the Basys 3. `REC_END` to `PLAY_STARTED` is only a digital diagnostic; simulation does not establish the competition score.

## Current state

- **Reorganized & cleaned repo:** Crucial documentation moved into `docs/` (`README.md`, `CHALLENGE_SUMMARY.md`, `EXPECTED_BEHAVIOR.md`, `HANDOFF.md`, `TODO.md`, `WIRING_GUIDE.md`, `protocol.md`) with simple per-file docs under `docs/code/` (`fpga/`, `server/`, `gui/`, `scripts/`); `README.md` remade in popular open-source layout with **Vivado GUI Guide**, **Benchmarks**, and **Documentation** index; hardware-verified lab demo sources archived read-only in `reference/demo_vivado/` (not compiled by Vivado/sim scripts); disposable residues removed (`build/smoke/`, `xvlog.pb`, `.Xil/`, backup logs, and empty-project cache dirs; original root `project_projectfpga1_1.xpr` kept untouched).
- **FPGA RTL, hardware probe & bitstreams (LIVE ON BASYS 3):**
  - Hardware probe (`build/hw-probe/probe.bit` on `xc7a35t_0`, read live from `COM6 @ 921600`) confirmed physical `jc` wiring: `SCL=1 SDA=1` (3.3 V pull-ups healthy), **`NORM=27(1) SWAP=00(0)`** (PCF8574 LCD1602 ACKs at `0x27` on `JB1=SCL, JB2=SDA`), `MIC=09DD` (INMP441 live on `JA1–JA6`), `SW0=0 BTNC=0 BTNU=0`, and MAX98357A on `JC1–JC5` (3.3 V bench PSU).
  - Updated RTL: pipelined `fpga/vb_vu_meter.sv` (`LD5`–`LD10` mic VU, `LD11`–`LD15` speaker VU), `0x27`/`0x3F` auto-probing + 25 kHz SCL + `BOOT_BANNER` (`projectfpga1` / `Ready: PTT/Auto`) in `fpga/i2c_lcd.v` + `fpga/top.sv`, and extended `fpga/vb_session.sv` + `docs/protocol.md` with **PTT 1 s warmup** (`WARMUP_START` `0x07`), **host mode override** (`SET_MODE` `0x15` for live PTT / Autonomous Auto-VAD), **post-playback Auto-VAD cooldown** (`400 ms`), and **Speaker Replay** (`BTNR` `T17` → `REPLAY_REQ` `0x08`, host `PLAY_START` `0x16`).
  - Vivado 2025.2 XSim (`scripts/sim.ps1`): **4/4 PASS** (`tb_audio`, `tb_i2c_lcd`, `tb_transport`, `tb_vad`).
  - Built `build/vivado-jc/projectfpga1-jc.bit`: WNS `+0.377 ns`, WHS `+0.063 ns`, `1,210` LUT logic / `192` LUTRAM / `1,069` FF / `1` BRAM, 0 DRC errors, 0 critical warnings.
- **Host CLI, DSP & GUI (`server/`, `gui/`, `docs/`):** Added vectorized MMSE-STFT voice isolation (`server/audio_dsp.py`, `numpy`, **30 ms** for 1.5 s audio, ON by default with live GUI toggle), persistent keep-alive HTTP/1.1 asyncio runner (`server/speech.py`, `max_tokens=120`, clean cancellation wait via `coro_started`/`finished` events), PTT-only faulty-recording guard (`server/speech.py`, `server/bridge.py`: detects `"Hãy subscribe cho..."` / `"Ghiền Mì Gõ"` silence hallucinations, mutes audio, displays `FAULTY` / `RECORDINGS!!!` on the 16×2 LCD, flags the GUI notice banner for re-recording, and preserves `last_replay`), 5 ms UART poll (`server/bridge.py`) + 50 ms GUI poll (`server/__main__.py`), 2-line `{SRC}: ...` / `{DST}: ...` 16×2 LCD formatting (`server/speech.py`, `preserve_spaces=True`), **PTT (1s) / Autonomous** mode toggle, **Replay Speaker** button, and bolder **Expected LCD Output (16×2)** preview (`gui/ui/main.slint`, `gui/src/cli.rs`, `gui/src/main.rs`). Added [docs/QUICK_WIRING_LEGO.md](docs/QUICK_WIRING_LEGO.md) linked in `README.md`. All **42/42** Python tests, `compileall`, **4/4** Rust tests, `cargo clippy --all-targets -- -D warnings`, and release build pass.

## Next steps

1. Physically test on the flashed Basys 3 (`COM6`, GUI open): click **Start Session** in the GUI, test **PTT (1s)** mode (hold `BTNC` 1 s warmup → speak → release), **Autonomous** mode (no button press needed, just speak), **Voice isolation** toggle, and **Replay Speaker** (`GUI button` or `BTNR`).
2. Visually confirm on hardware: `LD3` OFF + `projectfpga1 / Ready: PTT/Auto` boot banner on the LCD1602 (turn the blue contrast screw on the backpack if faint at 3.3 V; HD44780 CGROM has no software bold flag — optionally move LCD to 5 V via the 5 V↔3.3 V converter for darker contrast), `LD5`–`LD10` mic VU + `LD11`–`LD15` speaker VU, audible output from MAX98357A, and matching 2-line text in the GUI's **Expected LCD Output (16×2)** card.
3. In Windows Device Manager, set `COM6` USB Serial Port **Latency Timer** from `16` ms to `2` ms (currently 16 ms per ACK in logs).
4. Once live test passes, commit & push all updates to `origin/main`.
