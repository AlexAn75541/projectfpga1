#!/usr/bin/env python3
"""
song_cong.py - Vua phat am thanh ra loa, vua ghi am tu mic, cung luc,
qua Basys 3 (INMP441 + MAX98357A). Dat cung thu muc voi phat_mp3.py
va ghi_am_mp3.py.

Can cai:  pip install pyserial numpy scipy miniaudio lameenc

Vi du:
    # phat bai hat va ghi am suot thoi gian phat
    python song_cong.py --port COM5 --play bai_hat.mp3 --record ghi_am.mp3

    # chi phat
    python song_cong.py --port COM5 --play bai_hat.mp3

    # chi ghi am 15 giay
    python song_cong.py --port COM5 --record ghi_am.mp3 --seconds 15
"""
import argparse
import time

import numpy as np

from phat_mp3 import (FS_FPGA, FLUSH_CMD, UartParser, load_audio, pack,
                      open_port, start_session, stream)
from ghi_am_mp3 import FS_OUT, process, save_mp3, save_wav


def record_only(ser, parser, seconds):
    start_session(ser, parser)
    t0 = time.time()
    while time.time() - t0 < seconds:
        parser.feed(ser.read(ser.in_waiting or 1))
        print(f"\r  {time.time() - t0:5.1f} / {seconds:g} s", end="", flush=True)
    print()


def save_recording(samples, args):
    if len(samples) == 0:
        print("Khong nhan duoc mau mic nao. Kiem tra day mic va bitstream.")
        return
    print(f"Da ghi {len(samples) / FS_FPGA:.1f} s am thanh tu mic.")
    pcm = process(np.asarray(samples, dtype=np.int32), normalize=not args.no_normalize)
    if args.wav:
        wav_path = args.record.rsplit(".", 1)[0] + ".wav"
        save_wav(wav_path, pcm, FS_OUT)
        print(f"Da luu {wav_path}")
    try:
        save_mp3(args.record, pcm, FS_OUT, args.bitrate)
        print(f"Da luu {args.record}")
    except ImportError:
        wav_path = args.record.rsplit(".", 1)[0] + ".wav"
        save_wav(wav_path, pcm, FS_OUT)
        print(f"Chua cai 'lameenc' nen chi luu {wav_path}. Cai: pip install lameenc")


def main():
    ap = argparse.ArgumentParser(description="Vua phat vua ghi am qua Basys 3")
    ap.add_argument("--port", required=True, help="Cong COM cua Basys 3, vd COM5")
    ap.add_argument("--baud", type=int, default=2_000_000)
    ap.add_argument("--play", help="File de phat ra loa (mp3, wav, flac)")
    ap.add_argument("--record", help="File MP3 de luu am thanh tu mic")
    ap.add_argument("--seconds", type=float, default=10.0,
                    help="Thoi gian ghi khi khong phat gi (giay)")
    ap.add_argument("--volume", type=float, default=0.5, help="Am luong phat 0..1")
    ap.add_argument("--bitrate", type=int, default=192, help="Bitrate MP3 ghi am (kbps)")
    ap.add_argument("--no-normalize", action="store_true", help="Khong tu khuech dai ban ghi")
    ap.add_argument("--wav", action="store_true", help="Luu them ban ghi WAV")
    args = ap.parse_args()

    if not args.play and not args.record:
        ap.error("can it nhat --play hoac --record")

    frames = None
    if args.play:
        pcm = load_audio(args.play)
        print(f"Da giai ma {args.play}: {len(pcm) / FS_FPGA:.1f} s")
        frames = pack(pcm, args.volume)

    parser = UartParser(keep_samples=bool(args.record))

    with open_port(args.port, args.baud) as ser:
        try:
            if frames is not None:
                print("Dang phat" + (" va ghi am" if args.record else "") + "... (Ctrl+C de dung)")
                stream(ser, frames, parser)
            else:
                print(f"Dang ghi am {args.seconds:g} s... (Ctrl+C de dung som)")
                record_only(ser, parser, args.seconds)
        except KeyboardInterrupt:
            ser.write(FLUSH_CMD)
            ser.flush()
            print("\nDa dung.")

    if args.record:
        save_recording(parser.samples, args)


if __name__ == "__main__":
    main()
