# `server/config.py`

**Source:** [server/config.py](../../../server/config.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Loads and validates immutable runtime configuration from defaults, optional `server/.env`, and process environment variables (process env always wins).

## Key Defaults

| Field | Env Var | Default |
|---|---|---|
| `port` / `baud` | `PROJECTFPGA1_PORT` / `PROJECTFPGA1_BAUD` | `auto` / `921600` (`auto` or explicit `COMx`) |
| `fallback_port` | `PROJECTFPGA1_FALLBACK_PORT` | `""` (optional `COMx` if `auto` cannot connect) |
| `stt_model` | `PROJECTFPGA1_STT_MODEL` | `whisper-v3-turbo-FLM` |
| `translation` | `PROJECTFPGA1_TRANSLATION` | `lemonade` (local translation is Lemonade-only) |
| `direction` | `PROJECTFPGA1_DIRECTION` | `vi-en` (`vi-en` or `en-vi`; auto-syncs `source`/`target` languages) |
| `translation_model` | `PROJECTFPGA1_TRANSLATION_MODEL` | `hy-mt3-flash-1.8b-FLM` |
| `lemonade_startup` | `PROJECTFPGA1_LEMONADE_STARTUP` | `auto` (`auto`, `asis`, or `custom`) |
| `lemonade_ctx_size` / `lemonade_flm_args` | `PROJECTFPGA1_LEMONADE_CTX_SIZE` / `FLM_ARGS` | `-1` / `""` (safe allowlisted `flm serve` flags only) |
| `lemonade_pin` / `lemonade_save_options` | `PROJECTFPGA1_LEMONADE_PIN` / `SAVE_OPTIONS` | `true` / `false` |
| `screen_format` | `PROJECTFPGA1_SCREEN_FORMAT` | `both` (`IN: ... \| OUT: ...`; `output` = translation only) |
| `tts` | `PROJECTFPGA1_TTS` | `sapi` (`kokoro` optional) |
| `source_language` / `target_language` | `PROJECTFPGA1_SOURCE_LANGUAGE` / `TARGET_LANGUAGE` | `vi-VN` / `en-US` |
| `ack_timeout` / `inference_timeout` | `PROJECTFPGA1_ACK_TIMEOUT` / `INFERENCE_TIMEOUT` | `1.0 s` / `50.0 s` |

## How It Works

- Uses a frozen `@dataclass(slots=True)` and validates COM name format, baud range, TCP ports, finite timeouts, enum choices, language tags, and model ID characters.
- Credentials (`LEMONADE_API_KEY`, `GOOGLE_CLOUD_ACCESS_TOKEN`, `GOOGLE_CLOUD_QUOTA_PROJECT`) are **not** stored in `Config`; they are read directly from the process environment.
