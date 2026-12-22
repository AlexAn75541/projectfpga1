# `fpga/basys3.xdc` & `fpga/basys3_legacy_ja.xdc`

**Sources:** [fpga/basys3.xdc](../../../fpga/basys3.xdc) · [fpga/basys3_legacy_ja.xdc](../../../fpga/basys3_legacy_ja.xdc) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Pin location, `LVCMOS33` I/O standard, 100 MHz clock, and false-path constraints for the Digilent Basys 3 (`xc7a35tcpg236-1`). Add **exactly one** of these two files to `constrs_1` — never both.

## Profile Comparison

| Signal | `basys3.xdc` (**default `jc`**) | `basys3_legacy_ja.xdc` (**`legacy-ja`**) |
|---|---|---|
| `amp_bclk` | `JC1` (`K17`) | `JA7` (`H1`) |
| `amp_lrc` | `JC2` (`M18`) | `JA8` (`K2`) |
| `amp_din` | `JC3` (`N17`) | `JA9` (`H2`) |
| `amp_sd` | `JC4` (`P18`) | `JA10` (`G3`) |
| Shared pins | `clk` `W5`, `uart_txd/rxd` `A18/B18`, INMP441 `JA1–JA4`, LCD `JB1/JB2`, `BTNU/BTNC/SW0` `T18/U18/V17`, `LD0–LD4` `U16/E19/U19/V19/W18` | Same |

## Key Constraints

- `create_clock -name sys_clk -period 10.000 [get_ports clk]` (100 MHz).
- `PULLTYPE PULLDOWN` on `mic_sd` (`J2`) so the tri-stated INMP441 line stays low outside active slots.
- `set_false_path` on async inputs (`rst_btn`, `ptt_btn`, `mode_auto`, `uart_rxd`, `lcd_scl`, `lcd_sda`).
- `legacy-ja` matches the verified lab demo archive (`reference/demo_vivado/rtl/basys3_mic.xdc`).

## Related

- Visual header maps: [../../WIRING_GUIDE.md](../../WIRING_GUIDE.md).
