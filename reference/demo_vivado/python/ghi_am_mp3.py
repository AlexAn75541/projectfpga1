#!/usr/bin/env python3
"""
ghi_am_mp3.py - Ghi am thanh tu Basys 3 + INMP441 qua cong USB-UART va luu MP3.

Can cai:  pip install pyserial numpy scipy lameenc

Vi du:
    python ghi_am_mp3.py --list-ports
    python ghi_am_mp3.py --port COM5 --seconds 10 --out ghi_am.mp3

Dinh dang du lieu tu FPGA (audio_uart_streamer.v), 2 Mbaud 8N1:
    moi mau = 3 byte: [1 s23..s17] [0 s16..s10] [0 s9..s3]  (21 bit bu 2)
Tan so lay mau cua FPGA = 100 MHz / 2048 = 48828.125 Hz,
script chuyen ve 48000 Hz chuan truoc khi nen MP3.
"""
import argparse
import sys
import time
import wave

import numpy as np

FS_FPGA = 100_000_000 / 2048        # 48828.125 Hz
FS_OUT = 48_000
RESAMPLE_UP, RESAMPLE_DOWN = 3072, 3125   # 48000 / 48828.125 = 3072 / 3125


def parse_stream(data: bytes):
    """Tach chuoi byte thanh mang mau 21 bit co dau. Tra ve (mau, so byte bo qua)."""
    b = np.frombuffer(data, dtype=np.uint8)
    if len(b) < 3:
        return np.zeros(0, dtype=np.int32), len(b)
    ok = ((b[:-2] & 0x80) != 0) & ((b[1:-1] & 0x80) == 0) & ((b[2:] & 0x80) == 0)
    idx = np.nonzero(ok)[0]
    v = ((b[idx].astype(np.int32) & 0x7F) << 14) \
        | ((b[idx + 1].astype(np.int32) & 0x7F) << 7) \
        | (b[idx + 2].astype(np.int32) & 0x7F)
    v = np.where(v & (1 << 20), v - (1 << 21), v)
    return v.astype(np.int32), len(b) - 3 * len(idx)


def process(samples: np.ndarray, normalize: bool) -> np.ndarray:
    """Bo DC, chuan hoa am luong, chuyen tan so ve 48 kHz, tra ve int16."""
    from scipy.signal import resample_poly

    x = samples.astype(np.float64) / (1 << 20)        # ve khoang [-1, 1)
    x -= x.mean()
    x = resample_poly(x, RESAMPLE_UP, RESAMPLE_DOWN)
    peak = np.max(np.abs(x)) if len(x) else 0.0
    if normalize and peak > 0:
        x *= 0.89 / peak                                # dinh ~ -1 dBFS
    x = np.clip(x, -1.0, 1.0)
    return (x * 32767).astype(np.int16)


def save_wav(path, pcm16, fs):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(fs)
        w.writeframes(pcm16.tobytes())


def save_mp3(path, pcm16, fs, bitrate):
    import lameenc
    enc = lameenc.Encoder()
    enc.set_bit_rate(bitrate)
    enc.set_in_sample_rate(fs)
    enc.set_channels(1)
    enc.set_quality(2)                                  # 2 = chat luong cao
    mp3 = enc.encode(pcm16.tobytes()) + enc.flush()
    with open(path, "wb") as f:
        f.write(mp3)


def record(port, baud, seconds):
    import serial
    need = int(seconds * FS_FPGA * 3)
    buf = bytearray()
    with serial.Serial(port, baud, timeout=0.2) as ser:
        if hasattr(ser, "set_buffer_size"):             # Windows
            try:
                ser.set_buffer_size(rx_size=1 << 20)
            except Exception:
                pass
        ser.reset_input_buffer()
        print(f"Dang ghi {seconds:g} s tu {port} ... (Ctrl+C de dung som)")
        t0 = time.time()
        try:
            while len(buf) < need:
                chunk = ser.read(ser.in_waiting or 4096)
                buf += chunk
                done = len(buf) / need
                print(f"\r  {done*100:5.1f}%  ({len(buf)/1024:.0f} KB)", end="", flush=True)
                if not chunk and time.time() - t0 > 3 and len(buf) == 0:
                    print("\nKhong nhan duoc du lieu. Kiem tra cong COM, bitstream da nap, va nut reset.")
                    sys.exit(1)
        except KeyboardInterrupt:
            print("\nDung som theo yeu cau.")
        print()
        elapsed = time.time() - t0
    return bytes(buf), elapsed


def main():
    ap = argparse.ArgumentParser(description="Ghi am tu Basys 3 qua UART va luu MP3")
    ap.add_argument("--port", help="Cong COM cua Basys 3, vd COM5 (Windows) hoac /dev/ttyUSB1")
    ap.add_argument("--baud", type=int, default=2_000_000)
    ap.add_argument("--seconds", type=float, default=10.0, help="Thoi gian ghi (giay)")
    ap.add_argument("--out", default="ghi_am.mp3", help="Ten file MP3")
    ap.add_argument("--bitrate", type=int, default=192, help="Bitrate MP3 (kbps)")
    ap.add_argument("--no-normalize", action="store_true", help="Khong tu khuech dai am luong")
    ap.add_argument("--wav", action="store_true", help="Luu them ban WAV")
    ap.add_argument("--list-ports", action="store_true", help="Liet ke cac cong COM")
    args = ap.parse_args()

    if args.list_ports:
        from serial.tools import list_ports
        for p in list_ports.comports():
            print(f"{p.device:10s} {p.description}")
        return
    if not args.port:
        ap.error("can --port (dung --list-ports de xem cac cong)")

    raw, elapsed = record(args.port, args.baud, args.seconds)
    samples, skipped = parse_stream(raw)
    print(f"Nhan {len(raw)} byte trong {elapsed:.1f} s -> {len(samples)} mau "
          f"({len(samples)/FS_FPGA:.2f} s am thanh), bo qua {skipped} byte loi.")
    if len(samples) == 0:
        print("Khong co mau hop le. Kiem tra toc do baud va bitstream.")
        sys.exit(1)
    rate = len(raw) / 3 / max(elapsed, 1e-6)
    if rate < 0.95 * FS_FPGA:
        print(f"Canh bao: toc do nhan ~{rate:.0f} mau/s, thap hon {FS_FPGA:.0f} -> co the mat du lieu.")

    pcm = process(samples, normalize=not args.no_normalize)

    if args.wav:
        wav_path = args.out.rsplit(".", 1)[0] + ".wav"
        save_wav(wav_path, pcm, FS_OUT)
        print(f"Da luu {wav_path}")
    try:
        save_mp3(args.out, pcm, FS_OUT, args.bitrate)
        print(f"Da luu {args.out}")
    except ImportError:
        wav_path = args.out.rsplit(".", 1)[0] + ".wav"
        save_wav(wav_path, pcm, FS_OUT)
        print(f"Chua cai 'lameenc' nen chi luu {wav_path}. Cai: pip install lameenc")


if __name__ == "__main__":
    main()
