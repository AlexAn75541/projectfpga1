import math
import os
import re
import shlex
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}
_ALLOWED_PMODES = {"powersaver", "balanced", "performance", "turbo"}
_NUMERIC_FLM_FLAGS = {"--prefill-chunk-len", "--img-pre-resize", "--socket", "--q-len", "--preemption"}
_DIRECTION_LANGS = {
    "vi-en": ("vi-VN", "en-US"),
    "en-vi": ("en-US", "vi-VN"),
}


def _parse_bool(value, key: str) -> bool:
    if isinstance(value, bool):
        return value
    norm = str(value).strip().casefold()
    if norm in _TRUE_VALUES:
        return True
    if norm in _FALSE_VALUES:
        return False
    raise ValueError(f"Invalid {key}")


def _validate_flm_args(raw: str) -> None:
    text = raw.strip()
    if not text:
        return
    try:
        tokens = shlex.split(text)
    except ValueError:
        raise ValueError("Invalid lemonade_flm_args syntax") from None
    idx = 0
    while idx < len(tokens):
        flag = tokens[idx]
        if flag == "--pmode":
            if idx + 1 >= len(tokens) or tokens[idx + 1] not in _ALLOWED_PMODES:
                raise ValueError("Invalid --pmode value; use powersaver, balanced, performance, or turbo")
            idx += 2
        elif flag in _NUMERIC_FLM_FLAGS:
            if idx + 1 >= len(tokens) or not re.fullmatch(r"-?[0-9]+", tokens[idx + 1]):
                raise ValueError(f"{flag} requires an integer value")
            idx += 2
        else:
            raise ValueError(f"Unsupported FLM startup flag: {flag}")


@dataclass(frozen=True, slots=True)
class Config:
    port: str = "auto"
    fallback_port: str = ""
    baud: int = 921600
    dashboard_port: int = 8765
    lemonade_port: int = 13305
    stt_model: str = "whisper-v3-turbo-FLM"
    tts_model: str = "kokoro-v1"
    tts: str = "sapi"
    kokoro_voice: str = "af_heart"
    sapi_voice: str = ""
    translation: str = "lemonade"
    translation_model: str = "hy-mt3-flash-1.8b-FLM"
    direction: str = "vi-en"
    lemonade_startup: str = "auto"
    lemonade_ctx_size: int = -1
    lemonade_flm_args: str = ""
    lemonade_pin: bool = True
    lemonade_save_options: bool = False
    screen_format: str = "both"
    capture_mode: str = "ptt"
    voice_isolation: bool = True
    source_language: str = "vi-VN"
    target_language: str = "en-US"
    max_record_seconds: float = 25.0
    ack_timeout: float = 1.0
    inference_timeout: float = 50.0

    @classmethod
    def load(
        cls,
        *,
        port=None,
        baud=None,
        fallback_port=None,
        direction=None,
        lemonade_startup=None,
        lemonade_ctx_size=None,
        lemonade_flm_args=None,
        lemonade_pin=None,
        lemonade_save_options=None,
        capture_mode=None,
        voice_isolation=None,
    ):
        env_file = dotenv_values(Path(__file__).with_name(".env"), interpolate=False, encoding="utf-8-sig")
        defaults = cls()
        overrides = {
            "port": port,
            "baud": baud,
            "fallback_port": fallback_port,
            "direction": direction,
            "lemonade_startup": lemonade_startup,
            "lemonade_ctx_size": lemonade_ctx_size,
            "lemonade_flm_args": lemonade_flm_args,
            "lemonade_pin": lemonade_pin,
            "lemonade_save_options": lemonade_save_options,
            "capture_mode": capture_mode,
            "voice_isolation": voice_isolation,
        }
        values = {}
        explicit = set()
        for name in cls.__dataclass_fields__:
            key = "PROJECTFPGA1_" + name.upper()
            default = getattr(defaults, name)
            value = overrides.get(name)
            if value is None:
                value = os.environ.get(key, env_file.get(key))
            if value is not None:
                explicit.add(name)
                if isinstance(default, bool):
                    values[name] = _parse_bool(value, key)
                else:
                    try:
                        values[name] = type(default)(value)
                    except ValueError:
                        raise ValueError(f"Invalid {key}") from None
        # Sync direction <-> source/target languages unless overridden explicitly.
        eff_dir = values.get("direction", defaults.direction).strip().casefold()
        if "direction" in explicit:
            if eff_dir in _DIRECTION_LANGS:
                src, dst = _DIRECTION_LANGS[eff_dir]
                if "source_language" not in explicit:
                    values["source_language"] = src
                if "target_language" not in explicit:
                    values["target_language"] = dst
            values["direction"] = eff_dir
        elif "source_language" in explicit or "target_language" in explicit:
            src_val = values.get("source_language", defaults.source_language).casefold()
            dst_val = values.get("target_language", defaults.target_language).casefold()
            if src_val.startswith("en") and dst_val.startswith("vi"):
                values["direction"] = "en-vi"
            elif src_val.startswith("vi") and dst_val.startswith("en"):
                values["direction"] = "vi-en"
        return cls(**values).validate()

    def validate(self):
        port_val = self.port.strip()
        if port_val.casefold() != "auto" and not re.fullmatch(r"COM[1-9][0-9]{0,4}", port_val, re.IGNORECASE):
            raise ValueError("Set port to 'auto' or a Windows serial device such as COM5")
        fallback_val = self.fallback_port.strip()
        if fallback_val and not re.fullmatch(r"COM[1-9][0-9]{0,4}", fallback_val, re.IGNORECASE):
            raise ValueError("Set fallback_port to a Windows serial device such as COM5")
        if not 1 <= self.baud <= 4_000_000:
            raise ValueError("Baud must be between 1 and 4000000")
        if not 1 <= self.dashboard_port <= 65535 or not 1 <= self.lemonade_port <= 65535:
            raise ValueError("TCP ports must be between 1 and 65535")
        for name, ceiling in [("max_record_seconds", 50), ("ack_timeout", 10), ("inference_timeout", 300)]:
            val = getattr(self, name)
            if not math.isfinite(val) or not 0.1 <= val <= ceiling:
                raise ValueError(f"{name} must be between 0.1 and {ceiling} seconds")
        if self.tts not in {"sapi", "kokoro"}:
            raise ValueError("TTS must be sapi or kokoro")
        if self.translation != "lemonade":
            raise ValueError("translation must be lemonade")
        if self.direction not in _DIRECTION_LANGS:
            raise ValueError("direction must be vi-en or en-vi")
        if self.lemonade_startup not in {"auto", "asis", "custom"}:
            raise ValueError("lemonade_startup must be auto, asis, or custom")
        if self.lemonade_ctx_size != -1 and not 256 <= self.lemonade_ctx_size <= 262144:
            raise ValueError("lemonade_ctx_size must be -1 or between 256 and 262144")
        _validate_flm_args(self.lemonade_flm_args)
        if self.screen_format not in {"both", "output"}:
            raise ValueError("screen_format must be both or output")
        if self.capture_mode not in {"ptt", "auto"}:
            raise ValueError("capture_mode must be ptt or auto")
        for name in ("source_language", "target_language"):
            if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", getattr(self, name)):
                raise ValueError(f"{name} must be a language tag such as en-US")
        for name in ("stt_model", "tts_model", "translation_model"):
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:+-]{0,127}", getattr(self, name)):
                raise ValueError(f"{name} must be a Lemonade model ID")
        return self
