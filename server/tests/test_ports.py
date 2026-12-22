import unittest
from types import SimpleNamespace

from server.config import Config
from server.ports import detect_fpga_port, resolve_port_candidates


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
