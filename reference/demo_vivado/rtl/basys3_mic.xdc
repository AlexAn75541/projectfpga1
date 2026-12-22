## ============================================================================
## basys3_mic.xdc - Constraint cho basys3_mic_top tren Basys 3 (Artix-7 XC7A35T)
## Chan lay theo Basys-3-Master.xdc cua Digilent.
## ============================================================================

## ---- Clock 100 MHz ----
set_property -dict { PACKAGE_PIN W5   IOSTANDARD LVCMOS33 } [get_ports clk]
create_clock -add -name sys_clk_pin -period 10.00 -waveform {0 5} [get_ports clk]

## ---- Nut reset (nut giua) ----
set_property -dict { PACKAGE_PIN U18  IOSTANDARD LVCMOS33 } [get_ports btnC]

## ---- Cong tac ----
## SW0: chon kenh mic
set_property -dict { PACKAGE_PIN V17  IOSTANDARD LVCMOS33 } [get_ports sw0]

## ---- INMP441 tren Pmod JA hang tren ----
## JA1 -> SCK
set_property -dict { PACKAGE_PIN J1   IOSTANDARD LVCMOS33 } [get_ports mic_sck]
## JA2 -> WS
set_property -dict { PACKAGE_PIN L2   IOSTANDARD LVCMOS33 } [get_ports mic_ws]
## JA3 <- SD (keo xuong noi vi mic tha noi chan SD ngoai 24 bit du lieu)
set_property -dict { PACKAGE_PIN J2   IOSTANDARD LVCMOS33 PULLDOWN TRUE } [get_ports mic_sd]
## JA4 -> L/R
set_property -dict { PACKAGE_PIN G2   IOSTANDARD LVCMOS33 } [get_ports mic_lr]

## ---- MAX98357A tren Pmod JA hang duoi ----
## JA7 -> BCLK
set_property -dict { PACKAGE_PIN H1   IOSTANDARD LVCMOS33 } [get_ports amp_bclk]
## JA8 -> LRC
set_property -dict { PACKAGE_PIN K2   IOSTANDARD LVCMOS33 } [get_ports amp_lrc]
## JA9 -> DIN
set_property -dict { PACKAGE_PIN H2   IOSTANDARD LVCMOS33 } [get_ports amp_din]
## JA10 -> SD (bat/tat ampli)
set_property -dict { PACKAGE_PIN G3   IOSTANDARD LVCMOS33 } [get_ports amp_sd]

## JA5/JA11 = GND, JA6/JA12 = 3.3V (chan nguon cua Pmod, khong can khai bao)

## ---- USB-UART (FT2232, cung cong micro-USB dung de nap code) ----
## RsTx: FPGA -> laptop
set_property -dict { PACKAGE_PIN A18  IOSTANDARD LVCMOS33 } [get_ports RsTx]
## RsRx: laptop -> FPGA
set_property -dict { PACKAGE_PIN B18  IOSTANDARD LVCMOS33 } [get_ports RsRx]

## ---- 16 LED ----
set_property -dict { PACKAGE_PIN U16  IOSTANDARD LVCMOS33 } [get_ports {led[0]}]
set_property -dict { PACKAGE_PIN E19  IOSTANDARD LVCMOS33 } [get_ports {led[1]}]
set_property -dict { PACKAGE_PIN U19  IOSTANDARD LVCMOS33 } [get_ports {led[2]}]
set_property -dict { PACKAGE_PIN V19  IOSTANDARD LVCMOS33 } [get_ports {led[3]}]
set_property -dict { PACKAGE_PIN W18  IOSTANDARD LVCMOS33 } [get_ports {led[4]}]
set_property -dict { PACKAGE_PIN U15  IOSTANDARD LVCMOS33 } [get_ports {led[5]}]
set_property -dict { PACKAGE_PIN U14  IOSTANDARD LVCMOS33 } [get_ports {led[6]}]
set_property -dict { PACKAGE_PIN V14  IOSTANDARD LVCMOS33 } [get_ports {led[7]}]
set_property -dict { PACKAGE_PIN V13  IOSTANDARD LVCMOS33 } [get_ports {led[8]}]
set_property -dict { PACKAGE_PIN V3   IOSTANDARD LVCMOS33 } [get_ports {led[9]}]
set_property -dict { PACKAGE_PIN W3   IOSTANDARD LVCMOS33 } [get_ports {led[10]}]
set_property -dict { PACKAGE_PIN U3   IOSTANDARD LVCMOS33 } [get_ports {led[11]}]
set_property -dict { PACKAGE_PIN P3   IOSTANDARD LVCMOS33 } [get_ports {led[12]}]
set_property -dict { PACKAGE_PIN N3   IOSTANDARD LVCMOS33 } [get_ports {led[13]}]
set_property -dict { PACKAGE_PIN P1   IOSTANDARD LVCMOS33 } [get_ports {led[14]}]
set_property -dict { PACKAGE_PIN L1   IOSTANDARD LVCMOS33 } [get_ports {led[15]}]

## ---- Timing I/O ----
## Cac cong I/O deu cham (SCK 3.125 MHz, UART 2 Mbaud) va duoc lay mau
## giua bit, nen bo qua phan tich timing cho chung.
set_false_path -from [get_ports {btnC sw0 mic_sd RsRx}]
set_false_path -to   [get_ports {mic_sck mic_ws mic_lr amp_bclk amp_lrc amp_din amp_sd RsTx led[*]}]

## ---- Cau hinh bitstream ----
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
