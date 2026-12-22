# projectfpga1 Native Rust GUI (Slint + Material Design 3)

Lightweight native Windows desktop control panel built with **Rust 2024 + Slint 1.19 + Material Design 3** — **zero HTML, zero browser, zero WebView, and 0% idle CPU** (event-driven updates via `slint::invoke_from_event_loop`).

It manages the Python host CLI (`server/__main__.py`) directly with JSON-line streaming (`--cli --watch-stdin`) and releases `COM5` cleanly on Stop or window close.

## Highlights

- **Material Design 3 UI:** Vendored MIT-licensed `material-1.1.0/` components (`ElevatedCard`, `FilledCard`, `OutlinedCard`, `FilledButton`, `TonalButton`, `OutlineButton`, `SegmentedButton`, `DropDownMenu`, `TextField`, `Switch`, `LinearProgressIndicator`) with live **Dark / Light theme toggle**.
- **Event-driven & lightweight:** Compiled with `opt-level = "s"`, `lto = "thin"`, `codegen-units = 1`, `strip = "symbols"`, `panic = "abort"`, using `femtovg` + `software` fallback (no Chromium, no WebView2, no Skia).
- **Safe Rust 2024:** Handwritten code enforces `deny(unsafe_code)`, strict Clippy lints (`all`, `pedantic`, `unwrap_used`, `expect_used`, `panic`), and typed enums (`PortMode`, `Backend`, `Direction`, `LemonadeStartup`, `TtsEngine`).
- **Full CLI integration:** **Auto Connect** (`--ports` + auto-detection with fallback to **Manual COM**), **VI ↔ EN** direction switch, **Lemonade-only** translation with startup flag tuning (**Auto / As-Is / Custom**), **Load / Unload** model memory controls (`Load All`, `Unload All`, `Load/Unload STT`, `Load/Unload TR`), **Doctor** (`--doctor`), **Warmup** (`--warmup`), **Verbose debug → `logs/`** (`--debug`), and **Start / Stop Session** (`--cli --watch-stdin`).
- **Privacy & security:** Google OAuth token is password-masked, held in RAM only, and stripped unless `Google` backend is explicitly selected. Turn history stays in memory only.

## Build, test, lint, and run (Windows)

```powershell
# Run from Visual Studio Developer PowerShell (or after calling vcvars64.bat):
cargo test --manifest-path gui\Cargo.toml
cargo clippy --manifest-path gui\Cargo.toml --all-targets -- -D warnings
cargo build --manifest-path gui\Cargo.toml --release

# Launch the compiled binary:
.\gui.cmd
```

> Vivado synthesis, implementation, bitstream generation, and board programming are done interactively in **Vivado GUI** — see the [Vivado GUI Guide](../README.md#vivado-gui-guide).
