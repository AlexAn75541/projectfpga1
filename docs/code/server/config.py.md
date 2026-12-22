# `server/config.py`

**Source:** [server/config.py](../../../server/config.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Loads and validates immutable runtime configuration from defaults, optional `server/.env`, and process environment variables (process env always wins).

## Key Defaults

| Field | Env Var | Default |
|---|---|---|
| `port` / `baud` | `VOICEBRIDGE_PORT` / `VOICEBRIDGE_BAUD` | `auto` / `921600` (`auto` or explicit `COMx`) |
| `fallback_port` | `VOICEBRIDGE_FALLBACK_PORT` | `""` (optional `COMx` if `auto` cannot connect) |
| `stt_model` | `VOICEBRIDGE_STT_MODEL` | `whisper-v3-turbo-FLM` |
| `translation` | `VOICEBRIDGE_TRANSLATION` | `placeholder` (`lemonade` enables VI→EN) |
| `translation_model` | `VOICEBRIDGE_TRANSLATION_MODEL` | `hy-mt3-flash-1.8b-FLM` |
| `screen_format` | `VOICEBRIDGE_SCREEN_FORMAT` | `both` (`IN: ... \| OUT: ...`; `output` = translation only) |
| `tts` | `VOICEBRIDGE_TTS` | `sapi` (`kokoro` optional) |
| `source_language` / `target_language` | `VOICEBRIDGE_SOURCE_LANGUAGE` / `TARGET_LANGUAGE` | `vi-VN` / `en-US` |
| `ack_timeout` / `inference_timeout` | `VOICEBRIDGE_ACK_TIMEOUT` / `INFERENCE_TIMEOUT` | `1.0 s` / `50.0 s` |

## How It Works

- Uses a frozen `@dataclass(slots=True)` and validates COM name format, baud range, TCP ports, finite timeouts, enum choices, language tags, and model ID characters.
- Credentials (`LEMONADE_API_KEY`, `GOOGLE_CLOUD_ACCESS_TOKEN`, `GOOGLE_CLOUD_QUOTA_PROJECT`) are **not** stored in `Config`; they are read directly from the process environment.
