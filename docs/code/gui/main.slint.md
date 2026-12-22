# `gui/ui/main.slint`

**Source:** [gui/ui/main.slint](../../../gui/ui/main.slint) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Declarative **Material Design 3** UI layout built on the vendored MIT-licensed Slint library (`gui/material-1.1.0/`). Compiled at build time by [build.rs](../../../gui/build.rs) — zero HTML, CSS, or WebView.

## Key Sections & Exported Types

| Item | Description |
|---|---|
| `TurnItem` | Struct for completed in-memory turns (`turn`, `transcript`, `output`, `timing_badge`, `updated_at`) |
| `TimingMetric` | Struct for latency tiles (`label`, `value`, `tone`: normal / good / warn / over) |
| `MetricTile` | Color-coded rounded tile highlighting `Host Total` against the 3,000 ms target |
| `MainWindow` | Full responsive window (1140×760 default, 900×600 min): Top App Bar (`Auto Connect`, `Doctor`, `Warmup`, `Start/Stop`), Dark/Light `Switch`, `LinearProgressIndicator`, left config rail (`Auto Connect`/`Manual COM`, `Fallback`/`Manual Port`, `Verbose debug → logs/`, `VI → EN`/`EN → VI`, Lemonade startup `Auto`/`As-Is`/`Custom`, Model Load/Unload controls), side-by-side IN/OUT hero cards, latency diagnostics, and tabbed Turn History / CLI Console |

## Related

- Rust controller: [main.rs.md](main.rs.md) · Process bridge: [cli.rs.md](cli.rs.md)
