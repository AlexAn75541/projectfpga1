# projectfpga1 — Quick LEGO-Style Wiring & DC Voltage Guide

Build the entire Basys 3 translator in **5 quick bags** (~5 minutes).  
**Golden rule:** unplug **Micro-USB** and switch **OFF** the bench PSU before plugging or unplugging any wire.

> This guide matches the **default `jc` bitstream** (`build/vivado-jc/projectfpga1-jc.bit`) and your verified physical layout:  
> **INMP441** on **`JA`** · **LCD1602** on **`JB`** · **MAX98357A + Speaker** on **`JC`**.  
> For deeper theory and troubleshooting, see [WIRING_GUIDE.md](WIRING_GUIDE.md).

---

## Parts & DC Voltage Brick Legend

| Brick / Part | Qty | Exact DC Voltage | Where Power Comes From | Watch Out! |
|---|---:|---|---|---|
| **Basys 3** (`xc7a35tcpg236-1`) | 1 | **5 V** (board makes 3.3 V I/O) | Micro-USB to Windows PC | All Pmod logic pins are **3.3 V only**! |
| **INMP441** I²S mic | 1 | **3.3 V DC** | `JA6` (3V3 pin on Pmod JA) | Never connect to 5 V |
| **LCD1602 + I²C backpack** | 1 | **3.3 V DC** *(or **5 V** w/ converter)* | `JB6` (3V3 pin on Pmod JB) | If upping to 5 V for bolder text, add the **5 V↔3.3 V converter** on `SCL`/`SDA`! |
| **MAX98357A** I²S amp | 1 | **3.3 V – 5.0 V DC** | **External bench PSU** (`+`) | **Leave `JC6` empty.** 3.3 V = safe & quieter; 5.0 V = loudest clean audio |
| **8 Ω Speaker** | 1 | Driven by amp | MAX98357A **`+`** & **`−`** screw block | Never wire either speaker lead to GND |
| **5 V ↔ 3.3 V Converter** | 0–1 | `LV=3.3 V` / `HV=5 V` | Only if LCD runs at 5 V | Not needed when LCD is on 3.3 V |

### Wire Color Convention (optional, makes debugging instant)
- **Black / Brown** = **`GND`** (0 V — shared everywhere!)
- **Red** = **`3.3 V DC`** (from Basys 3 Pmod pins `JA6` / `JB6`)
- **Orange / Yellow** = **`External 3.3 V–5.0 V DC`** (from bench PSU `+` → `MAX98357A VIN` **only**)
- **White / Blue / Green / Purple** = **Logic signals** (`I²S` / `I²C`, always 3.3 V)

---

## Visual Power & Signal Blueprint

```mermaid
flowchart LR
    PC["Windows PC\n(Lemonade NPU + GUI)"]
    PSU["External Bench PSU\n3.3 V to 5.0 V DC"]
    B3["Basys 3 FPGA\n(3.3 V I/O)"]
    MIC["INMP441 Mic\n(3.3 V)"]
    LCD["LCD1602 I2C\n(3.3 V, addr 0x27/0x3F)"]
    AMP["MAX98357A Amp\n(3.3-5 V VIN)"]
    SPK["8 Ohm Speaker"]
    GND["COMMON GND RAIL\n(Breadboard -)"]

    PC <-->|"Micro-USB\n5 V Power + 921600 UART"| B3
    B3 -->|"JA: SCK, WS, SD, L/R + 3.3 V"| MIC
    B3 <-->|"JB: SCL, SDA + 3.3 V"| LCD
    B3 -->|"JC: BCLK, LRC, DIN, SD"| AMP
    PSU -->|"+3.3 V to +5.0 V ONLY to VIN"| AMP
    AMP -->|"Spk+ / Spk-"| SPK
    PSU -.->|"PSU (-)"| GND
    B3 -.->|"JA5 / JB5 / JC5 GND"| GND
    MIC -.->|"GND"| GND
    LCD -.->|"GND"| GND
    AMP -.->|"GND"| GND
```

---

## Top-Down Basys 3 Pmod Socket Map (Rev B)

Stand the Basys 3 upright with the **VGA port at the top** and the **switches at the bottom**:

```text
          [Micro-USB]        [VGA]              [USB]
   ┌──────────────────────────────────────────────────────────┐
   │  JA (top-left)                           JB (top-right)  │
   │  ┌───────┐                               ┌───────┐       │
   │  │6  3V3 │← Red (Mic VDD)   SCL (LCD) ←  │1  A14 │       │
   │  │5  GND │← Blk (Mic GND)   SDA (LCD) ←  │2  A16 │       │
   │  │4  G2  │← Mic L/R         (empty)      │3      │       │
   │  │3  J2  │← Mic SD          (empty)      │4      │       │
   │  │2  L2  │← Mic WS          Blk (GND) ←  │5  GND │       │
   │  │1  J1  │← Mic SCK         Red (3V3) ←  │6  3V3 │       │
   │  └───────┘                               └───────┘       │
   │                                                          │
   │  JXADC (unused)             [BTNU]       JC (bot-right)  │
   │                        [BTNL][BTNC][BTNR]┌───────┐       │
   │                             [BTND]       │1  K17 │→ BCLK │
   │                                          │2  M18 │→ LRC  │
   │                                          │3  N17 │→ DIN  │
   │                                          │4  P18 │→ SD*  │
   │                                          │5  GND │→ GND  │
   │                                          │6  3V3 │ EMPTY!│
   │                                          └───────┘       │
   │  LD15..LD11 (Spk VU)  LD10..LD5 (Mic VU)  LD4..LD0  SW0  │
   └──────────────────────────────────────────────────────────┘
```
> *`JC4` (`SD/EN`): leave unconnected if your amp breakout pulls `SD/EN` up to 5 V. **Always leave `JC6` (3V3) empty!***

---

## Bag 1 — Common Ground Rail (Do This First!)

| From | To | DC Voltage |
|---|---|---|
| External Bench PSU **`(−)` / GND** | Breadboard **`−` (blue/black) rail** | **0 V** |
| Basys 3 **`JC5` (GND)** | Same breadboard **`−` rail** | **0 V** |
| MAX98357A **`GND`** | Same breadboard **`−` rail** | **0 V** |

> If the PSU and Basys 3 do not share GND, the speaker will be silent or buzz.

---

## Bag 2 — INMP441 Microphone → Pmod **`JA`** (3.3 V)

| Step | INMP441 Pin | Basys 3 Pin | FPGA Pad | DC Level |
|---:|---|---|---|---|
| 1 | `SCK` | **`JA1`** | `J1` | 3.3 V clock |
| 2 | `WS` | **`JA2`** | `L2` | 3.3 V word select |
| 3 | `SD` | **`JA3`** | `J2` | 3.3 V data (FPGA pulldown) |
| 4 | `L/R` | **`JA4`** | `G2` | 0 V (driven LOW = Left) |
| 5 | `GND` | **`JA5`** | — | **0 V** |
| 6 | `VDD` | **`JA6`** | — | **3.3 V DC** |

---

## Bag 3 — LCD1602 Screen → Pmod **`JB`** (3.3 V Default)

| Step | LCD Backpack Pin | Basys 3 Pin | FPGA Pad | DC Level |
|---:|---|---|---|---|
| 1 | `SCL` | **`JB1`** | `A14` | 3.3 V I²C clock |
| 2 | `SDA` | **`JB2`** | `A16` | 3.3 V I²C data |
| 3 | `GND` | **`JB5`** | — | **0 V** |
| 4 | `VCC` | **`JB6`** | — | **3.3 V DC** |

- **Dim or blank letters?** Slowly turn the small **blue contrast screw** on the back of the I²C backpack!
- **Still faint and want 5 V LCD power?** Insert your **5 V ↔ 3.3 V bidirectional converter** between `JB` and the LCD:

| Converter Side | Pin | Connect To | DC Level |
|---|---|---|---|
| **`LV` (3.3 V)** | `LV`, `GND`, `LV1`, `LV2` | `JB6` (3V3), `JB5` (GND), `JB1` (SCL), `JB2` (SDA) | **3.3 V** |
| **`HV` (5.0 V)** | `HV`, `GND`, `HV1`, `HV2` | External `5 V (+)`, Common `GND`, LCD `SCL`, LCD `SDA` | **5.0 V** |
| LCD Power | `VCC`, `GND` | External `5 V (+)`, Common `GND` | **5.0 V** |

---

## Bag 4 — MAX98357A Amp + 8 Ω Speaker → Pmod **`JC`**

| Step | MAX98357A / Speaker Pin | Connect To | FPGA Pad | DC Level |
|---:|---|---|---|---|
| 1 | Amp `BCLK` | **`JC1`** | `K17` | 3.3 V logic |
| 2 | Amp `LRC` | **`JC2`** | `M18` | 3.3 V logic |
| 3 | Amp `DIN` | **`JC3`** | `N17` | 3.3 V logic |
| 4 | Amp `SD` / `EN` | **`JC4`** *(skip if pulled to 5 V)* | `P18` | 3.3 V logic |
| 5 | Amp `GND` | **`JC5`** + **Common GND rail** | — | **0 V** |
| 6 | Amp `VIN` | **External PSU `(+)`** *(NOT `JC6`!)* | — | **3.3 V (quiet) or 5.0 V (loud)** |
| 7 | Speaker **`+` / `−`** | Amp screw block **`+` / `−`** | — | Audio output only |

---

## Bag 5 — 10-Second Smoke Check & Controls Cheat Sheet

### Before Turning Power ON
- [ ] **`JC6` (3V3)** is **EMPTY** (not touching external PSU `+`).
- [ ] **External PSU `+`** touches **ONLY** `MAX98357A VIN` (and `HV`/LCD `VCC` if using the 5 V converter).
- [ ] **Common GND** links `PSU (−)` ↔ `JC5` ↔ `Amp GND`.
- [ ] Speaker wires go **only** to the amp's `+` / `−` screw block.
- [ ] LCD `SCL`→`JB1`, `SDA`→`JB2` (never swapped).

### Controls & LEDs Once Powered ON
| Control | Action |
|---|---|
| **`BTNC`** (center) | **Push-to-Talk:** press & hold — **1 s warmup**, then records & streams; release to translate |
| **`BTNR`** (right) | **Replay Speaker:** replays the last translation on the speaker |
| **`BTNU`** (up) | **Reset:** returns FPGA to `IDLE` and re-runs LCD init |
| **`SW0`** (far-right) | Hardware fallback: DOWN=`0` (PTT), UP=`1` (Autonomous Auto-VAD). GUI toggle overrides live |

| LEDs | Meaning |
|---|---|
| `LD0` | Recording / draining mic audio |
| `LD1` | Warming up (1 s) or waiting for NPU response |
| `LD2` | Playing translated audio to speaker |
| `LD3` | Fault **or** LCD not responding on `JB` (OFF = LCD OK!) |
| `LD4` | Idle / ready |
| **`LD5`–`LD10`** | Live **microphone volume (VU)** |
| **`LD11`–`LD15`** | Live **speaker playback volume (VU)** |
