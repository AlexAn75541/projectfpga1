import math
import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values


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
    kokoro_voice: str = ""
    sapi_voice: str = ""
    translation: str = "placeholder"
    translation_model: str = "hy-mt3-flash-1.8b-FLM"
    screen_format: str = "both"
    source_language: str = "vi-VN"
    target_language: str = "en-US"
    max_record_seconds: float = 25.0
    ack_timeout: float = 1.0
    inference_timeout: float = 50.0

    @classmethod
    def load(cls, *, port=None, baud=None, fallback_port=None):
        env_file = dotenv_values(Path(__file__).with_name(".env"), interpolate=False, encoding="utf-8-sig")
        defaults = cls()
        overrides = {"port": port, "baud": baud, "fallback_port": fallback_port}
        values = {}
        for name in cls.__dataclass_fields__:
            key = "VOICEBRIDGE_" + name.upper()
            default = getattr(defaults, name)
            value = overrides.get(name)
            if value is None:
                value = os.environ.get(key, env_file.get(key))
            if value is not None:
                try:
                    values[name] = type(default)(value)
                except ValueError:
                    raise ValueError(f"Invalid {key}") from None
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
        if self.tts not in {"sapi", "kokoro"} or self.translation not in {"placeholder", "lemonade", "off"}:
            raise ValueError("TTS must be sapi or kokoro; translation must be placeholder, lemonade or off")
        if self.screen_format not in {"both", "output"}:
            raise ValueError("screen_format must be both or output")
        for name in ("source_language", "target_language"):
            if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", getattr(self, name)):
                raise ValueError(f"{name} must be a language tag such as en-US")
        for name in ("stt_model", "tts_model", "translation_model"):
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:+-]{0,127}", getattr(self, name)):
                raise ValueError(f"{name} must be a Lemonade model ID")
        return self
