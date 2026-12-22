"""Verbose debug logging with immediate file flushing and secret redaction."""
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path

_REDACT_RE = re.compile(
    r"(?i)((?:api[_-]?key|access[_-]?token|authorization)\s*[:=]\s*(?:Bearer\s+)?)\S+|(Bearer\s+)\S+"
)
_TRUE_VALUES = {"1", "true", "yes", "on"}
_HANDLER_TAG = "_projectfpga1_managed"


class _SecretRedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        redacted = _REDACT_RE.sub(lambda m: f"{m.group(1) or m.group(2)}<redacted>", message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


class _FlushingFileHandler(logging.FileHandler):
    def emit(self, record: logging.LogRecord) -> None:
        super().emit(record)
        self.flush()


def parse_bool_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().casefold() in _TRUE_VALUES


def close_logging() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_TAG, False):
            root.removeHandler(handler)
            try:
                handler.flush()
                handler.close()
            except OSError:
                pass


def setup_logging(
    *,
    debug: bool,
    mode: str,
    log_dir: str | Path | None = None,
    log_file: str | Path | None = None,
) -> Path | None:
    enabled = bool(debug or parse_bool_env("PROJECTFPGA1_DEBUG"))
    close_logging()

    root = logging.getLogger()
    root.setLevel(logging.DEBUG if enabled else logging.INFO)

    if enabled:
        fmt = logging.Formatter(
            "%(asctime)s.%(msecs)03d [%(levelname)s] [%(threadName)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    else:
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    redactor = _SecretRedactingFilter()

    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(logging.DEBUG if enabled else logging.INFO)
    stderr_handler.setFormatter(fmt)
    stderr_handler.addFilter(redactor)
    setattr(stderr_handler, _HANDLER_TAG, True)
    root.addHandler(stderr_handler)

    # Keep httpcore quiet so raw auth headers are never dumped; server.speech logs safely.
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.INFO)

    target: Path | None = None
    if log_file is not None:
        target = Path(log_file)
    elif enabled:
        base_dir = (
            Path(log_dir)
            if log_dir is not None
            else Path(os.environ.get("PROJECTFPGA1_LOG_DIR") or (Path(__file__).resolve().parent.parent / "logs"))
        )
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safe_mode = re.sub(r"[^A-Za-z0-9_-]", "_", mode or "run")
        target = base_dir / f"projectfpga1-{stamp}-{safe_mode}.log"

    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        file_handler = _FlushingFileHandler(target, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG if enabled else logging.INFO)
        file_handler.setFormatter(fmt)
        file_handler.addFilter(redactor)
        setattr(file_handler, _HANDLER_TAG, True)
        root.addHandler(file_handler)

    return target


def log_startup_context(
    logger: logging.Logger, *, mode: str, config, backend: str, log_path: Path | None
) -> None:
    lemonade_key = "present" if os.environ.get("LEMONADE_API_KEY") else "absent"
    google_key = "present" if os.environ.get("GOOGLE_CLOUD_ACCESS_TOKEN") else "absent"
    logger.debug(
        "Startup mode=%s pid=%d python=%s log_file=%s backend=%s port=%s fallback_port=%s "
        "baud=%d direction=%s translation=%s translation_model=%s lemonade_startup=%s "
        "lemonade_ctx_size=%d lemonade_flm_args=%r lemonade_pin=%s lemonade_save_options=%s "
        "stt_model=%s tts=%s tts_model=%s screen_format=%s source=%s target=%s lemonade_port=%d "
        "max_record_s=%s ack_timeout_s=%s inference_timeout_s=%s LEMONADE_API_KEY=%s GOOGLE_CLOUD_ACCESS_TOKEN=%s",
        mode,
        os.getpid(),
        sys.version.split()[0],
        str(log_path) if log_path else "none",
        backend,
        config.port,
        config.fallback_port or "-",
        config.baud,
        config.direction,
        config.translation,
        config.translation_model,
        config.lemonade_startup,
        config.lemonade_ctx_size,
        config.lemonade_flm_args,
        config.lemonade_pin,
        config.lemonade_save_options,
        config.stt_model,
        config.tts,
        config.tts_model,
        config.screen_format,
        config.source_language,
        config.target_language,
        config.lemonade_port,
        config.max_record_seconds,
        config.ack_timeout,
        config.inference_timeout,
        lemonade_key,
        google_key,
    )
