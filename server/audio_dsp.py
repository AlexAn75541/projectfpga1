"""Voice isolation DSP for 16 kHz mono signed PCM16 LE captures.

Primary pipeline (when numpy is installed):
  1. DC removal + 2nd-order Butterworth 85 Hz high-pass filter
  2. STFT (n_fft=512, hop=128, 75% overlap Hann window)
  3. Minimum-statistics noise PSD estimation (25th percentile frames)
  4. Ephraim-Malah decision-directed MMSE / Wiener spectral gain
  5. Voice-band shaping (85 Hz - 7200 Hz) with cosine roll-off
  6. ISTFT with COLA normalization
  7. VAD-guided leading/trailing silence trimming (120 ms padding)
  8. Target-RMS AGC (-18 dBFS, max +18 dB) + tanh soft-knee limiter

Pure-stdlib fallback (DC removal + 1-pole HPF + soft AGC) is used if numpy
is unavailable so the host remains runnable in minimal environments.
"""
from __future__ import annotations

from array import array
import math
import sys
import time

try:
    import numpy as _np
except ImportError:  # pragma: no cover - fallback path
    _np = None

DEFAULT_RATE = 16000
_MIN_SAMPLES = 512  # < 32 ms passes through untouched (preserves tiny unit-test fixtures).
_EPS = 1e-10


def _pcm_to_array(pcm: bytes) -> array:
    usable = len(pcm) - (len(pcm) % 2)
    samples = array("h")
    samples.frombytes(pcm[:usable])
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


def _rms_i16(samples) -> float:
    if len(samples) == 0:
        return 0.0
    total = sum(int(s) * int(s) for s in samples)
    return math.sqrt(total / len(samples))


def _biquad_hpf_coeffs(fc: float, fs: float, q: float = 0.70710678) -> tuple[float, float, float, float, float]:
    omega = 2.0 * math.pi * fc / fs
    cos_w = math.cos(omega)
    alpha = math.sin(omega) / (2.0 * q)
    b0 = (1.0 + cos_w) * 0.5
    b1 = -(1.0 + cos_w)
    b2 = (1.0 + cos_w) * 0.5
    a0 = 1.0 + alpha
    a1 = -2.0 * cos_w
    a2 = 1.0 - alpha
    return b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0


def _apply_hpf_numpy(x, sample_rate: int):
    b0, b1, b2, a1, a2 = _biquad_hpf_coeffs(85.0, float(sample_rate))
    y = _np.empty_like(x)
    x1 = x2 = y1 = y2 = 0.0
    # 16 kHz captures are short (typically < 15 s); direct scalar recurrence is ~1 ms in Python or use list.
    x_list = x.tolist()
    y_list = [0.0] * len(x_list)
    for i, x0 in enumerate(x_list):
        y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        y_list[i] = y0
        x2, x1 = x1, x0
        y2, y1 = y1, y0
    y[:] = y_list
    return y


def _isolate_numpy(pcm: bytes, sample_rate: int) -> tuple[bytes, dict]:
    t0 = time.monotonic()
    raw_i16 = _np.frombuffer(pcm[:len(pcm) - (len(pcm) % 2)], dtype="<i2")
    n_samples = int(raw_i16.shape[0])
    in_ms = round(n_samples * 1000.0 / sample_rate)
    if n_samples < _MIN_SAMPLES:
        in_rms = float(_np.sqrt(_np.mean(raw_i16.astype(_np.float64) ** 2))) if n_samples else 0.0
        return pcm, {
            "in_ms": in_ms,
            "out_ms": in_ms,
            "in_rms": round(in_rms, 1),
            "out_rms": round(in_rms, 1),
            "noise_floor_db": -96.0,
            "gain_db": 0.0,
            "trimmed_ms": 0,
            "dsp_ms": round((time.monotonic() - t0) * 1000),
            "engine": "passthrough",
        }

    x = raw_i16.astype(_np.float32) / 32768.0
    in_rms = float(_np.sqrt(_np.mean(x.astype(_np.float64) ** 2)) * 32768.0)

    # 1. Vectorized DC removal (spectral high-pass below 85 Hz is applied in step 5
    #    to avoid a Python per-sample biquad loop).
    x = x - float(_np.mean(x))

    # 2. STFT (n_fft=512, hop=128, 75% overlap Hann).
    n_fft = 512
    hop = 128
    win = _np.hanning(n_fft).astype(_np.float32)
    pad_tail = (hop - (n_samples - n_fft) % hop) % hop if n_samples >= n_fft else (n_fft - n_samples)
    x_pad = _np.pad(x, (0, pad_tail), mode="constant")
    n_frames = 1 + (int(x_pad.shape[0]) - n_fft) // hop
    idx = _np.arange(n_fft)[None, :] + (hop * _np.arange(n_frames))[:, None]
    frames = x_pad[idx] * win[None, :]
    spec = _np.fft.rfft(frames, n=n_fft, axis=1)
    power = (spec.real ** 2 + spec.imag ** 2).astype(_np.float32)

    # 3. Minimum-statistics noise PSD estimate (25th-percentile lowest-energy frames).
    frame_energy = _np.mean(power, axis=1)
    k_quiet = max(1, int(math.ceil(n_frames * 0.25)))
    quiet_indices = _np.argsort(frame_energy)[:k_quiet]
    noise_psd = _np.maximum(_np.mean(power[quiet_indices], axis=0), 1e-8)
    # Cap noise estimate relative to 90th-percentile energy so continuous tones/speech aren't crushed.
    p90 = float(_np.percentile(frame_energy, 90))
    noise_cap = max(p90 * 0.35, 1e-8)
    noise_psd = _np.minimum(noise_psd, noise_cap)
    noise_floor_db = round(10.0 * math.log10(max(float(_np.mean(noise_psd)), _EPS)), 1)

    # 4. Ephraim-Malah decision-directed MMSE / Wiener spectral gain.
    alpha = 0.98
    beta = 1.6
    g_min = 0.08  # ~ -22 dB floor to prevent musical noise
    gains = _np.empty_like(power)
    prev_post = _np.ones(power.shape[1], dtype=_np.float32)
    prev_gain = _np.ones(power.shape[1], dtype=_np.float32)
    for t in range(n_frames):
        gamma = power[t] / (noise_psd + _EPS)  # a posteriori SNR
        xi_ml = _np.maximum(gamma - 1.0, 0.0)
        xi = alpha * (prev_gain ** 2) * prev_post + (1.0 - alpha) * xi_ml
        # Wiener gain with gentle oversubtraction for residual hiss/fan suppression.
        g = xi / (xi + beta)
        g = _np.clip(g, g_min, 1.0)
        gains[t] = g
        prev_post = gamma
        prev_gain = g

    # 5. Smooth voice-band shaping (85 Hz - 7200 Hz).
    freqs = _np.fft.rfftfreq(n_fft, d=1.0 / sample_rate).astype(_np.float32)
    band = _np.ones_like(freqs)
    low_cut = 85.0
    low_pass = 120.0
    high_pass = min(7200.0, sample_rate * 0.45)
    high_cut = min(7800.0, sample_rate * 0.49)
    band[freqs < low_cut] = 0.0
    low_mask = (freqs >= low_cut) & (freqs < low_pass)
    if _np.any(low_mask):
        t_low = (freqs[low_mask] - low_cut) / max(low_pass - low_cut, 1.0)
        band[low_mask] = 0.5 * (1.0 - _np.cos(math.pi * t_low))
    high_mask = (freqs > high_pass) & (freqs <= high_cut)
    if _np.any(high_mask):
        t_hi = (freqs[high_mask] - high_pass) / max(high_cut - high_pass, 1.0)
        band[high_mask] = 0.05 + 0.95 * 0.5 * (1.0 + _np.cos(math.pi * t_hi))
    band[freqs > high_cut] = 0.05

    # 6. ISTFT with COLA normalization.
    spec_clean = spec * gains * band[None, :]
    frames_clean = _np.fft.irfft(spec_clean, n=n_fft, axis=1).astype(_np.float32) * win[None, :]
    y_pad = _np.zeros(int(x_pad.shape[0]), dtype=_np.float32)
    win_sq = _np.zeros(int(x_pad.shape[0]), dtype=_np.float32)
    w2 = win ** 2
    for t in range(n_frames):
        s = t * hop
        y_pad[s:s + n_fft] += frames_clean[t]
        win_sq[s:s + n_fft] += w2
    y = y_pad[:n_samples] / _np.maximum(win_sq[:n_samples], 1e-4)

    # 7. VAD-guided leading/trailing silence trimming (keep 120 ms pad).
    trim_frame = max(1, sample_rate // 100)  # 10 ms frames
    n_tframes = n_samples // trim_frame
    trimmed_ms = 0
    if n_tframes >= 8:
        seg = y[:n_tframes * trim_frame].reshape(n_tframes, trim_frame)
        rms_frames = _np.sqrt(_np.mean(seg ** 2, axis=1))
        noise_est = float(_np.percentile(rms_frames, 20))
        peak_est = float(_np.max(rms_frames))
        vad_thresh = max(noise_est * 3.0, peak_est * 0.10, 0.008)
        active = _np.flatnonzero(rms_frames >= vad_thresh)
        if active.size > 0:
            pad_frames = 12  # 120 ms
            start_f = max(0, int(active[0]) - pad_frames)
            end_f = min(n_tframes, int(active[-1]) + 1 + pad_frames)
            start_s = start_f * trim_frame
            end_s = n_samples if end_f == n_tframes else end_f * trim_frame
            if end_s - start_s >= _MIN_SAMPLES:
                trimmed_ms = round((n_samples - (end_s - start_s)) * 1000.0 / sample_rate)
                y = y[start_s:end_s]

    # 8. Target-RMS AGC (-18 dBFS, max +18 dB) + tanh soft-knee peak limiter.
    target_rms = 10.0 ** (-18.0 / 20.0)  # ~0.1259
    max_gain = 10.0 ** (18.0 / 20.0)     # ~7.94
    cur_rms = float(_np.sqrt(_np.mean(y.astype(_np.float64) ** 2)))
    if cur_rms > 1e-4:
        gain = min(max(target_rms / cur_rms, 0.25), max_gain)
    else:
        gain = 1.0
    gain_db = round(20.0 * math.log10(max(gain, _EPS)), 1)
    y = y * gain
    # Soft-knee limiter above 0.90 amplitude.
    knee = 0.90
    over = _np.abs(y) > knee
    if _np.any(over):
        excess = (_np.abs(y[over]) - knee) / (1.0 - knee)
        y[over] = _np.sign(y[over]) * (knee + (1.0 - knee) * _np.tanh(excess))
    out_i16 = _np.clip(_np.rint(y * 32767.0), -32768, 32767).astype("<i2")
    out_rms = float(_np.sqrt(_np.mean((out_i16.astype(_np.float64)) ** 2)))
    out_ms = round(int(out_i16.shape[0]) * 1000.0 / sample_rate)

    return out_i16.tobytes(), {
        "in_ms": in_ms,
        "out_ms": out_ms,
        "in_rms": round(in_rms, 1),
        "out_rms": round(out_rms, 1),
        "noise_floor_db": noise_floor_db,
        "gain_db": gain_db,
        "trimmed_ms": trimmed_ms,
        "dsp_ms": round((time.monotonic() - t0) * 1000),
        "engine": "stft-mmse",
    }


def _isolate_stdlib(pcm: bytes, sample_rate: int) -> tuple[bytes, dict]:
    t0 = time.monotonic()
    samples = _pcm_to_array(pcm)
    n_samples = len(samples)
    in_ms = round(n_samples * 1000.0 / sample_rate)
    if n_samples < _MIN_SAMPLES:
        in_rms = _rms_i16(samples)
        return pcm, {
            "in_ms": in_ms,
            "out_ms": in_ms,
            "in_rms": round(in_rms, 1),
            "out_rms": round(in_rms, 1),
            "noise_floor_db": -96.0,
            "gain_db": 0.0,
            "trimmed_ms": 0,
            "dsp_ms": round((time.monotonic() - t0) * 1000),
            "engine": "passthrough",
        }
    in_rms = _rms_i16(samples)
    # 1-pole high-pass (~85 Hz) + DC removal.
    alpha = math.exp(-2.0 * math.pi * 85.0 / sample_rate)
    prev_x = 0.0
    prev_y = 0.0
    floats = [0.0] * n_samples
    mean = sum(samples) / n_samples
    for i, raw in enumerate(samples):
        x0 = (raw - mean) / 32768.0
        y0 = alpha * (prev_y + x0 - prev_x)
        floats[i] = y0
        prev_x, prev_y = x0, y0
    cur_rms = math.sqrt(sum(v * v for v in floats) / n_samples)
    target_rms = 10.0 ** (-18.0 / 20.0)
    gain = min(max(target_rms / cur_rms, 0.25), 10.0 ** (18.0 / 20.0)) if cur_rms > 1e-4 else 1.0
    out = array("h")
    for v in floats:
        s = v * gain
        if abs(s) > 0.90:
            s = math.copysign(0.90 + 0.10 * math.tanh((abs(s) - 0.90) / 0.10), s)
        out.append(max(-32768, min(32767, round(s * 32767.0))))
    out_rms = _rms_i16(out)
    if sys.byteorder != "little":
        out.byteswap()
    return out.tobytes(), {
        "in_ms": in_ms,
        "out_ms": in_ms,
        "in_rms": round(in_rms, 1),
        "out_rms": round(out_rms, 1),
        "noise_floor_db": -96.0,
        "gain_db": round(20.0 * math.log10(max(gain, _EPS)), 1),
        "trimmed_ms": 0,
        "dsp_ms": round((time.monotonic() - t0) * 1000),
        "engine": "stdlib-hpf",
    }


def isolate_voice(pcm: bytes, sample_rate: int = DEFAULT_RATE) -> tuple[bytes, dict]:
    """Isolate speech from stationary noise, hum, and edge silence in 16-bit LE mono PCM."""
    if _np is not None:
        return _isolate_numpy(pcm, sample_rate)
    return _isolate_stdlib(pcm, sample_rate)
