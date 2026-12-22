# `server/ports.py`

**Source:** [server/ports.py](../../../server/ports.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Vivado-style serial port discovery, FTDI/Basys 3 scoring, and candidate resolution (`auto` with optional manual fallback COM port).

## Key Symbols

| Symbol | Role |
|---|---|
| `list_serial_ports()` | Sorted wrapper over `serial.tools.list_ports.comports()` |
| `score_fpga_port(port)` | Scores ports (`100` Digilent Basys 3 FT2232H, `85` FT2232H, `65` FTDI/USB Serial, `40` generic USB-UART; `0` Bluetooth) |
| `detect_fpga_port(ports)` | Picks the unique best FPGA port or returns an actionable reason when absent/ambiguous |
| `resolve_port_candidates(port, fallback_port)` | Returns ordered `(device, reason)` candidates: manual-only, or auto-detected followed by optional manual fallback |
| `ConnectedDevice` / `list_usb_pnp_devices()` | Dataclass + read-only Windows PnP USB/Ports query (`Get-PnpDevice`, filtered & secret-free) |
| `list_connected_devices()` / `format_connected_devices()` | Combines serial COM + USB/FPGA devices, deduplicates COM rows, sorts `[FPGA]` first, formats human-readable or JSON output |

## Related & Verification

- Used by [server/bridge.py](../../../server/bridge.py) and [server/__main__.py](../../../server/__main__.py).
- Verified by `server/tests/test_ports.py` in [tests.md](tests.md).
