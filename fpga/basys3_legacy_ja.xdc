# Basys 3 projectfpga1: legacy amplifier on Pmod JA's lower row.
# Use this file OR basys3.xdc, never both.
# Pin reference: Digilent Basys-3-Master.xdc (Basys 3 rev. B).
set_property CONFIG_VOLTAGE 3.3 [current_design]
set_property CFGBVS VCCO [current_design]
set_property -dict {PACKAGE_PIN W5 IOSTANDARD LVCMOS33} [get_ports clk]
create_clock -name sys_clk -period 10.000 [get_ports clk]

# Active-high BTNU reset, BTNC push-to-talk, BTNR replay last, SW0 auto mode.
set_property -dict {PACKAGE_PIN T18 IOSTANDARD LVCMOS33} [get_ports rst_btn]
set_property -dict {PACKAGE_PIN U18 IOSTANDARD LVCMOS33} [get_ports ptt_btn]
set_property -dict {PACKAGE_PIN T17 IOSTANDARD LVCMOS33} [get_ports replay_btn]
set_property -dict {PACKAGE_PIN V17 IOSTANDARD LVCMOS33} [get_ports mode_auto]

# On-board USB-UART, direction relative to the FPGA.
set_property -dict {PACKAGE_PIN A18 IOSTANDARD LVCMOS33} [get_ports uart_txd]
set_property -dict {PACKAGE_PIN B18 IOSTANDARD LVCMOS33} [get_ports uart_rxd]

# INMP441 on JA1..JA4. Bias SD low while the microphone is tri-stated.
set_property -dict {PACKAGE_PIN J1 IOSTANDARD LVCMOS33} [get_ports mic_sck]
set_property -dict {PACKAGE_PIN L2 IOSTANDARD LVCMOS33} [get_ports mic_ws]
set_property -dict {PACKAGE_PIN J2 IOSTANDARD LVCMOS33 PULLTYPE PULLDOWN} [get_ports mic_sd]
set_property -dict {PACKAGE_PIN G2 IOSTANDARD LVCMOS33} [get_ports mic_lr]

# LCD I2C on JB1/JB2: use external pull-ups to 3.3 V on the FPGA side.
# A 5 V backpack with pull-ups to 5 V must not be wired directly to these pins.
set_property -dict {PACKAGE_PIN A14 IOSTANDARD LVCMOS33} [get_ports lcd_scl]
set_property -dict {PACKAGE_PIN A16 IOSTANDARD LVCMOS33} [get_ports lcd_sda]

# MAX98357 on JA7, JA8, JA9 and JA10.
set_property -dict {PACKAGE_PIN H1 IOSTANDARD LVCMOS33} [get_ports amp_bclk]
set_property -dict {PACKAGE_PIN K2 IOSTANDARD LVCMOS33} [get_ports amp_lrc]
set_property -dict {PACKAGE_PIN H2 IOSTANDARD LVCMOS33} [get_ports amp_din]
set_property -dict {PACKAGE_PIN G3 IOSTANDARD LVCMOS33} [get_ports amp_sd]

set_property -dict {PACKAGE_PIN U16 IOSTANDARD LVCMOS33} [get_ports {led[0]}]
set_property -dict {PACKAGE_PIN E19 IOSTANDARD LVCMOS33} [get_ports {led[1]}]
set_property -dict {PACKAGE_PIN U19 IOSTANDARD LVCMOS33} [get_ports {led[2]}]
set_property -dict {PACKAGE_PIN V19 IOSTANDARD LVCMOS33} [get_ports {led[3]}]
set_property -dict {PACKAGE_PIN W18 IOSTANDARD LVCMOS33} [get_ports {led[4]}]
set_property -dict {PACKAGE_PIN U15 IOSTANDARD LVCMOS33} [get_ports {led[5]}]
set_property -dict {PACKAGE_PIN U14 IOSTANDARD LVCMOS33} [get_ports {led[6]}]
set_property -dict {PACKAGE_PIN V14 IOSTANDARD LVCMOS33} [get_ports {led[7]}]
set_property -dict {PACKAGE_PIN V13 IOSTANDARD LVCMOS33} [get_ports {led[8]}]
set_property -dict {PACKAGE_PIN V3  IOSTANDARD LVCMOS33} [get_ports {led[9]}]
set_property -dict {PACKAGE_PIN W3  IOSTANDARD LVCMOS33} [get_ports {led[10]}]
set_property -dict {PACKAGE_PIN U3  IOSTANDARD LVCMOS33} [get_ports {led[11]}]
set_property -dict {PACKAGE_PIN P3  IOSTANDARD LVCMOS33} [get_ports {led[12]}]
set_property -dict {PACKAGE_PIN N3  IOSTANDARD LVCMOS33} [get_ports {led[13]}]
set_property -dict {PACKAGE_PIN P1  IOSTANDARD LVCMOS33} [get_ports {led[14]}]
set_property -dict {PACKAGE_PIN L1  IOSTANDARD LVCMOS33} [get_ports {led[15]}]

# Asynchronous pad inputs: synchronize/debounce in RTL as appropriate.
# Paths between synchronizer stages remain timed by sys_clk.
set_false_path -from [get_ports {rst_btn ptt_btn replay_btn mode_auto uart_rxd lcd_scl lcd_sda}]
# No board/peripheral I2S input/output delays are specified here. Pin mapping
# and internal timing do not establish external I2S setup/hold closure.
