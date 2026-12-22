# projectfpga1 — native Windows handoff

**Start here:** Open the project root in native Windows (not the parent demo folder):

```text
C:\Users\Aretzera\Downloads\i2s_basys3_audio\i2s_basys3_audio\project_projectfpga1_1
```

Key guides: [../AGENTS.md](../AGENTS.md) (rules & current state), [../README.md](../README.md) (project structure & Vivado GUI guide), [WIRING_GUIDE.md](WIRING_GUIDE.md) (visual Pmod pin maps), [EXPECTED_BEHAVIOR.md](EXPECTED_BEHAVIOR.md) (full behavior & Stages A–F checklist), [CHALLENGE_SUMMARY.md](CHALLENGE_SUMMARY.md) (competition rubric), [protocol.md](protocol.md) (UART contract), [TODO.md](TODO.md) (completion checklist), [../gui/README.md](../gui/README.md) (native Rust GUI), and [../reference/demo_vivado/README.md](../reference/demo_vivado/README.md) (verified lab demo archive).

## What works, and how it was verified

| Area | Evidence |
|---|---|
| FPGA RTL | All four benches passed in Vivado 2025.2 XSim (`tb_audio`, `tb_i2c_lcd`, `tb_transport`, `tb_vad`) and Linux Icarus. |
| Default `jc` bitstream | `build\vivado-jc\projectfpga1-jc.bit` (2,192,127 B); worst setup **+0.613 ns**, hold **+0.044 ns**; zero bitgen DRC errors. |
| Alternate `legacy-ja` bitstream | `build\vivado-legacy-ja\projectfpga1-legacy-ja.bit` (2,192,127 B); worst setup **+1.112 ns**, hold **+0.046 ns**; zero bitgen DRC errors. Matches the lower-JA amp wiring in [../reference/demo_vivado/README.md](../reference/demo_vivado/README.md). |
| Windows host CLI | `program.cmd --ports` finds **COM5**. `--doctor` checks dependencies, serial enumeration, Lemonade model readiness, slot limits (`unlimited`), and loaded/pinned models. `--warmup` preloads and pins downloaded FLM models (`--no-pin` to opt out) and initializes persistent 16 kHz SAPI. **23/23** Python unit tests pass; `compileall` and `pip check` clean. |
| Native Windows Rust GUI | `gui\` (**Rust 2024 + Slint 1.19 + Material Design 3**, zero HTML/WebView, 0% idle CPU, Dark/Light toggle) launched via `gui.cmd`. **4/4** `cargo test` OK, `cargo clippy --all-targets -- -D warnings` clean, release exe **10.19 MB**. |
| Local FLM speech | Lemonade **2026.51.5** (`127.0.0.1:13305`), FLM NPU **v1.0.15**. `whisper-v3-turbo-FLM` + **`hy-mt3-flash-1.8b-FLM`** (new default; `nemotron3.5-bolt-e4b-FLM` kept as fallback) + persistent 16 kHz SAPI. Warm 8-sentence VI→EN avg: **321 ms** (`hy-mt3-flash-1.8b-FLM`) vs **1,347 ms** (`nemotron3.5-bolt-e4b-FLM`). Warm E2E host `Pipeline.run`: **1.36–1.40 s** (`~1.04 s` STT, `~0.30–0.35 s` TR, `11–13 ms` TTS), down from **4.32 s**. Synthetic host timings only; live acoustic scoring remains open. |
| Physical board | Read-only JTAG detected `xc7a35t_0` on `Digilent/210183C09F67A`; not yet programmed with the new image. |

## First session in native Windows

```powershell
# Verify port, models, and warm up NPU + SAPI:
.\program.cmd --ports
$env:PROJECTFPGA1_TRANSLATION = 'lemonade'
$env:PROJECTFPGA1_TRANSLATION_MODEL = 'hy-mt3-flash-1.8b-FLM'
$env:PROJECTFPGA1_SAPI_VOICE = 'Microsoft Zira Desktop'
.\program.cmd --doctor
.\program.cmd --warmup

# Option A: launch native Windows Rust GUI (no HTML/WebView)
.\gui.cmd

# Option B: run CLI JSON-line mode directly in terminal
.\program.cmd --cli
```

## Vivado GUI workflow

See the [Vivado GUI Guide](../README.md#vivado-gui-guide) for opening `build\vivado-jc\project\project_projectfpga1_1.xpr` or `build\vivado-legacy-ja\project\project_projectfpga1_1.xpr` (never the empty root `project_projectfpga1_1.xpr`), running simulation/synthesis/implementation/bitstream, and programming the Basys 3 via Hardware Manager.

## Next work once hardware is connected

1. Confirm MAX98357A header physically (`jc` vs `legacy-ja` — note the verified demo wired lower JA), 3.3 V LCD I²C pull-ups on JB1/JB2, and external 5 V amp power / SD/EN.
2. Set `COM5` FTDI **Latency Timer** from `16` ms to `2` ms in Device Manager.
3. Program the matching bitstream in Vivado Hardware Manager (or `scripts\program.ps1 -Wiring <jc|legacy-ja>`).
4. Run [EXPECTED_BEHAVIOR.md](EXPECTED_BEHAVIOR.md) Stages D–F: mock sanity check → live PTT/Auto-VAD/LCD/recovery → **5 fresh Vietnamese sentences** timed from physical end-of-speech to audible speaker onset (≤ 3.0 s target).
