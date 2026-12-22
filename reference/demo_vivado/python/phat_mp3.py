#!/usr/bin/env python3
"""
phat_mp3.py - Phat file MP3 (hoac WAV/FLAC) ra loa qua Basys 3 + MAX98357A.
(Muon vua phat vua ghi am: dung song_cong.py)

Can cai:  pip install pyserial numpy miniaudio

Vi du:
    python phat_mp3.py --port COM5 bai_hat.mp3
    python phat_mp3.py --port COM5 --volume 0.3 bai_hat.mp3

Giao thuc:
  Laptop -> FPGA: moi mau 3 byte [1 s23..s17][0 s16..s10][0 s9..s3], 2 Mbaud.
                  Byte 0x7F = lenh xoa FIFO.
  FPGA -> laptop: goi mau mic 3 byte (cung dinh dang), xen giua cac goi la
                  byte credit 0x4B: moi byte = FPGA vua phat xong 256 mau.
  FIFO tren FPGA chua 8192 mau. Laptop gui truoc 7680 mau, sau do moi
  credit thi gui them 256 mau -> FIFO khong bao gio tran.
"""
import argparse
import sys
import time
from array import array

import numpy as np

FS_FPGA = 100_000_000 / 2048        # 48828.125 Hz
FIFO_DEPTH = 8192
CREDIT = 256
INITIAL = FIFO_DEPTH - 2 * CREDIT   # 7680 mau gui truoc
CREDIT_BYTE = 0x4B
FLUSH_CMD = b"\x7f" * 8


class UartParser:
    """Tach dong byte FPGA -> laptop thanh mau mic (21 bit co dau) va credit."""

    def __init__(self, keep_samples=False):
        self.keep = keep_samples
        self.samples = array("i")
        self.credits = 0
        self.st = 0
        self.b0 = 0
        self.b1 = 0

    def resync(self):
        self.st = 0

    def feed(self, data):
        """Xu ly mot doan byte. Tra ve so credit vua nhan."""
        st, b0, b1, keep = self.st, self.b0, self.b1, self.keep
        out = self.samples
        cr = 0
        for b in data:
            if b & 0x80:                 # dau goi mau
                b0 = b & 0x7F
                st = 1
            elif st == 1:
                b1 = b
                st = 2
            elif st == 2:
                if keep:
                    v = (b0 << 14) | (b1 << 7) | b
                    out.append(v - (1 << 21) if v & 0x100000 else v)
                st = 0
            elif b == CREDIT_BYTE:       # byte 0xxxxxxx giua cac goi = credit
                cr += 1
        self.st, self.b0, self.b1 = st, b0, b1
        self.credits += cr
        return cr


def load_audio(path):
    """Giai ma MP3/WAV/FLAC thanh mono int16 o tan so lay mau cua FPGA."""
    try:
        import miniaudio
    except ImportError:
        sys.exit("Chua cai 'miniaudio'. Cai: pip install miniaudio")
    d = miniaudio.decode_file(
        path,
        output_format=miniaudio.SampleFormat.SIGNED16,
        nchannels=1,                       # tron stereo thanh mono
        sample_rate=round(FS_FPGA),        # 48828 Hz
    )
    return np.frombuffer(d.samples, dtype=np.int16).copy()


def pack(pcm16, volume):
    """int16 -> mang (n, 3) byte theo dinh dang cua FPGA."""
    x = np.clip(np.round(pcm16.astype(np.float64) * volume), -32768, 32767).astype(np.int32)
    v = (x << 5) & 0x1FFFFF                 # 16 bit -> 21 bit cao cua mau 24 bit
    out = np.empty((len(v), 3), dtype=np.uint8)
    out[:, 0] = 0x80 | (v >> 14)
    out[:, 1] = (v >> 7) & 0x7F
    out[:, 2] = v & 0x7F
    return out


def start_session(ser, parser):
    """Xoa FIFO tren FPGA, bo du lieu cu, bat dau ghi/nghe tu day."""
    ser.write(FLUSH_CMD)
    ser.flush()
    time.sleep(0.15)
    ser.reset_input_buffer()
    parser.resync()


def stream(ser, frames, parser, fs=FS_FPGA, progress=True, tail=0.3):
    """Gui cac mau xuong FPGA theo credit, dong thoi doc (va ghi) du lieu mic.
    Tra ve so mau da gui."""
    n = len(frames)
    start_session(ser, parser)

    sent = 0
    allowed = INITIAL
    last_credit = time.time()
    warned = False
    while sent < n:
        if sent < allowed:
            k = min(allowed, n) - sent
            ser.write(frames[sent:sent + k].tobytes())
            sent += k
        got = parser.feed(ser.read(ser.in_waiting or 1))
        if got:
            allowed += got * CREDIT
            last_credit = time.time()
        elif time.time() - last_credit > 2.0 and not warned:
            print("\nKhong nhan duoc credit tu FPGA. Bitstream moi da nap chua? "
                  "Da dong Vivado Hardware Manager chua?")
            warned = True
        if progress:
            print(f"\r  {sent / n * 100:5.1f}%  ({sent / fs:6.1f} / {n / fs:.1f} s)",
                  end="", flush=True)

    # cho FIFO tren FPGA phat het, van tiep tuc doc du lieu mic
    outstanding = max(sent - (allowed - INITIAL), 0)
    t_end = time.time() + outstanding / fs + tail
    while time.time() < t_end:
        parser.feed(ser.read(ser.in_waiting or 1))
    if progress:
        print()
    return sent


def open_port(port, baud):
    import serial
    ser = serial.Serial(port, baud, timeout=0.05, write_timeout=5)
    if hasattr(ser, "set_buffer_size"):         # Windows
        try:
            ser.set_buffer_size(rx_size=1 << 20, tx_size=1 << 18)
        except Exception:
            pass
    return ser


def main():
    ap = argparse.ArgumentParser(description="Phat MP3 ra loa qua Basys 3 + MAX98357A")
    ap.add_argument("file", help="File am thanh (mp3, wav, flac)")
    ap.add_argument("--port", required=True, help="Cong COM cua Basys 3, vd COM5")
    ap.add_argument("--baud", type=int, default=2_000_000)
    ap.add_argument("--volume", type=float, default=0.5,
                    help="Am luong 0..1 (mac dinh 0.5; MAX98357A kha to)")
    args = ap.parse_args()

    pcm = load_audio(args.file)
    print(f"Da giai ma {args.file}: {len(pcm) / FS_FPGA:.1f} s, mono, {round(FS_FPGA)} Hz")
    frames = pack(pcm, args.volume)

    with open_port(args.port, args.baud) as ser:
        print("Dang phat... (Ctrl+C de dung)")
        try:
            stream(ser, frames, UartParser(keep_samples=False))
            print("Xong.")
        except KeyboardInterrupt:
            ser.write(FLUSH_CMD)                # xoa FIFO -> loa im ngay
            ser.flush()
            print("\nDa dung.")


if __name__ == "__main__":
    main()
