# Documentation Hub

Everything for **VoiceBridge Round 1** lives here — organized into **Guides** and a simple **Per-File Code Reference**.

## Guides

| Document | Description |
|---|---|
| [CHALLENGE_SUMMARY.md](CHALLENGE_SUMMARY.md) | Official Round 1 rules, scoring rubric (100 + 5 bonus), and hardware kit list |
| [WIRING_GUIDE.md](WIRING_GUIDE.md) | Visual 2×6 Pmod header diagrams, Mermaid power diagram, and pin-by-pin tables |
| [EXPECTED_BEHAVIOR.md](EXPECTED_BEHAVIOR.md) | Controls, `LD0–LD4` truth table, fault codes, and Stages A–F verification checklist |
| [HANDOFF.md](HANDOFF.md) | Verified Windows status, benchmark summary, and bring-up steps |
| [protocol.md](protocol.md) | Locked UART frame format (`921600 8N1`, CRC-16) and golden frames |
| [TODO.md](TODO.md) | Project completion checklist |

## Code Reference

One short, readable Markdown page per source file — grouped by module:

- **[code/README.md](code/README.md)** — Full index of every FPGA, host server, Rust GUI, and script file
  - `code/fpga/` — Verilog / SystemVerilog RTL, XDC constraints, and testbenches
  - `code/server/` — Python 3.14 serial bridge, speech pipeline, config, and tests
  - `code/gui/` — Native Windows Rust (`eframe`/`egui`) desktop control panel
  - `code/scripts/` — Build, simulation, JTAG helper, and launcher scripts

## Related Folders

- [../README.md](../README.md) — Main project overview, quick start, and Vivado GUI guide
- [../gui/README.md](../gui/README.md) — Rust GUI build & run notes
- [../server/README.md](../server/README.md) — Host CLI configuration & recovery notes
- [../reference/demo_vivado/README.md](../reference/demo_vivado/README.md) — Hardware-verified lab demo archive (read-only)
