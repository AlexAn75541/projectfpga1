import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from server import __main__ as cli_main
from server.config import Config
from server.ports import (
    _parse_pnp_json,
    detect_fpga_port,
    format_connected_devices,
    list_connected_devices,
    resolve_port_candidates,
)


def fake_port(device, description="", *, vid=None, pid=None, hwid="", manufacturer="", product="", serial_number=""):
    return SimpleNamespace(
        device=device,
        description=description,
        vid=vid,
        pid=pid,
        hwid=hwid,
        manufacturer=manufacturer,
        product=product,
        serial_number=serial_number,
        interface=None,
    )


class PortAutoConnectTests(unittest.TestCase):
    def test_prefers_digilent_basys3_over_bluetooth_and_generic_usb(self):
        ports = [
            fake_port("COM3", "Standard Serial over Bluetooth link", hwid="BTHENUM\\{00001101}"),
            fake_port("COM4", "Silicon Labs CP210x USB to UART Bridge", vid=0x10C4, pid=0xEA60, hwid="USB VID:PID=10C4:EA60"),
            fake_port(
                "COM7",
                "USB Serial Port (COM7)",
                vid=0x0403,
                pid=0x6010,
                hwid="USB VID:PID=0403:6010 SER=210183C09F67B",
                manufacturer="FTDI",
                product="Digilent USB Device",
            ),
        ]
        device, reason = detect_fpga_port(ports)
        self.assertEqual(device, "COM7")
        self.assertIn("Digilent Basys 3", reason)

    def test_single_generic_usb_succeeds_and_multiple_generic_require_manual_port(self):
        single = [
            fake_port("COM3", "Bluetooth link", hwid="BTHMODEM"),
            fake_port("COM9", "USB Serial Device (COM9)", vid=0x1A86, pid=0x7523, hwid="USB VID:PID=1A86:7523"),
        ]
        self.assertEqual(detect_fpga_port(single)[0], "COM9")

        ambiguous = [
            fake_port("COM8", "CH340 USB Serial", vid=0x1A86, pid=0x7523, hwid="USB VID:PID=1A86:7523"),
            fake_port("COM9", "CP2102 USB Serial", vid=0x10C4, pid=0xEA60, hwid="USB VID:PID=10C4:EA60"),
        ]
        device, reason = detect_fpga_port(ambiguous)
        self.assertIsNone(device)
        self.assertIn("multiple generic USB serial ports", reason)

    def test_resolve_candidates_supports_auto_with_manual_fallback(self):
        basys = [
            fake_port("COM7", "USB Serial Port (COM7)", vid=0x0403, pid=0x6010, hwid="USB VID:PID=0403:6010"),
        ]
        candidates, err = resolve_port_candidates("auto", fallback_port="COM5", ports=basys)
        self.assertEqual(err, "")
        self.assertEqual([c[0] for c in candidates], ["COM7", "COM5"])

        # Same port is not duplicated.
        candidates, _ = resolve_port_candidates("auto", fallback_port="COM7", ports=basys)
        self.assertEqual([c[0] for c in candidates], ["COM7"])

        # No detected FPGA -> falls back directly to manual fallback port.
        candidates, err = resolve_port_candidates("auto", fallback_port="com5", ports=[])
        self.assertEqual(err, "")
        self.assertEqual([c[0] for c in candidates], ["COM5"])

        # Neither detected nor fallback -> empty with actionable error.
        candidates, err = resolve_port_candidates("auto", fallback_port="", ports=[])
        self.assertEqual(candidates, [])
        self.assertIn("no FPGA USB-UART port detected", err)

        # Explicit manual port bypasses auto-detection.
        candidates, err = resolve_port_candidates("com6", fallback_port="COM5", ports=basys)
        self.assertEqual(err, "")
        self.assertEqual(candidates, [("COM6", "manual COM port")])

    def test_config_validates_auto_manual_and_fallback_port(self):
        self.assertEqual(Config().port, "auto")
        self.assertEqual(Config(port="COM5", fallback_port="COM7").validate().port, "COM5")
        self.assertEqual(Config(port="AUTO", fallback_port="com5").validate().fallback_port, "com5")
        with self.assertRaises(ValueError):
            Config(port="COM0").validate()
        with self.assertRaises(ValueError):
            Config(port="auto", fallback_port="BADPORT").validate()

    def test_parse_pnp_json_handles_single_dict_and_list(self):
        single = json.dumps({
            "Status": "OK",
            "Class": "USB",
            "FriendlyName": "USB Serial Converter A",
            "Manufacturer": "FTDI",
            "InstanceId": r"USB\VID_0403&PID_6010\210183C09F67A",
        })
        parsed_single = _parse_pnp_json(single)
        self.assertEqual(len(parsed_single), 1)
        self.assertTrue(parsed_single[0].is_fpga)
        self.assertEqual(parsed_single[0].vid_pid, "0403:6010")

        many = json.dumps([
            {
                "Status": "OK",
                "Class": "Ports",
                "FriendlyName": "USB Serial Port (COM7)",
                "Manufacturer": "FTDI",
                "InstanceId": r"FTDIBUS\VID_0403+PID_6010+210183B\0000",
            },
            {
                "Status": "OK",
                "Class": "USBDevice",
                "FriendlyName": "APP Mode",
                "Manufacturer": "WinUsb Device",
                "InstanceId": r"USB\VID_5986&PID_2183&MI_02\7&1234&0&0002",
            },
        ])
        parsed_many = _parse_pnp_json(many)
        self.assertEqual(len(parsed_many), 2)
        self.assertEqual(parsed_many[0].device, "COM7")
        self.assertTrue(parsed_many[0].is_fpga)
        self.assertFalse(parsed_many[1].is_fpga)
        self.assertEqual(_parse_pnp_json("not json"), [])

    def test_list_and_format_connected_devices_dedups_com_and_orders_fpga_first(self):
        serial_ports = [
            fake_port("COM3", "Bluetooth link", hwid="BTHMODEM"),
            fake_port(
                "COM7",
                "USB Serial Port (COM7)",
                vid=0x0403,
                pid=0x6010,
                hwid="USB VID:PID=0403:6010 SER=210183C09F67B",
                manufacturer="FTDI",
                product="Digilent USB Device",
            ),
        ]
        usb_pnp = _parse_pnp_json(json.dumps([
            {
                "Status": "OK",
                "Class": "Ports",
                "FriendlyName": "USB Serial Port (COM7)",
                "Manufacturer": "FTDI",
                "InstanceId": r"FTDIBUS\VID_0403+PID_6010+210183B\0000",
            },
            {
                "Status": "OK",
                "Class": "USB",
                "FriendlyName": "USB Composite Device",
                "Manufacturer": "Standard USB",
                "InstanceId": r"USB\VID_0403&PID_6010\210183C09F67",
            },
        ]))
        devices = list_connected_devices(ports=serial_ports, usb_devices=usb_pnp)
        self.assertEqual([d.device for d in devices], ["COM7", "USB", "COM3"])
        self.assertTrue(devices[0].is_fpga)
        self.assertTrue(devices[1].is_fpga)
        text = format_connected_devices(devices)
        self.assertIn("Serial / COM Ports (2):", text)
        self.assertIn("Connected USB / FPGA Devices (1):", text)
        self.assertIn("[FPGA] COM7:", text)
        self.assertEqual(format_connected_devices([]), "No connected serial or USB devices found.")

    def test_cli_devices_json_output(self):
        fake = list_connected_devices(
            ports=[fake_port("COM7", "USB Serial Port (COM7)", vid=0x0403, pid=0x6010, hwid="USB VID:PID=0403:6010")],
            usb_devices=[],
        )
        buf = io.StringIO()
        with patch.object(cli_main, "list_connected_devices", return_value=fake), redirect_stdout(buf):
            rc = cli_main.main(["--devices", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["device"], "COM7")
        self.assertTrue(payload[0]["is_fpga"])
