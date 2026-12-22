# `server/__main__.py`

**Source:** [server/\_\_main\_\_.py](../../../server/__main__.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

CLI entry point for the Windows host (`python -m server`, wrapped by `program.cmd` and spawned by the Rust GUI).

## Commands & Flags

| Flag | Description |
|---|---|
| `--ports` (or `ports`) | Lists serial ports without opening them (marks auto-detected FPGA port with `fpga` + reason; supports `--json`) |
| `--devices` (or `devices`) | Lists connected serial COM **and** Windows USB/FPGA PnP devices without opening ports (supports `--json` and `--debug`) |
| `--doctor` | Read-only check of Python packages, `auto`/manual `COM` resolution, Lemonade slot limits (`unlimited`), loaded/pinned models, and PowerShell SAPI presence |
| `--warmup` | Preloads and **pins** downloaded local Lemonade FLM models and warms the persistent SAPI worker (`--no-pin` to opt out) |
| `--load-model [all\|stt\|translation\|tts]` | Loads Lemonade model(s) using the selected startup flags |
| `--unload-model [all\|stt\|translation\|tts]` | Unloads Lemonade model(s) from memory |
| `--model-status` | Prints JSON loaded status for the configured STT and translation models |
| `--cli` | Runs the serial bridge in terminal JSON-line mode (no HTTP server) |
| `--watch-stdin` | Stops gracefully when stdin closes (used by `gui/` for clean `COM` release) |
| `--start` | Runs the serial bridge with the optional loopback-only FastAPI view (`127.0.0.1:8765`) |
| `--direction` | Translation direction: `vi-en` (VI→EN) or `en-vi` (EN→VI) |
| `--lemonade-startup`, `--lemonade-ctx-size`, `--lemonade-flm-args`, `--lemonade-save-options`, `--no-pin` | Tune Lemonade model startup flags (`auto`, `asis`, or `custom`) |
| `--port`, `--fallback-port`, `--auto-connect`, `--baud`, `--backend` | Choose `auto` (default) or explicit `COMx`, optional fallback port, baud rate, or backend (`local` / `google` / `mock`) |
| `--debug` (`-v`, `--verbose`), `--log-dir`, `--log-file` | Enable verbose `DEBUG` tracing to `stderr` and flushed log files under `logs/` (secret-redacted) |

## How It Works

- Validates `Config.load(...)` and constructs `Pipeline(config, backend)`.
- Never opens `COM5` or runs inference during `--ports`, `--doctor`, or `--warmup`.
- Warms SAPI before starting `--cli`/`--start` and always calls `pipeline.close()` on exit.

## Related

- Used by [../../gui/src/cli.rs](../../../gui/src/cli.rs) and [../scripts/README.md](../scripts/README.md).
