# `server/speech.py`

**Source:** [server/speech.py](../../../server/speech.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Speech pipeline supporting local **AMD Lemonade / FLM** (`whisper-v3-turbo-FLM` + `hy-mt3-flash-1.8b-FLM`), a **persistent 16 kHz Windows SAPI worker**, optional Kokoro TTS, and explicit opt-in **Google Cloud REST**.

## Key Symbols

| Symbol | Role |
|---|---|
| `pcm_as_wav` / `wave_to_pcm` | 16 kHz mono PCM16 conversion (fast-path zero-copy when already 16 kHz mono) |
| `format_screen_text` | Formats `IN: <input> \| OUT: <output>` (ASCII-transliterated, fairly truncated ≤ 192 B; `output` mode returns translation only) |
| `Budget` | Shared monotonic deadline + `threading.Event` cancellation guard |
| `Lemonade` | Loopback-only (`127.0.0.1:13305`) HTTP adapter with cached readiness, `load_options()` (`auto`/`asis`/`custom`), bidirectional `vi-en`/`en-vi` translation, `load_model()`, `unload_model()`, and `loaded_models()` |
| `_SapiWorker` / `sapi_wave` | Persistent `powershell.exe` + `System.Speech` worker outputting 16 kHz mono PCM16 directly to memory |
| `Google` | Opt-in REST STT / Translate v2 / TTS using `GOOGLE_CLOUD_ACCESS_TOKEN` |
| `Pipeline` | Orchestrates `warmup()`, `preload(target=...)`, `unload(target=...)`, `model_status()`, `run()` (publishes `stt_ms`, `translation_ms`, `tts_ms`, `pipeline_ms`), and `close()` |

## How It Works

- Loads `certifi` CA bundle once (`CA_CONTEXT`) and disables redirects/proxies (`trust_env=False`).
- Refuses missing or cloud-backed Lemonade models — never triggers auto-downloads.
- Invalidates readiness cache on POST `SpeechError` so subsequent turns re-verify model state.
- Translates with `temperature: 0`, `max_tokens: 160`, `enable_thinking: False`, and rejects non-`stop` finish reasons.

## Related & Verification

- Verified by `test_speech.py` in [tests.md](tests.md).
