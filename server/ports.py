"""Serial port discovery, connected USB/FPGA listing, and auto-connect scoring."""
import json
import logging
import os
import re
import subprocess
from dataclasses import asdict, dataclass
from types import SimpleNamespace

from serial.tools import list_ports

LOG = logging.getLogger(__name__)

BASYS3_FTDI_VID = 0x0403
BASYS3_FTDI_PID = 0x6010
GENERIC_USB_UART_VIDS = {0x10C4, 0x1A86, 0x067B, 0x2341, 0x0483}
_BLUETOOTH_MARKERS = ("bluetooth", "bthmodem", "bthenum")
_VID_PID_RE = re.compile(
    r"(?i)VID[_:=]([0-9A-F]{4})[&:\s]+PID[_:=]([0-9A-F]{4})|VID:PID=([0-9A-F]{4}):([0-9A-F]{4})"
)
_COM_PORT_RE = re.compile(r"(?i)\((COM[1-9][0-9]{0,4})\)")
_PNP_QUERY = (
    "Get-PnpDevice -PresentOnly -Class Ports,USB,USBDevice -ErrorAction SilentlyContinue "
    "| Where-Object { $_.FriendlyName -and $_.FriendlyName -notmatch "
    "'Root Hub|Host Controller|Root Router|Host Router|Generic.*USB Hub' } "
    "| Select-Object Status,Class,FriendlyName,Manufacturer,InstanceId "
    "| ConvertTo-Json -Compress"
)


@dataclass(frozen=True, slots=True)
class ConnectedDevice:
    kind: str
    device: str
    name: str
    manufacturer: str = ""
    vid_pid: str = ""
    serial_number: str = ""
    hwid: str = ""
    status: str = "OK"
    is_fpga: bool = False
    fpga_reason: str = ""
    score: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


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


def _extract_vid_pid(text: str) -> tuple[str, int | None, int | None]:
    match = _VID_PID_RE.search(text or "")
    if not match:
        return "", None, None
    vid_s = match.group(1) or match.group(3)
    pid_s = match.group(2) or match.group(4)
    return f"{vid_s.upper()}:{pid_s.upper()}", int(vid_s, 16), int(pid_s, 16)


def _parse_pnp_json(raw: str) -> list[ConnectedDevice]:
    text = (raw or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        LOG.debug("PnP JSON parse failed (len=%d)", len(text))
        return []
    items = [data] if isinstance(data, dict) else data if isinstance(data, list) else []
    devices: list[ConnectedDevice] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        friendly = str(item.get("FriendlyName") or "").strip()
        if not friendly:
            continue
        cls_name = str(item.get("Class") or "USB").strip()
        manufacturer = str(item.get("Manufacturer") or "").strip()
        instance_id = str(item.get("InstanceId") or "").strip()
        status = str(item.get("Status") or "OK").strip()
        vid_pid, vid, pid = _extract_vid_pid(instance_id)
        probe = SimpleNamespace(
            description=friendly,
            manufacturer=manufacturer,
            product=friendly,
            hwid=instance_id,
            serial_number="",
            interface=cls_name,
            vid=vid,
            pid=pid,
        )
        score, reason = score_fpga_port(probe)
        com_match = _COM_PORT_RE.search(friendly) if cls_name.casefold() == "ports" else None
        device = com_match.group(1).upper() if com_match else cls_name
        devices.append(
            ConnectedDevice(
                kind="usb",
                device=device,
                name=friendly,
                manufacturer=manufacturer,
                vid_pid=vid_pid,
                hwid=instance_id,
                status=status,
                is_fpga=score >= 65,
                fpga_reason=reason,
                score=score,
            )
        )
    return devices


def list_usb_pnp_devices(*, timeout: float = 8.0) -> list[ConnectedDevice]:
    if os.name != "nt":
        return []
    windows = os.environ.get("SystemRoot", r"C:\Windows")
    powershell = os.path.join(windows, r"System32\WindowsPowerShell\v1.0\powershell.exe")
    env = {
        k: v for k, v in os.environ.items()
        if k not in ("LEMONADE_API_KEY", "GOOGLE_CLOUD_ACCESS_TOKEN")
    }
    try:
        proc = subprocess.run(
            [powershell, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _PNP_QUERY],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        LOG.debug("PnP USB query failed: %s", type(exc).__name__)
        return []
    if proc.returncode != 0:
        LOG.debug("PnP USB query exited with %d", proc.returncode)
        return []
    return _parse_pnp_json(proc.stdout)


def list_connected_devices(
    *, include_usb: bool = True, ports=None, usb_devices=None
) -> list[ConnectedDevice]:
    serial_ports = list_serial_ports() if ports is None else list(ports)
    detected, _ = detect_fpga_port(serial_ports)
    devices: list[ConnectedDevice] = []
    seen_com: set[str] = set()
    for port in serial_ports:
        dev_name = port.device.upper()
        seen_com.add(dev_name)
        score, reason = score_fpga_port(port)
        vid = getattr(port, "vid", None)
        pid = getattr(port, "pid", None)
        hwid = getattr(port, "hwid", "") or ""
        if vid is not None and pid is not None:
            vid_pid = f"{vid:04X}:{pid:04X}"
        else:
            vid_pid, _, _ = _extract_vid_pid(hwid)
        is_fpga = score >= 65 or (detected is not None and dev_name == detected.upper())
        devices.append(
            ConnectedDevice(
                kind="serial",
                device=dev_name,
                name=getattr(port, "description", "") or dev_name,
                manufacturer=getattr(port, "manufacturer", "") or "",
                vid_pid=vid_pid,
                serial_number=getattr(port, "serial_number", "") or "",
                hwid=hwid,
                status="OK",
                is_fpga=is_fpga,
                fpga_reason=reason,
                score=score,
            )
        )
    if include_usb:
        pnp_list = list_usb_pnp_devices() if usb_devices is None else list(usb_devices)
        for item in pnp_list:
            if item.device.upper().startswith("COM") and item.device.upper() in seen_com:
                continue
            devices.append(item)
    devices.sort(key=lambda d: (not d.is_fpga, d.kind != "serial", -d.score, d.device, d.name))
    LOG.debug("Connected devices total=%d (include_usb=%s)", len(devices), include_usb)
    for dev in devices:
        LOG.debug(
            "Device: kind=%s fpga=%s device=%s name=%r vid_pid=%s status=%s reason=%r",
            dev.kind, dev.is_fpga, dev.device, dev.name, dev.vid_pid or "-", dev.status, dev.fpga_reason,
        )
    return devices


def format_connected_devices(devices: list[ConnectedDevice]) -> str:
    if not devices:
        return "No connected serial or USB devices found."
    serial_list = [d for d in devices if d.kind == "serial"]
    usb_list = [d for d in devices if d.kind != "serial"]
    lines: list[str] = []
    if serial_list:
        lines.append(f"Serial / COM Ports ({len(serial_list)}):")
        for d in serial_list:
            tag = "[FPGA] " if d.is_fpga else ""
            meta = " · ".join(part for part in (d.vid_pid, d.manufacturer, d.fpga_reason) if part)
            suffix = f"  [{meta}]" if meta else ""
            lines.append(f"  {tag}{d.device}: {d.name}{suffix}")
    else:
        lines.append("Serial / COM Ports (0): none")
    if usb_list:
        if lines:
            lines.append("")
        lines.append(f"Connected USB / FPGA Devices ({len(usb_list)}):")
        for d in usb_list:
            tag = "[FPGA] " if d.is_fpga else ""
            meta = " · ".join(part for part in (d.vid_pid, d.manufacturer, d.fpga_reason) if part)
            suffix = f"  [{meta}]" if meta else ""
            lines.append(f"  {tag}{d.device}: {d.name}{suffix}")
            if d.hwid:
                lines.append(f"    HWID: {d.hwid}")
    return "\n".join(lines)
