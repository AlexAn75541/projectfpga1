# projectfpga1 — Component & Wiring Guide

Step-by-step physical assembly and visual pin-by-pin wiring guide for the **Digilent Basys 3** (`xc7a35tcpg236-1`), verified against [../fpga/basys3.xdc](../fpga/basys3.xdc) (`jc` default) and [../fpga/basys3_legacy_ja.xdc](../fpga/basys3_legacy_ja.xdc) (`legacy-ja` alternate).

> [!CAUTION]
> **Always wire with power OFF and the Micro-USB unplugged.**
> - **INMP441** and **LCD1602 I²C pull-ups** MUST run at **3.3 V** — never 5 V.
> - **MAX98357A `VIN`** uses an **external 5 V supply**, sharing a **common GND** with the Basys 3. Never connect `JC6` (or `JA12`) 3.3 V to `VIN`, and do **not** wire `SD/EN` to the FPGA if your amp module pulls `SD/EN` up to 5 V.
> - Match the programmed bitstream (`projectfpga1-jc.bit` vs `projectfpga1-legacy-ja.bit`) to the exact header where your MAX98357A is plugged in.

---

## 1. Component overview

| Component | Qty | Voltage | Interface | Basys 3 connection | Role |
|---|---:|---|---|---|---|
| **Digilent Basys 3** (`xc7a35tcpg236-1`) | 1 | USB 5 V (3.3 V I/O) | JTAG + USB-UART | Micro-USB to Windows PC | I²S audio, PTT/VAD, CRC framing, LCD driver |
| **INMP441** MEMS mic | 1 | **3.3 V** | I²S (input, left slot) | **Pmod JA** (`JA1–JA6`) | 16 kHz mono Vietnamese voice capture |
| **LCD1602** + **PCF8574** backpack (`0x27`) | 1 | **3.3 V** (with 3.3 V pull-ups) | I²C (open-drain) | **Pmod JB** (`JB1–JB2, JB5–JB6`) | Displays English ASCII text (2×16, auto-pages every 2 s) |
| **MAX98357A** I²S amplifier | 1 | **External 5 V** (3.3 V logic) | I²S (output, mono) | **Pmod JC** (`JC1–JC5`, default) or **JA7–JA11** (`legacy-ja`) | Drives the 8 Ω speaker |
| **8 Ω speaker** | 1 | Driven by amp | Differential BTL (`+`/`-`) | **MAX98357A** speaker terminals | Plays English TTS audio |
| **External 5 V power supply** | 1 | **5 V DC** | Power | Amp `VIN` + common `GND` (`JC5`/`JA11`) | Powers MAX98357A safely |
| **Windows 11 host PC** | 1 | — | USB-UART 921600 8N1 | Basys 3 Micro-USB (`COM5`) | Local Lemonade/FLM STT + translation + SAPI TTS |

---

## 2. Basys 3 physical board orientation map

Hold the Basys 3 flat with the **Micro-USB port and power switch at the top**, switches along the bottom:

```text
   [POWER SW]   [MICRO-USB -> PC]
  +----------------------------------------------------------+
  | [JA]  <-- INMP441 Mic (top row)           [JB] <-- LCD   |
  |           (legacy amp: bottom row)        (top row)      |
  |                                                          |
  |                    ( Artix-7 FPGA )                      |
  |                        [BTNU] Reset                      |
  |                        [BTNC] Push-to-Talk               |
  |                                                          |
  |  LD4 LD3 LD2 LD1 LD0                 [JC] <-- Amp*       |
  |  [SW0] 0=PTT / 1=VAD                          (top row)  |
  +----------------------------------------------------------+
  * Default jc build uses Pmod JC (JC1–JC5).
    Verified lab demo (legacy-ja) uses Pmod JA bottom row (JA7–JA11).
```

> **How to read any 2×6 Pmod socket:** Looking straight into the pins from the edge of the board:
> - **Top row** (closest to board label): `1  2  3  4  GND(5)  3.3V(6)`
> - **Bottom row**: `7  8  9  10  GND(11)  3.3V(12)`
> - Check the tiny white silkscreen numbers next to `JA`, `JB`, `JC` before pushing in jumper wires.

---

## 3. Step-by-step physical assembly (for first-time builders)

### Step 0 — Power off & recommended wire colors

1. Unplug **Micro-USB** and turn **OFF** the external 5 V supply.
2. If you have color-coded jumper wires, stick to this convention so mistakes stand out instantly:
   - **Black** = `GND` (ground)
   - **Red** = `3.3 V` logic/module power (from Basys 3 `JA6`/`JB6`)
   - **Orange / Yellow** = `5 V` (external PSU **only** → MAX98357A `VIN`)
   - **Any other colors** = signal wires (`SCK/BCLK`, `WS/LRC`, `SD/DIN`, `SCL/SDA`)

### Step 1 — Build the Common Ground (`GND`) rail on your breadboard

**Do this first.** If the Basys 3 and the external 5 V supply do not share the same ground, the speaker will be silent or crackle loudly.

```text
  Breadboard BLUE (–) GND rail:
  ●──────●──────●──────●──────●──────●
  │      │      │      │      │
  │      │      │      │      └──► MAX98357A  GND pin
  │      │      │      └─────────► External 5 V PSU  (–) / GND
  │      │      └────────────────► Basys 3  JC5 (or JA11 in legacy-ja)
  │      └───────────────────────► (optional spare GND)
  └──────────────────────────────► (keep every GND tied here)
```

### Step 2 — Connect INMP441 Microphone (`Pmod JA`, top row — 6 wires, 3.3 V)

1. `INMP441 VDD` → **Red** → **`JA6`** (`3.3 V`)
2. `INMP441 GND` → **Black** → **`JA5`** (`GND`)
3. `INMP441 SCK` → signal wire → **`JA1`** (`J1`)
4. `INMP441 WS`  → signal wire → **`JA2`** (`L2`)
5. `INMP441 SD`  → signal wire → **`JA3`** (`J2`)
6. `INMP441 L/R` → signal wire → **`JA4`** (`G2`, driven LOW by FPGA; or tie `L/R` directly to `GND`)

### Step 3 — Connect LCD1602 I²C Backpack (`Pmod JB`, top row — 4 wires, 3.3 V)

1. `LCD VCC` → **Red** → **`JB6`** (`3.3 V`)
2. `LCD GND` → **Black** → **`JB5`** (`GND`)
3. `LCD SCL` → signal wire → **`JB1`** (`A14`, open-drain)
4. `LCD SDA` → signal wire → **`JB2`** (`A16`, open-drain)

> Confirm the backpack is **3.3 V** and its `SCL`/`SDA` pull-ups go to **3.3 V**, not 5 V. After powering on later, if the backlight glows but letters look invisible or like white blocks, gently turn the small **blue contrast screw** on the back of the I²C board with a screwdriver.

### Step 4 — Connect MAX98357A Amplifier + 8 Ω Speaker + External 5 V PSU

Pick the **one** header that matches the bitstream you plan to program:

- **Option A — Default `jc` (`projectfpga1-jc.bit`)** → Basys 3 **`Pmod JC` top row**:
  1. `AMP BCLK` → **`JC1`** (`K17`)
  2. `AMP LRC`  → **`JC2`** (`M18`)
  3. `AMP DIN`  → **`JC3`** (`N17`)
  4. `AMP SD/EN` → **`JC4`** (`P18`) *(skip this wire if your breakout pulls `SD/EN` up to 5 V!)*
  5. `AMP GND`  → **Black** → **Breadboard common GND rail** (connected to **`JC5`** and PSU `−`)
  6. `AMP VIN`  → **Orange** → **External 5 V PSU `(+)`** *(leave `JC6` 3.3 V **empty**!)*
  7. `AMP GAIN` → leave **unconnected** (default 9 dB gain)
  8. `Speaker + / −` → **8 Ω speaker terminals** (one wire to `+`, one wire to `−`; **never** connect either wire to `GND`)

- **Option B — Alternate `legacy-ja` (`projectfpga1-legacy-ja.bit`, matches [verified lab demo](../reference/demo_vivado/README.md))** → Basys 3 **`Pmod JA` bottom row**:
  - Same 8 steps above, using **`JA7` (`BCLK`), `JA8` (`LRC`), `JA9` (`DIN`), `JA10` (`SD/EN`), `JA11` (`GND`)**, leaving **`JA12` (3.3 V) empty**.

### Step 5 — 30-second pre-power smoke-prevention audit

Before turning anything on, trace each item with your finger:

- [ ] **No 5 V on Pmod pins:** External `5 V (+)` touches **only** `MAX98357A VIN`. `JC6` (and `JA12`) have **no wire**.
- [ ] **Common ground:** `Basys 3 GND (JC5/JA11)` ↔ `External 5 V PSU (−)` ↔ `MAX98357A GND` all meet on the same breadboard rail.
- [ ] **3.3 V peripherals:** `INMP441 VDD` is on `JA6` (`3.3 V`), `LCD VCC` is on `JB6` (`3.3 V`), and LCD pull-ups are **3.3 V**.
- [ ] **Speaker isolated:** Both 8 Ω speaker wires go strictly to `MAX98357A` `+` and `−` (not `GND`).
- [ ] **Matching bitstream:** Remember whether you used **`JC`** (`projectfpga1-jc.bit`) or **lower `JA`** (`projectfpga1-legacy-ja.bit`).

---

## 4. System & power wiring diagram

```mermaid
flowchart LR
  subgraph PC["Windows 11 Host (no PC mic/speaker)"]
    HOST["gui.cmd / program.cmd --cli\n921600 8N1 · COM5\nLemonade FLM + SAPI"]
  end

  subgraph FPGA["Digilent Basys 3 (3.3 V I/O, 100 MHz)"]
    UART["USB-UART\nA18 TX / B18 RX"]
    JA["Pmod JA (top)\nJA1–JA6"]
    JB["Pmod JB (top)\nJB1–JB2, JB5–JB6"]
    JC["Pmod JC (top)\nJC1–JC5\n(or Legacy JA7–JA11)"]
  end

  subgraph MIC["INMP441 Mic (3.3 V)"]
    M["SCK / WS / SD / L/R\nGND / VDD"]
  end

  subgraph LCD["LCD1602 + PCF8574 (0x27, 3.3 V)"]
    L["SCL / SDA\n(3.3 V pull-ups)\nGND / VCC"]
  end

  subgraph AMP["MAX98357A Amp"]
    A["BCLK / LRC / DIN / SD\nGND / VIN"]
  end

  PSU["External 5 V DC\nPower Supply"]
  SPK["8 Ohm Speaker\n(+ / - terminals)"]

  PC <-->|"Micro-USB\n(JTAG + 921600 UART)"| UART
  JA -->|"3.3 V I2S + 3.3 V power"| M
  JB <-->|"3.3 V Open-Drain I2C + 3.3 V power"| L
  JC -->|"3.3 V I2S + common GND\n(leave JC6 3.3 V open!)"| A
  PSU -->|"5 V to VIN"| A
  PSU ---|"Common GND"| A
  A <-->|"SPK+ / SPK- (BTL)"| SPK
```

---

## 5. Visual Pmod header pin maps (front view, 2×6)

### Pmod JA — Microphone (top row) & optional legacy amp (bottom row)

```text
          Pin 1        Pin 2        Pin 3        Pin 4        Pin 5        Pin 6
        +------------+------------+------------+------------+------------+------------+
  TOP   | JA1 (J1)   | JA2 (L2)   | JA3 (J2)   | JA4 (G2)   | JA5 (GND)  | JA6 (3.3V) |
        | MIC SCK    | MIC WS     | MIC SD     | MIC L/R    | MIC GND    | MIC VDD    |
        +------------+------------+------------+------------+------------+------------+
  BOT   | JA7 (H1)   | JA8 (K2)   | JA9 (H2)   | JA10 (G3)  | JA11 (GND) | JA12 (3.3V)|
        | [leg] BCLK | [leg] LRC  | [leg] DIN  | [leg] SD   | [leg] GND  | DO NOT USE |
        +------------+------------+------------+------------+------------+------------+
          Pin 7        Pin 8        Pin 9        Pin 10       Pin 11       Pin 12
```

- **Default `jc` build:** leave the bottom row (`JA7–JA12`) empty.
- **Alternate `legacy-ja` build (`projectfpga1-legacy-ja.bit`):** plug the MAX98357A signals into `JA7–JA11` and leave `JA12` disconnected.

### Pmod JB — LCD1602 I²C backpack (3.3 V only)

```text
          Pin 1        Pin 2        Pin 3        Pin 4        Pin 5        Pin 6
        +------------+------------+------------+------------+------------+------------+
  TOP   | JB1 (A14)  | JB2 (A16)  | JB3 (B15)  | JB4 (B16)  | JB5 (GND)  | JB6 (3.3V) |
        | LCD SCL    | LCD SDA    | (unused)   | (unused)   | LCD GND    | LCD VCC    |
        +------------+------------+------------+------------+------------+------------+
  BOT   | JB7        | JB8        | JB9        | JB10       | JB11 (GND) | JB12 (3.3V)|
        | (unused)   | (unused)   | (unused)   | (unused)   | (unused)   | (unused)   |
        +------------+------------+------------+------------+------------+------------+
          Pin 7        Pin 8        Pin 9        Pin 10       Pin 11       Pin 12
```

### Pmod JC — MAX98357A amplifier (default `jc` profile)

```text
          Pin 1        Pin 2        Pin 3        Pin 4        Pin 5        Pin 6
        +------------+------------+------------+------------+------------+------------+
  TOP   | JC1 (K17)  | JC2 (M18)  | JC3 (N17)  | JC4 (P18)  | JC5 (GND)  | JC6 (3.3V) |
        | AMP BCLK   | AMP LRC    | AMP DIN    | AMP SD/EN* | Common GND | DO NOT USE |
        +------------+------------+------------+------------+------------+------------+
  BOT   | JC7        | JC8        | JC9        | JC10       | JC11 (GND) | JC12 (3.3V)|
        | (unused)   | (unused)   | (unused)   | (unused)   | (unused)   | (unused)   |
        +------------+------------+------------+------------+------------+------------+
          Pin 7        Pin 8        Pin 9        Pin 10       Pin 11       Pin 12
```

`*` Leave `SD/EN` unconnected to the FPGA if your MAX98357A breakout board pulls `SD/EN` up to **5 V**.

---

## 6. Detailed pin-to-pin wiring tables

### A. INMP441 microphone → Pmod JA (top row)

| INMP441 pin | Basys 3 header | FPGA pin | Direction (FPGA) | I/O note |
|---|---|---|---|---|
| `SCK` | **JA1** | `J1` | Output | Shared I²S bit clock (1.024 MHz = 64 × 16 kHz) |
| `WS` | **JA2** | `L2` | Output | Shared I²S word select (16 kHz) |
| `SD` | **JA3** | `J2` | Input | Internal `PULLDOWN` enabled in XDC |
| `L/R` | **JA4** | `G2` | Output | Driven LOW (`0`) = left channel (or tie `L/R` to GND) |
| `GND` | **JA5** | — | Ground | Common ground |
| `VDD` | **JA6** | — | 3.3 V | Power from Basys 3 Pmod 3.3 V |

### B. LCD1602 I²C (PCF8574 `0x27`) → Pmod JB (top row)

| LCD backpack pin | Basys 3 header | FPGA pin | Direction (FPGA) | I/O note |
|---|---|---|---|---|
| `SCL` | **JB1** | `A14` | Open-drain | External pull-up to **3.3 V only** |
| `SDA` | **JB2** | `A16` | Open-drain | External pull-up to **3.3 V only** |
| `GND` | **JB5** | — | Ground | Common ground |
| `VCC` | **JB6** | — | 3.3 V | Must support 3.3 V logic & pull-ups |

> PCF8574 pin map used by [../fpga/i2c_lcd.v](../fpga/i2c_lcd.v): `P0=RS`, `P1=RW`, `P2=E`, `P3=Backlight (active high)`, `P4–P7=D4–D7`.

#### If you don't know which screen module you will get yet

The FPGA already separates the UART/session logic from the display driver via `fpga/top.sv`'s generic `text_*` bus (`text_write`, `text_commit`, `text_index`, `text_byte`, `text_length`, up to **192 printable ASCII bytes** formatted as `IN: <input> | OUT: <output>`). **No wire-protocol or host-code changes** are needed to swap displays.

When the screen arrives, check the **pin labels printed on the back**:

| Screen module | How to identify it (back labels) | Pmod JB wiring (**3.3 V only**) | FPGA change required |
|---|---|---|---|
| **LCD1602 I²C** (`0x27`, default) | 4 pins: `GND`, `VCC`, `SDA`, `SCL` · 2×16 chars · PCF8574 backpack | `JB1=SCL`, `JB2=SDA`, `JB5=GND`, `JB6=3.3V` | **None** — works out of the box |
| **LCD1602 I²C** (`0x3F`) | Same 4 pins · PCF8574A chip (address `0x3F`) | `JB1=SCL`, `JB2=SDA`, `JB5=GND`, `JB6=3.3V` | 1-line `I2C_ADDR` change in `fpga/i2c_lcd.v` + rebuild in Vivado GUI |
| **LCD2004 I²C** (4×20 chars) | Same 4 pins (`GND/VCC/SDA/SCL`) · 4×20 display | `JB1=SCL`, `JB2=SDA`, `JB5=GND`, `JB6=3.3V` | Adjust row addressing / paging in `fpga/i2c_lcd.v` behind `text_*` bus |
| **SSD1306 OLED** (128×64, I²C `0x3C`) | 4 pins: `GND`, `VCC`, `SCL`, `SDA` · small dark glass panel | `JB1=SCL`, `JB2=SDA`, `JB5=GND`, `JB6=3.3V` | Drop-in SSD1306 driver behind `fpga/top.sv`'s `text_*` bus |
| **SPI TFT** (e.g., ST7735 / ILI9341) | 6–8 pins: `SCK/CLK`, `MOSI/SDA`, `CS`, `DC`, `RES/RST`, `VCC`, `GND` | `JB1=SCLK`, `JB2=MOSI`, `JB3=CS`, `JB4=DC`, `JB5=GND`, `JB6=3.3V` *(optional `JB7=RST`)* | Drop-in SPI display driver behind `fpga/top.sv`'s `text_*` bus |

> Always confirm the module accepts **3.3 V logic** and power (`VCC` on `JB6`). Never feed 5 V pull-ups into `JB1`/`JB2`.

### C. MAX98357A amplifier + speaker → Pmod JC (default) or Legacy JA (bottom row)

| MAX98357A / speaker pin | Default `jc` header | `jc` FPGA pin | Legacy `legacy-ja` header | `legacy-ja` FPGA pin | I/O note |
|---|---|---|---|---|---|
| `BCLK` | **JC1** | `K17` | **JA7** | `H1` | Output (shared 1.024 MHz bit clock) |
| `LRC` | **JC2** | `M18` | **JA8** | `K2` | Output (shared 16 kHz word select) |
| `DIN` | **JC3** | `N17` | **JA9** | `H2` | Output (mono audio duplicated L+R) |
| `SD` / `EN` | **JC4** | `P18` | **JA10** | `G3` | Output (`!rst`). **Do not connect** if pulled to 5 V! |
| `GND` | **JC5** | — | **JA11** | — | Bond to **external 5 V supply GND** |
| `VIN` | **External 5 V** | — | **External 5 V** | — | Leave `JC6` / `JA12` (3.3 V) **unconnected** |
| `SPK+` / `SPK-` | **8 Ω speaker** | — | **8 Ω speaker** | — | Wire speaker **between `+` and `-`**, never to GND |

### D. On-board Basys 3 controls, status LEDs, clock & USB-UART

| Signal | Basys 3 label | FPGA pin | Direction | Function |
|---|---|---|---|---|
| Clock | On-board osc. | `W5` | Input | 100 MHz system clock |
| USB-UART TX | Micro-USB | `A18` | Output | FPGA → PC (`921600 8N1`) |
| USB-UART RX | Micro-USB | `B18` | Input | PC → FPGA (`921600 8N1`) |
| Reset | **BTNU** | `T18` | Input | Active-high reset (`IDLE`, `turn=0`, LCD re-init) |
| Push-to-talk | **BTNC** | `U18` | Input | Active-high PTT (10 ms debounce; when `SW0=0`) |
| Talk mode | **SW0** | `V17` | Input | `0` = PTT, `1` = Auto-VAD |
| Status `LD0` | **LD0** | `U16` | Output | Recording / draining mic PCM |
| Status `LD1` | **LD1** | `E19` | Output | Processing / waiting for host reply |
| Status `LD2` | **LD2** | `U19` | Output | Playing audio to MAX98357A |
| Status `LD3` | **LD3** | `V19` | Output | Fault (or LCD absent / NACK at `0x27`) |
| Status `LD4` | **LD4** | `W18` | Output | Idle / ready for next turn |

---

## 7. Quick wiring troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| **`LD3` stays ON after power-up** | LCD unplugged, `JB1`/`JB2` swapped, wrong I²C address (not `0x27`), or missing 3.3 V pull-ups | Check `SCL→JB1`, `SDA→JB2`, `VCC→JB6`, `GND→JB5`. *(Audio & UART still work while `LD3` is lit for LCD error.)* |
| **LCD backlight ON, blank or solid white blocks** | Contrast pot turned too far | Gently rotate the small blue potentiometer screw on the back of the I²C backpack until text sharpens |
| **Mic records silence / garbage** | Loose `JA3` (`SD`), missing `JA5`/`JA6` power, or swapped `JA1`/`JA2` | Re-seat INMP441 wires; verify `JA6` = 3.3 V and `L/R` is on `JA4` (or GND). Wait ~85 ms after reset for mic settle |
| **`LD2` blinks during playback, speaker silent** | Missing 5 V on `VIN`, no common GND, `SD/EN` held low, or wrong bitstream (`jc` vs `legacy-ja`) | Measure 5 V across `AMP VIN` and `AMP GND`; confirm bitstream matches physical header (`JC` vs lower `JA`) |
| **Loud crackle or distorted audio** | Missing common GND, loose jumper, or amp powered from 3.3 V | Bond Basys 3 GND, PSU `−`, and `AMP GND` on the same breadboard rail; confirm 5 V on `VIN` |

When everything checks out, proceed to **[EXPECTED_BEHAVIOR.md](EXPECTED_BEHAVIOR.md)** Stages B → F.
