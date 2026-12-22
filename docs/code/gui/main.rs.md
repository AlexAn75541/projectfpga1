# `gui/src/main.rs`

**Source:** [gui/src/main.rs](../../../gui/src/main.rs) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Native Windows desktop control panel built with **Rust + `eframe`/`egui` (`glow`)** — zero HTML, zero browser, and zero WebView.

## Key Components

| Item | Role |
|---|---|
| `VoiceBridgeApp` | Holds config, detected COM ports, active `LiveSession`, latest `StateSnapshot`, in-memory turn history (max 30), and CLI log buffer (max 300) |
| `install_unicode_font()` | Loads `C:\Windows\Fonts\segoeui.ttf` (fallback `arial.ttf`) so Vietnamese diacritics render cleanly |
| `TIMING_LABELS` | Maps `capture_ms`, `stt_ms`, `translation_ms`, `tts_ms`, `pipeline_ms`, `rec_end_to_play_started_ms`, `rec_end_to_play_end_ack_ms` |

## UI Layout

- **Top bar:** Connection/phase/turn badge, **Refresh Ports**, **Doctor**, **Warmup Models**, **Start / Stop Session**.
- **Left sidebar:** Serial port dropdown, baud, backend (`local` / `mock` / `google`), translation mode, model IDs, TTS engine/voice, RAM-only password-masked Google fields when `google` is selected (locked while running).
- **Center panel:** Error banner, large Vietnamese **Transcript** & English **Speech Output**, color-coded `pipeline_ms` timings grid (green ≤ 2.6 s, amber ≤ 3.0 s, red > 3.0 s), and in-memory turn history.
- **Bottom panel:** Collapsible live CLI log console.

## Related

- Backend bridge: [cli.rs.md](cli.rs.md) · Usage: [../../../gui/README.md](../../../gui/README.md).
