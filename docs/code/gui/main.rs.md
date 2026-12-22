# `gui/src/main.rs`

**Source:** [gui/src/main.rs](../../../gui/src/main.rs) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Rust 2024 entry point connecting the Slint **Material Design 3** `MainWindow` ([main.slint.md](main.slint.md)) to the CLI process manager ([cli.rs.md](cli.rs.md)) with event-driven updates (0% idle CPU).

## Key Design Decisions

- **Safety:** `#![deny(unsafe_code)]` at crate root; Slint's generated `include_modules!()` is isolated inside `#[allow(unsafe_code, ...)] mod ui` so 100% of handwritten code stays safe Rust.
- **No panics in runtime code:** Zero `.unwrap()`, `.expect()`, or `panic!()` outside tests (enforced by Clippy lints in `gui/Cargo.toml`).
- **Event-driven UI updates:** Background threads send `CliEvent` over `std::sync::mpsc` and wake the UI thread via `slint::invoke_from_event_loop` (no busy polling timers).
- **Auto Connect UX:** Marks detected Basys 3 ports with `[FPGA]`, displays the match reason, and switches to **Manual COM** automatically when an explicit **Auto Connect** scan finds no Basys 3.
- **Clean shutdown:** Stops any active `LiveSession` cleanly after `win.run()` returns so `COM5` is always released.

## Related

- UI definition: [main.slint.md](main.slint.md) · Subprocess layer: [cli.rs.md](cli.rs.md) · Usage: [../../../gui/README.md](../../../gui/README.md).
