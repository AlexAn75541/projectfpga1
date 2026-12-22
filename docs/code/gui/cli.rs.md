# `gui/src/cli.rs`

**Source:** [gui/src/cli.rs](../../../gui/src/cli.rs) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Subprocess and IPC layer that locates the project root, builds `python -m server` commands, runs one-shot diagnostics, and manages live `--cli --watch-stdin` sessions.

## Key Symbols

| Symbol | Role |
|---|---|
| `SessionConfig` | Configuration passed as CLI flags & `VOICEBRIDGE_*` env vars (defaults to `COM5`, `921600`, `local`, `lemonade`, `hy-mt3-flash-1.8b-FLM`) |
| `StateSnapshot` | Serde model matching `server/bridge.py`'s JSON snapshot |
| `PortEntry` / `parse_ports()` | Parses `program.cmd --ports` tab-delimited output |
| `run_one_shot()` | Runs `--ports`, `--doctor`, or `--warmup` off the UI thread and sends `CliEvent` back |
| `LiveSession` | Spawns `--cli --watch-stdin` with piped stdin/stdout/stderr (`CREATE_NO_WINDOW` on Windows) |

## Lifecycle & Safety

- Closes the child's `stdin` pipe on **Stop** or `Drop` (window close) so `--watch-stdin` aborts cleanly and releases `COM5` before falling back to `kill()`.
- Passes `GOOGLE_CLOUD_ACCESS_TOKEN` and `GOOGLE_CLOUD_QUOTA_PROJECT` **only** when `backend == "google"`.

## Verification

- 4 unit tests inside `#[cfg(test)]`: `parses_ports_output`, `deserializes_unicode_snapshot`, `builds_command_with_expected_args_and_env`, `finds_project_root_from_gui_crate`.
- Run: `cargo test --manifest-path gui\Cargo.toml`
