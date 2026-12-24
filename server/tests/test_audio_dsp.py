import math
import random
import struct
import unittest

from server.audio_dsp import isolate_voice


def _tone(freq: float, n_samples: int, amp: float, rate: int = 16000) -> list[float]:
    return [amp * math.sin(2.0 * math.pi * freq * i / rate) for i in range(n_samples)]


def _pack(samples: list[float]) -> bytes:
    return struct.pack(
        f"<{len(samples)}h",
        *(max(-32768, min(32767, round(s * 32767.0))) for s in samples),
    )


def _unpack(pcm: bytes) -> list[float]:
    count = len(pcm) // 2
    return [v / 32768.0 for v in struct.unpack(f"<{count}h", pcm)]


def _rms(xs: list[float]) -> float:
    return math.sqrt(sum(x * x for x in xs) / max(1, len(xs)))


class AudioDspTests(unittest.TestCase):
    def test_tiny_buffer_passthrough(self):
        raw = b"\x01\x02"
        out, stats = isolate_voice(raw)
        self.assertEqual(out, raw)
        self.assertEqual(stats["engine"], "passthrough")

    def test_trims_leading_and_trailing_silence(self):
        rate = 16000
        lead = [0.0] * (rate // 2)      # 500 ms silence
        speech = _tone(440.0, rate // 2, 0.25, rate)  # 500 ms voice-band tone
        tail = [0.0] * (rate // 2)      # 500 ms silence
        pcm = _pack(lead + speech + tail)
        clean, stats = isolate_voice(pcm, sample_rate=rate)
        self.assertGreater(len(clean), 0)
        self.assertEqual(len(clean) % 2, 0)
        self.assertGreater(stats["trimmed_ms"], 400)
        self.assertLess(stats["out_ms"], stats["in_ms"])

    def test_improves_snr_against_hum_and_white_noise(self):
        rng = random.Random(42)
        rate = 16000
        n = rate  # 1.0 s
        hum = _tone(50.0, n, 0.12, rate)
        noise = [rng.gauss(0.0, 0.03) for _ in range(n)]
        speech = [0.0] * (n // 4) + _tone(600.0, n // 2, 0.20, rate) + [0.0] * (n // 4)
        noisy = [h + nz + s for h, nz, s in zip(hum, noise, speech)]
        clean_bytes, stats = isolate_voice(_pack(noisy), sample_rate=rate)
        clean = _unpack(clean_bytes)
        self.assertEqual(len(clean_bytes) % 2, 0)
        self.assertGreater(len(clean), rate // 2)
        # Estimate ratio of speech-region RMS vs quiet-edge RMS before and after DSP.
        in_edge = _rms(noisy[:rate // 6])
        in_mid = _rms(noisy[rate // 3:2 * rate // 3])
        out_n = len(clean)
        out_edge = _rms(clean[:max(1, out_n // 10)])
        out_mid = _rms(clean[out_n // 3:2 * out_n // 3])
        self.assertGreater(out_mid / max(out_edge, 1e-6), in_mid / max(in_edge, 1e-6))
        self.assertIn(stats["engine"], {"stft-mmse", "stdlib-hpf"})


if __name__ == "__main__":
    unittest.main()
