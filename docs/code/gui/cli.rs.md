# `gui/src/cli.rs`

**Source:** [gui/src/cli.rs](../../../gui/src/cli.rs) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Strongly typed Rust 2024 subprocess and IPC layer that locates the project root, builds `python -m server` commands, runs one-shot diagnostics, and manages live `--cli --watch-stdin` sessions.

## Key Symbols

| Symbol | Role |
|---|---|
| `CliError` | Explicit error enum (`MissingProjectRoot`, `Spawn(io::Error)`) implementing `Display` + `Error` |
| `PortMode` / `Backend` / `Direction` / `LemonadeStartup` / `TtsEngine` | Typed enums converting UI segment/dropdown indices into exact CLI values (`VI → EN` / `EN → VI`, Lemonade startup `Auto` / `As-Is` / `Custom`) |
| `SessionConfig` | Defaults to `PortMode::Auto` (with `COM5` fallback), `921600`, `Backend::Local`, `Direction::ViToEn`, `LemonadeStartup::Auto`, `hy-mt3-flash-1.8b-FLM`, `debug_verbose: false` |
| `StateSnapshot` | Serde model matching `server/bridge.py`'s JSON snapshot |
| `run_one_shot()` / `refresh_model_status()` | Runs `--ports`, `--doctor`, `--warmup`, `--load-model`, `--unload-model`, and silent `--model-status` checks off the UI thread |
| `LiveSession` | Spawns `--cli --watch-stdin` with piped stdin/stdout/stderr (`CREATE_NO_WINDOW` on Windows) |

## Lifecycle & Safety

- Closes the child's `stdin` pipe on **Stop** or `Drop` so `--watch-stdin` aborts cleanly and releases `COM5` before falling back to `kill()`.
- Strips `GOOGLE_CLOUD_ACCESS_TOKEN` and `GOOGLE_CLOUD_QUOTA_PROJECT` unless `backend == Backend::Google`.

## Verification

- 4 unit tests inside `#[cfg(test)]`: `parses_ports_output`, `deserializes_unicode_snapshot`, `builds_command_with_typed_enums_and_no_token_leak`, `finds_project_root_from_gui_crate`.
