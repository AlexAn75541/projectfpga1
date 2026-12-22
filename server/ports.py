"""Serial port discovery and Vivado-style auto-connect scoring for Basys 3."""
import logging

from serial.tools import list_ports

LOG = logging.getLogger(__name__)

BASYS3_FTDI_VID = 0x0403
BASYS3_FTDI_PID = 0x6010
GENERIC_USB_UART_VIDS = {0x10C4, 0x1A86, 0x067B, 0x2341, 0x0483}
_BLUETOOTH_MARKERS = ("bluetooth", "bthmodem", "bthenum")


def list_serial_ports():
    return sorted(list_ports.comports(), key=lambda p: p.device)


def _port_text(port) -> str:
    parts = (
        getattr(port, "description", "") or "",
        getattr(port, "manufacturer", "") or "",
        getattr(port, "product", "") or "",
        getattr(port, "hwid", "") or "",
        getattr(port, "serial_number", "") or "",
        getattr(port, "interface", "") or "",
    )
    return " ".join(str(part) for part in parts).casefold()


def score_fpga_port(port) -> tuple[int, str]:
    text = _port_text(port)
    if any(marker in text for marker in _BLUETOOTH_MARKERS):
        return 0, ""
    vid = getattr(port, "vid", None)
    pid = getattr(port, "pid", None)
    hwid = (getattr(port, "hwid", "") or "").casefold()
    desc = (getattr(port, "description", "") or "").casefold()

    is_ft2232h = (vid == BASYS3_FTDI_VID and pid == BASYS3_FTDI_PID) or (
        "vid_0403" in hwid and "pid_6010" in hwid
    )
    if is_ft2232h:
        if any(marker in text for marker in ("digilent", "basys", "210183")):
            return 100, "Digilent Basys 3 (FTDI FT2232H)"
        return 85, "FTDI FT2232H USB-UART (Basys 3 bridge)"
    if vid == BASYS3_FTDI_VID or any(marker in text for marker in ("ftdi", "digilent", "usb serial port")):
        return 65, "FTDI USB Serial Port"
    if vid in GENERIC_USB_UART_VIDS or "usb" in hwid or "usb" in desc:
        return 40, "USB Serial adapter"
    return 0, ""


def detect_fpga_port(ports=None) -> tuple[str | None, str]:
    available = list_serial_ports() if ports is None else list(ports)
    scored = []
    for port in available:
        score, reason = score_fpga_port(port)
        LOG.debug(
            "Port scan: device=%s vid=%s pid=%s hwid=%r desc=%r score=%d reason=%r",
            port.device,
            f"0x{port.vid:04X}" if getattr(port, "vid", None) is not None else "-",
            f"0x{port.pid:04X}" if getattr(port, "pid", None) is not None else "-",
            getattr(port, "hwid", "") or "",
            getattr(port, "description", "") or "",
            score,
            reason,
        )
        if score > 0:
            scored.append((score, port.device, reason))
    if not scored:
        msg = "Auto-connect: no FPGA USB-UART port detected; plug in Basys 3 or specify a COM port"
        LOG.debug("Port detect: none (%s)", msg)
        return None, msg
    scored.sort(key=lambda item: (-item[0], item[1]))
    best_score, best_device, best_reason = scored[0]
    if best_score >= 65 or (best_score == 40 and len(scored) == 1):
        LOG.debug("Port detect: selected %s (score=%d, %s)", best_device, best_score, best_reason)
        return best_device, best_reason
    msg = "Auto-connect: multiple generic USB serial ports found; specify --port COMx"
    LOG.debug("Port detect: ambiguous candidates=%s", [(d, s) for s, d, _ in scored])
    return None, msg


def resolve_port_candidates(
    configured_port: str, *, fallback_port: str = "", ports=None
) -> tuple[list[tuple[str, str]], str]:
    port = configured_port.strip()
    if port.casefold() != "auto":
        candidates = [(port.upper(), "manual COM port")]
        LOG.debug("Port resolve: manual candidates=%s", candidates)
        return candidates, ""
    detected, reason = detect_fpga_port(ports)
    candidates: list[tuple[str, str]] = []
    if detected:
        candidates.append((detected.upper(), f"auto-detected: {reason}"))
    fallback = fallback_port.strip()
    if fallback and fallback.upper() != (detected or "").upper():
        fb_reason = (
            "manual fallback after auto-connect"
            if detected
            else f"manual fallback ({reason})"
        )
        candidates.append((fallback.upper(), fb_reason))
    if candidates:
        LOG.debug("Port resolve: auto candidates=%s", candidates)
        return candidates, ""
    LOG.debug("Port resolve: no candidates (%s)", reason)
    return [], reason
