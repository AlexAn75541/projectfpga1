# VoiceBridge Round 1 — handoff to Antigravity on Windows 11

**Start here:** Open the existing project folder in native Windows, not the parent Vivado demo:

```text
C:\Users\Aretzera\Downloads\i2s_basys3_audio\i2s_basys3_audio\project_voicebridge_1
```

The source is on `main` in the [private GitHub repository](https://github.com/AlexAn75541/voicebridge-round-1). The last tested source/workflow revision is `419e666`; subsequent handoff changes are documentation only. Read [AGENTS.md](AGENTS.md) for project rules, [EXPECTED_BEHAVIOR.md](EXPECTED_BEHAVIOR.md) for full FPGA/host behavior and the staged verification checklist, [todo.md](todo.md) for completion criteria, [README.md](README.md) for wiring, and [docs/protocol.md](docs/protocol.md) before touching the serial interface. Keep the immediate parent and the old `.xpr` unchanged; the original `.xpr` is empty and targets the wrong part.

## What works, and how it was verified

| Area | Evidence |
|---|---|
| FPGA RTL | All four benches passed in native Vivado 2025.2 XSim and Linux Icarus: I²S audio, LCD paging and bus recovery, UART turns and fault handling, VAD pre-roll and hangover. |
| Default JC bitstream | `build\vivado-jc\voicebridge-jc.bit`; worst setup **+0.613 ns**, hold **+0.044 ns**; zero bitgen DRC errors. |
| Alternate lower-JA bitstream | `build\vivado-legacy-ja\voicebridge-legacy-ja.bit`; worst setup **+1.112 ns**, hold **+0.046 ns**; zero bitgen DRC errors. |
| Windows host | `program.cmd --ports` found **COM5**. `--doctor` passed with local translation enabled and reports loaded Lemonade models. All **22** native Python tests passed and `pip check` found no broken requirements. Persistent 16 kHz SAPI worker and Lemonade readiness caching are enabled. Edge rendered the read-only dashboard with mock data. |
| Hosted CI | Both the Windows Python and Ubuntu Icarus jobs passed in [run 51028450259](https://github.com/AlexAn75541/voicebridge-round-1/actions/runs/51028450259). Native bitstreams were built locally; the optional Windows Vivado workflow has no registered runner. |
| Local speech | Lemonade **2026.51.5** on `127.0.0.1:13305`, FLM NPU **1.0.15**, `whisper-v3-turbo-FLM` and `nemotron3.5-bolt-e4b-FLM` downloaded and warmed. With the persistent 16 kHz SAPI worker (warm TTS **15–65 ms**, down from ~1.07 s), two warm in-memory `Pipeline.run` tests took **2.71 s** (STT 1.32 s, translation 1.36 s, TTS 0.025 s) and **3.47 s** (STT 2.02 s, translation 1.44 s, TTS 0.015 s). These are synthetic host timings, not physical competition tests. |
| Physical board | Read-only JTAG (`scripts\program.ps1 -ListOnly`) detected `xc7a35t_0` on `Digilent/210183C09F67A`; the new image has **not** been programmed, and live mic, speaker, LCD, and acoustic latency have **not** been verified. |

Local bitstreams and reports live under `build\` and are ignored. They won't exist in a fresh Git clone. No recordings, credentials, installers, or generated projects were pushed. Native Windows GitHub CLI authentication was not used; publication was done from WSL. Do not copy WSL credentials into Windows.

## First session in native Windows

Run from the project root in PowerShell. Reuse `server\.venv` if present; otherwise create it with Windows Python 3.14 and install `server\requirements.txt`. Do not use a WSL virtual environment.

```powershell
.\program.cmd --ports
$env:VOICEBRIDGE_TRANSLATION = 'lemonade'
$env:VOICEBRIDGE_TRANSLATION_MODEL = 'nemotron3.5-bolt-e4b-FLM'
$env:VOICEBRIDGE_SAPI_VOICE = 'Microsoft Zira Desktop'  # or another installed English desktop voice
.\program.cmd --doctor
```

The launcher defaults to an explicitly labeled **source echo**, not translation. The settings above enable real local FLM translation in this PowerShell session. `--doctor` does not open COM5 or run inference. If models are not loaded, use `lemonade --no-discovery load whisper-v3-turbo-FLM` and `lemonade --no-discovery load nemotron3.5-bolt-e4b-FLM`; then warm up with a live turn once the board is verified. Kokoro was not downloaded; SAPI writes to memory, never to the PC speakers. Do not silently fall back to Google. Google sends audio/text off-device and needs explicit selection, permission, and process-environment credentials; check competition rules before substituting a local backend.

If builds are absent or RTL changes, run:

```powershell
# Normally auto-detected; set only if needed.
$env:VIVADO_BIN = 'C:\AMDDesignTools\2025.2\Vivado\bin'
.\scripts\sim.ps1
.\scripts\build.ps1 -Stage bitstream -Wiring jc
# Use -Wiring legacy-ja only if the amp really is wired to lower JA.
.\server\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s server/tests -v
```

## Next work: hardware first, then latency

1. **Physically confirm the pin profile and voltage before programming.** The user confirmed the board is connected. JTAG/COM enumeration cannot tell which Pmod is used or measure voltage. In the requested build, the amp uses JC1–JC4; the old demo used JA7–JA10. LCD is JB1/JB2 with pull-ups to **3.3 V**. Amp uses external **5 V**, common ground, and a speaker across its two outputs; do not connect SD/EN to the FPGA if it is pulled to 5 V. If you cannot inspect the wiring directly, ask the person at the board. Don't select an image by guessing.
2. Once wiring is confirmed, program the matching `.bit` using `scripts\program.ps1` (it refuses to program without an explicit `-Wiring` flag; pass `-ExecutionPolicy Bypass` if local PowerShell scripts are restricted):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\program.ps1 -ListOnly
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\program.ps1 -Wiring jc
   # Use -Wiring legacy-ja only if the amp really is wired to lower JA.
   ```
   Close other serial clients. Use **921600 baud, 8N1**. On this host the FTDI latency timer was observed at **16 ms**; set it to **2 ms** before evaluating long playback (Device Manager → Ports → USB Serial Port → Properties → Port Settings → Advanced). It has not been changed. Run `.\program.cmd --start` with the local-translation environment above and open `http://127.0.0.1:8765/`.
3. Check LED status, BTNC push-to-talk (`SW0=0`), then `SW0=1` Auto-VAD. Verify the real mic transcript, speaker output, LCD text, and recovery after a stopped/restarted host. Do not substitute laptop/phone audio I/O or a prerecorded answer for this test.
4. Run **five fresh Vietnamese sentences** and record correctness and actual end-of-speech → audible-onset timing. `REC_END → PLAY_STARTED` is only a digital diagnostic. The **≤3 s average** is still open; the single warm synthetic run was slower even before serial/speaker overhead. Check the dashboard stage timings first. If TTS startup dominates, benchmark a warm local TTS path. If STT dominates, evaluate overlap with the streamed capture. Benchmark changes on the real board rather than assuming they meet the target.
5. Update `AGENTS.md` and `todo.md` with exact results at the end of the next work turn. Re-run the affected simulator/host tests on any code change and verify both timing reports before replacing known-good bitstreams.
