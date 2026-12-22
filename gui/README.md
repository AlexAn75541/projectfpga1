# VoiceBridge Native Rust GUI

Pure native Windows desktop control panel built with **Rust + `eframe`/`egui` (`glow`)** — **zero HTML, zero browser, zero WebView**.

It spawns and manages the existing Python CLI (`server/__main__.py`) directly with JSON-line streaming (`--cli --watch-stdin`) and releases `COM5` cleanly on Stop or window close.

## Features

- **No web stack:** renders directly via native OpenGL window (`eframe` + `glow`).
- **Full CLI integration:** `Refresh Ports` (`--ports`), `Doctor` (`--doctor`), `Warmup Models` (`--warmup`), and `Start / Stop Session` (`--cli --watch-stdin`).
- **Unicode Vietnamese support:** loads Windows `Segoe UI` (fallback `Arial`) so Vietnamese diacritics render cleanly.
- **Live diagnostics:** transcript, English output, `capture_ms`, `stt_ms`, `translation_ms`, `tts_ms`, color-coded `pipeline_ms` (vs 3,000 ms target), `REC_END → PLAY_STARTED`, `REC_END → PLAY_END ACK`, parser discards, and in-memory turn history (nothing written to disk).
- **Safe credential handling:** Google OAuth token is password-masked, kept in RAM only, and passed only when `google` backend is explicitly selected.

## Build, test, and run (Windows)

```powershell
# From the project root:
cargo test --manifest-path gui\Cargo.toml
cargo build --manifest-path gui\Cargo.toml --release
.\gui.cmd
```

> **Note on MSVC linker:** If `scoop`'s `uutils` `link.exe` shadows Visual Studio's `link.exe` on `PATH`, run from a Visual Studio Developer PowerShell or set `CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER` to your MSVC `Hostx64\x64\link.exe`.

> Vivado synthesis, implementation, bitstream generation, and board programming are done interactively in **Vivado GUI** — see the [Vivado GUI Guide](../README.md#vivado-gui-guide).
