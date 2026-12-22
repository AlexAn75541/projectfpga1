# `server/__main__.py`

**Source:** [server/\_\_main\_\_.py](../../../server/__main__.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

CLI entry point for the Windows host (`python -m server`, wrapped by `program.cmd` and spawned by the Rust GUI).

## Commands & Flags

| Flag | Description |
|---|---|
| `--ports` (or `ports`) | Lists serial ports without opening them |
| `--doctor` | Read-only check of Python packages, `COM` listing, Lemonade slot limits (`unlimited`), loaded/pinned models, and PowerShell SAPI presence |
| `--warmup` | Preloads and **pins** downloaded local Lemonade FLM models and warms the persistent SAPI worker (`--no-pin` to opt out) |
| `--cli` | Runs the serial bridge in terminal JSON-line mode (no HTTP server) |
| `--watch-stdin` | Stops gracefully when stdin closes (used by `gui/` for clean `COM5` release) |
| `--start` | Runs the serial bridge with the optional loopback-only FastAPI view (`127.0.0.1:8765`) |
| `--port`, `--baud`, `--backend` | Override `COM5`, `921600`, or backend (`local` / `google` / `mock`) |

## How It Works

- Validates `Config.load(...)` and constructs `Pipeline(config, backend)`.
- Never opens `COM5` or runs inference during `--ports`, `--doctor`, or `--warmup`.
- Warms SAPI before starting `--cli`/`--start` and always calls `pipeline.close()` on exit.

## Related

- Used by [../../gui/src/cli.rs](../../../gui/src/cli.rs) and [../scripts/README.md](../scripts/README.md).
