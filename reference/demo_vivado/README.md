# Reference: Hardware-Verified Basys 3 Full-Duplex Audio Demo

Read-only archive of the lab-verified `inmp441_i2s` demo (`basys3_mic_top` + Python MP3 scripts) copied from the parent workspace. **This folder is NOT compiled or simulated** — `scripts/build.tcl`, `scripts/sim.ps1`, and `scripts/sim.sh` only read `fpga/`.

## Contents

- `rtl/`: `basys3_mic_top.v`, `i2s_master.v`, `audio_player.v`, `audio_uart_streamer.v`, `uart_rx.v`, `uart_tx.v`, `vu_meter.v`, `basys3_mic.xdc`
- `tb/`: `tb_i2s_master.v`, `tb_audio_player.v`, `tb_audio_uart_streamer.v`
- `python/`: `song_cong.py`, `ghi_am_mp3.py`, `phat_mp3.py`

## Key hardware facts inferred & cross-checked against `fpga/`

1. **I²S Philips timing (`rtl/i2s_master.v` ↔ `fpga/vb_audio.sv`):**
   - `WS` and `DOUT` update on `SCK` falling edge; `SD` is sampled on `SCK` rising edge with a 1-bit `WS` lead and 2-FF input synchronizer on `mic_sd`.
   - `fpga/vb_audio.sv` preserves this exact electrical timing at 16 kHz / 16-bit mono (duplicated into both left/right slots for MAX98357A).
2. **Active-high amp enable & mic pulldown (`rtl/basys3_mic_top.v`, `rtl/basys3_mic.xdc` ↔ `fpga/top.sv`, `fpga/basys3*.xdc`):**
   - `amp_sd = ~rst` enables the MAX98357A out of reset.
   - `mic_sd` (`JA3` / `J2`) uses `PULLDOWN TRUE` because INMP441 tri-states `SD` outside active data slots.
3. **Critical pinout difference (`legacy-ja` vs `jc`):**
   - This verified demo wired **MAX98357A to lower Pmod JA (`JA7–JA11`)** (`H1`, `K2`, `H2`, `G3`, `GND`), matching VoiceBridge's `-Wiring legacy-ja` profile (`fpga/basys3_legacy_ja.xdc`).
   - VoiceBridge's default `-Wiring jc` profile (`fpga/basys3.xdc`) places the amp on **Pmod JC (`JC1–JC5`)** (`K17`, `M18`, `N17`, `P18`, `GND`).
   - Always confirm the physical header before programming: use `scripts\program.ps1 -Wiring jc` or `-Wiring legacy-ja`.
4. **Difference in transport design:**
   - The demo runs **48.828 kHz** / **2 Mbaud** raw 3-byte self-sync packets with credit bytes (`0x4B`).
   - VoiceBridge Round 1 uses **16 kHz PCM16 LE** / **921600 baud 8N1** CRC-16/CCITT-FALSE framed turns (`docs/protocol.md`) with bounded stop-and-wait ACKs, PTT/Auto-VAD, and HD44780 I²C LCD paging.
5. **Known demo guide note:**
   - After power-on or reset, the INMP441 microphone needs ~85 ms to settle before audio stabilizes; brief initial activity is normal.
